# A missing PHP entry changed the coverage denominator

The first local run failed on `rounding`. The JD has eight distinct skills. The resume contains JS, which maps to JavaScript. The expected coverage is one out of eight, or 12.5% rounded up to 13%.

| Observation | Before | After |
|---|---:|---:|
| Skills sent to compute_skill_overlap | 7 | 8 |
| Matches | 1 | 1 |
| Returned coverage | 14% | 13% |
| Exact coverage check | 0 | 1 |

The [before trace](../docs/local_checks/before.json) showed that PHP was absent from the tool input. The rounding formula was correct. Adding PHP to the shared skill vocabulary restored the missing requirement. The [after trace](../docs/local_checks/after.json) shows PHP in both the input and the gaps.

Both files come from local LangChain callbacks on the real MCP tools. The question generator was a test double in this regression check. Neither file is a hosted Langfuse result. Rerun `uv run python tests/trace_case.py` to inspect the corrected call. The full regression test checks every labeled pair against both skill lists and its exact score.
