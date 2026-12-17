"""Single-command bootstrap for Python 3.12, uv, Node 24 and running Ollama."""

import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

root = Path(__file__).resolve().parents[1]


def run(command, *args):
    exe = shutil.which(command)
    if not exe:
        raise SystemExit(f"Install {command} and add it to PATH.")
    subprocess.run([exe, *args], cwd=root, check=True)


def model_ready(base_url: str, target: str) -> bool:
    url = base_url if "://" in base_url else f"http://{base_url}"
    try:
        with urllib.request.urlopen(f"{url.rstrip('/')}/api/tags", timeout=3) as res:
            names = {m.get("name", "") for m in json.load(res).get("models", [])}
        return target in names or (":" not in target and f"{target}:latest" in names)
    except (OSError, ValueError):
        return False


run("uv", "sync", "--frozen", "--no-dev")
run("npm", "ci", "--ignore-scripts", "--no-fund", "--no-audit")
if not os.getenv("OLLAMA_HOST"):
    host = subprocess.check_output(
        [
            "uv",
            "run",
            "--frozen",
            "--no-dev",
            "python",
            "-c",
            "import os, src.config; print(os.getenv('OLLAMA_BASE_URL','http://127.0.0.1:11434'))",
        ],
        cwd=root,
        text=True,
    )
    os.environ["OLLAMA_HOST"] = host.strip()
model = subprocess.check_output(
    [
        "uv",
        "run",
        "--frozen",
        "--no-dev",
        "python",
        "-c",
        "from src.config import MODEL;print(MODEL)",
    ],
    cwd=root,
    text=True,
).strip()
base_url = os.environ["OLLAMA_HOST"]
if not model_ready(base_url, model):
    exe = shutil.which("ollama")
    if not exe:
        raise SystemExit(
            f"Ollama model {model!r} is not reachable at {base_url}. "
            "Start Ollama or install the ollama CLI and add it to PATH."
        )
    if subprocess.run(
        [exe, "show", model], stdout=subprocess.DEVNULL, check=False
    ).returncode:
        run("ollama", "pull", model)
run("uv", "run", "--frozen", "--no-dev", "python", "src/app.py", *sys.argv[1:])
