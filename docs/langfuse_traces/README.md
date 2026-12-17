# Hosted evaluation and trace evidence

[Open the Langfuse experiment](https://us.cloud.langfuse.com/project/cmxq331dd00k4ad0eyyobxtqh/datasets/cmxqdoez5001iad0k12icungx/runs/b5b0107c-b9a2-487b-8b61-74883cf460e0) · [Download the results](hosted-eval.json) · [Inspect all 12 trace trees](hosted-traces.json) · [Eval dashboard screenshot](eval-dashboard.png) · [Trace tree screenshot](trace-tree-rounding.png)

**12/12 passed on 17 December 2026.** The Langfuse experiment used Qwen3 4B, the `preploop/skill-gap-v1` Dataset and version 3 of `preploop/interview-practice`. The project dashboard requires membership. The JSON exports and screenshots below work offline.

![Langfuse 12-item evaluation dashboard showing 1.00 average across all six scores](eval-dashboard.png)

![Langfuse trace tree for the rounding case showing all four pipeline stages, nested MCP tools, latency and 1,204 model tokens](trace-tree-rounding.png)

Each case has five numeric checks and one overall pass score. All 60 checks and all 12 pass scores were 1. The checks cover exact coverage, matched and missing skill lists, state, question structure (`>= 4` questions) and tool order with a successful save. Each case returned five practice questions and ATS project suggestions. The scores do not assess the pedagogical quality of the answers.

## Results by case

| Sample | Expected | Observed | Checks | Graph time | Input tokens | Output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| rounding | 13% | 13% | 5/5 | 54.68 s | 305 | 899 |
| general | Unavailable | Unavailable | 5/5 | 54.59 s | 288 | 1,029 |
| zero | 0% | 0% | 5/5 | 49.42 s | 287 | 938 |
| full | 100% | 100% | 5/5 | 46.05 s | 293 | 886 |
| punctuation | 50% | 50% | 5/5 | 40.35 s | 289 | 770 |
| aliases | 67% | 67% | 5/5 | 51.40 s | 297 | 952 |
| kaggle-65 | 10% | 10% | 5/5 | 69.60 s | 332 | 1,242 |
| kaggle-56 | 20% | 20% | 5/5 | 51.99 s | 326 | 953 |
| kaggle-44 | 36% | 36% | 5/5 | 61.63 s | 328 | 1,124 |
| kaggle-34 | 44% | 44% | 5/5 | 61.93 s | 327 | 1,129 |
| kaggle-11 | 27% | 27% | 5/5 | 60.31 s | 330 | 1,101 |
| kaggle-5 | 0% | 0% | 5/5 | 61.98 s | 337 | 1,132 |

The median graph time was **54.63 seconds**. The model consumed **3,739 input tokens** and generated **12,155 output tokens** across **60 validated questions**. Timing covers the `resume-gap` graph. The enclosing experiment also starts MCP servers and scores outputs.

## Follow a trace

Use session `79e95df2b2654f51aad3e2661b4419e1` with tags `agent` and `eval`. In the exported JSON, find the trace ID from the results file, then use the span IDs and parent IDs to reconstruct the tree. The exports preserve model and tool arguments and outputs for the public examples. Local directory prefixes are replaced with `<repo>`.

The `rounding` case is the regression described in the [failure report](../../eval/failure_case.md). Its hosted trace is `9bdd80435ff4925a960913639a50d0b3`. One match out of eight rounds to 13%.

| Stage | Child calls | Inclusive latency | Input tokens | Output tokens |
| --- | --- | ---: | ---: | ---: |
| extract_skills | read_text_file | 11 ms | 0 | 0 |
| score_gap | compute_skill_overlap | 10 ms | 0 | 0 |
| research_company_questions | (eval skips external web search) | < 1 ms | 0 | 0 |
| generate_questions | ChatOllama, save_prep_sheet | 54,650 ms | 305 | 899 |

## Reproduce the hosted evidence

Follow the [setup instructions](../../README.md). Run the commands below in order with your own Langfuse project. The first command writes `outputs/eval/report.json`. The second reads the matching experiment and its observations from Langfuse, checks scores against that report, and regenerates both hosted JSON files. Run it within seven days and before an offline evaluation replaces the report. If ingestion is still in progress, retry the export alone.

```sh
uv run python eval/run_eval.py
uv run python scripts/export_hosted.py
```

## Local comparison runs

The local [evaluation report](ollama-eval.json) records **12/12** passing cases with Qwen3 4B and both MCP servers. All 60 numeric checks passed. This evaluates deterministic scoring, state, JSON structure and execution order. Answer quality still needs human review.

The [trace export](ollama.json) comes from a separate run of `uv run python scripts/trace_local.py --sample aliases` with the Langfuse SDK and a local in-memory span exporter (including live web research). Two of three skills matched, giving 67%. The root span took 77,575.31 ms across 10 spans (`1,395` input / `1,337` output tokens). Durations include child calls.

| Stage | Time (ms) | Child calls | Input tokens | Output tokens |
| --- | ---: | --- | ---: | ---: |
| extract_skills | 6.88 | read_text_file | 0 | 0 |
| score_gap | 12.98 | compute_skill_overlap | 0 | 0 |
| research_company_questions | 28,139.98 | ChatOllama | 1,001 | 420 |
| generate_questions | 49,401.11 | ChatOllama, save_prep_sheet | 394 | 917 |

Follow the parent IDs to inspect the trace tree, tool arguments and outputs. The [fixture export](fixture.json) uses a model test double for CI.
