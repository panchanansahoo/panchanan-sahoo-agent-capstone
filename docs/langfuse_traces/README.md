# Trace and evaluation evidence

The local [evaluation report](ollama-eval.json) records **12/12** passing cases with Qwen3 4B and both MCP servers. All 60 numeric checks passed. This evaluates deterministic scoring, state, JSON structure and execution order. Answer quality still needs human review.

The [trace export](ollama.json) comes from a separate run of `uv run python scripts/trace_local.py --sample aliases` with the Langfuse SDK and a local in-memory span exporter. Two of three skills matched, giving 67%. The root span took 21,354.99 ms. Durations include child calls.

| Stage | Time (ms) | Child calls | Input tokens | Output tokens |
| --- | ---: | --- | ---: | ---: |
| extract_skills | 19.62 | read_text_file | 0 | 0 |
| score_gap | 10.81 | compute_skill_overlap | 0 | 0 |
| generate_questions | 21,319.40 | ChatOllama, save_prep_sheet | 149 | 334 |

Follow the parent IDs to inspect the trace tree, tool arguments and outputs. The [fixture export](fixture.json) uses a model test double for CI.

## Hosted project

The local report has a null `dataset_run`. Hosted evidence requires credentials. Set the three Langfuse values in the ignored `.env`, then run `uv run python eval/run_eval.py`. This syncs the prompt and Dataset and logs scores. The report will include the run URL. Export the hosted trace and capture the timing, generation usage and Dataset dashboard here using only public samples. Link that run and pass count from the repository README.
