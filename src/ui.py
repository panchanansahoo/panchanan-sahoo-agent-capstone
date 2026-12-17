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
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <link rel="icon" href="data:," />
  <title>PrepLoop · Skill Gap &amp; Interview Prep Agent</title>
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
    .wrap { max-width: 1160px; margin: 0 auto; padding: 28px 20px 48px; }
    header { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 24px; }
    h1 { margin: 0; font-size: 1.5rem; letter-spacing: -0.02em; }
    .sub { color: var(--muted); font-size: 0.9rem; margin-top: 4px; }
    .badge {
      padding: 6px 12px; border-radius: 999px; font-size: 0.8rem;
      background: var(--panel-2); border: 1px solid var(--border); color: var(--accent-2);
    }
    .grid { display: grid; grid-template-columns: 1.02fr 1.08fr; gap: 20px; align-items: start; }
    @media (max-width: 920px) { .grid { grid-template-columns: 1fr; } }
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
    .label-row { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin: 12px 0 6px; }
    .label-row label { margin: 0; }
    .meta-tag { font-size: 0.76rem; color: var(--accent-2); }
    select, input, textarea {
      width: 100%; border-radius: 9px; border: 1px solid var(--border);
      background: #0d1426; color: var(--text); padding: 10px 12px; font: inherit; font-size: 0.92rem;
    }
    textarea { min-height: 120px; resize: vertical; line-height: 1.45; }
    .row { display: flex; gap: 8px; align-items: center; }
    .row input { flex: 1; }
    .dropzone {
      display: flex; align-items: center; justify-content: space-between; gap: 10px;
      padding: 10px 12px; border-radius: 10px; border: 1px dashed var(--border);
      background: rgba(13, 20, 38, 0.75); margin-bottom: 8px; transition: border-color 0.2s ease;
    }
    .dropzone.drag { border-color: var(--accent-2); background: rgba(56, 189, 248, 0.08); }
    .drop-hint { font-size: 0.82rem; color: var(--muted); }
    .btn-sm {
      padding: 8px 12px; border-radius: 8px; border: 1px solid var(--border);
      background: var(--panel-2); color: var(--text); font-weight: 600; font-size: 0.82rem;
      cursor: pointer; white-space: nowrap;
    }
    .btn-sm:hover { border-color: var(--accent); }
    .btn-sm:disabled { opacity: 0.6; cursor: wait; }
    .btn {
      margin-top: 16px; width: 100%; padding: 12px 16px; border-radius: 10px; border: 0;
      background: linear-gradient(135deg, var(--accent), #3b82f6); color: #fff;
      font-weight: 700; font-size: 0.95rem; cursor: pointer;
    }
    .btn:disabled { opacity: 0.6; cursor: wait; }
    .btn-top-pdf {
      display: inline-block; text-decoration: none; padding: 7px 12px;
      border-radius: 9px; background: rgba(56, 189, 248, 0.14); border: 1px solid var(--accent-2);
      color: var(--accent-2); font-weight: 700; font-size: 0.82rem; white-space: nowrap;
    }
    .btn-top-pdf:hover { background: rgba(56, 189, 248, 0.24); }
    .score-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }
    .copy-btn {
      margin-left: 8px; padding: 2px 8px; border-radius: 6px; border: 1px solid var(--border);
      background: #0d1426; color: var(--accent-2); font-size: 0.74rem; font-weight: 600; cursor: pointer;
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
    .status { margin-top: 10px; font-size: 0.86rem; color: var(--muted); }
    .error { margin-top: 12px; padding: 10px 12px; border-radius: 8px; background: var(--err-bg); color: var(--err-fg); font-size: 0.88rem; }
    .hidden { display: none; }
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>PrepLoop · Skill Gap &amp; Interview Prep Agent</h1>
        <div class="sub">4-node LangGraph pipeline (extract_skills → score_gap → research_company_questions → generate_questions)</div>
      </div>
      <div class="badge" id="modelBadge">Agent Track · MCP + FastMCP</div>
    </header>
    <div class="grid">
      <section class="card">
        <div class="tabs">
          <button type="button" class="tab active" id="tabSample">Seeded Sample</button>
          <button type="button" class="tab" id="tabCustom">Upload &amp; Job Link</button>
        </div>

        <div id="samplePane">
          <label for="sampleSelect">Dataset sample (read via Filesystem MCP)</label>
          <select id="sampleSelect"></select>
        </div>

        <div id="customPane" class="hidden">
          <div class="label-row">
            <label>Upload Resume (.pdf, .docx, .txt, .md)</label>
            <span class="meta-tag" id="resumeMeta"></span>
          </div>
          <div class="dropzone" id="resumeDrop">
            <span class="drop-hint" id="resumeHint">Drop resume file here or choose a file</span>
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
            <input id="jobUrl" type="url" placeholder="https://jobs.lever.co/... or public job posting URL" />
            <button type="button" class="btn-sm" id="fetchJobBtn">Fetch Link</button>
            <input id="jdFile" type="file" accept=".pdf,.docx,.txt,.md" class="hidden" />
            <button type="button" class="btn-sm" id="jdPickBtn">Upload JD</button>
          </div>

          <div class="row" style="margin-top: 8px;">
            <div style="flex:1;">
              <label for="company">Company Name (for past question search)</label>
              <input id="company" type="text" placeholder="e.g. Google, Stripe, Infosys" />
            </div>
            <div style="flex:1;">
              <label for="jobTitle">Job Title / Role (optional)</label>
              <input id="jobTitle" type="text" placeholder="e.g. Backend Engineer" />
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

      <section class="card" id="resultCard">
        <div class="score-row">
          <div>
            <div class="sub">JD Skill Coverage</div>
            <div class="score-num" id="scoreNum">—</div>
          </div>
          <div class="score-actions">
            <a class="btn-top-pdf hidden" id="pdfLink" target="_blank" rel="noopener">Download Prep Sheet (PDF)</a>
            <div class="badge" id="modeBadge">idle</div>
          </div>
        </div>
        <div class="bar"><div class="bar-fill" id="barFill" style="width: 0%"></div></div>

        <div class="sub">Matched Skills</div>
        <div class="chips" id="matchedChips"></div>

        <div class="sub" style="margin-top: 14px;">Missing Skills</div>
        <div class="chips" id="missingChips"></div>

        <div class="sub" style="margin-top: 16px;">ATS Resume Project Suggestions (Bridge Skill Gaps)</div>
        <div id="projectsList"><div class="status">Run an analysis to get ATS-aligned project ideas and resume bullets.</div></div>

        <div class="sub" style="margin-top: 14px;">Execution Path</div>
        <div class="chips" id="toolChips"></div>

        <div class="sub" style="margin-top: 14px;">Full Preparation Questions</div>
        <div id="questionsList"><div class="status">Run an analysis to generate interview questions and a prep PDF.</div></div>

        <div class="sub" style="margin-top: 16px;">Company &amp; Role Questions (Researched Online)</div>
        <div id="companyQuestionsList"><div class="status">Company and role web findings appear here.</div></div>

        <div class="sub" style="margin-top: 14px;">Web Sources</div>
        <div class="chips" id="sourceChips"></div>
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
        box.className = "q-card";

        const title = document.createElement("div");
        title.className = "q-title";
        title.textContent = `${idx + 1}. ${proj.title}`;

        const tags = document.createElement("div");
        tags.className = "chips";
        tags.style.marginBottom = "8px";
        for (const sk of proj.targetSkills || []) {
          const chip = document.createElement("span");
          chip.className = "chip warn";
          chip.textContent = sk;
          tags.appendChild(chip);
        }

        const desc = document.createElement("div");
        desc.className = "q-meta";
        desc.textContent = proj.description;

        const bullet = document.createElement("div");
        bullet.className = "q-meta";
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

        box.append(title, tags, desc, bullet);
        container.appendChild(box);
      });
    }

    function renderResult(data) {
      const sheet = data.sheet;
      const score = sheet.matchScore;
      document.getElementById("scoreNum").textContent = score === null ? "Unavailable" : score + "%";
      document.getElementById("modeBadge").textContent = "mode: " + data.mode;
      document.getElementById("barFill").style.width = (score === null ? 0 : score) + "%";
      renderChips(document.getElementById("matchedChips"), sheet.matchedSkills, "ok", "None");
      renderChips(document.getElementById("missingChips"), sheet.missingSkills, "warn", "None");
      renderProjectCards(document.getElementById("projectsList"), sheet.projectSuggestions);
      renderChips(document.getElementById("toolChips"), data.tools, "tool", "—");

      renderQuestionCards(
        document.getElementById("questionsList"),
        sheet.practiceQuestions,
        "No skill-gap questions returned."
      );
      renderQuestionCards(
        document.getElementById("companyQuestionsList"),
        sheet.companyQuestions,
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
