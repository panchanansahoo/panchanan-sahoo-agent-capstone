"""Rebuild the six redacted Kaggle excerpts from a locally downloaded archive."""

import csv
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDICES = [5, 11, 34, 44, 56, 65]


def seed(filename):
    with zipfile.ZipFile(filename) as archive:
        raw = archive.read("resumeJD2_pairs.csv")
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    folder = ROOT / "data" / "samples"
    folder.mkdir(parents=True, exist_ok=True)
    source = {
        "dataset": "jainishkumar/resume-job-description-matching-dataset",
        "file": "resumeJD2_pairs.csv",
        "sha256": hashlib.sha256(raw).hexdigest(),
        "zero_based_rows": INDICES,
        "samples": {},
    }
    for index in INDICES:
        resume, jd = (rows[index][key] for key in ("resume_text", "job_description"))
        skills = resume.split("SKILLS || ")[1].split(" ||")[0]
        duty = jd.split("RESPONSIBILITIES || ")[1].split(" ||")[0].strip("• ")
        requirements = (
            jd.split("REQUIRED SKILLS: ")[1].split(" || ---")[0].replace(" || ", "\n")
        )
        pair = {
            "resumeText": "Skills: " + skills,
            "jobDescription": duty + "\nRequired skills: " + requirements,
        }
        path = folder / f"kaggle-{index}.json"
        path.write_bytes(
            (json.dumps(pair, indent=2, ensure_ascii=False) + "\n").encode()
        )
        source["samples"][path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (ROOT / "data/source.json").write_text(
        json.dumps(source, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    seed(sys.argv[1])
