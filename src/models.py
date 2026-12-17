from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]
Skill = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Documents(Strict):
    resumeText: str = Field(min_length=1, max_length=60000)
    jobDescription: str = Field(min_length=1, max_length=60000)


class Gap(Strict):
    matchScore: int | None = Field(ge=0, le=100, strict=True)
    matchedSkills: list[Skill]
    missingSkills: list[Skill]

    @model_validator(mode="after")
    def check_score(self):
        skills = self.matchedSkills + self.missingSkills
        if len(skills) != len(set(skills)) or self.matchScore != coverage(
            len(self.matchedSkills), len(skills)
        ):
            raise ValueError("Inconsistent gap result")
        return self

    @property
    def mode(self):
        if self.matchScore is None:
            return "general"
        return "gaps" if self.missingSkills else "applied"


def coverage(matched: int, total: int) -> int | None:
    # Integer arithmetic rounds exact halves upward, including 1/8 -> 13%.
    return (200 * matched + total) // (2 * total) if total else None


class PracticeItem(Strict):
    question: Text
    hint: Text
    sample_answer: Text


class ProjectSuggestion(Strict):
    title: Text
    targetSkills: list[Skill] = Field(min_length=1, max_length=8)
    description: Text
    atsBullet: Text


class Practice(Strict):
    practiceQuestions: list[PracticeItem] = Field(min_length=1, max_length=10)
    projectSuggestions: list[ProjectSuggestion] = Field(
        default_factory=list, max_length=4
    )


class ResearchSource(Strict):
    title: Text
    url: str = Field(min_length=8, max_length=2048)


class Sheet(Gap, Practice):
    analysisId: UUID
    createdAt: datetime
    company: str = Field(default="", max_length=120)
    jobTitle: str = Field(default="", max_length=160)
    talkingPoints: list[Text] = Field(min_length=1, max_length=8)
    companyQuestions: list[PracticeItem] = Field(default_factory=list, max_length=6)
    researchSources: list[ResearchSource] = Field(default_factory=list, max_length=6)


class Receipt(Strict):
    status: Literal["saved", "unsaved"]
    location: str | None = None


class Request(Documents):
    analysisId: UUID
    company: str = Field(default="", max_length=120)
    jobTitle: str = Field(default="", max_length=160)
    saveTicket: str = Field(min_length=20, max_length=1024)
