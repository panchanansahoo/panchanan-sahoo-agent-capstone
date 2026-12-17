# Demo video and live run guide

[Watch the narrated walkthrough](https://drive.google.com/file/d/1CGGVkDMqO7jPIQxRbi2DOAvrLS_Q3hv7/view?usp=drivesdk). The recording uses synthetic narration, public examples and measured output from local runs.

| Start | Video chapter |
| --- | --- |
| 0:00 | Candidate problem and pipeline architecture |
| 1:00 | Setup and both MCP servers |
| 2:00 | Read a public sample and compute coverage |
| 3:30 | Aliases, duplicates, zero and unavailable coverage |
| 4:30 | Model inputs, validation and generated questions |
| 6:00 | Local trace tree, latency and token usage |
| 7:00 | Evaluation commands and five scoring checks |
| 8:00 | PHP failure and regression fix |
| 9:00 | PrepLoop history, PDF and reproduction |

## Live presentation guide (current v3 4-node agent & UI)

Use sample data only. Check the local Ollama server (or Groq/OpenAI API fallback), warm `qwen3:4b`, open the Langfuse project and finish a Dataset run before recording. Hide secrets, account menus and unrelated tabs.

| Time | Demonstrate |
| --- | --- |
| 0–1 min | Identify Agent track, topic 5 and the candidate's question. Explain how 3 of 11 becomes 27%, and preview the 4-node pipeline (`extract_skills → score_gap → research_company_questions → generate_questions`). |
| 1–2 min | Show the standard layout, pinned packages, `qwen3:4b` (`num_ctx=8192`), API fallback (`src/llm.py`), both stdio MCP servers and the two typed local tools. |
| 2–4 min | Launch `uv run python src/app.py --ui`. Show a seeded sample (`kaggle-11`), then switch to **Upload & Job Link** to upload a PDF/DOCX resume or fetch a job-apply URL, set a company (e.g., `Stripe`), and download the PDF from the top hero bar. |
| 4–5 min | Point out **ATS Resume Project Suggestions** bridging missing skills (with copy-ready bullets), 5 full preparation questions, 3 web-researched company/role questions, and contrast `general` (unavailable coverage) vs. `zero`. |
| 5–7 min | Follow all four nodes and nested MCP tools in Langfuse (`9bdd80435ff4925a960913639a50d0b3` / `ollama.json`). Show session, tags, latency, token counts and prompt `v3`. |
| 7–9 min | Show the 12 ground-truth cases (`b5b0107c-b9a2-487b-8b61-74883cf460e0`), `12/12` pass summary and numeric scores. Walk through the PHP omission, before/after traces and regression check. |
| 9–10 min | Show the same graph imported by private FastAPI (`src/api.py`). End on the README one-command run and evidence links. |
