# Hosted evaluation and trace evidence

[Open the Langfuse experiment](https://us.cloud.langfuse.com/project/cmxq331dd00k4ad0eyyobxtqh/datasets/cmxqdoez5001iad0k12icungx/runs/302c0274-bce0-47f0-aedc-4ed67a35f9f2) · [Download the results](hosted-eval.json) · [Inspect all 12 trace trees](hosted-traces.json) · [Eval dashboard screenshot](eval-dashboard.png) · [Trace tree screenshot](trace-tree-rounding.png)

**12/12 passed on 16 December 2026.** The Langfuse experiment used Qwen3 4B, the `preploop/skill-gap-v1` Dataset and version 1 of `preploop/interview-practice`. The project dashboard requires membership. The JSON exports and screenshots below work offline.

![Langfuse 12-item evaluation dashboard showing 1.00 average across all six scores](eval-dashboard.png)

![Langfuse trace tree for the rounding case showing all three pipeline stages, nested MCP tools, latency and 460 tokens](trace-tree-rounding.png)

Each case has five numeric checks and one overall pass score. All 60 checks and all 12 pass scores were 1. The checks cover exact coverage, matched and missing skill lists, state, question structure and tool order with a successful save. Each case returned two practice questions. The scores do not assess the pedagogical quality of the answers.

## Results by case

| Sample | Expected | Observed | Checks | Graph time | Input tokens | Output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| rounding | 13% | 13% | 5/5 | 22.52 s | 157 | 303 |
| general | Unavailable | Unavailable | 5/5 | 14.90 s | 140 | 278 |
| zero | 0% | 0% | 5/5 | 14.99 s | 139 | 282 |
| full | 100% | 100% | 5/5 | 18.74 s | 145 | 353 |
| punctuation | 50% | 50% | 5/5 | 13.59 s | 141 | 229 |
| aliases | 67% | 67% | 5/5 | 16.20 s | 149 | 315 |
| kaggle-65 | 10% | 10% | 5/5 | 22.49 s | 184 | 409 |
| kaggle-56 | 20% | 20% | 5/5 | 19.02 s | 178 | 345 |
| kaggle-44 | 36% | 36% | 5/5 | 17.81 s | 180 | 321 |
| kaggle-34 | 44% | 44% | 5/5 | 22.13 s | 179 | 367 |
| kaggle-11 | 27% | 27% | 5/5 | 12.91 s | 182 | 228 |
| kaggle-5 | 0% | 0% | 5/5 | 24.11 s | 189 | 402 |

The median graph time was **18.28 seconds**. The model consumed **1,963 input tokens** and generated **3,832 output tokens**. Timing covers the `resume-gap` graph. The enclosing experiment also starts MCP servers and scores outputs.

## Follow a trace

Use session `51ca963d87334803bdfdb8ad8ff20ebf` with tags `agent` and `eval`. In the exported JSON, find the trace ID from the results file, then use the span IDs and parent IDs to reconstruct the tree. The exports preserve model and tool arguments and outputs for the public examples. Local directory prefixes are replaced with `<repo>`.

The `rounding` case is the regression described in the [failure report](../../eval/failure_case.md). Its hosted trace is `2ee8a33bcee2abcd8c773797b39e722b`. One match out of eight rounds to 13%.

| Stage | Child calls | Inclusive latency | Input tokens | Output tokens |
| --- | --- | ---: | ---: | ---: |
| extract_skills | read_text_file | 16 ms | 0 | 0 |
| score_gap | compute_skill_overlap | 14 ms | 0 | 0 |
| generate_questions | ChatOllama, save_prep_sheet | 22,487 ms | 157 | 303 |

## Reproduce the hosted evidence

Follow the [setup instructions](../../README.md). Run the commands below in order with your own Langfuse project. The first command writes `outputs/eval/report.json`. The second reads the matching experiment and its observations from Langfuse, checks scores against that report, and regenerates both hosted JSON files. Run it within seven days and before an offline evaluation replaces the report. If ingestion is still in progress, retry the export alone.

```sh
uv run python eval/run_eval.py
uv run python scripts/export_hosted.py
```

## Local comparison runs

The local [evaluation report](ollama-eval.json) records **12/12** passing cases with Qwen3 4B and both MCP servers. All 60 numeric checks passed. This evaluates deterministic scoring, state, JSON structure and execution order. Answer quality still needs human review.

The [trace export](ollama.json) comes from a separate run of `uv run python scripts/trace_local.py --sample aliases` with the Langfuse SDK and a local in-memory span exporter. Two of three skills matched, giving 67%. The root span took 21,354.99 ms. Durations include child calls.

| Stage | Time (ms) | Child calls | Input tokens | Output tokens |
| --- | ---: | --- | ---: | ---: |
| extract_skills | 19.62 | read_text_file | 0 | 0 |
| score_gap | 10.81 | compute_skill_overlap | 0 | 0 |
| generate_questions | 21,319.40 | ChatOllama, save_prep_sheet | 149 | 334 |

Follow the parent IDs to inspect the trace tree, tool arguments and outputs. The [fixture export](fixture.json) uses a model test double for CI.
