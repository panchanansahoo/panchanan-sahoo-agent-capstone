# PrepLoop · Resume vs. JD skill gap and interview prep

**Agent track · Topic 5 · Sequential plan-and-execute · Ollama Qwen3 4B**

A candidate needs to know which requirements their resume actually mentions and what to practice before an interview. The agent measures distinct JD skill coverage, then creates practice questions, hints and sample answers. Each CLI run saves a PDF. The same graph powers PrepLoop through a private FastAPI adapter.

[Watch the demo video on Google Drive](https://drive.google.com/file/d/1NbGuGX8vY6rY9M8GFSZ09T27hlJLHBme/view?usp=sharing) · [Run the demo yourself](docs/demo.md) · [Example prep sheet](docs/local_checks/sample-prep.pdf)

The recorded walkthrough (5 min 13 sec) covers the GitHub repository, live CLI and Bento UI runs (`kaggle-11` and Stripe PDF upload), live Langfuse Cloud traces, `12/12` [hosted evaluation](docs/langfuse_traces/README.md) results, and the PHP failure-to-fix post-mortem. Anyone with the link can view the recording.

## Quick start

Use Python 3.12 or 3.13, [uv](https://docs.astral.sh/uv/), Node.js 24 with npm and [Ollama](https://ollama.com/download). Start the Ollama application or run `ollama serve` in a separate terminal. Open a terminal in this checkout. Local generation needs no hosted model key. If Ollama is unavailable, set `GROQ_API_KEY` (defaults to `llama-3.3-70b-versatile` on `https://api.groq.com/openai/v1`) or `OPENAI_API_KEY` (plus optional `OPENAI_BASE_URL` / `OPENAI_MODEL`, or `LLM_PROVIDER=groq` / `api`) in `.env` to fall back to an API. The initial install and model pull require network access.

```sh
python scripts/run_demo.py
```

The launcher installs locked dependencies, locates or pulls `qwen3:4b`, uses the seeded files in `data/` and launches `src/app.py`. It reads the named pair via the official stdio Filesystem server and starts the local FastMCP server. No manual MCP startup or database is needed.

The default `kaggle-11` example covers Angular, FastAPI and Vue.js. Three of eleven JD skills gives **27%**. The terminal shows the saved path under `outputs/demo/`. Use a sample ID from [sample_queries.json](data/sample_queries.json) to try another comparison.

```sh
uv run python src/app.py --ui
```

Opens a local browser demo UI at `http://127.0.0.1:8501` where you can run any seeded sample, upload a resume or JD file (`.pdf`, `.docx`, `.txt`, `.md`), or fetch a public job-apply link and download the generated PDF.

### Equivalent manual CLI steps

```sh
ollama pull qwen3:4b
uv sync --frozen
npm ci --ignore-scripts --no-audit --no-fund
uv run python src/app.py --sample kaggle-11
uv run python src/app.py --sample general
uv run python src/app.py --sample aliases
```

All twelve pairs are seeded in Git. Six are de-identified excerpts from [Jainish Kumar’s Kaggle dataset](https://www.kaggle.com/datasets/jainishkumar/resume-job-description-matching-dataset), version 1, CC0. For an optional rebuild from the original ZIP run `python scripts/seed.py /path/to/archive.zip`. [Source checksums and row IDs](data/source.json) identify the inputs. Ground-truth labels were reviewed independently of the dataset's original match score.

## Architecture

```mermaid
flowchart LR
  CLI[CLI / Demo UI] --> X
  WEB[Private FastAPI request] --> X
  X[extract_skills] --> S[score_gap] --> R[research_company_questions] --> G[generate_questions]
  X -. sample files only .-> F[Filesystem MCP]
  S --> C[FastMCP compute_skill_overlap]
  R --> W[Public Web Sources: HN / SO / GitHub]
  G --> O[Ollama Qwen3 4B / API Fallback]
  G --> P[FastMCP save_prep_sheet]
```

[The graph](src/agent/graph.py) runs a deterministic sequential pipeline (`recursion_limit=6`). The CLI, Demo UI and Dataset run use both MCP servers via `langchain-mcp-adapters`. The web path takes documents in memory and needs only the local tools.

1. **Extract skills.** Find whole skill names and normalize aliases against the [versioned vocabulary](src/agent/skills.json) while ignoring negated phrases (`no`, `not`, `without`, `avoid`). Remove duplicates. Related technologies stay distinct. The score measures mentions. It cannot establish proficiency. The dictionary may miss new skills or ambiguous abbreviations.
2. **Score the gap.** The tool computes 100 × distinct matches ÷ distinct JD skills, with equal weight and half-up rounding. No overlap returns 0%. No recognized JD skills returns null and general questions. Extra resume skills never reduce coverage.
3. **Research company & role questions.** Search public web sources (Hacker News Algolia, Stack Overflow, GitHub) using only sanitized company, role, and core skill names (no resume text or private data), then synthesize past/common company & role questions.
4. **Generate full preparation questions & ATS projects.** Send matched skills, gaps, selected duties, and researched questions to avoid duplicates to the model with `num_ctx=8192` for 5 full preparation questions and 2–3 ATS resume project suggestions (`v3`). Validate every question, hint, sample answer, and project bullet with Pydantic, retry malformed JSON once, and save only complete results. Only the tool determines the score.

## Langfuse setup and evaluation proof

Copy `.env.example` to `.env`. Set `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` to the project credentials. Set `LANGFUSE_BASE_URL` to the project's regional endpoint, such as `https://us.cloud.langfuse.com` for US Cloud. The legacy `LANGFUSE_HOST` setting is used when `LANGFUSE_BASE_URL` is unset. Keep secrets out of Git. The following commands create or update the project's versioned prompt and Dataset.

```sh
uv run python src/app.py --sample aliases --sync-prompts
uv run python eval/run_eval.py
uv run python scripts/export_hosted.py
```

The shared callback configuration uses a per-run session and tags. Open the trace for `resume-gap` to inspect all four stages, nested MCP inputs and outputs, model calls, retries and timing. Extraction and scoring make zero model calls. Inspect generation usage for actual input and output token counts. Only nonpersonal sample runs should be used for screenshots.

[run_eval.py](eval/run_eval.py) loads [12 labeled cases](eval/dataset.json), runs the Langfuse Dataset and logs numeric checks for coverage, exact skill lists, state, structured output and tool order including a successful save. A case passes only if every score equals 1. Errors count against the denominator. The runner writes `outputs/eval/report.json` and exits nonzero on a failed case. Run `uv run python eval/run_eval.py --offline` for an Ollama evaluation without a hosted project.

| Evidence | Result |
| --- | --- |
| [Hosted Langfuse experiment](https://us.cloud.langfuse.com/project/cmxq331dd00k4ad0eyyobxtqh/datasets/cmxqdoez5001iad0k12icungx/runs/b5b0107c-b9a2-487b-8b61-74883cf460e0) | **12/12 passed (100%)** on 17 December 2026 (`v3`). Project access required ([eval screenshot](docs/langfuse_traces/eval-dashboard.png)) |
| [Hosted results](docs/langfuse_traces/hosted-eval.json) and [trace trees](docs/langfuse_traces/hosted-traces.json) | 156 spans, 36 tool calls and 60 validated questions. [Timing, scores and screenshots](docs/langfuse_traces/README.md) ([rounding trace](docs/langfuse_traces/trace-tree-rounding.png)) |
| [Local MCP regression](tests/test_graph.py) | 12/12 labeled pairs passed with a test question generator |
| [Failure and fix](eval/failure_case.md) | Missing PHP caused 14% instead of 13%. Corrected result 13% |
| [Langfuse SDK callback tree](docs/langfuse_traces/fixture.json) | Local export using a labeled model test double |
| [Qwen3 4B evaluation](docs/langfuse_traces/ollama-eval.json) | **12/12 passed (100%)** with both MCP servers and local Ollama, offline (`v3`) |
| [Qwen3 4B trace](docs/langfuse_traces/ollama.json) | 10 spans (4 nodes), 1,395 input tokens, 1,337 output tokens, 77.58 seconds total |

Run `uv run pytest -q` for isolated tests and `uv run python scripts/trace_local.py` for a local SDK export using Ollama. Add `--fixture` to test the callback path with no model. The fixture exercises real MCP tools but cannot demonstrate model reliability or token consumption.

## Optional PrepLoop integration

The grader does not need PrepLoop. To connect the web app, use the same random 32+ character `PREP_AGENT_TOKEN` in both server environments. Set `PREP_STORAGE_URL` to the private Express endpoint, e.g. `http://127.0.0.1:5000/api/resume/prep-sheets/internal`. Configure Express with `PREP_AGENT_URL=http://127.0.0.1:8100` and apply the PrepLoop prep-sheets migration in the target development database.

```sh
uv run uvicorn src.api:app --host 127.0.0.1 --port 8100
```

FastAPI serves `GET /health`, `POST /v1/analyze` and `POST /v1/pdf`. The POST routes require server-only bearer authentication. Express supplies `analysisId`, `resumeText`, `jobDescription`, optional `jobTitle` and a signed `saveTicket`. The response contains the [validated sheet](src/models.py) and a saved flag. The local tool sends only the sheet and the short-lived ticket back to Express, which owns account checks and database credentials. No original documents are written to history. Live trace content is masked. For container use of the web adapter (`src/api.py`; CLI samples require the local checkout with Node.js and `data/`), build with `docker build -t preploop-capstone:1.0.0 .` and run the optional prep profile in PrepLoop.

## Troubleshooting

- If the model is unavailable, check `ollama list`, `OLLAMA_BASE_URL` and whether the service is running. Allow time for the initial pull and warm-up. To run without Ollama, set `GROQ_API_KEY` (with optional `GROQ_MODEL`) or `OPENAI_API_KEY` (with optional `OPENAI_BASE_URL` and `OPENAI_MODEL`), or force `LLM_PROVIDER=groq` / `LLM_PROVIDER=api` in `.env`.
- For missing sample tools, check Node 24 and rerun `npm ci --ignore-scripts`. Restrict the filesystem server to `data/samples`.
- If the evaluation cannot authenticate, check the project and regional host. Local tests work without Langfuse credentials. A local trace export does not create a hosted run.
