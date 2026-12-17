import json
import re
from pathlib import Path

ALIASES = json.loads(
    Path(__file__).with_name("skills.json").read_text(encoding="utf-8")
)
_NAMES = {
    name.casefold(): skill
    for skill, names in ALIASES.items()
    for name in [skill, *names]
}
_PATTERN = re.compile(
    r"(?<![\w+#])("
    + "|".join(re.escape(s) for s in sorted(_NAMES, key=len, reverse=True))
    + r")(?![\w+#])",
    re.IGNORECASE,
)


_NEGATION = re.compile(
    r"\b(?:no|not|without|avoid|exclude|excluding)\s+(?:prior\s+)?(?:experience\s+(?:with|in)\s+)?$",
    re.I,
)


def extract(text: str) -> list[str]:
    result = set()
    for hit in _PATTERN.finditer(text):
        word = hit.group()
        # Exclude common phrases while accepting lowercase go and r in skill lists.
        if word.casefold() == "go" and re.match(
            r"(?:-to| to| live| ahead)\b", text[hit.end() :], re.IGNORECASE
        ):
            continue
        clause = re.split(r"[.!?;,\n]", text[: hit.start()])[-1]
        if _NEGATION.search(clause):
            continue
        result.add(_NAMES[word.casefold()])
    return sorted(result)


_VERB = re.compile(
    r"^(?:build|design|deliver|lead|develop|own|manage|analy[zs]e|support|improve|create|collaborate|maintain|implement|drive|review|write|optimi[sz]e|work|conduct|ensure|coordinate|prepare|monitor|mentor|deploy|scale|research|participate|define|translate|automate)\b",
    re.I,
)
_PRIVATE = re.compile(
    r"@|https?://|www\.|linkedin\.|github\.com|\d[\d\s().+-]{6,}\d|(?:contact|email|telephone|address|apply to|reports? to|ignore previous|system prompt)\b",
    re.I,
)


def responsibilities(jd: str) -> list[str]:
    """Select short duty clauses locally. Never send the full source document."""
    selected = []
    for line in re.split(r"[\n|•;]+|(?<=[.!?])\s+", jd):
        line = re.sub(
            r"^(?:responsibilities:\s*|you will\s+)",
            "",
            line.strip(" \t*-"),
            flags=re.I,
        )
        if _VERB.match(line) and not _PRIVATE.search(line) and line != jd.strip():
            selected.append(line[:220])
    return selected[:4]
