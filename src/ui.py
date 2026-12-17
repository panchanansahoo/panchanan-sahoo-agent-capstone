"""Local browser demo UI for PrepLoop Resume vs. JD skill gap and interview prep."""

import json
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src import config
from src.agent.graph import analyze, sample_path
from src.agent.tools import connect


class DemoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sample: str | None = Field(default=None, min_length=1, max_length=64)
    resumeText: str | None = Field(default=None, min_length=1, max_length=60000)
    jobDescription: str | None = Field(default=None, min_length=1, max_length=60000)
    jobTitle: str = Field(default="", max_length=160)

    @model_validator(mode="after")
    def validate_choice(self):
        if self.sample is not None:
            if self.resumeText is not None or self.jobDescription is not None:
                raise ValueError("Provide either sample or custom resume/JD text.")
            return self
        if not (self.resumeText and self.jobDescription):
            raise ValueError("Provide both resumeText and jobDescription.")
        return self


class CustomInput(BaseModel):
    analysisId: UUID
    resumeText: str
    jobDescription: str
    jobTitle: str = ""
    saveTicket: str | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.telemetry = config.telemetry()
    app.state.llm = config.model()
    async with connect("demo") as tools:
        app.state.tools = tools
        yield
    if app.state.telemetry:
        app.state.telemetry.flush()


app = FastAPI(title="PrepLoop Demo UI", lifespan=lifespan)

HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <link rel="icon" href="data:," />
  <title>PrepLoop · Skill Gap & Interview Prep Agent</title>
  <style>
    :root {
      --bg: #0b1020;
      --panel: #131a2e;
      --panel-2: #19233d;
      --border: #273558;
      --text: #e7ecf7;
      --muted: #9aa8c7;
      --accent: #5b8cff;
      --accent-2: #38bdf8;
      --ok-bg: rgba(34, 197, 94, 0.14);
      --ok-fg: #6ee7b7;
      --warn-bg: rgba(245, 158, 11, 0.15);
      --warn-fg: #fcd34d;
      --err-bg: rgba(239, 68, 68, 0.15);
      --err-fg: #fca5a5;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: radial-gradient(circle at top right, #18254a, var(--bg) 55%);
      color: var(--text);
      min-height: 100vh;
    }
    .wrap { max-width: 1120px; margin: 0 auto; padding: 28px 20px 48px; }
    header { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 24px; }
    h1 { margin: 0; font-size: 1.5rem; letter-spacing: -0.02em; }
    .sub { color: var(--muted); font-size: 0.92rem; margin-top: 4px; }
    .badge {
      padding: 6px 12px; border-radius: 999px; font-size: 0.8rem;
      background: var(--panel-2); border: 1px solid var(--border); color: var(--accent-2);
    }
    .grid { display: grid; grid-template-columns: 1fr 1.1fr; gap: 20px; align-items: start; }
    @media (max-width: 900px) { .grid { grid-template-columns: 1fr; } }
    .card {
      background: var(--panel); border: 1px solid var(--border);
      border-radius: 14px; padding: 20px; box-shadow: 0 12px 30px rgba(0,0,0,0.25);
    }
    .tabs { display: flex; gap: 8px; margin-bottom: 16px; }
    .tab {
      flex: 1; padding: 9px 12px; border-radius: 9px; border: 1px solid var(--border);
      background: var(--panel-2); color: var(--muted); cursor: pointer; font-weight: 600;
    }
    .tab.active { background: var(--accent); border-color: var(--accent); color: #fff; }
    label { display: block; font-size: 0.82rem; color: var(--muted); margin: 12px 0 6px; font-weight: 600; }
    select, input, textarea {
      width: 100%; border-radius: 9px; border: 1px solid var(--border);
      background: #0d1426; color: var(--text); padding: 10px 12px; font: inherit; font-size: 0.92rem;
    }
    textarea { min-height: 120px; resize: vertical; line-height: 1.45; }
    .btn {
      margin-top: 16px; width: 100%; padding: 12px 16px; border-radius: 10px; border: 0;
      background: linear-gradient(135deg, var(--accent), #3b82f6); color: #fff;
      font-weight: 700; font-size: 0.95rem; cursor: pointer;
    }
    .btn:disabled { opacity: 0.6; cursor: wait; }
    .btn-secondary {
      display: inline-block; text-decoration: none; margin-top: 12px; padding: 9px 14px;
      border-radius: 9px; background: var(--panel-2); border: 1px solid var(--border);
      color: var(--accent-2); font-weight: 600; font-size: 0.88rem;
    }
    .score-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 14px; }
    .score-num { font-size: 2.2rem; font-weight: 800; letter-spacing: -0.03em; }
    .bar { height: 10px; border-radius: 999px; background: #0d1426; overflow: hidden; margin-bottom: 16px; border: 1px solid var(--border); }
    .bar-fill { height: 100%; background: linear-gradient(90deg, var(--accent), #22c55e); transition: width 0.3s ease; }
    .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
    .chip { padding: 4px 10px; border-radius: 999px; font-size: 0.8rem; font-weight: 600; }
    .chip.ok { background: var(--ok-bg); color: var(--ok-fg); }
    .chip.warn { background: var(--warn-bg); color: var(--warn-fg); }
    .chip.tool { background: var(--panel-2); color: var(--muted); border: 1px solid var(--border); }
    .q-card {
      margin-top: 12px; padding: 14px; border-radius: 10px;
      background: var(--panel-2); border: 1px solid var(--border);
    }
    .q-title { font-weight: 700; margin-bottom: 8px; line-height: 1.4; }
    .q-meta { font-size: 0.85rem; color: var(--muted); margin-top: 6px; line-height: 1.45; }
    .q-meta strong { color: var(--text); }
    .status { margin-top: 10px; font-size: 0.88rem; color: var(--muted); }
    .error { margin-top: 12px; padding: 10px 12px; border-radius: 8px; background: var(--err-bg); color: var(--err-fg); font-size: 0.88rem; }
    .hidden { display: none; }
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>PrepLoop · Skill Gap &amp; Interview Prep Agent</h1>
        <div class="sub">Deterministic 3-stage LangGraph pipeline (extract_skills → score_gap → generate_questions)</div>
      </div>
      <div class="badge" id="modelBadge">Agent Track · MCP + FastMCP</div>
    </header>
    <div class="grid">
      <section class="card">
        <div class="tabs">
          <button type="button" class="tab active" id="tabSample">Seeded Sample</button>
          <button type="button" class="tab" id="tabCustom">Custom Resume &amp; JD</button>
        </div>

        <div id="samplePane">
          <label for="sampleSelect">Dataset sample (read via Filesystem MCP)</label>
          <select id="sampleSelect"></select>
        </div>

        <div id="customPane" class="hidden">
          <label for="jobTitle">Job Title (optional)</label>
          <input id="jobTitle" type="text" placeholder="e.g. Backend Engineer" />
        </div>

        <label for="resumeText">Resume Text</label>
        <textarea id="resumeText" placeholder="Paste candidate resume text..."></textarea>

        <label for="jdText">Job Description</label>
        <textarea id="jdText" placeholder="Paste job description text..."></textarea>

        <button type="button" class="btn" id="runBtn">Analyze Skill Gap &amp; Generate Prep</button>
        <div class="status" id="statusLine">Ready.</div>
        <div class="error hidden" id="errorBox"></div>
      </section>

      <section class="card" id="resultCard">
        <div class="score-row">
          <div>
            <div class="sub">JD Skill Coverage</div>
            <div class="score-num" id="scoreNum">—</div>
          </div>
          <div class="badge" id="modeBadge">idle</div>
        </div>
        <div class="bar"><div class="bar-fill" id="barFill" style="width: 0%"></div></div>

        <div class="sub">Matched Skills</div>
        <div class="chips" id="matchedChips"></div>

        <div class="sub" style="margin-top: 14px;">Missing Skills</div>
        <div class="chips" id="missingChips"></div>

        <div class="sub" style="margin-top: 14px;">MCP Tool Execution Order</div>
        <div class="chips" id="toolChips"></div>

        <div class="sub" style="margin-top: 14px;">Targeted Practice Questions</div>
        <div id="questionsList"><div class="status">Run an analysis to generate interview questions and a prep PDF.</div></div>

        <a class="btn-secondary hidden" id="pdfLink" target="_blank" rel="noopener">Download Prep Sheet (PDF)</a>
      </section>
    </div>
  </div>
  <script>
    let mode = "sample";
    let samples = [];

    const tabSample = document.getElementById("tabSample");
    const tabCustom = document.getElementById("tabCustom");
    const samplePane = document.getElementById("samplePane");
    const customPane = document.getElementById("customPane");
    const sampleSelect = document.getElementById("sampleSelect");
    const jobTitle = document.getElementById("jobTitle");
    const resumeText = document.getElementById("resumeText");
    const jdText = document.getElementById("jdText");
    const runBtn = document.getElementById("runBtn");
    const statusLine = document.getElementById("statusLine");
    const errorBox = document.getElementById("errorBox");

    function setMode(next) {
      mode = next;
      tabSample.classList.toggle("active", next === "sample");
      tabCustom.classList.toggle("active", next === "custom");
      samplePane.classList.toggle("hidden", next !== "sample");
      customPane.classList.toggle("hidden", next !== "custom");
      resumeText.readOnly = next === "sample";
      jdText.readOnly = next === "sample";
      if (next === "sample") fillSelectedSample();
    }

    function fillSelectedSample() {
      const found = samples.find(s => s.id === sampleSelect.value);
      if (found) {
        resumeText.value = found.resumeText;
        jdText.value = found.jobDescription;
      }
    }

    function renderChips(el, items, cls, emptyLabel) {
      el.replaceChildren();
      if (!items.length) {
        const span = document.createElement("span");
        span.className = "chip tool";
        span.textContent = emptyLabel;
        el.appendChild(span);
        return;
      }
      for (const item of items) {
        const span = document.createElement("span");
        span.className = "chip " + cls;
        span.textContent = item;
        el.appendChild(span);
      }
    }

    function renderResult(data) {
      const sheet = data.sheet;
      const score = sheet.matchScore;
      document.getElementById("scoreNum").textContent = score === null ? "Unavailable" : score + "%";
      document.getElementById("modeBadge").textContent = "mode: " + data.mode;
      document.getElementById("barFill").style.width = (score === null ? 0 : score) + "%";
      renderChips(document.getElementById("matchedChips"), sheet.matchedSkills, "ok", "None");
      renderChips(document.getElementById("missingChips"), sheet.missingSkills, "warn", "None");
      renderChips(document.getElementById("toolChips"), data.tools, "tool", "—");

      const qList = document.getElementById("questionsList");
      qList.replaceChildren();
      sheet.practiceQuestions.forEach((item, idx) => {
        const box = document.createElement("div");
        box.className = "q-card";

        const title = document.createElement("div");
        title.className = "q-title";
        title.textContent = `${idx + 1}. ${item.question}`;

        const hint = document.createElement("div");
        hint.className = "q-meta";
        const hStrong = document.createElement("strong");
        hStrong.textContent = "Hint: ";
        hint.append(hStrong, item.hint);

        const ans = document.createElement("div");
        ans.className = "q-meta";
        const aStrong = document.createElement("strong");
        aStrong.textContent = "Sample answer: ";
        ans.append(aStrong, item.sample_answer);

        box.append(title, hint, ans);
        qList.appendChild(box);
      });

      const pdfLink = document.getElementById("pdfLink");
      if (data.pdfUrl) {
        pdfLink.href = data.pdfUrl;
        pdfLink.classList.remove("hidden");
      } else {
        pdfLink.classList.add("hidden");
      }
    }

    tabSample.addEventListener("click", () => setMode("sample"));
    tabCustom.addEventListener("click", () => setMode("custom"));
    sampleSelect.addEventListener("change", fillSelectedSample);

    runBtn.addEventListener("click", async () => {
      errorBox.classList.add("hidden");
      runBtn.disabled = true;
      statusLine.textContent = "Running 3-stage pipeline via MCP + LLM...";
      try {
        const body = mode === "sample"
          ? { sample: sampleSelect.value }
          : { resumeText: resumeText.value, jobDescription: jdText.value, jobTitle: jobTitle.value };
        const res = await fetch("/api/analyze", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Analysis failed");
        renderResult(data);
        statusLine.textContent = "Completed and saved PDF.";
      } catch (err) {
        errorBox.textContent = err.message;
        errorBox.classList.remove("hidden");
        statusLine.textContent = "Failed.";
      } finally {
        runBtn.disabled = false;
      }
    });

    (async () => {
      const res = await fetch("/api/samples");
      const data = await res.json();
      samples = data.samples || [];
      document.getElementById("modelBadge").textContent = "Model: " + (data.model || "qwen3:4b");
      for (const s of samples) {
        const opt = document.createElement("option");
        opt.value = s.id;
        opt.textContent = s.id;
        sampleSelect.appendChild(opt);
      }
      if (samples.some(s => s.id === "kaggle-11")) sampleSelect.value = "kaggle-11";
      setMode("sample");
    })();
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index():
    return HTML


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/samples")
def list_samples():
    entries = json.loads((config.ROOT / "data/sample_queries.json").read_text())
    items = []
    for entry in entries:
        data = json.loads(Path(sample_path(entry["id"])).read_text(encoding="utf-8"))
        items.append(
            {
                "id": entry["id"],
                "resumeText": data["resumeText"],
                "jobDescription": data["jobDescription"],
            }
        )
    active_model = getattr(app.state.llm, "model", config.MODEL)
    return {"model": active_model, "samples": items}


@app.post("/api/analyze")
async def analyze_demo(body: DemoRequest):
    try:
        if body.sample is not None:
            result = await analyze(
                app.state.tools,
                app.state.llm,
                sample=body.sample,
                channel="demo",
                client=app.state.telemetry,
                session=uuid4().hex,
            )
        else:
            req = CustomInput(
                analysisId=uuid4(),
                resumeText=body.resumeText or "",
                jobDescription=body.jobDescription or "",
                jobTitle=body.jobTitle,
            )
            result = await analyze(
                app.state.tools,
                app.state.llm,
                request=req,
                channel="demo",
                client=app.state.telemetry,
                session=uuid4().hex,
            )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    except TimeoutError:
        raise HTTPException(504, "Analysis timed out") from None
    except Exception:
        raise HTTPException(503, "Unable to generate a validated sheet") from None

    sheet = result["sheet"]
    pdf_url = (
        f"/api/pdf/{sheet['analysisId']}"
        if result["receipt"]["status"] == "saved"
        else None
    )
    return {
        "sheet": sheet,
        "mode": result["mode"],
        "tools": result["tools"],
        "receipt": result["receipt"],
        "pdfUrl": pdf_url,
    }


@app.get("/api/pdf/{analysis_id}")
def download_pdf(analysis_id: UUID):
    folder = (config.ROOT / "outputs" / "demo").resolve()
    target = (folder / f"{analysis_id}.pdf").resolve()
    if target.parent != folder or not target.is_file():
        raise HTTPException(404, "PDF not found")
    return Response(
        content=target.read_bytes(),
        media_type="application/pdf",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f"attachment; filename=prep-{analysis_id}.pdf",
        },
    )
