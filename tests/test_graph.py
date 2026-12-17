import json
from types import SimpleNamespace

from eval.run_eval import scores
from src.agent.graph import analyze
from src.agent.tools import connect
from src.config import ROOT


class MockModel:
    def __init__(self):
        self.calls = []

    async def ainvoke(self, messages, config):
        self.calls.append(messages)
        assert config["recursion_limit"] <= 6
        return SimpleNamespace(
            content=json.dumps(
                {
                    "practiceQuestions": [
                        {
                            "question": "How would you test this approach?",
                            "hint": "Use a realistic input.",
                            "sample_answer": "Define the expected result, run a small trial and compare outcomes.",
                        },
                        {
                            "question": "What trade-offs would you watch in production?",
                            "hint": "Consider latency and failure recovery.",
                            "sample_answer": "Monitor p95 latency and add bounded retries with clear error reporting.",
                        },
                    ]
                }
            )
        )


async def test_public_pairs(tmp_path):
    records = json.loads((ROOT / "eval/dataset.json").read_text())
    assert 10 <= len(records) <= 15
    async with connect("eval", tmp_path) as tools:
        for row in records:
            state = await analyze(tools, MockModel(), sample=row["id"], channel="eval")
            assert {**state["gap"], "mode": state["mode"]} == row["expected"], row["id"]
            assert all(scores(state, row["expected"]).values())
            assert state["tools"] == [
                "read_text_file",
                "compute_skill_overlap",
                "save_prep_sheet",
            ]
            assert state["receipt"]["status"] == "saved"
            assert (
                (tmp_path / (state["sheet"]["analysisId"] + ".pdf"))
                .read_bytes()
                .startswith(b"%PDF")
            )
