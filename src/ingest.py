"""Document text extraction (PDF/DOCX/TXT/MD) and SSRF-safe job posting fetcher."""

import html
import ipaddress
import json
import re
import socket
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx
from docx import Document
from pypdf import PdfReader

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PAGE_BYTES = 1_500_000
MAX_TEXT_CHARS = 60_000
MAX_REDIRECTS = 5
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}
ALLOWED_CONTENT_TYPES = {"text/html", "application/xhtml+xml", "text/plain"}

_SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "header", "footer"}
_BLOCK_TAGS = {
    "p",
    "div",
    "li",
    "br",
    "tr",
    "section",
    "article",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
}
_LD_JSON_RE = re.compile(
    r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)


def _clean_text(text: str) -> str:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in normalized.split("\n")]
    joined = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return joined[:MAX_TEXT_CHARS]


def _read_txt(data: bytes) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def _read_pdf(data: bytes) -> str:
    try:
        reader = PdfReader(BytesIO(data))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception as exc:
        raise ValueError("Could not read that PDF file.") from exc


def _read_docx(data: bytes) -> str:
    try:
        doc = Document(BytesIO(data))
    except Exception as exc:
        raise ValueError("Could not read that DOCX file.") from exc
    parts = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" | ".join(dict.fromkeys(cells)))
    return "\n".join(parts)


_READERS = {
    ".txt": _read_txt,
    ".md": _read_txt,
    ".pdf": _read_pdf,
    ".docx": _read_docx,
}


