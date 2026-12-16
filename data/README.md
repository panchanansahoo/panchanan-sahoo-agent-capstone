# Sample provenance

Six excerpts from [Jainish Kumar’s synthetic resume/JD pairs](https://www.kaggle.com/datasets/jainishkumar/resume-job-description-matching-dataset) (version 1, CC0) retain only the skills section, first responsibility, required skills and preferred skills. The files omit profile and contact fields. See `source.json` for the CSV checksum, row numbers and sample hashes. Rebuild with `python scripts/seed.py path/to/kaggle.zip`. The other six cases are original edge cases.

The labels in `eval/dataset.json` measure distinct JD skill coverage independently of the source match score.
