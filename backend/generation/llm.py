import os
from functools import lru_cache

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

from config import ENV_FILE, LLM_MODEL, LLM_TEMPERATURE

load_dotenv(ENV_FILE)


@lru_cache(maxsize=8)
def _build_llm(api_key: str) -> ChatOpenAI:
    return ChatOpenAI(model=LLM_MODEL, temperature=LLM_TEMPERATURE, api_key=api_key)


def has_server_key() -> bool:
    return bool(os.getenv("OPENAI_API_KEY"))


def get_llm(api_key: str | None = None) -> ChatOpenAI:
    """The chat model. A key sent from the chat page wins over the OPENAI_API_KEY in .env."""
    key = (api_key or "").strip() or os.getenv("OPENAI_API_KEY", "")
    if not key:
        raise RuntimeError("No OpenAI API key. Click the key icon in the chat page to enter one.")
    return _build_llm(key)
