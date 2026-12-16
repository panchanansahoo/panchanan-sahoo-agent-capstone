"""Verify the last hosted evaluation against the Langfuse experiments API."""

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.run_eval import CHECKS, DATASET
from src import config, prompts
from src.models import Sheet

OUTPUT = config.ROOT / "docs/langfuse_traces"
OPTIONS = {"timeout_in_seconds": 45}
FIELDS = "core,basic,usage,io,model,prompt,metrics,trace_context"
STAGES = ("extract_skills", "score_gap", "generate_questions")
TOOLS = ("read_text_file", "compute_skill_overlap", "save_prep_sheet")


def decode(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            pass
    return value


def trace(client, trace_id):
    rows = client.api.observations.get_many(
        trace_id=trace_id, fields=FIELDS, request_options=OPTIONS
    ).data
    spans = []
    for row in sorted(rows, key=lambda r: r.start_time):
        span = {
            "id": row.id,
            "parent": row.parent_observation_id,
            "name": row.name,
            "type": row.type,
            "start": row.start_time.isoformat(),
            "elapsed_ms": round(
                (row.end_time - row.start_time).total_seconds() * 1000, 3
            ),
        }
        if row.name == "resume-gap":
            span.update(session=row.session_id, tags=row.tags)
        if row.type == "GENERATION":
            span.update(
                model=row.model,
                usage=row.usage_details,
                prompt=row.prompt_name,
                version=row.prompt_version,
            )
        if row.name in TOOLS or row.type == "GENERATION":
            span.update(input=decode(row.input), output=decode(row.output))
        spans.append(span)
    return spans


def main():
    report = json.loads((config.ROOT / "outputs/eval/report.json").read_text())
    if not report.get("dataset_run"):
        raise SystemExit("Run the hosted evaluation first.")
    client = config.telemetry()
    if not client or not client.auth_check():
        raise SystemExit("Check the Langfuse project and regional URL.")
    dataset = client.get_dataset(DATASET)
    run_id = report["dataset_run"].rstrip("/").split("/")[-1]
    start = datetime.now(UTC) - timedelta(days=7)
    items = client.api.experiments.list_items(
        from_start_time=start,
        experiment_id=run_id,
        fields="core,dataset,io,scores",
        limit=50,
        request_options=OPTIONS,
    ).data
    expected = {
        r["id"]: r["expected"]
        for r in json.loads((config.ROOT / "eval/dataset.json").read_text())
    }
    if len(items) != len(expected) or {i.experiment_item_id for i in items} != {
        "prep-v1-" + k for k in expected
    }:
        raise SystemExit("Incomplete hosted experiment. Wait for ingestion and retry.")
    summary = []
    trees = {}

    def inspect(item):
        key = item.experiment_item_id.removeprefix("prep-v1-")
        if item.experiment_dataset_id != dataset.id or decode(item.input) != {
            "sample": key
        }:
            raise ValueError("Unexpected dataset or input")
        sheet = Sheet.model_validate(decode(item.output)["sheet"])
        values = {s.name: s.value for s in item.scores if s.name in (*CHECKS, "passed")}
        local = report["results"][key]
        if values != {**local["scores"], "passed": int(local["pass"])}:
            raise ValueError(
                f"{key}: hosted scores incomplete or different from local run"
            )
        spans = trace(client, item.trace_id)
        names = {s["name"]: s for s in spans}
        root = names["resume-gap"]
        if root["session"] != report["session"] or not {"agent", "eval"} <= set(
            root["tags"]
        ):
            raise ValueError(f"{key}: unexpected session or tags")
        for stage, tool in zip(STAGES, TOOLS, strict=True):
            if (
                names[stage]["parent"] != root["id"]
                or names[tool]["parent"] != names[stage]["id"]
            ):
                raise ValueError(f"{key}: unexpected parent for {stage} or {tool}")
        generations = [s for s in spans if s["type"] == "GENERATION"]
        if not generations or any(
            s["prompt"] != prompts.NAME
            or s["model"] != report["model"]
            or not s["usage"].get("output")
            for s in generations
        ):
            raise ValueError(f"{key}: missing generation evidence")
        return {
            "sample": key,
            "trace": item.trace_id,
            "expected": expected[key]["matchScore"],
            "actual": sheet.matchScore,
            "mode": sheet.mode,
            "questions": len(sheet.practiceQuestions),
            "scores": values,
            "elapsed_ms": root["elapsed_ms"],
            "stages_ms": {k: names[k]["elapsed_ms"] for k in STAGES},
            "tokens": {
                k: sum(s["usage"][k] for s in generations) for k in ("input", "output")
            },
        }, spans

    with ThreadPoolExecutor(max_workers=3) as pool:
        for result, spans in pool.map(
            inspect, sorted(items, key=lambda x: x.start_time)
        ):
            print(result["sample"], result["scores"]["passed"], flush=True)
            summary.append(result)
            trees[result["trace"]] = spans
    export = {
        "source": "Langfuse Cloud experiments and observations APIs",
        "dataset": DATASET,
        "experiment": items[0].experiment_name,
        "url": report["dataset_run"],
        "session": report["session"],
        "model": report["model"],
        "passed": sum(int(r["scores"]["passed"]) for r in summary),
        "total": len(summary),
        "cases": summary,
    }
    for filename, data in (("hosted-eval", export), ("hosted-traces", trees)):
        text = json.dumps(data, indent=2, ensure_ascii=False)
        for depth in (8, 4, 2):
            text = text.replace(
                str(config.ROOT).replace(chr(92), chr(92) * depth), "<repo>"
            )
        if re.search(r"[ps]k-lf-|Bearer |[A-Za-z]:\\+|/Users/|/home/", text):
            raise SystemExit("Review the export for credentials or absolute paths.")
        (OUTPUT / (filename + ".json")).write_text(text + "\n", encoding="utf-8")
    print(f"Verified {export['passed']}/{len(summary)} hosted cases.")


if __name__ == "__main__":
    main()
