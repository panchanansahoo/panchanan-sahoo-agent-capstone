# Demo video and live run guide

[Watch the narrated walkthrough](https://drive.google.com/file/d/1CGGVkDMqO7jPIQxRbi2DOAvrLS_Q3hv7/view?usp=drivesdk). The recording uses synthetic narration, public examples and measured output from local runs.

| Start | Video chapter |
| --- | --- |
| 0:00 | Candidate problem and the three stages |
| 1:00 | Setup and both MCP servers |
| 2:00 | Read a public sample and compute coverage |
| 3:30 | Aliases, duplicates, zero and unavailable coverage |
| 4:30 | Model inputs, validation and a generated question |
| 6:00 | Local trace tree, latency and token usage |
| 7:00 | Evaluation commands and five scoring checks |
| 8:00 | PHP failure and regression fix |
| 9:00 | PrepLoop history, PDF and reproduction |

## Optional live presentation with a configured Langfuse project

Use sample data only. Check the local server, warm the model, open the Langfuse project and finish a Dataset run before recording. Hide secrets, account menus and unrelated tabs.

| Time | Demonstrate |
| --- | --- |
| 0–1 min | Identify Agent track, topic 5 and the candidate's question. Explain how 3 of 11 becomes 27%. |
| 1–2 min | Show the standard layout, pinned packages, 4B model tag and context limit. Point out both stdio MCP servers and the two typed local tools. |
| 2–4 min | Run `python scripts/run_demo.py --sample kaggle-11`. Open the PDF. Relate one generated hint and answer to a missing skill. |
| 4–5 min | Run `uv run python src/app.py --sample general`. Contrast unavailable coverage with the zero-match case. |
| 5–7 min | Follow the three nodes and nested tools in Langfuse. Show session, tags, latency, token counts and the active prompt version. |
| 7–9 min | Show the 12 ground-truth cases, run summary and individual numeric scores. Walk through the PHP omission, before and after traces and regression check. |
| 9–10 min | Show the same graph imported by FastAPI. Reopen a sheet in Job Copilot if available. End on the README run command and evidence links. |
