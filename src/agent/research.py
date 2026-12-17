"""Public internet research for previously asked company and role interview questions."""

import asyncio
import html
import re
from typing import Any

import httpx

_TAG_RE = re.compile(r"<[^>]+>")
_PRIVATE_TERM_RE = re.compile(
    r"@|https?://|www\.|\d[\d\s().+-]{6,}\d|(?:sentinel|private\.invalid)\b",
    re.I,
)
MAX_SOURCES = 5
MAX_SNIPPETS = 8


def sanitize_term(value: str, limit: int = 80) -> str:
    """Keep only non-private company/role text safe to send to public search APIs."""
    cleaned = re.sub(r"\s+", " ", (value or "")).strip()[:limit]
    if not cleaned or _PRIVATE_TERM_RE.search(cleaned):
        return ""
    return cleaned


def _strip_tags(raw: str) -> str:
    return re.sub(r"\s+", " ", _TAG_RE.sub(" ", html.unescape(raw or ""))).strip()


async def _search_hn(client: httpx.AsyncClient, query: str) -> list[dict[str, str]]:
    res = await client.get(
        "https://hn.algolia.com/api/v1/search",
        params={"query": query, "tags": "story", "hitsPerPage": 6},
    )
    res.raise_for_status()
    items = []
    for hit in res.json().get("hits", []):
        oid = hit.get("objectID")
        title = _strip_tags(hit.get("title") or hit.get("story_title") or "")
        if "who is hiring" in title.lower():
            continue
        snippet = _strip_tags(hit.get("story_text") or hit.get("comment_text") or title)
        if not snippet:
            continue
        url = hit.get("url") or (
            f"https://news.ycombinator.com/item?id={oid}" if oid else ""
        )
        if url:
            items.append(
                {
                    "title": (title or "Hacker News interview discussion")[:140],
                    "url": str(url)[:400],
                    "snippet": snippet[:240],
                }
            )
    return items[:2]


async def _search_stackexchange(
    client: httpx.AsyncClient, query: str
) -> list[dict[str, str]]:
    res = await client.get(
        "https://api.stackexchange.com/2.3/search/advanced",
        params={
            "q": query,
            "site": "stackoverflow",
            "pagesize": 4,
            "sort": "relevance",
        },
    )
    res.raise_for_status()
    items = []
    for row in res.json().get("items", []):
        title = _strip_tags(row.get("title") or "")
        url = str(row.get("link") or "")
        if title and url:
            items.append(
                {
                    "title": title[:140],
                    "url": url[:400],
                    "snippet": f"Stack Overflow Q&A: {title}"[:240],
                }
            )
    return items


async def _search_github(client: httpx.AsyncClient, query: str) -> list[dict[str, str]]:
    res = await client.get(
        "https://api.github.com/search/repositories",
        params={"q": query, "sort": "stars", "per_page": 3},
        headers={"Accept": "application/vnd.github+json"},
    )
    res.raise_for_status()
    items = []
    for repo in res.json().get("items", []):
        name = str(repo.get("full_name") or "").strip()
        desc = _strip_tags(repo.get("description") or "")
        url = str(repo.get("html_url") or "")
        if name and url:
            items.append(
                {
                    "title": f"GitHub: {name}"[:140],
                    "url": url[:400],
                    "snippet": (desc or f"Interview questions repository {name}")[:240],
                }
            )
    return items


async def search_interview_questions(
    company: str,
    role: str,
    skills: list[str],
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    """Query public internet sources for company/role interview questions."""
    safe_company = sanitize_term(company, 60)
    safe_role = sanitize_term(role, 80)
    top_skills = [sanitize_term(s, 30) for s in skills[:3] if sanitize_term(s, 30)]

    if not (safe_company or safe_role or top_skills):
        return {"sources": [], "snippets": []}

    focus = " ".join(p for p in (safe_company, safe_role) if p) or " ".join(top_skills)
    hn_query = f"{focus} interview questions".strip()
    tech_query = " ".join(p for p in (safe_role, *top_skills[:2], "interview") if p)
    gh_query = (
        f"{safe_company} interview questions".strip()
        if safe_company
        else f"{' '.join(top_skills[:2]) or safe_role} interview questions".strip()
    )

    async with httpx.AsyncClient(
        timeout=4.0,
        transport=transport,
        headers={"User-Agent": "PrepLoopCapstone/1.0"},
    ) as client:
        batches = await asyncio.gather(
            _search_hn(client, hn_query),
            _search_stackexchange(client, tech_query),
            _search_github(client, gh_query),
            return_exceptions=True,
        )

    sources: list[dict[str, str]] = []
    snippets: list[str] = []
    seen_urls: set[str] = set()
    for batch in batches:
        if isinstance(batch, BaseException):
            continue
        for item in batch[:2]:
            url = item["url"]
            if url not in seen_urls and len(sources) < MAX_SOURCES:
                seen_urls.add(url)
                sources.append({"title": item["title"], "url": url})
            if item["snippet"] and len(snippets) < MAX_SNIPPETS:
                snippets.append(item["snippet"])
    return {"sources": sources, "snippets": snippets}
