from types import SimpleNamespace
from uuid import uuid4

import httpx

from src.agent.graph import analyze
from src.agent.research import sanitize_term, search_interview_questions
from src.agent.tools import connect
from tests.test_graph import MockModel


def test_sanitize_term_blocks_private_values():
    assert sanitize_term("Stripe") == "Stripe"
    assert sanitize_term("user@example.com") == ""
    assert sanitize_term("https://linkedin.com/in/abc") == ""
    assert sanitize_term("sentinel@test.invalid") == ""


async def test_search_interview_questions_aggregates_sources():
    def handler(req: httpx.Request) -> httpx.Response:
        host = req.url.host
        if host == "hn.algolia.com":
            return httpx.Response(
                200,
                json={
                    "hits": [
                        {
                            "objectID": "12345",
                            "title": "Ask HN: Stripe backend interview experiences",
                            "comment_text": "<p>Asked to design an idempotent payment API.</p>",
                        }
                    ]
                },
            )
        if host == "api.stackexchange.com":
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "title": "How to implement idempotency keys in REST APIs?",
                            "link": "https://stackoverflow.com/questions/999/idempotency",
                        }
                    ]
                },
            )
        if host == "api.github.com":
            return httpx.Response(500)
        return httpx.Response(404)

    result = await search_interview_questions(
        "Stripe",
        "Backend Engineer",
        ["Python", "PostgreSQL"],
        transport=httpx.MockTransport(handler),
    )
    assert len(result["sources"]) == 2
    assert any("news.ycombinator.com" in s["url"] for s in result["sources"])
    assert any("idempotent payment API" in snip for snip in result["snippets"])


async def test_four_node_graph_populates_company_and_full_questions(monkeypatch, tmp_path):
    async def fake_search(company, role, skills):
        assert company == "Stripe"
        assert role == "Backend Engineer"
        return {
            "sources": [
                {
                    "title": "Stripe interview discussion",
                    "url": "https://news.ycombinator.com/item?id=12345",
                }
            ],
            "snippets": ["Asked to design an idempotent payment retry workflow."],
        }

    monkeypatch.setattr("src.agent.graph.search_interview_questions", fake_search)
    req = SimpleNamespace(
        analysisId=uuid4(),
        resumeText="Experienced Python and FastAPI developer.",
        jobDescription="Build resilient services with Python, PostgreSQL, and Redis.",
        company="Stripe",
        jobTitle="Backend Engineer",
        saveTicket=None,
    )
    async with connect("demo", tmp_path) as tools:
        state = await analyze(tools, MockModel(), request=req, channel="demo")
    sheet = state["sheet"]
    assert sheet["company"] == "Stripe"
    assert sheet["jobTitle"] == "Backend Engineer"
    assert len(sheet["practiceQuestions"]) == 5
    assert len(sheet["companyQuestions"]) == 4
    assert len(sheet["projectSuggestions"]) == 1
    assert "Docker" in sheet["projectSuggestions"][0]["targetSkills"]
    assert sheet["researchSources"][0]["title"] == "Stripe interview discussion"
    assert (tmp_path / f"{sheet['analysisId']}.pdf").read_bytes().startswith(b"%PDF")
