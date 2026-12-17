"""Default: a real Langfuse Dataset run. --offline uses real Ollama without Langfuse."""

import argparse
import asyncio
import json
import sys
from pathlib import Path
from uuid import uuid4

if __package__ in ("", None):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import config, prompts
from src.agent.graph import analyze
from src.agent.tools import connect
from src.models import Sheet

DATASET = "preploop/skill-gap-v1"
CHECKS = ("exact_coverage", "exact_skills", "state", "question_json", "tool_order")


def scores(output, expected):
    try:
        sheet = Sheet.model_validate(output["sheet"])
        return dict(
            zip(
                CHECKS,
                map(
                    int,
                    [
                        sheet.matchScore == expected["matchScore"],
                        sheet.matchedSkills == expected["matchedSkills"]
                        and sheet.missingSkills == expected["missingSkills"],
                        output["mode"] == expected["mode"] == sheet.mode,
                        len(sheet.practiceQuestions) >= 4
                        and (sheet.mode != "gaps" or len(sheet.projectSuggestions) >= 1),
                        output["tools"]
                        == [
                            "read_text_file",
                            "compute_skill_overlap",
                            "save_prep_sheet",
                        ]
                        and output["receipt"]["status"] == "saved",
                    ],
                ),
            )
        )
    except (ValueError, KeyError, TypeError):
        return dict.fromkeys(CHECKS, 0)


async def run_case(
    tools, llm, key, session, client=None, prompt=None, *, with_research=False
):
    try:
        result = await analyze(
            tools,
            llm,
            sample=key,
            enable_web_research=with_research,
            channel="eval",
            client=client,
            session=session,
            prompt=prompt,
        )
        return {k: result[k] for k in ("sheet", "mode", "tools", "receipt")}
    except Exception as exc:
        return {"error": type(exc).__name__}


async def offline(rows, session, llm=None, *, with_research=False):
    llm = llm or config.model()
    async with connect("eval") as tools:
        for row in rows:
            output = await run_case(
                tools, llm, row["id"], session, with_research=with_research
            )
            report(row["id"], output, row["expected"])


results = {}


def report(key, output, expected):
    values = scores(output, expected)
    results[key] = {
        "scores": values,
        "pass": all(values.values()),
        "error": output.get("error"),
    }
    print(key, results[key], flush=True)
    return values


def remote(rows, session, llm=None, *, with_research=False):
    from langfuse import Evaluation

    client = config.telemetry()
    if not client or not client.auth_check():
        raise SystemExit(
            "Set valid LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY and LANGFUSE_BASE_URL or LANGFUSE_HOST."
        )
    llm = llm or config.model()
    active_model = getattr(llm, "model", config.MODEL)
    prompt = prompts.sync(client)
    client.create_dataset(name=DATASET)
    for row in rows:
        client.create_dataset_item(
            dataset_name=DATASET,
            id="prep-v1-" + row["id"],
            input={"sample": row["id"]},
            expected_output=row["expected"],
        )
    dataset = client.get_dataset(name=DATASET)
    expected = {row["id"]: row["expected"] for row in rows}
    if len(dataset.items) != len(rows) or any(
        item.expected_output != expected[item.input["sample"]] for item in dataset.items
    ):
        raise SystemExit("Remote dataset differs from the pinned local dataset.")

    async def task(*, item, **kwargs):
        async with connect("eval") as tools:
            return await run_case(
                tools,
                llm,
                item.input["sample"],
                session,
                client,
                prompt,
                with_research=with_research,
            )

    def evaluate(*, input, output, expected_output, **kwargs):
        values = report(input["sample"], output or {}, expected_output)
        return [Evaluation(name=k, value=v) for k, v in values.items()] + [
            Evaluation(name="passed", value=int(all(values.values())))
        ]

    experiment = dataset.run_experiment(
        name="PrepLoop skill coverage",
        task=task,
        evaluators=[evaluate],
        max_concurrency=1,
        metadata={"model": active_model, "prompt_version": prompts.VERSION},
    )
    client.flush()
    print(experiment.format())
    return experiment.dataset_run_url


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--offline", action="store_true", help="Run without uploading metrics to Langfuse"
    )
    parser.add_argument(
        "--with-research",
        action="store_true",
        help="Enable live internet research inside research_company_questions",
    )
    args = parser.parse_args()
    rows = json.loads(Path(__file__).with_name("dataset.json").read_text())
    if not 10 <= len({r["id"] for r in rows}) == len(rows) <= 15:
        raise SystemExit("Expected 10 to 15 unique cases")
    session = uuid4().hex
    llm = config.model()
    active_model = getattr(llm, "model", config.MODEL)
    url = None
    if args.offline:
        asyncio.run(offline(rows, session, llm, with_research=args.with_research))
    else:
        url = remote(rows, session, llm, with_research=args.with_research)
    passed = sum(v["pass"] for v in results.values())
    report_path = config.ROOT / "outputs" / "eval" / "report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(
            {
                "session": session,
                "model": active_model,
                "dataset_run": url,
                "passed": passed,
                "total": len(rows),
                "results": results,
            },
            indent=2,
        )
    )
    print(f"{passed}/{len(rows)} passed. Report: {report_path}")
    if passed != len(rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
