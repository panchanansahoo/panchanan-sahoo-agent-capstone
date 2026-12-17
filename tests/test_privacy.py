import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from eval.run_eval import scores
from src.agent.graph import practice, sample_path
from src.agent.skills import extract
from src.api import app
from src.models import Gap, Practice


@pytest.mark.parametrize("bad", ["", "  ", None])
def test_incomplete_item(bad):
    with pytest.raises(ValidationError):
        Practice(
            practiceQuestions=[
                dict(question="Explain", hint=bad, sample_answer="Try this")
            ]
        )


def test_input_boundaries():
    with pytest.raises(ValueError):
        sample_path("../.env")
    with pytest.raises(ValidationError):
        Gap(matchScore=0, matchedSkills=[], missingSkills=[])
    assert not any(scores({"error": "timeout"}, {}).values())
    one_question = {
        "sheet": {
            "matchScore": None,
            "matchedSkills": [],
            "missingSkills": [],
            "analysisId": str(uuid4()),
            "createdAt": "2026-12-16T00:00:00Z",
            "talkingPoints": ["Describe a recent project."],
            "practiceQuestions": [
                {"question": "Q", "hint": "H", "sample_answer": "A"}
            ],
        },
        "mode": "general",
        "tools": ["read_text_file", "compute_skill_overlap", "save_prep_sheet"],
        "receipt": {"status": "saved"},
    }
    expected = {
        "matchScore": None,
        "matchedSkills": [],
        "missingSkills": [],
        "mode": "general",
    }
    assert scores(one_question, expected)["question_json"] == 0
    assert extract("Python, not R, without Docker, no PHP required") == ["Python"]
    assert extract("Experience: no. Skills: Python, SQL") == ["Python", "SQL"]
    gaps_no_project = {
        "sheet": {
            "matchScore": 0,
            "matchedSkills": [],
            "missingSkills": ["Docker"],
            "analysisId": str(uuid4()),
            "createdAt": "2026-12-16T00:00:00Z",
            "talkingPoints": ["Describe a recent project."],
            "practiceQuestions": [
                {"question": f"Q{i}", "hint": "H", "sample_answer": "A"}
                for i in range(4)
            ],
            "projectSuggestions": [],
        },
        "mode": "gaps",
        "tools": ["read_text_file", "compute_skill_overlap", "save_prep_sheet"],
        "receipt": {"status": "saved"},
    }
    assert (
        scores(
            gaps_no_project,
            {
                "matchScore": 0,
                "matchedSkills": [],
                "missingSkills": ["Docker"],
                "mode": "gaps",
            },
        )["question_json"]
        == 0
    )


class Fake:
    def __init__(self, broken=False):
        self.calls = []
        self.broken = broken

    async def ainvoke(self, messages, config):
        self.calls.append(messages[-1][1])
        if self.broken:
            return SimpleNamespace(content="{}")
        return SimpleNamespace(
            content=json.dumps(
                {"practiceQuestions": [dict(question="Q", hint="H", sample_answer="A")]}
            )
        )


async def test_invalid_response_retry():
    llm = Fake(True)
    with pytest.raises(ValueError):
        await practice(
            llm, Gap(matchScore=None, matchedSkills=[], missingSkills=[]), [], {}
        )
    assert len(llm.calls) == 2


def test_web(monkeypatch):
    token = "x" * 40
    monkeypatch.setenv("PREP_AGENT_TOKEN", token)
    monkeypatch.setenv("PREP_STORAGE_URL", "")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "")

    async def no_web(*args, **kwargs):
        return {"sources": [], "snippets": []}

    monkeypatch.setattr("src.agent.graph.search_interview_questions", no_web)
    body = {
        "analysisId": str(uuid4()),
        "jobTitle": "Private title",
        "saveTicket": "z" * 32,
        "resumeText": "Private name sentinel@test.invalid. Experienced Java engineer",
        "jobDescription": "Lead planning workshops. Contact recruiter@private.invalid.",
    }
    headers = {"Authorization": "Bearer " + token}
    with TestClient(app) as client:
        app.state.llm = Fake()
        assert client.post("/v1/analyze", json=body).status_code == 401
        assert (
            client.post(
                "/v1/analyze", json={**body, "unexpected": "secret"}, headers=headers
            ).status_code
            == 422
        )
        result = client.post("/v1/analyze", json=body, headers=headers)
        assert result.status_code == 200, result.text
        sheet = result.json()["sheet"]
        assert sheet["matchScore"] is None and not result.json()["saved"]
        payload = json.loads(app.state.llm.calls[-1])
        assert payload["matchedSkills"] == []
        assert payload["missingSkills"] == []
        assert payload["responsibilities"] == ["Lead planning workshops."]
        all_prompts = "\n".join(app.state.llm.calls)
        assert "sentinel@test.invalid" not in all_prompts
        assert "recruiter@private.invalid" not in all_prompts
        assert client.post("/v1/pdf", json=sheet, headers=headers).content.startswith(
            b"%PDF"
        )
        body["jobDescription"] = "Develop services. Python and SQL."
        assert (
            client.post("/v1/analyze", json=body, headers=headers).json()["sheet"][
                "matchScore"
            ]
            == 0
        )
