import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from src.config import ROOT
from src.ui import app


class MockUIModel:
    model = "mock-4b"

    async def ainvoke(self, messages, config):
        return SimpleNamespace(
            content=json.dumps(
                {
                    "practiceQuestions": [
                        {
                            "question": "How would you index SQL filters?",
                            "hint": "Check column order.",
                            "sample_answer": "Put equality columns before range columns in a composite index.",
                        },
                        {
                            "question": "How would you containerize a Python API?",
                            "hint": "Use multi-stage builds.",
                            "sample_answer": "Install locked dependencies in a slim image and run as a non-root user.",
                        },
                    ]
                }
            )
        )


def test_demo_ui_routes(monkeypatch):
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "")
    created_pdf = None
    try:
        with TestClient(app) as client:
            app.state.llm = MockUIModel()

            home = client.get("/")
            assert home.status_code == 200
            assert "PrepLoop" in home.text

            samples = client.get("/api/samples")
            assert samples.status_code == 200
            data = samples.json()
            assert data["model"] == "mock-4b"
            assert any(s["id"] == "kaggle-11" for s in data["samples"])

            res = client.post("/api/analyze", json={"sample": "kaggle-11"})
            assert res.status_code == 200, res.text
            payload = res.json()
            assert payload["sheet"]["matchScore"] == 27
            assert payload["tools"] == [
                "read_text_file",
                "compute_skill_overlap",
                "save_prep_sheet",
            ]
            assert payload["pdfUrl"]
            created_pdf = ROOT / "outputs" / "demo" / f"{payload['sheet']['analysisId']}.pdf"

            pdf_res = client.get(payload["pdfUrl"])
            assert pdf_res.status_code == 200
            assert pdf_res.content.startswith(b"%PDF")

            custom = client.post(
                "/api/analyze",
                json={
                    "resumeText": "Experienced Python developer.",
                    "jobDescription": "Build services with Python and SQL.",
                    "jobTitle": "Backend Engineer",
                },
            )
            assert custom.status_code == 200, custom.text
            custom_payload = custom.json()
            assert custom_payload["sheet"]["matchScore"] == 50
            custom_pdf = (
                ROOT
                / "outputs"
                / "demo"
                / f"{custom_payload['sheet']['analysisId']}.pdf"
            )
            if custom_pdf.exists():
                custom_pdf.unlink()
    finally:
        if created_pdf and created_pdf.exists():
            created_pdf.unlink()
