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


def ollama_status(base_url: str, target: str) -> tuple[bool, bool]:
    """Return (server_reachable, model_present) for the configured Ollama host."""
    url = base_url if "://" in base_url else f"http://{base_url}"
    try:
        with urllib.request.urlopen(f"{url.rstrip('/')}/api/tags", timeout=3) as res:
            names = {m.get("name", "") for m in json.load(res).get("models", [])}
        present = target in names or (":" not in target and f"{target}:latest" in names)
        return True, present
    except (OSError, ValueError):
        return False, False


run("uv", "sync", "--frozen", "--no-dev")
run("npm", "ci", "--ignore-scripts", "--no-fund", "--no-audit")
info = json.loads(
    subprocess.check_output(
        [
            "uv",
            "run",
            "--frozen",
            "--no-dev",
            "python",
            "-c",
            (
                "import json, os, src.config as c; "
                "provider = (os.getenv('LLM_PROVIDER') or 'auto').strip().lower(); "
                "key, _, api_model = c._api_settings(provider); "
                "print(json.dumps({"
                "'provider': provider, "
                "'ollama_host': os.getenv('OLLAMA_HOST') or os.getenv('OLLAMA_BASE_URL', 'http://127.0.0.1:11434'), "
                "'ollama_model': os.getenv('OLLAMA_MODEL', c.MODEL), "
                "'api_ready': bool(key), "
                "'api_model': api_model"
                "}))"
            ),
        ],
        cwd=root,
        text=True,
    )
)
os.environ.setdefault("OLLAMA_HOST", info["ollama_host"])
provider = info["provider"]
if provider in {"groq", "api"}:
    if not info["api_ready"]:
        key_name = "GROQ_API_KEY" if provider == "groq" else "OPENAI_API_KEY (or GROQ_API_KEY)"
        raise SystemExit(f"Set {key_name} when LLM_PROVIDER={provider}.")
    print(f"Using API model {info['api_model']} (LLM_PROVIDER={provider}).", flush=True)
else:
    server_up, has_model = ollama_status(info["ollama_host"], info["ollama_model"])
    if not has_model:
        exe = shutil.which("ollama")
        if server_up and exe:
            if subprocess.run(
                [exe, "show", info["ollama_model"]],
                stdout=subprocess.DEVNULL,
                check=False,
            ).returncode:
                run("ollama", "pull", info["ollama_model"])
        elif provider == "auto" and info["api_ready"]:
            print(
                f"Ollama unavailable at {info['ollama_host']}; using API fallback ({info['api_model']}).",
                flush=True,
            )
        else:
            raise SystemExit(
                f"Ollama model {info['ollama_model']!r} is not reachable at {info['ollama_host']}. "
                "Start Ollama / pull the model, or set GROQ_API_KEY / OPENAI_API_KEY in .env for API fallback."
            )
run("uv", "run", "--frozen", "--no-dev", "python", "src/app.py", *sys.argv[1:])
