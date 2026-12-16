"""Single-command bootstrap for Python 3.12, uv, Node 24 and running Ollama."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]


def run(command, *args):
    exe = shutil.which(command)
    if not exe:
        raise SystemExit(f"Install {command} and add it to PATH.")
    subprocess.run([exe, *args], cwd=root, check=True)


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
            "import src.config,os; print(os.getenv('OLLAMA_BASE_URL','http://127.0.0.1:11434'))",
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
if subprocess.run(
    ["ollama", "show", model], stdout=subprocess.DEVNULL, check=False
).returncode:
    run("ollama", "pull", model)
run("uv", "run", "--frozen", "--no-dev", "python", "src/app.py", *sys.argv[1:])
