from fastmcp import FastMCP

from src.agent.storage import save
from src.models import Gap, Receipt, Sheet, coverage

server = FastMCP("PrepLoop")


@server.tool
def compute_skill_overlap(resume_skills: list[str], jd_skills: list[str]) -> Gap:
    """Score distinct, canonical JD skills with equal weight."""
    required, present = set(jd_skills), set(resume_skills)
    matched = required & present
    return Gap(
        matchScore=coverage(len(matched), len(required)),
        matchedSkills=sorted(matched),
        missingSkills=sorted(required - present),
    )


@server.tool
async def save_prep_sheet(sheet: Sheet, ticket: str | None = None) -> Receipt:
    """Save a validated prep sheet to the configured destination."""
    return await save(sheet, ticket)


if __name__ == "__main__":
    server.run(transport="stdio", show_banner=False)
