"""Exercise the real Ollama client and private save callback on loopback."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from uuid import uuid4

from fastapi.testclient import TestClient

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
            assert json.loads(llm["messages"][-1]["content"]) == {
                "matchedSkills": ["Node.js"],
                "missingSkills": ["SQL"],
                "responsibilities": ["Build useful tools."],
            }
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
