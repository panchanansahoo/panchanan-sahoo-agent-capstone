"""Capture the actual Langfuse callback tree to disk without network export.

By default calls local Ollama. --fixture uses a clearly labeled deterministic test
double. This does not create a hosted Langfuse Dataset or dashboard.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langfuse import Langfuse
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from src import config
from src.agent.graph import analyze
from src.agent.tools import connect


async def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", action="store_true")
    parser.add_argument("--sample", default="aliases")
    args = parser.parse_args()
    exporter = InMemorySpanExporter()
    client = Langfuse(
        public_key="local-export-only",
        secret_key="local-export-only",
        base_url="http://127.0.0.1:1",
        span_exporter=exporter,
    )
    session = uuid4().hex
    model = (
        config.model()
        if not args.fixture
        else FakeListChatModel(
            responses=[
                json.dumps(
                    {
                        "practiceQuestions": [
                            {
                                "question": "How do you filter aggregate SQL results?",
                                "hint": "Compare WHERE and HAVING.",
                                "sample_answer": "WHERE filters rows before grouping. Use HAVING for an aggregate condition such as COUNT(*) > 1.",
                            }
                        ]
                    }
                )
            ]
        )
    )
    async with connect("demo") as tools:
        result = await analyze(
            tools,
            model,
            sample=args.sample,
            channel="demo",
            session=session,
            client=client,
        )
    client.flush()
    spans = []
    for span in exporter.get_finished_spans():
        attrs = dict(span.attributes)
        event = {
            "name": span.name,
            "id": format(span.context.span_id, "016x"),
            "trace": format(span.context.trace_id, "032x"),
            "parent": format(span.parent.span_id, "016x") if span.parent else None,
            "elapsed_ms": round((span.end_time - span.start_time) / 1e6, 3),
            "attributes": {
                k: v
                for k, v in attrs.items()
                if k
                in (
                    "session.id",
                    "langfuse.trace.tags",
                    "langfuse.observation.type",
                    "langfuse.observation.input",
                    "langfuse.observation.output",
                    "langfuse.observation.usage_details",
                )
            },
        }
        spans.append(event)
    names = {s["name"] for s in spans}
    print(sorted(names))
    required = {
        "extract_skills",
        "score_gap",
        "generate_questions",
        "compute_skill_overlap",
        "save_prep_sheet",
        "read_text_file",
    }
    if not required.issubset(names):
        raise SystemExit(f"Missing trace spans: {required - names}")
    evidence = {
        "export": "Langfuse SDK in-memory exporter",
        "session": session,
        "sample": args.sample,
        "model": "TEST DOUBLE, no real token usage" if args.fixture else config.MODEL,
        "matchScore": result["gap"]["matchScore"],
        "spans": spans,
    }
    text = json.dumps(evidence, indent=2, ensure_ascii=False)
    # Tool results can contain JSON nested inside a serialized message.
    for depth in (8, 4, 2):
        text = text.replace(str(config.ROOT).replace(chr(92), chr(92) * depth), "<repo>")
    dest = config.ROOT / "docs" / "langfuse_traces"
    dest.mkdir(exist_ok=True, parents=True)
    (dest / ("fixture.json" if args.fixture else "ollama.json")).write_text(
        text + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    asyncio.run(run())
