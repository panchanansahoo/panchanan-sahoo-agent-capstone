"""Exercise the real Ollama client and private save callback on loopback."""

import json
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src import config
from src.api import app


def test_ollama_protocol_and_storage_callback(monkeypatch):
    seen = {}
    ticket = "short-lived-test-ticket-only"
    token = "test-agent-" + "a" * 32

    class Server(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen[self.path] = (payload, self.headers.get("Authorization"))
            if self.path == "/api/chat":
                response = {
                    "model": "qwen3:4b",
                    "done": True,
                    "prompt_eval_count": 42,
                    "eval_count": 20,
                    "message": {
                        "role": "assistant",
                        "content": json.dumps(
                            {
                                "practiceQuestions": [
                                    {
                                        "question": "What can go wrong with SQL joins?",
                                        "hint": "Think about cardinality.",
                                        "sample_answer": "A one-to-many join can multiply rows. Check grouped counts.",
                                    }
                                ]
                            }
                        ),
                    },
                }
            elif self.path == "/save":
                response = {"analysisId": payload["sheet"]["analysisId"]}
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(response).encode() + b"\n")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = "http://127.0.0.1:" + str(server.server_port)
        monkeypatch.setenv("OLLAMA_BASE_URL", base)
        monkeypatch.setenv("PREP_STORAGE_URL", base + "/save")
        monkeypatch.setenv("PREP_AGENT_TOKEN", token)
        monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "")

        async def no_web(*args, **kwargs):
            return {"sources": [], "snippets": []}

        monkeypatch.setattr("src.agent.graph.search_interview_questions", no_web)
        body = {
            "resumeText": "Restricted-phrase. I use NodeJS, but also Java.",
            "jobDescription": "Build useful tools. Requires Node.js and SQL. Contact hidden@example.test.",
            "jobTitle": "Do not send title",
            "analysisId": str(uuid4()),
            "saveTicket": ticket,
        }
        with TestClient(app) as client:
            response = client.post(
                "/v1/analyze", json=body, headers={"Authorization": "Bearer " + token}
            )
            assert response.status_code == 200
            result = response.json()
            assert result["saved"] and result["sheet"]["matchScore"] == 50
            llm, auth = seen["/api/chat"]
            assert llm["options"]["num_ctx"] == 8192
            llm_payload = json.loads(llm["messages"][-1]["content"])
            assert llm_payload["matchedSkills"] == ["Node.js"]
            assert llm_payload["missingSkills"] == ["SQL"]
            assert llm_payload["responsibilities"] == ["Build useful tools."]
            assert auth is None
            save, auth = seen["/save"]
            assert save == {"ticket": ticket, "sheet": result["sheet"]}
            assert auth == "Bearer " + token
            assert "Restricted-phrase" not in json.dumps(seen)
            assert "hidden@example.test" not in json.dumps(seen)
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def _closed_port_url() -> str:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    return f"http://127.0.0.1:{port}"


def test_api_fallback_when_ollama_unavailable(monkeypatch):
    seen = {}
    ticket = "short-lived-api-fallback-ticket"
    token = "test-agent-" + "b" * 32
    api_key = "test-openai-key-" + "k" * 16

    class Server(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen[self.path] = (payload, self.headers.get("Authorization"))
            if self.path == "/v1/chat/completions":
                response = {
                    "id": "chatcmpl-test",
                    "model": "gpt-4o-mini",
                    "choices": [
                        {
                            "index": 0,
                            "message": {
                                "role": "assistant",
                                "content": json.dumps(
                                    {
                                        "practiceQuestions": [
                                            {
                                                "question": "How do you avoid N+1 queries in SQL?",
                                                "hint": "Look at joins and batching.",
                                                "sample_answer": "Join or preload related records in one query instead of querying inside loops.",
                                            },
                                            {
                                                "question": "When would you add a composite SQL index?",
                                                "hint": "Check filter and sort order.",
                                                "sample_answer": "Order columns by equality filters before range filters to match query predicates.",
                                            },
                                        ]
                                    }
                                ),
                            },
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {
                        "prompt_tokens": 55,
                        "completion_tokens": 44,
                        "total_tokens": 99,
                    },
                }
            elif self.path == "/save":
                response = {"analysisId": payload["sheet"]["analysisId"]}
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(response).encode())

    server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        monkeypatch.setenv("OLLAMA_BASE_URL", _closed_port_url())
        monkeypatch.setenv("LLM_PROVIDER", "auto")
        monkeypatch.setenv("OPENAI_API_KEY", api_key)
        monkeypatch.setenv("OPENAI_BASE_URL", base + "/v1")
        monkeypatch.setenv("OPENAI_MODEL", "gpt-4o-mini")
        monkeypatch.setenv("PREP_STORAGE_URL", base + "/save")
        monkeypatch.setenv("PREP_AGENT_TOKEN", token)
        monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "")

        async def no_web_api(*args, **kwargs):
            return {"sources": [], "snippets": []}

        monkeypatch.setattr("src.agent.graph.search_interview_questions", no_web_api)
        body = {
            "resumeText": "Restricted-phrase. I use NodeJS, but also Java.",
            "jobDescription": "Build useful tools. Requires Node.js and SQL. Contact hidden@example.test.",
            "jobTitle": "Backend Engineer",
            "analysisId": str(uuid4()),
            "saveTicket": ticket,
        }
        with TestClient(app) as client:
            response = client.post(
                "/v1/analyze", json=body, headers={"Authorization": "Bearer " + token}
            )
            assert response.status_code == 200
            result = response.json()
            assert result["saved"] and result["sheet"]["matchScore"] == 50
            assert len(result["sheet"]["practiceQuestions"]) == 2
            llm, auth = seen["/v1/chat/completions"]
            assert auth == "Bearer " + api_key
            assert llm["model"] == "gpt-4o-mini"
            assert llm["response_format"] == {"type": "json_object"}
            llm_payload = json.loads(llm["messages"][-1]["content"])
            assert llm_payload["matchedSkills"] == ["Node.js"]
            assert llm_payload["missingSkills"] == ["SQL"]
            assert llm_payload["responsibilities"] == ["Build useful tools."]
            assert "Restricted-phrase" not in json.dumps(seen)
            assert "hidden@example.test" not in json.dumps(seen)
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def test_api_provider_requires_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "api")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("LLM_API_KEY", "")
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        config.model()

    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "")
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        config.model()


def test_groq_auto_selection(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", _closed_port_url())
    monkeypatch.setenv("LLM_PROVIDER", "auto")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("LLM_API_KEY", "")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key_123")
    monkeypatch.delenv("GROQ_BASE_URL", raising=False)
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    llm = config.model()
    assert llm.api_key == "gsk_test_key_123"
    assert llm.base_url == "https://api.groq.com/openai/v1"
    assert llm.model == "llama-3.3-70b-versatile"