def extract_document_text(filename: str, data: bytes) -> str:
    """Extract plain text from uploaded PDF, DOCX, TXT, or MD bytes."""
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise ValueError(f"Unsupported file type {ext or '(none)'}. Allowed: {allowed}.")
    if not data:
        raise ValueError("Uploaded file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("Uploaded file exceeds the 5 MB limit.")

    text = _clean_text(_READERS[ext](data))
    if not text:
        hint = " If it is a scanned image PDF, paste the text instead." if ext == ".pdf" else ""
        raise ValueError(f"Could not extract text from {filename}.{hint}")
    return text


def _is_public_ip(raw_ip: str) -> bool:
    try:
        ip = ipaddress.ip_address(raw_ip.split("%", 1)[0])
    except ValueError:
        return False
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_public_url(url: str) -> str:
    """Allow only public http(s) URLs whose resolved IPs are globally routable."""
    cleaned = url.strip()
    parsed = urlsplit(cleaned)
    host = (parsed.hostname or "").rstrip(".").lower()
    if parsed.scheme.lower() not in {"http", "https"} or not host:
        raise ValueError("Enter a valid http:// or https:// job posting URL.")
    if parsed.username or parsed.password:
        raise ValueError("Job URLs with embedded credentials are not allowed.")
    if host == "localhost" or host.endswith((".local", ".internal")):
        raise ValueError("Local or private hostnames are not allowed.")
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError(f"Could not resolve host {host!r}.") from exc
    ips = [info[4][0] for info in infos if info[4]]
    if not ips or not all(_is_public_ip(ip) for ip in ips):
        raise ValueError("Private, loopback, or reserved IP addresses are not allowed.")
    return cleaned


class _VisibleTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._in_title = False
        self._in_h1 = False
        self.title_parts: list[str] = []
        self.h1_parts: list[str] = []
        self.body_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        name = tag.lower()
        if name in _SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if name == "title":
            self._in_title = True
        elif name == "h1" and not self.h1_parts:
            self._in_h1 = True
        if name in _BLOCK_TAGS:
            self.body_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        name = tag.lower()
        if name in _SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if name == "title":
            self._in_title = False
        elif name == "h1":
            self._in_h1 = False
        if not self._skip_depth and name in _BLOCK_TAGS:
            self.body_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        if self._in_title:
            self.title_parts.append(data)
        if self._in_h1:
            self.h1_parts.append(data)
        self.body_parts.append(data)


def _strip_html(raw: str) -> str:
    parser = _VisibleTextParser()
    parser.feed(html.unescape(raw))
    parser.close()
    return _clean_text("".join(parser.body_parts))


def _find_job_posting(node: Any) -> dict[str, Any] | None:
    if isinstance(node, list):
        for item in node:
            found = _find_job_posting(item)
            if found:
                return found
        return None
    if isinstance(node, dict):
        kind = node.get("@type")
        types = kind if isinstance(kind, list) else [kind]
        if any(isinstance(t, str) and t.lower() == "jobposting" for t in types):
            return node
        for key in ("@graph", "mainEntity"):
            if key in node:
                found = _find_job_posting(node[key])
                if found:
                    return found
    return None


def _extract_json_ld(raw_html: str) -> tuple[str, str, str] | None:
    for match in _LD_JSON_RE.finditer(raw_html):
        try:
            data = json.loads(html.unescape(match.group(1)).strip())
        except ValueError:
            continue
        posting = _find_job_posting(data)
        if not posting:
            continue
        title = str(posting.get("title") or "").strip()
        org = posting.get("hiringOrganization")
        company = org.get("name", "").strip() if isinstance(org, dict) else ""
        sections = []
        if title:
            sections.append(f"{title} — {company}" if company else title)
        for field in ("description", "responsibilities", "qualifications", "skills"):
            value = posting.get(field)
            if isinstance(value, list):
                value = "\n".join(str(v) for v in value if v)
            if isinstance(value, str) and value.strip():
                sections.append(_strip_html(value))
        description = _clean_text("\n\n".join(sections))
        if len(description) >= 40:
            return company[:120], title[:160], description
    return None


def _extract_html_text(raw_html: str) -> tuple[str, str]:
    parser = _VisibleTextParser()
    parser.feed(raw_html)
    parser.close()
    h1 = _clean_text("".join(parser.h1_parts))
    title = _clean_text("".join(parser.title_parts))
    return (h1 or title)[:160], _clean_text("".join(parser.body_parts))


async def fetch_job_posting(url: str, *, transport=None) -> dict[str, str]:
    """Fetch a public job posting page and extract its title and description."""
    current_url = validate_public_url(url)
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; PrepLoopBot/1.0)",
        "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.1",
    }
    async with httpx.AsyncClient(
        timeout=10.0, follow_redirects=False, transport=transport, headers=headers
    ) as client:
        for _ in range(MAX_REDIRECTS + 1):
            current_url = validate_public_url(current_url)
            try:
                res = await client.get(current_url)
            except httpx.HTTPError as exc:
                raise ValueError(f"Could not fetch job URL: {type(exc).__name__}") from exc
            if res.is_redirect:
                location = res.headers.get("location")
                if not location:
                    raise ValueError("Job URL returned an invalid redirect.")
                current_url = urljoin(current_url, location)
                continue
            break
        else:
            raise ValueError("Job URL exceeded maximum redirects.")

    if res.status_code in {401, 403, 429}:
        raise ValueError(
            "The job site blocked automated access or requires login. "
            "Please paste the job description or upload it as a file."
        )
    if res.status_code >= 400:
        raise ValueError(f"Job URL returned HTTP {res.status_code}.")

    media = res.headers.get("content-type", "").split(";")[0].strip().lower()
    if media and media not in ALLOWED_CONTENT_TYPES:
        raise ValueError(f"Unsupported job URL content type: {media}.")
    if len(res.content) > MAX_PAGE_BYTES:
        raise ValueError("Job posting page exceeds the 1.5 MB size limit.")

    if media == "text/plain":
        company, title, description = "", "", _clean_text(res.text)
    else:
        parsed = _extract_json_ld(res.text)
        if parsed:
            company, title, description = parsed
        else:
            company = ""
            title, description = _extract_html_text(res.text)

    if len(description) < 40:
        raise ValueError(
            "Could not extract job details from that page (it may require JavaScript or sign-in). "
            "Please paste the job description or upload a JD file."
        )
    return {
        "company": company[:120],
        "jobTitle": title[:160],
        "jobDescription": description,
        "sourceUrl": current_url,
    }
