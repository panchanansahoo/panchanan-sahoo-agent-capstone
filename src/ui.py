"""Local browser demo UI for PrepLoop Resume vs. JD skill gap and interview prep."""

import json
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import FastAPI, File, HTTPException, Response, UploadFile
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src import config
from src.agent.graph import analyze, sample_path
from src.agent.tools import connect
from src.ingest import MAX_UPLOAD_BYTES, extract_document_text, fetch_job_posting


class JobUrlRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=8, max_length=2048)


class DemoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sample: str | None = Field(default=None, min_length=1, max_length=64)
    resumeText: str | None = Field(default=None, min_length=1, max_length=60000)
    jobDescription: str | None = Field(default=None, min_length=1, max_length=60000)
    jobUrl: str | None = Field(default=None, min_length=8, max_length=2048)
    company: str = Field(default="", max_length=120)
    jobTitle: str = Field(default="", max_length=160)

    @model_validator(mode="after")
    def validate_choice(self):
        if self.sample is not None:
            if any(v is not None for v in (self.resumeText, self.jobDescription, self.jobUrl)):
                raise ValueError("Provide either sample or custom resume/JD input.")
            return self
        if not self.resumeText:
            raise ValueError("Provide resumeText or upload a resume file.")
        if not (self.jobDescription or self.jobUrl):
            raise ValueError("Provide jobDescription, upload a JD file, or enter a jobUrl.")
        return self


