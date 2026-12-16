"""Run with python -m src.app or python src/app.py after setup."""

import argparse
import asyncio
import sys
from pathlib import Path

if __package__ in ("", None):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import config, prompts
from src.agent.graph import analyze
from src.agent.tools import connect


async def main():
    parser = argparse.ArgumentParser(
        description="Compare a seeded resume and JD and save a practice PDF."
    )
    parser.add_argument(
        "--sample", default="kaggle-11", help="ID from data/sample_queries.json"
    )
    parser.add_argument(
        "--sync-prompts",
        action="store_true",
        help="Publish the local version to Langfuse",
    )
    args = parser.parse_args()
    client = config.telemetry()
    if args.sync_prompts and not client:
        parser.error("Set Langfuse credentials before syncing prompts")
    prompt = prompts.sync(client) if args.sync_prompts else None
    try:
        async with connect() as tools:
            result = await analyze(
                tools, config.model(), sample=args.sample, client=client, prompt=prompt
            )
            sheet = result["sheet"]
            print(
                "Coverage unavailable"
                if sheet["matchScore"] is None
                else f"JD skill coverage: {sheet['matchScore']}%"
            )
            for key in ["matchedSkills", "missingSkills"]:
                print(key, ", ".join(sheet[key]) or "—")
            for i, question in enumerate(sheet["practiceQuestions"], 1):
                print(
                    f"\n{i}. {question['question']}\nHint: {question['hint']}\nSample answer: {question['sample_answer']}"
                )
            print("\nPDF:", result["receipt"]["location"] or "Save failed")
            if result["receipt"]["status"] != "saved":
                raise SystemExit(1)
    finally:
        if client:
            client.flush()


if __name__ == "__main__":
    asyncio.run(main())
