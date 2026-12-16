import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

from src.prompts import VERSION

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
MODEL = os.getenv("OLLAMA_MODEL", "qwen3:4b")
LIMIT = 6


def model():
    from langchain_ollama import ChatOllama

    from src.models import Practice

    return ChatOllama(
        model=MODEL,
        base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        num_ctx=8192,
        temperature=0,
        reasoning=False,
        num_predict=1200,
        client_kwargs={"timeout": 150},
        format=Practice.model_json_schema(),
    )


@lru_cache
def telemetry(private=False):
    if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
        return None
    from langfuse import Langfuse

    host = os.getenv("LANGFUSE_BASE_URL") or os.getenv("LANGFUSE_HOST")
    if not host:
        raise ValueError(
            "Set LANGFUSE_BASE_URL or LANGFUSE_HOST for your project region."
        )
    # Web and sample entry points run in separate processes.
    return Langfuse(
        base_url=host,
        mask=(lambda **kwargs: "[private]") if private else None,
    )


def run_config(session, channel, client=None, prompt=None):
    metadata = {
        "langfuse_session_id": session,
        "langfuse_tags": ["agent", channel],
        "prompt_version": VERSION,
    }
    callbacks = []
    if client:
        from langfuse.langchain import CallbackHandler

        callbacks.append(CallbackHandler())
    if prompt:
        metadata["langfuse_prompt"] = prompt
    return {
        "recursion_limit": LIMIT,
        "callbacks": callbacks,
        "tags": ["agent", channel],
        "metadata": metadata,
        "run_name": "resume-gap",
    }
