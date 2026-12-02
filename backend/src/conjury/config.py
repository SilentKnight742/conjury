"""Runtime settings, read from environment variables."""

import os
from dataclasses import dataclass

from dotenv import find_dotenv, load_dotenv


@dataclass(frozen=True)
class Settings:
    db_path: str
    llm_provider: str  # "gemini" or "fake"
    gemini_api_key: str | None
    gemini_model: str


def load_settings() -> Settings:
    # Read .env from the working directory if present; real env vars win.
    load_dotenv(find_dotenv(usecwd=True), override=False)
    return Settings(
        db_path=os.environ.get("CONJURY_DB", "conjury.db"),
        llm_provider=os.environ.get("CONJURY_LLM", "gemini"),
        gemini_api_key=os.environ.get("GEMINI_API_KEY"),
        # Model names change often; override with CONJURY_GEMINI_MODEL.
        gemini_model=os.environ.get("CONJURY_GEMINI_MODEL", "gemini-3.5-flash-lite"),
    )
