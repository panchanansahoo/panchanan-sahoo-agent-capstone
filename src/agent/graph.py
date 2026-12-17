import asyncio
import json
import logging
import os
from datetime import UTC, datetime
from typing import TypedDict
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from src import prompts
from src.agent.research import sanitize_term, search_interview_questions
from src.agent.skills import extract, responsibilities
from src.agent.tools import call
from src.config import ROOT, run_config
from src.models import Documents, Gap, Practice, Receipt, Sheet

logger = logging.getLogger(__name__)


class State(TypedDict, total=False):
    resume: list[str]
    jd: list[str]
    duties: list[str]
    gap: dict
    company_questions: list[dict]
    research_sources: list[dict]
    sheet: dict
    receipt: dict
    tools: list[str]
    mode: str


def sample_path(key):
    entries = json.loads((ROOT / "data/sample_queries.json").read_text())
    filename = next((q["file"] for q in entries if q["id"] == key), None)
    if not filename or filename != key + ".json" or not key.replace("-", "").isalnum():
        raise ValueError("Unknown sample ID")
    return str(ROOT / "data/samples" / filename)


async def practice(llm, gap, duties, config, *, company_questions=None):
    payload = {
        "matchedSkills": gap.matchedSkills,
        "missingSkills": gap.missingSkills,
        "responsibilities": duties,
    }
    if company_questions:
        payload["existingQuestions"] = [q["question"] for q in company_questions]
    for attempt in range(2):
        instruction = prompts.SYSTEM
        if attempt:
            instruction += " Each item must contain nonempty question, hint and sample_answer fields."
        response = await llm.ainvoke(
            [("system", instruction), ("human", json.dumps(payload))], config=config
        )
        try:
            return Practice.model_validate_json(response.content)
        except (ValidationError, TypeError):
            if attempt:
                raise ValueError("Invalid practice material") from None


async def research_practice(llm, company, role, skills, snippets, config):
    payload = {
        "company": company or "General software engineering",
        "role": role or "Software Engineer",
        "coreSkills": skills[:6],
        "webFindings": snippets,
    }
    for attempt in range(2):
        instruction = prompts.RESEARCH_SYSTEM
        if attempt:
            instruction += " Return valid JSON with practiceQuestions containing question, hint and sample_answer."
        response = await llm.ainvoke(
            [("system", instruction), ("human", json.dumps(payload))], config=config
        )
        try:
            return Practice.model_validate_json(response.content)
        except (ValidationError, TypeError):
            if attempt:
                return Practice(practiceQuestions=[])


async def analyze(
    tools,
    llm,
    *,
    sample=None,
    request=None,
    company="",
    job_title="",
    enable_web_research=None,
    channel="demo",
    client=None,
    session=None,
    prompt=None,
    callbacks=None,
):
    """Keep unfiltered source documents and the save credential outside graph state."""
    if (sample is None) == (request is None):
        raise ValueError("Provide exactly one input")
    analysis_id = request.analysisId if request else uuid4()
    target_company = sanitize_term(
        company or (getattr(request, "company", "") if request else ""), 120
    )
    target_role = sanitize_term(
        job_title or (request.jobTitle if request else ""), 160
    )
    run_research = (
        enable_web_research
        if enable_web_research is not None
        else (channel != "eval" or os.getenv("PREP_EVAL_RESEARCH") == "1")
    )
    events = []

    async def invoke(name, args, config):
        events.append(name)
        return await call(tools, name, args, config)

    async def extract_skills(state: State, config: RunnableConfig):
        doc = request
        if sample:
            text = await invoke("read_text_file", {"path": sample_path(sample)}, config)
            doc = Documents.model_validate_json(text)
        return {
            "resume": extract(doc.resumeText),
            "jd": extract(doc.jobDescription),
            "duties": responsibilities(doc.jobDescription),
        }

    async def score_gap(state: State, config: RunnableConfig):
        raw = await invoke(
            "compute_skill_overlap",
            {"resume_skills": state["resume"], "jd_skills": state["jd"]},
            config,
        )
        result = Gap.model_validate(raw)
        return {"gap": result.model_dump(), "mode": result.mode}

    async def research_company_questions(state: State, config: RunnableConfig):
        if not run_research:
            return {"company_questions": [], "research_sources": []}
        findings = await search_interview_questions(
            target_company, target_role, state["jd"]
        )
        if not (target_company or target_role or findings["snippets"] or state["jd"]):
            return {"company_questions": [], "research_sources": findings["sources"]}
        researched = await research_practice(
            llm,
            target_company,
            target_role,
            state["jd"],
            findings["snippets"],
            config,
        )
        items = [q.model_dump() for q in researched.practiceQuestions[:4]]
        return {
            "company_questions": items,
            "research_sources": findings["sources"][:5],
        }

    async def generate_questions(state: State, config: RunnableConfig):
        gap = Gap.model_validate(state["gap"])
        company_qs = state.get("company_questions", [])
        questions = await practice(
            llm,
            gap,
            state["duties"],
            config,
            company_questions=company_qs,
        )
        points = []
        if gap.matchedSkills:
            points.append(
                "Describe a measurable result using "
                + ", ".join(gap.matchedSkills[:3])
                + "."
            )
        if gap.missingSkills:
            points.append(
                "Explain how you would start learning "
                + ", ".join(gap.missingSkills[:3])
                + "."
            )
        sheet = Sheet(
            **state["gap"],
            **questions.model_dump(),
            analysisId=analysis_id,
            createdAt=datetime.now(UTC),
            company=target_company,
            jobTitle=target_role or (request.jobTitle if request else ""),
            talkingPoints=points
            or ["Describe a recent project, your contribution and its outcome."],
            companyQuestions=company_qs,
            researchSources=state.get("research_sources", []),
        )
        data = sheet.model_dump(mode="json")
        try:
            saved = await invoke(
                "save_prep_sheet",
                {"sheet": data, "ticket": request.saveTicket if request else None},
                config,
            )
            receipt = Receipt.model_validate(saved)
        except Exception as exc:
            logger.warning("save_prep_sheet failed: %s", type(exc).__name__)
            receipt = Receipt(status="unsaved")
        return {"sheet": data, "receipt": receipt.model_dump(), "tools": events}

    builder = StateGraph(State)
    builder.add_sequence(
        [extract_skills, score_gap, research_company_questions, generate_questions]
    )
    builder.add_edge(START, "extract_skills")
    builder.add_edge("generate_questions", END)
    config = run_config(session or uuid4().hex, channel, client, prompt)
    config["callbacks"].extend(callbacks or [])
    async with asyncio.timeout(320):
        return await builder.compile().ainvoke({"tools": []}, config=config)
