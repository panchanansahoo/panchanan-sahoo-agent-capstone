import os
from functools import lru_cache
from pathlib import Path

import httpx
from dotenv import load_dotenv

from src.prompts import VERSION

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
MODEL = os.getenv("OLLAMA_MODEL", "qwen3:4b")
LIMIT = 6


def ollama_reachable(base_url: str) -> bool:
    url = base_url if "://" in base_url else f"http://{base_url}"
    try:
        httpx.get(f"{url.rstrip('/')}/api/tags", timeout=1.5, trust_env=False)
        return True
    except httpx.HTTPError:
        return False


def _api_settings() -> tuple[str, str, str]:
    key = (os.getenv("OPENAI_API_KEY") or os.getenv("LLM_API_KEY") or "").strip()
    base = (
        os.getenv("OPENAI_BASE_URL")
        or os.getenv("LLM_BASE_URL")
        or "https://api.openai.com/v1"
    ).strip()
    name = (
        os.getenv("OPENAI_MODEL") or os.getenv("LLM_MODEL") or "gpt-4o-mini"
    ).strip()
    return key, base, name


def model():
    provider = (os.getenv("LLM_PROVIDER") or "auto").strip().lower()
    if provider not in {"auto", "ollama", "api"}:
        raise ValueError("LLM_PROVIDER must be one of: auto, ollama, api.")

    ollama_base = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    ollama_model = os.getenv("OLLAMA_MODEL", MODEL)
    api_key, api_base, api_model = _api_settings()

    if provider == "api" or (
        provider == "auto" and api_key and not ollama_reachable(ollama_base)
    ):
        if not api_key:
            raise ValueError(
                "Set OPENAI_API_KEY (or LLM_API_KEY) when LLM_PROVIDER=api."
            )
        from src.llm import OpenAICompatChatModel

        return OpenAICompatChatModel(
            model=api_model,
            api_key=api_key,
            base_url=api_base,
            temperature=0.0,
            max_tokens=1200,
            timeout=150.0,
        )

    from langchain_ollama import ChatOllama

    from src.models import Practice

    return ChatOllama(
        model=ollama_model,
        base_url=ollama_base,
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
