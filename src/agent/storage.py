import os
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

import httpx
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from src.models import Receipt, Sheet


def pdf(sheet: Sheet) -> bytes:
    out = BytesIO()
    doc = SimpleDocTemplate(
        out, pagesize=A4, title="PrepLoop interview prep", allowSplitting=1
    )
    styles = getSampleStyleSheet()
    story = []

    def add(text, style="BodyText"):
        story.append(Paragraph(escape(text), styles[style]))

    add("PREPLOOP   /   INTERVIEW PRACTICE", "Heading3")
    title = (
        f"{sheet.company} — {sheet.jobTitle}"
        if sheet.company and sheet.jobTitle
        else (sheet.jobTitle or sheet.company or "Interview prep")
    )
    add(title, "Title")
    add(sheet.createdAt.date().isoformat())
    if sheet.matchScore is None:
        add("Coverage unavailable", "Heading2")
    else:
        add(f"JD skill coverage   {sheet.matchScore}%", "Heading2")
        add("Matched skills: " + (", ".join(sheet.matchedSkills) or "None"))
        add("Missing skills: " + (", ".join(sheet.missingSkills) or "None"))
    add("Talking points", "Heading2")
    for point in sheet.talkingPoints:
        add(point)
    if sheet.projectSuggestions:
        story.append(Spacer(1, 10))
        add("ATS resume project suggestions", "Heading2")
        for i, proj in enumerate(sheet.projectSuggestions, 1):
            story.append(Spacer(1, 8))
            add(f"{i}. {proj.title} ({', '.join(proj.targetSkills)})", "Heading3")
            add(proj.description)
            add("Resume ATS bullet: " + proj.atsBullet)
    add("Skill-gap & role preparation questions", "Heading2")
    for i, item in enumerate(sheet.practiceQuestions, 1):
        story.append(Spacer(1, 10))
        add(f"{i}. {item.question}", "Heading3")
        add("Hint: " + item.hint)
        add("Sample answer: " + item.sample_answer)
    if sheet.companyQuestions:
        story.append(Spacer(1, 14))
        add("Company & role questions researched online", "Heading2")
        for i, item in enumerate(sheet.companyQuestions, 1):
            story.append(Spacer(1, 10))
            add(f"{i}. {item.question}", "Heading3")
            add("Hint: " + item.hint)
            add("Sample answer: " + item.sample_answer)
    if sheet.researchSources:
        story.append(Spacer(1, 12))
        add("Public web sources", "Heading3")
        for src in sheet.researchSources:
            add(f"{src.title}: {src.url}")
    doc.build(story)
    return out.getvalue()


async def save(sheet: Sheet, ticket: str | None) -> Receipt:
    if ticket:
        # Only the trusted Express writer holds database credentials.
        url = os.environ.get("PREP_STORAGE_URL")
        if not url:
            return Receipt(status="unsaved")
        try:
            async with httpx.AsyncClient(timeout=8, trust_env=False) as client:
                res = await client.post(
                    url,
                    headers={
                        "Authorization": f"Bearer {os.environ['PREP_AGENT_TOKEN']}"
                    },
                    json={"ticket": ticket, "sheet": sheet.model_dump(mode="json")},
                )
                res.raise_for_status()
                if res.json().get("analysisId") == str(sheet.analysisId):
                    return Receipt(status="saved")
        except (httpx.HTTPError, ValueError, KeyError):
            pass
        return Receipt(status="unsaved")
    if os.environ.get("PREP_WEB") == "1":
        raise ValueError("Missing save authorization")
    folder = Path(os.environ["PREP_OUTPUT_DIR"])
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{sheet.analysisId}.pdf"
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(pdf(sheet))
    tmp.replace(path)
    return Receipt(status="saved", location=str(path))