class CustomInput(BaseModel):
    analysisId: UUID
    resumeText: str
    jobDescription: str
    company: str = ""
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
<html lang="en" data-theme="light">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <link rel="icon" href="data:," />
  <title>PrepLoop · Skill Gap &amp; Interview Prep Agent</title>
  <style>
    :root {
      --bg: #eceae4;
      --card: #faf9f6;
      --card-elevated: #ffffff;
      --tile: #f1efe9;
      --input-bg: #f4f2ec;
      --border: #e1ded6;
      --border-strong: #cfcbc0;
      --text: #18191c;
      --muted: #6c6b66;
      --pill-active-bg: #18191c;
      --pill-active-fg: #ffffff;
      --obsidian-bg: #18191c;
      --obsidian-tile: #23252a;
      --obsidian-border: #2e3138;
      --obsidian-fg: #f7f6f2;
      --obsidian-muted: #9fa3ac;
      --mint: #7ad3a0;
      --mint-bg: rgba(22, 163, 74, 0.12);
      --mint-fg: #15803d;
      --amber-bg: rgba(217, 119, 6, 0.13);
      --amber-fg: #b45309;
      --obs-ok-bg: rgba(122, 211, 160, 0.16);
      --obs-ok-fg: #7ad3a0;
      --obs-warn-bg: rgba(251, 191, 36, 0.15);
      --obs-warn-fg: #fcd34d;
      --err-bg: rgba(220, 38, 38, 0.1);
      --err-fg: #b91c1c;
      --shadow: 0 1px 2px rgba(24, 25, 28, 0.04), 0 12px 30px rgba(24, 25, 28, 0.05);
    }
    html[data-theme="dark"] {
      --bg: #0f1115;
      --card: #17191f;
      --card-elevated: #1d2028;
      --tile: #21242d;
      --input-bg: #12141a;
      --border: #2a2e39;
      --border-strong: #393e4c;
      --text: #f3f4f6;
      --muted: #9ca3af;
      --pill-active-bg: #f3f4f6;
      --pill-active-fg: #111318;
      --obsidian-bg: #111318;
      --obsidian-tile: #1b1e26;
      --obsidian-border: #2a2e39;
      --obsidian-fg: #f3f4f6;
      --obsidian-muted: #9ca3af;
      --mint: #7ad3a0;
      --mint-bg: rgba(122, 211, 160, 0.16);
      --mint-fg: #7ad3a0;
      --amber-bg: rgba(251, 191, 36, 0.16);
      --amber-fg: #fcd34d;
      --err-bg: rgba(239, 68, 68, 0.15);
      --err-fg: #fca5a5;
      --shadow: 0 12px 30px rgba(0, 0, 0, 0.35);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: "Plus Jakarta Sans", Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      min-height: 100vh;
      -webkit-font-smoothing: antialiased;
      transition: background 0.2s ease, color 0.2s ease;
    }
    .wrap { max-width: 1240px; margin: 0 auto; padding: 22px 22px 48px; }

    /* Floating top pill bar */
    .topbar {
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
      gap: 14px; margin-bottom: 18px;
    }
    .brand { display: flex; align-items: center; gap: 11px; }
    .brand-mark {
      width: 36px; height: 36px; border-radius: 12px;
      background: var(--obsidian-bg); color: var(--obsidian-fg);
      display: grid; place-items: center; font-weight: 800; font-size: 0.95rem;
      box-shadow: var(--shadow);
    }
    .brand-title { font-weight: 700; font-size: 1.02rem; letter-spacing: -0.02em; }
    .brand-sub { font-size: 0.78rem; color: var(--muted); }

    .nav-pill-bar {
      display: inline-flex; align-items: center; gap: 4px; padding: 5px;
      background: var(--card); border: 1px solid var(--border);
      border-radius: 999px; box-shadow: var(--shadow);
    }
    .tab {
      padding: 8px 16px; border-radius: 999px; border: 0;
      background: transparent; color: var(--muted); cursor: pointer;
      font: inherit; font-weight: 600; font-size: 0.84rem; transition: all 0.18s ease;
    }
    .tab:hover { color: var(--text); }
    .tab.active { background: var(--pill-active-bg); color: var(--pill-active-fg); }

    .top-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .pill-badge {
      padding: 7px 13px; border-radius: 999px; font-size: 0.78rem; font-weight: 600;
      background: var(--card); border: 1px solid var(--border); color: var(--muted);
      box-shadow: var(--shadow);
    }
    .theme-btn {
      padding: 7px 13px; border-radius: 999px; font: inherit; font-size: 0.78rem; font-weight: 600;
      background: var(--card); border: 1px solid var(--border); color: var(--text);
      cursor: pointer; box-shadow: var(--shadow);
    }

    /* Bento Hero Row */
    .hero-grid {
      display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 16px; margin-bottom: 16px;
    }
    @media (max-width: 960px) { .hero-grid { grid-template-columns: 1fr; } }

    .bento {
      background: var(--card); border: 1px solid var(--border);
      border-radius: 22px; padding: 22px; box-shadow: var(--shadow);
    }
    .bento-obsidian {
      background: var(--obsidian-bg); border: 1px solid var(--obsidian-border);
      color: var(--obsidian-fg); border-radius: 22px; padding: 22px;
      box-shadow: 0 14px 34px rgba(17, 19, 24, 0.18);
    }

    .card-head {
      display: flex; align-items: center; justify-content: space-between; gap: 10px;
      flex-wrap: wrap; margin-bottom: 16px;
    }
    .eyebrow {
      font-size: 0.72rem; font-weight: 700; text-transform: uppercase;
      letter-spacing: 0.07em; color: var(--muted);
    }
    .bento-obsidian .eyebrow { color: var(--obsidian-muted); }

    .score-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .btn-top-pdf {
      display: inline-flex; align-items: center; gap: 6px; text-decoration: none;
      padding: 8px 14px; border-radius: 999px;
      background: var(--pill-active-bg); color: var(--pill-active-fg);
      font-weight: 700; font-size: 0.8rem; white-space: nowrap;
      transition: transform 0.15s ease, opacity 0.15s ease;
    }
    .btn-top-pdf:hover { opacity: 0.9; transform: translateY(-1px); }

    .hero-body {
      display: grid; grid-template-columns: 0.85fr 1.15fr; gap: 18px; align-items: center;
    }
    @media (max-width: 640px) { .hero-body { grid-template-columns: 1fr; } }

    .score-num {
      font-size: 3.1rem; font-weight: 800; letter-spacing: -0.045em; line-height: 1;
      margin: 4px 0 10px;
    }
    .goal-line { font-size: 0.8rem; color: var(--muted); text-decoration: underline; text-underline-offset: 3px; }
    .bar {
      height: 8px; border-radius: 999px; background: var(--tile);
      overflow: hidden; margin: 12px 0 8px; border: 1px solid var(--border);
    }
    .bar-fill {
      height: 100%; background: linear-gradient(90deg, #18191c, #22c55e);
      border-radius: 999px; transition: width 0.35s ease;
    }
    html[data-theme="dark"] .bar-fill { background: linear-gradient(90deg, #7ad3a0, #38bdf8); }

    .kpi-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; }
    .kpi-tile {
      background: var(--tile); border: 1px solid var(--border);
      border-radius: 14px; padding: 12px 14px;
    }
    .kpi-label { font-size: 0.72rem; color: var(--muted); font-weight: 600; }
    .kpi-val { font-size: 1.25rem; font-weight: 800; letter-spacing: -0.02em; margin-top: 3px; }

    /* Obsidian Skills Matrix */
    .matrix-section + .matrix-section { margin-top: 14px; }
    .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 7px; }
    .chip {
      padding: 4px 10px; border-radius: 999px; font-size: 0.77rem; font-weight: 600;
      display: inline-flex; align-items: center; gap: 5px;
    }
    .bento-obsidian .chip.ok { background: var(--obs-ok-bg); color: var(--obs-ok-fg); }
    .bento-obsidian .chip.warn { background: var(--obs-warn-bg); color: var(--obs-warn-fg); }
    .bento-obsidian .chip.tool {
      background: var(--obsidian-tile); color: var(--obsidian-muted);
      border: 1px solid var(--obsidian-border);
    }
    .chip.ok { background: var(--mint-bg); color: var(--mint-fg); }
    .chip.warn { background: var(--amber-bg); color: var(--amber-fg); }
    .chip.tool { background: var(--tile); color: var(--muted); border: 1px solid var(--border); }

    /* Main Workspace Grid */
    .work-grid {
      display: grid; grid-template-columns: 0.92fr 1.08fr; gap: 16px; align-items: start;
    }
    @media (max-width: 960px) { .work-grid { grid-template-columns: 1fr; } }

    label { display: block; font-size: 0.79rem; color: var(--muted); margin: 12px 0 6px; font-weight: 600; }
    .label-row { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin: 12px 0 6px; }
    .label-row label { margin: 0; }
    .meta-tag { font-size: 0.74rem; color: var(--mint-fg); font-weight: 600; }
    select, input, textarea {
      width: 100%; border-radius: 12px; border: 1px solid var(--border);
      background: var(--input-bg); color: var(--text); padding: 10px 12px;
      font: inherit; font-size: 0.89rem; transition: border-color 0.15s ease;
    }
    select:focus, input:focus, textarea:focus {
      outline: none; border-color: var(--text);
    }
    textarea { min-height: 112px; resize: vertical; line-height: 1.5; }
    .row { display: flex; gap: 8px; align-items: center; }
    .row input { flex: 1; }

    .dropzone {
      display: flex; align-items: center; justify-content: space-between; gap: 10px;
      padding: 10px 12px; border-radius: 14px; border: 1.5px dashed var(--border-strong);
      background: var(--tile); margin-bottom: 8px; transition: border-color 0.2s ease;
    }
    .dropzone.drag { border-color: var(--text); background: var(--card-elevated); }
    .drop-hint { font-size: 0.8rem; color: var(--muted); }

    .btn-sm {
      padding: 8px 13px; border-radius: 999px; border: 1px solid var(--border-strong);
      background: var(--card-elevated); color: var(--text); font: inherit;
      font-weight: 600; font-size: 0.8rem; cursor: pointer; white-space: nowrap;
    }
    .btn-sm:hover { border-color: var(--text); }
    .btn-sm:disabled { opacity: 0.55; cursor: wait; }

    .btn {
      margin-top: 16px; width: 100%; padding: 13px 18px; border-radius: 999px; border: 0;
      background: var(--pill-active-bg); color: var(--pill-active-fg);
      font: inherit; font-weight: 700; font-size: 0.92rem; cursor: pointer;
      transition: transform 0.15s ease, opacity 0.15s ease;
    }
    .btn:hover:not(:disabled) { opacity: 0.92; transform: translateY(-1px); }
    .btn:disabled { opacity: 0.55; cursor: wait; }

    /* Output Filter Pills & Tactile Cards */
    .filter-pills {
      display: inline-flex; flex-wrap: wrap; gap: 4px; padding: 4px;
      background: var(--tile); border: 1px solid var(--border); border-radius: 999px;
      margin-bottom: 14px;
    }
    .filter-btn {
      padding: 6px 12px; border-radius: 999px; border: 0; background: transparent;
      color: var(--muted); font: inherit; font-size: 0.78rem; font-weight: 600; cursor: pointer;
    }
    .filter-btn.active { background: var(--card-elevated); color: var(--text); box-shadow: 0 1px 3px rgba(0,0,0,0.08); }

    .section-title {
      display: flex; align-items: center; justify-content: space-between;
      margin: 16px 0 8px; font-size: 0.82rem; font-weight: 700; color: var(--text);
    }
    .section-title:first-child { margin-top: 0; }

    .item-card {
      margin-top: 10px; padding: 15px 16px; border-radius: 16px;
      background: var(--card-elevated); border: 1px solid var(--border);
    }
    .item-head { display: flex; align-items: flex-start; gap: 10px; margin-bottom: 8px; }
    .num-dot {
      flex: 0 0 24px; height: 24px; border-radius: 999px;
      background: var(--obsidian-bg); color: var(--obsidian-fg);
      display: grid; place-items: center; font-size: 0.74rem; font-weight: 700; margin-top: 1px;
    }
    .item-title { font-weight: 700; font-size: 0.93rem; line-height: 1.42; }
    .item-meta { font-size: 0.84rem; color: var(--muted); margin-top: 6px; line-height: 1.5; padding-left: 34px; }
    .item-meta strong { color: var(--text); }
    .item-tags { padding-left: 34px; margin-bottom: 6px; }

    .copy-btn {
      margin-left: 8px; padding: 3px 10px; border-radius: 999px;
      border: 1px solid var(--border-strong); background: var(--tile);
      color: var(--text); font: inherit; font-size: 0.72rem; font-weight: 700; cursor: pointer;
    }
    .status { margin-top: 10px; font-size: 0.83rem; color: var(--muted); }
    .error {
      margin-top: 12px; padding: 10px 13px; border-radius: 12px;
      background: var(--err-bg); color: var(--err-fg); font-size: 0.85rem; font-weight: 500;
    }
    .hidden { display: none !important; }
  </style>
</head>
<body>
  <div class="wrap">
    <header class="topbar">
      <div class="brand">
        <div class="brand-mark" aria-hidden="true">P</div>
        <div>
          <div class="brand-title">PrepLoop · Skill Gap &amp; Interview Prep</div>
          <div class="brand-sub">4-node LangGraph · extract_skills → score_gap → research → generate</div>
        </div>
      </div>

      <nav class="nav-pill-bar" aria-label="Input mode">
        <button type="button" class="tab active" id="tabSample">Seeded Sample</button>
        <button type="button" class="tab" id="tabCustom">Upload &amp; Job Link</button>
      </nav>

      <div class="top-actions">
        <div class="pill-badge" id="modelBadge">Agent Track · MCP</div>
        <button type="button" class="theme-btn" id="themeToggle">☀ Light</button>
      </div>
    </header>

    <section class="hero-grid">
      <div class="bento">
        <div class="card-head">
          <span class="eyebrow">JD Skill Coverage</span>
          <div class="score-actions">
            <a class="btn-top-pdf hidden" id="pdfLink" target="_blank" rel="noopener">↓ Download Prep Sheet (PDF)</a>
            <span class="pill-badge" id="modeBadge">idle</span>
          </div>
        </div>
        <div class="hero-body">
          <div>
            <div class="score-num" id="scoreNum">—</div>
            <div class="bar"><div class="bar-fill" id="barFill" style="width: 0%"></div></div>
            <div class="goal-line" id="goalLine">Goal: Full JD requirement coverage</div>
          </div>
          <div class="kpi-grid">
            <div class="kpi-tile">
              <div class="kpi-label">Matched Skills</div>
              <div class="kpi-val" id="kpiMatched">0</div>
            </div>
            <div class="kpi-tile">
              <div class="kpi-label">Missing Skills</div>
              <div class="kpi-val" id="kpiMissing">0</div>
            </div>
            <div class="kpi-tile">
              <div class="kpi-label">Prep Questions</div>
              <div class="kpi-val" id="kpiQuestions">0</div>
            </div>
            <div class="kpi-tile">
              <div class="kpi-label">ATS Projects</div>
              <div class="kpi-val" id="kpiProjects">0</div>
            </div>
          </div>
        </div>
      </div>

      <div class="bento-obsidian" id="skillCard">
        <div class="card-head">
          <span class="eyebrow">Skill Gap &amp; Sources</span>
          <div class="chips" id="toolChips" style="margin-top:0;"></div>
        </div>
        <div class="matrix-section">
          <div class="eyebrow">Matched Skills</div>
          <div class="chips" id="matchedChips"><span class="chip tool">—</span></div>
        </div>
        <div class="matrix-section">
          <div class="eyebrow">Missing Skills</div>
          <div class="chips" id="missingChips"><span class="chip tool">—</span></div>
        </div>
        <div class="matrix-section">
          <div class="eyebrow">Web Sources</div>
          <div class="chips" id="sourceChips"><span class="chip tool">—</span></div>
        </div>
      </div>
    </section>

    <div class="work-grid">
      <section class="bento">
        <div class="card-head" style="margin-bottom: 6px;">
          <span class="eyebrow">Candidate &amp; Role Inputs</span>
        </div>

        <div id="samplePane">
          <label for="sampleSelect">Dataset sample (read via Filesystem MCP)</label>
          <select id="sampleSelect"></select>
        </div>

        <div id="customPane" class="hidden">
          <div class="label-row">
            <label for="resumeFile">Upload Resume (.pdf, .docx, .txt, .md)</label>
            <span class="meta-tag" id="resumeMeta"></span>
          </div>
          <div class="dropzone" id="resumeDrop">
            <span class="drop-hint" id="resumeHint">Drop resume file here or browse</span>
            <input id="resumeFile" type="file" accept=".pdf,.docx,.txt,.md" class="hidden" />
            <button type="button" class="btn-sm" id="resumePickBtn">Upload Resume</button>
          </div>
        </div>

        <div class="label-row">
          <label for="resumeText">Resume Text</label>
          <span class="meta-tag" id="resumeChars"></span>
        </div>
        <textarea id="resumeText" placeholder="Upload a resume file above or paste resume text..."></textarea>

        <div id="jdToolsPane" class="hidden">
          <div class="label-row">
            <label for="jobUrl">Job Apply Link (or upload JD file)</label>
            <span class="meta-tag" id="jdMeta"></span>
          </div>
          <div class="row">
            <input id="jobUrl" type="url" autocomplete="off" placeholder="https://jobs.lever.co/... or public job posting URL" />
            <button type="button" class="btn-sm" id="fetchJobBtn">Fetch Link</button>
            <label for="jdFile" class="hidden">Upload Job Description File</label>
            <input id="jdFile" type="file" accept=".pdf,.docx,.txt,.md" class="hidden" />
            <button type="button" class="btn-sm" id="jdPickBtn">Upload JD</button>
          </div>

          <div class="row" style="margin-top: 4px;">
            <div style="flex:1;">
              <label for="company">Company Name (for past question search)</label>
              <input id="company" type="text" autocomplete="organization" placeholder="e.g. Google, Stripe, Infosys" />
            </div>
            <div style="flex:1;">
              <label for="jobTitle">Job Title / Role (optional)</label>
              <input id="jobTitle" type="text" autocomplete="organization-title" placeholder="e.g. Backend Engineer" />
            </div>
          </div>
        </div>

        <div class="label-row">
          <label for="jdText">Job Description</label>
          <span class="meta-tag" id="jdChars"></span>
        </div>
        <textarea id="jdText" placeholder="Fetch from a job link, upload a JD file, or paste job description text..."></textarea>

        <button type="button" class="btn" id="runBtn">Analyze Skill Gap &amp; Generate Prep</button>
        <div class="status" id="statusLine">Ready.</div>
        <div class="error hidden" id="errorBox"></div>
      </section>

      <section class="bento" id="resultCard">
        <div class="card-head" style="margin-bottom: 10px;">
          <span class="eyebrow">Preparation Plan</span>
          <div class="filter-pills" role="tablist" aria-label="Filter preparation sections">
            <button type="button" class="filter-btn active" data-view="all">All</button>
            <button type="button" class="filter-btn" data-view="projects">ATS Projects</button>
            <button type="button" class="filter-btn" data-view="prep">Full Prep</button>
            <button type="button" class="filter-btn" data-view="company">Company Qs</button>
          </div>
        </div>

        <div data-section="projects">
          <div class="section-title">ATS Resume Project Suggestions (Bridge Skill Gaps)</div>
          <div id="projectsList"><div class="status">Run an analysis to get ATS-aligned project ideas and copy-ready resume bullets.</div></div>
        </div>

        <div data-section="prep">
          <div class="section-title">Full Preparation Questions</div>
          <div id="questionsList"><div class="status">Run an analysis to generate full interview preparation questions and a PDF sheet.</div></div>
        </div>

        <div data-section="company">
          <div class="section-title">Company &amp; Role Questions (Researched Online)</div>
          <div id="companyQuestionsList"><div class="status">Company and role web findings appear here.</div></div>
        </div>
      </section>
    </div>
  </div>
  <script>
    let mode = "sample";
    let samples = [];

    const tabSample = document.getElementById("tabSample");
    const tabCustom = document.getElementById("tabCustom");
    const themeToggle = document.getElementById("themeToggle");
    const samplePane = document.getElementById("samplePane");
    const customPane = document.getElementById("customPane");
    const jdToolsPane = document.getElementById("jdToolsPane");
    const sampleSelect = document.getElementById("sampleSelect");
    const resumeFile = document.getElementById("resumeFile");
    const resumePickBtn = document.getElementById("resumePickBtn");
    const resumeDrop = document.getElementById("resumeDrop");
    const resumeHint = document.getElementById("resumeHint");
    const resumeMeta = document.getElementById("resumeMeta");
    const resumeChars = document.getElementById("resumeChars");
    const jdFile = document.getElementById("jdFile");
    const jdPickBtn = document.getElementById("jdPickBtn");
    const jobUrl = document.getElementById("jobUrl");
    const fetchJobBtn = document.getElementById("fetchJobBtn");
    const jdMeta = document.getElementById("jdMeta");
    const jdChars = document.getElementById("jdChars");
    const company = document.getElementById("company");
    const jobTitle = document.getElementById("jobTitle");
    const resumeText = document.getElementById("resumeText");
    const jdText = document.getElementById("jdText");
    const runBtn = document.getElementById("runBtn");
    const statusLine = document.getElementById("statusLine");
    const errorBox = document.getElementById("errorBox");

    themeToggle.addEventListener("click", () => {
      const root = document.documentElement;
      const dark = root.getAttribute("data-theme") === "dark";
      root.setAttribute("data-theme", dark ? "light" : "dark");
      themeToggle.textContent = dark ? "☀ Light" : "🌙 Dark";
    });

    document.querySelectorAll(".filter-btn").forEach(btn => {
      btn.addEventListener("click", () => {
        const view = btn.getAttribute("data-view");
        document.querySelectorAll(".filter-btn").forEach(b => b.classList.toggle("active", b === btn));
        document.querySelectorAll("[data-section]").forEach(sec => {
          sec.classList.toggle("hidden", view !== "all" && sec.getAttribute("data-section") !== view);
        });
      });
    });

    function updateCounters() {
      resumeChars.textContent = resumeText.value ? `${resumeText.value.length.toLocaleString()} chars` : "";
      jdChars.textContent = jdText.value ? `${jdText.value.length.toLocaleString()} chars` : "";
    }

    function showError(msg) {
      errorBox.textContent = msg;
      errorBox.classList.remove("hidden");
    }

    function clearError() {
      errorBox.classList.add("hidden");
    }

    function setMode(next) {
      mode = next;
      clearError();
      tabSample.classList.toggle("active", next === "sample");
      tabCustom.classList.toggle("active", next === "custom");
      samplePane.classList.toggle("hidden", next !== "sample");
      customPane.classList.toggle("hidden", next !== "custom");
      jdToolsPane.classList.toggle("hidden", next !== "custom");
      resumeText.readOnly = next === "sample";
      jdText.readOnly = next === "sample";
      if (next === "sample") {
        fillSelectedSample();
      } else {
        if (samples.some(s => s.id === sampleSelect.value) && resumeMeta.textContent === "" && jdMeta.textContent === "") {
          resumeText.value = "";
          jdText.value = "";
        }
        updateCounters();
      }
    }

    function fillSelectedSample() {
      const found = samples.find(s => s.id === sampleSelect.value);
      if (found) {
        resumeText.value = found.resumeText;
        jdText.value = found.jobDescription;
        updateCounters();
      }
    }

    async function uploadToField(file, targetTextarea, metaEl, hintEl) {
      if (!file) return;
      clearError();
      statusLine.textContent = `Extracting text from ${file.name}...`;
      const form = new FormData();
      form.append("file", file);
      try {
        const res = await fetch("/api/extract-file", { method: "POST", body: form });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Could not extract text from file");
        targetTextarea.value = data.text;
        metaEl.textContent = `${data.filename} (${data.chars.toLocaleString()} chars)`;
        if (hintEl) hintEl.textContent = `Loaded: ${data.filename}`;
        updateCounters();
        statusLine.textContent = `Extracted ${data.chars.toLocaleString()} characters from ${data.filename}.`;
      } catch (err) {
        showError(err.message);
        statusLine.textContent = "File extraction failed.";
      }
    }

    async function fetchJobFromUrl() {
      const url = jobUrl.value.trim();
      if (!url) {
        showError("Paste a public job posting URL first.");
        return;
      }
      clearError();
      fetchJobBtn.disabled = true;
      statusLine.textContent = "Fetching job posting from URL...";
      try {
        const res = await fetch("/api/fetch-job", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ url }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Could not fetch job posting");
        if (data.company && !company.value.trim()) company.value = data.company;
        if (data.jobTitle && !jobTitle.value.trim()) jobTitle.value = data.jobTitle;
        jdText.value = data.jobDescription;
        jdMeta.textContent = "Fetched from link";
        updateCounters();
        statusLine.textContent = "Job description loaded from link.";
      } catch (err) {
        showError(err.message);
        statusLine.textContent = "Could not fetch job link.";
      } finally {
        fetchJobBtn.disabled = false;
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

    function renderQuestionCards(container, items, emptyText) {
      container.replaceChildren();
      if (!items || !items.length) {
        const empty = document.createElement("div");
        empty.className = "status";
        empty.textContent = emptyText;
        container.appendChild(empty);
        return;
      }
      items.forEach((item, idx) => {
        const box = document.createElement("div");
        box.className = "item-card";

        const head = document.createElement("div");
        head.className = "item-head";
        const dot = document.createElement("span");
        dot.className = "num-dot";
        dot.textContent = String(idx + 1);
        const title = document.createElement("div");
        title.className = "item-title";
        title.textContent = item.question;
        head.append(dot, title);

        const hint = document.createElement("div");
        hint.className = "item-meta";
        const hStrong = document.createElement("strong");
        hStrong.textContent = "Hint: ";
        hint.append(hStrong, item.hint);

        const ans = document.createElement("div");
        ans.className = "item-meta";
        const aStrong = document.createElement("strong");
        aStrong.textContent = "Sample answer: ";
        ans.append(aStrong, item.sample_answer);

        box.append(head, hint, ans);
        container.appendChild(box);
      });
    }

    function renderProjectCards(container, items) {
      container.replaceChildren();
      if (!items || !items.length) {
        const empty = document.createElement("div");
        empty.className = "status";
        empty.textContent = "No additional project suggestions generated for this run.";
        container.appendChild(empty);
        return;
      }
      items.forEach((proj, idx) => {
        const box = document.createElement("div");
        box.className = "item-card";

        const head = document.createElement("div");
        head.className = "item-head";
        const dot = document.createElement("span");
        dot.className = "num-dot";
        dot.textContent = String(idx + 1);
        const title = document.createElement("div");
        title.className = "item-title";
        title.textContent = proj.title;
        head.append(dot, title);

        const tags = document.createElement("div");
        tags.className = "chips item-tags";
        for (const sk of proj.targetSkills || []) {
          const chip = document.createElement("span");
          chip.className = "chip warn";
          chip.textContent = sk;
          tags.appendChild(chip);
        }

        const desc = document.createElement("div");
        desc.className = "item-meta";
        desc.textContent = proj.description;

        const bullet = document.createElement("div");
        bullet.className = "item-meta";
        const bStrong = document.createElement("strong");
        bStrong.textContent = "ATS Resume Bullet: ";
        const copyBtn = document.createElement("button");
        copyBtn.type = "button";
        copyBtn.className = "copy-btn";
        copyBtn.textContent = "Copy";
        copyBtn.addEventListener("click", async () => {
          try {
            await navigator.clipboard.writeText(proj.atsBullet);
            copyBtn.textContent = "Copied!";
            setTimeout(() => { copyBtn.textContent = "Copy"; }, 1500);
          } catch {
            copyBtn.textContent = "Select & Copy";
          }
        });
        bullet.append(bStrong, proj.atsBullet, copyBtn);

        box.append(head, tags, desc, bullet);
        container.appendChild(box);
      });
    }

    function renderResult(data) {
      const sheet = data.sheet;
      const score = sheet.matchScore;
      const matched = sheet.matchedSkills || [];
      const missing = sheet.missingSkills || [];
      const prepQs = sheet.practiceQuestions || [];
      const companyQs = sheet.companyQuestions || [];
      const projects = sheet.projectSuggestions || [];

      document.getElementById("scoreNum").textContent = score === null ? "Unavailable" : score + "%";
      document.getElementById("modeBadge").textContent = "mode: " + data.mode;
      document.getElementById("barFill").style.width = (score === null ? 0 : score) + "%";
      document.getElementById("kpiMatched").textContent = String(matched.length);
      document.getElementById("kpiMissing").textContent = String(missing.length);
      document.getElementById("kpiQuestions").textContent = String(prepQs.length + companyQs.length);
      document.getElementById("kpiProjects").textContent = String(projects.length);

      renderChips(document.getElementById("matchedChips"), matched, "ok", "None");
      renderChips(document.getElementById("missingChips"), missing, "warn", "None");
      renderProjectCards(document.getElementById("projectsList"), projects);
      renderChips(document.getElementById("toolChips"), data.tools, "tool", "—");

      renderQuestionCards(
        document.getElementById("questionsList"),
        prepQs,
        "No skill-gap questions returned."
      );
      renderQuestionCards(
        document.getElementById("companyQuestionsList"),
        companyQs,
        "No online company/role questions found for this input."
      );

      const sourceEl = document.getElementById("sourceChips");
      sourceEl.replaceChildren();
      const sources = sheet.researchSources || [];
      if (!sources.length) {
        const span = document.createElement("span");
        span.className = "chip tool";
        span.textContent = "None";
        sourceEl.appendChild(span);
      } else {
        for (const src of sources) {
          const a = document.createElement("a");
          a.className = "chip tool";
          a.href = src.url;
          a.target = "_blank";
          a.rel = "noopener";
          a.style.textDecoration = "none";
          a.textContent = src.title;
          sourceEl.appendChild(a);
        }
      }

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
    resumeText.addEventListener("input", updateCounters);
    jdText.addEventListener("input", updateCounters);

    resumePickBtn.addEventListener("click", () => resumeFile.click());
    resumeFile.addEventListener("change", () => uploadToField(resumeFile.files[0], resumeText, resumeMeta, resumeHint));
    jdPickBtn.addEventListener("click", () => jdFile.click());
    jdFile.addEventListener("change", () => uploadToField(jdFile.files[0], jdText, jdMeta, null));
    fetchJobBtn.addEventListener("click", fetchJobFromUrl);

    resumeDrop.addEventListener("dragover", e => { e.preventDefault(); resumeDrop.classList.add("drag"); });
    resumeDrop.addEventListener("dragleave", () => resumeDrop.classList.remove("drag"));
    resumeDrop.addEventListener("drop", e => {
      e.preventDefault();
      resumeDrop.classList.remove("drag");
      if (e.dataTransfer.files[0]) uploadToField(e.dataTransfer.files[0], resumeText, resumeMeta, resumeHint);
    });

    runBtn.addEventListener("click", async () => {
      clearError();
      runBtn.disabled = true;
      statusLine.textContent = "Running 4-node pipeline via MCP + Web Research + LLM...";
      try {
        let body;
        if (mode === "sample") {
          body = { sample: sampleSelect.value };
        } else {
          const rText = resumeText.value.trim();
          const jText = jdText.value.trim();
          const jUrl = jobUrl.value.trim();
          if (!rText) throw new Error("Upload a resume file or paste resume text first.");
          if (!jText && !jUrl) throw new Error("Paste a job description, upload a JD file, or enter a job apply link.");
          body = {
            resumeText: rText,
            company: company.value.trim(),
            jobTitle: jobTitle.value.trim(),
            ...(jText ? { jobDescription: jText } : { jobUrl: jUrl }),
          };
        }
        const res = await fetch("/api/analyze", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Analysis failed");
        if (data.fetchedJob) {
          if (data.fetchedJob.company && !company.value.trim()) company.value = data.fetchedJob.company;
          if (data.fetchedJob.jobTitle && !jobTitle.value.trim()) jobTitle.value = data.fetchedJob.jobTitle;
          jdText.value = data.fetchedJob.jobDescription;
          jdMeta.textContent = "Fetched from link";
          updateCounters();
        }
        renderResult(data);
        statusLine.textContent = "Completed and saved PDF.";
      } catch (err) {
        showError(err.message);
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


@app.post("/api/extract-file")
async def extract_file(file: UploadFile = File(...)):
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    try:
        text = extract_document_text(file.filename or "", data)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    return {
        "filename": Path(file.filename or "document").name,
        "text": text,
        "chars": len(text),
    }


@app.post("/api/fetch-job")
async def fetch_job(body: JobUrlRequest):
    try:
        return await fetch_job_posting(body.url)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None


@app.post("/api/analyze")
async def analyze_demo(body: DemoRequest):
    fetched_job = None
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
            jd_text = body.jobDescription
            company_name = body.company
            job_title = body.jobTitle
            if not jd_text and body.jobUrl:
                fetched_job = await fetch_job_posting(body.jobUrl)
                jd_text = fetched_job["jobDescription"]
                company_name = company_name or fetched_job.get("company", "")
                job_title = job_title or fetched_job["jobTitle"]
            req = CustomInput(
                analysisId=uuid4(),
                resumeText=body.resumeText or "",
                jobDescription=jd_text or "",
                company=company_name,
                jobTitle=job_title,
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
        "fetchedJob": fetched_job,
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
