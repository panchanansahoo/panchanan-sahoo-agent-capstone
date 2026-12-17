"""Run with python -m src.app or python src/app.py after setup."""

import argparse
import asyncio
import socket
import sys
from pathlib import Path

if __package__ in ("", None):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import config, prompts
from src.agent.graph import analyze
from src.agent.tools import connect


def parse_args():
    parser = argparse.ArgumentParser(
        description="Compare a seeded resume and JD and save a practice PDF."
    )
    parser.add_argument(
        "--sample", default="kaggle-11", help="ID from data/sample_queries.json"
    )
    parser.add_argument("--company", default="", help="Optional target company name")
    parser.add_argument("--role", default="", help="Optional target role title")
    parser.add_argument(
        "--sync-prompts",
        action="store_true",
        help="Publish the local version to Langfuse",
    )
    parser.add_argument(
        "--ui",
        action="store_true",
        help="Launch the local browser demo UI",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host for --ui")
    parser.add_argument(
        "--port", type=int, default=None, help="Port for --ui (defaults to 8501+)"
    )
    return parser, parser.parse_args()


def pick_port(host: str, requested: int | None) -> int:
    if requested is not None:
        return requested
    for port in range(8501, 8520):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind((host, port))
                return port
            except OSError:
                continue
    return 8501


async def main(parser, args):
    client = config.telemetry()
    if args.sync_prompts and not client:
        parser.error("Set Langfuse credentials before syncing prompts")
    prompt = prompts.sync(client) if args.sync_prompts else None
    try:
        async with connect() as tools:
            result = await analyze(
                tools,
                config.model(),
                sample=args.sample,
                company=args.company,
                job_title=args.role,
                client=client,
                prompt=prompt,
            )
            sheet = result["sheet"]
            print(
                "Coverage unavailable"
                if sheet["matchScore"] is None
                else f"JD skill coverage: {sheet['matchScore']}%"
            )
            for key in ["matchedSkills", "missingSkills"]:
                print(key, ", ".join(sheet[key]) or "—")
            if sheet.get("projectSuggestions"):
                print("\n--- ATS Resume Project Suggestions ---")
                for i, proj in enumerate(sheet["projectSuggestions"], 1):
                    print(
                        f"\n{i}. {proj['title']} [{', '.join(proj['targetSkills'])}]\n"
                        f"Project: {proj['description']}\n"
                        f"ATS bullet: {proj['atsBullet']}"
                    )
            for i, question in enumerate(sheet["practiceQuestions"], 1):
                print(
                    f"\n{i}. {question['question']}\nHint: {question['hint']}\nSample answer: {question['sample_answer']}"
                )
            if sheet.get("companyQuestions"):
                print("\n--- Company & Role Questions (Researched Online) ---")
                for i, question in enumerate(sheet["companyQuestions"], 1):
                    print(
                        f"\n{i}. {question['question']}\nHint: {question['hint']}\nSample answer: {question['sample_answer']}"
                    )
            if sheet.get("researchSources"):
                print("\nSources:")
                for src in sheet["researchSources"]:
                    print(f"- {src['title']}: {src['url']}")
            print("\nPDF:", result["receipt"]["location"] or "Save failed")
            if result["receipt"]["status"] != "saved":
                raise SystemExit(1)
    finally:
        if client:
            client.flush()


if __name__ == "__main__":
    _parser, _args = parse_args()
    if _args.ui:
        import uvicorn

        port = pick_port(_args.host, _args.port)
        print(f"Open PrepLoop UI at http://{_args.host}:{port}", flush=True)
        uvicorn.run("src.ui:app", host=_args.host, port=port)
    else:
        asyncio.run(main(_parser, _args))
