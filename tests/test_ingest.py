import json
import socket
from io import BytesIO

import httpx
import pytest
from docx import Document
from reportlab.pdfgen import canvas

from src.ingest import (
    MAX_UPLOAD_BYTES,
    extract_document_text,
    fetch_job_posting,
    validate_public_url,
)


def make_pdf_bytes(lines: list[str]) -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf)
    y = 760
    for line in lines:
        c.drawString(72, y, line)
        y -= 20
    c.save()
    return buf.getvalue()


def make_docx_bytes(paragraphs: list[str], table_row: list[str] | None = None) -> bytes:
    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    if table_row:
        table = doc.add_table(rows=1, cols=len(table_row))
        for cell, val in zip(table.rows[0].cells, table_row, strict=True):
            cell.text = val
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_extract_supported_formats():
    assert extract_document_text("resume.txt", b"Skills: Python, SQL\n") == "Skills: Python, SQL"
    assert extract_document_text("jd.md", b"# Role\n\nRequires Docker") == "# Role\n\nRequires Docker"

    pdf_bytes = make_pdf_bytes(["Jane Doe", "Skills: Python, FastAPI, Docker"])
    pdf_text = extract_document_text("resume.pdf", pdf_bytes)
    assert "FastAPI" in pdf_text and "Docker" in pdf_text

    docx_bytes = make_docx_bytes(
        ["Backend Engineer"], table_row=["Skills", "PostgreSQL, Redis"]
    )
    docx_text = extract_document_text("jd.docx", docx_bytes)
    assert "Backend Engineer" in docx_text and "PostgreSQL, Redis" in docx_text


def test_extract_validation_errors():
    with pytest.raises(ValueError, match="Unsupported file type"):
        extract_document_text("resume.exe", b"mz")
    with pytest.raises(ValueError, match="empty"):
        extract_document_text("resume.txt", b"")
    with pytest.raises(ValueError, match="5 MB"):
        extract_document_text("resume.txt", b"a" * (MAX_UPLOAD_BYTES + 1))
    with pytest.raises(ValueError, match="scanned image PDF"):
        extract_document_text("scan.pdf", make_pdf_bytes([]))


@pytest.mark.parametrize(
    "bad_url",
    [
        "file:///etc/passwd",
        "ftp://example.com/job",
        "http://user:pass@example.com/job",
        "http://localhost:8000/job",
        "http://127.0.0.1:8100/health",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/internal",
        "http://[::1]:8000/",
    ],
)
def test_ssrf_blocked_urls(bad_url):
    with pytest.raises(ValueError):
        validate_public_url(bad_url)


async def test_fetch_job_json_ld(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, *args, **kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))
        ],
    )
    ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "JobPosting",
            "title": "Senior Backend Engineer",
            "hiringOrganization": {"@type": "Organization", "name": "Acme"},
            "description": "<p>Build scalable APIs with <b>Python</b>, <b>FastAPI</b>, and <b>PostgreSQL</b>.</p>",
        }
    )
    html = f'<html><head><script type="application/ld+json">{ld}</script></head><body></body></html>'
    transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200, text=html, headers={"content-type": "text/html; charset=utf-8"}
        )
    )
    result = await fetch_job_posting(
        "https://jobs.example.com/roles/123", transport=transport
    )
    assert result["jobTitle"] == "Senior Backend Engineer"
    assert "FastAPI" in result["jobDescription"]
    assert "PostgreSQL" in result["jobDescription"]


async def test_fetch_job_html_fallback_and_redirect_ssrf(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, *args, **kwargs: [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                ("127.0.0.1" if host == "127.0.0.1" else "93.184.216.34", 0),
            )
        ],
    )
    html = (
        "<html><head><title>Ignored Title</title></head><body>"
        "<nav>Home Jobs Login</nav>"
        "<h1>Platform Engineer</h1>"
        "<p>Manage Kubernetes clusters, Terraform modules, and AWS observability pipelines.</p>"
        "<footer>Copyright</footer></body></html>"
    )
    transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200, text=html, headers={"content-type": "text/html"}
        )
    )
    result = await fetch_job_posting("https://careers.example.com/1", transport=transport)
    assert result["jobTitle"] == "Platform Engineer"
    assert "Kubernetes" in result["jobDescription"]
    assert "Home Jobs Login" not in result["jobDescription"]

    redirect_transport = httpx.MockTransport(
        lambda req: httpx.Response(302, headers={"location": "http://127.0.0.1:8100/health"})
    )
    with pytest.raises(ValueError, match="Private, loopback, or reserved"):
        await fetch_job_posting(
            "https://careers.example.com/redirect", transport=redirect_transport
        )


async def test_fetch_job_blocked_or_empty(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, *args, **kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))
        ],
    )
    blocked = httpx.MockTransport(lambda req: httpx.Response(403))
    with pytest.raises(ValueError, match="blocked automated access"):
        await fetch_job_posting("https://careers.example.com/403", transport=blocked)

    js_shell = httpx.MockTransport(
        lambda req: httpx.Response(
            200, text="<html><body><div id='app'></div></body></html>", headers={"content-type": "text/html"}
        )
    )
    with pytest.raises(ValueError, match="Could not extract job details"):
        await fetch_job_posting("https://careers.example.com/spa", transport=js_shell)
