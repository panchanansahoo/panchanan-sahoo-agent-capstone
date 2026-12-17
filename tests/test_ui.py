import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from src.config import ROOT
from src.ui import app
from tests.test_ingest import make_docx_bytes, make_pdf_bytes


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
                        {
                            "question": "How would you cache hot API responses with Redis?",
                            "hint": "Set explicit TTLs.",
                            "sample_answer": "Cache read-heavy keys with short TTLs and invalidate on writes.",
                        },
                        {
                            "question": "How would you deploy zero-downtime updates?",
                            "hint": "Use readiness probes.",
                            "sample_answer": "Drain traffic on SIGTERM and pass health checks before routing.",
                        },
                        {
                            "question": "How would you trace slow database queries?",
                            "hint": "Use EXPLAIN ANALYZE.",
                            "sample_answer": "Inspect execution plans and add targeted indexes for hot predicates.",
                        },
                    ],
                    "projectSuggestions": [
                        {
                            "title": "Containerized API Gateway with Redis Rate Limiting",
                            "targetSkills": ["Docker", "Redis", "SQL"],
                            "description": "Deploy a Dockerized service with Redis token-bucket rate limiting and SQL analytics.",
                            "atsBullet": "Engineered a Dockerized API service with Redis rate limiting and SQL reporting, handling 2k RPS with p95 under 40ms.",
                        }
                    ],
                }
            )
        )


def test_demo_ui_routes(monkeypatch):
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "")

    async def fake_web_search(company, role, skills):
        return {
            "sources": [
                {
                    "title": "GitHub: backend-interview-questions",
                    "url": "https://github.com/example/backend-interview-questions",
                }
            ],
            "snippets": ["How does FastAPI handle async dependencies?"],
        }

    monkeypatch.setattr("src.agent.graph.search_interview_questions", fake_web_search)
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
            assert len(payload["sheet"]["projectSuggestions"]) == 1
            assert "Docker" in payload["sheet"]["projectSuggestions"][0]["targetSkills"]
            assert len(payload["sheet"]["companyQuestions"]) >= 1
            assert payload["sheet"]["researchSources"][0]["title"].startswith("GitHub:")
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

            pdf_upload = client.post(
                "/api/extract-file",
                files={
                    "file": (
                        "resume.pdf",
                        make_pdf_bytes(["Candidate Skills: Python, FastAPI"]),
                        "application/pdf",
                    )
                },
            )
            assert pdf_upload.status_code == 200, pdf_upload.text
            assert "FastAPI" in pdf_upload.json()["text"]

            docx_upload = client.post(
                "/api/extract-file",
                files={
                    "file": (
                        "jd.docx",
                        make_docx_bytes(["Requires Python, Docker, SQL"]),
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    )
                },
            )
            assert docx_upload.status_code == 200, docx_upload.text
            assert "Docker" in docx_upload.json()["text"]

            bad_upload = client.post(
                "/api/extract-file",
                files={"file": ("bad.exe", b"nope", "application/octet-stream")},
            )
            assert bad_upload.status_code == 400

            bad_job = client.post("/api/fetch-job", json={"url": "http://127.0.0.1:8100/"})
            assert bad_job.status_code == 400

            async def fake_fetch(url):
                return {
                    "company": "Acme Cloud",
                    "jobTitle": "Cloud Engineer",
                    "jobDescription": "Build services with Python, Docker, and Kubernetes.",
                    "sourceUrl": url,
                }

            monkeypatch.setattr("src.ui.fetch_job_posting", fake_fetch)
            fetched = client.post(
                "/api/fetch-job", json={"url": "https://jobs.example.com/role"}
            )
            assert fetched.status_code == 200
            assert fetched.json()["jobTitle"] == "Cloud Engineer"

            url_analyze = client.post(
                "/api/analyze",
                json={
                    "resumeText": "Experienced Python developer.",
                    "jobUrl": "https://jobs.example.com/role",
                },
            )
            assert url_analyze.status_code == 200, url_analyze.text
            url_payload = url_analyze.json()
            assert url_payload["sheet"]["matchScore"] == 33
            assert url_payload["fetchedJob"]["jobTitle"] == "Cloud Engineer"
            url_pdf = (
                ROOT
                / "outputs"
                / "demo"
                / f"{url_payload['sheet']['analysisId']}.pdf"
            )
            if url_pdf.exists():
                url_pdf.unlink()
    finally:
        if created_pdf and created_pdf.exists():
            created_pdf.unlink()
