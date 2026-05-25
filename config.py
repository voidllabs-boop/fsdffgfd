"""Runtime configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Optional

from dotenv import load_dotenv

load_dotenv()


def _parse_int_list(raw: str) -> list[int]:
    out: list[int] = []
    for chunk in raw.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        try:
            out.append(int(chunk))
        except ValueError:
            continue
    return out


def _parse_optional_int(raw: Optional[str]) -> Optional[int]:
    if not raw:
        return None
    raw = raw.strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


@dataclass(frozen=True)
class Settings:
    discord_token: str
    openrouter_api_key: str
    mongo_uri: str
    openrouter_model: str = "google/gemma-3-27b-it:free"
    dev_guild_ids: list[int] = field(default_factory=list)
    rp_category_id: Optional[int] = None
    openrouter_timeout_seconds: float = 60.0

    # Memory limits (rolling FIFO window of conversation turns)
    standard_memory_limit: int = 30
    booster_memory_limit: int = 100

    # Footer required by spec
    footer_text: str = "Made by United Servers of Sovereign Republics"


def load_settings() -> Settings:
    token = os.environ.get("DISCORD_TOKEN", "").strip()
    openrouter_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    mongo_uri = os.environ.get("MONGO_URI", "").strip()
    if not token:
        raise RuntimeError("DISCORD_TOKEN is not set. Copy .env.example to .env and fill it in.")
    if not openrouter_key:
        raise RuntimeError("OPENROUTER_API_KEY is not set. Copy .env.example to .env and fill it in.")
    if not mongo_uri:
        raise RuntimeError("MONGO_URI is not set. Copy .env.example to .env and fill it in.")

    timeout_raw = os.environ.get("OPENROUTER_TIMEOUT_SECONDS", "60").strip() or "60"
    try:
        timeout = float(timeout_raw)
    except ValueError:
        timeout = 60.0

    return Settings(
        discord_token=token,
        openrouter_api_key=openrouter_key,
        mongo_uri=mongo_uri,
        openrouter_model=os.environ.get("OPENROUTER_MODEL", "google/gemma-3-27b-it:free").strip()
        or "google/gemma-3-27b-it:free",
        dev_guild_ids=_parse_int_list(os.environ.get("DEV_GUILD_IDS", "")),
        rp_category_id=_parse_optional_int(os.environ.get("RP_CATEGORY_ID")),
        openrouter_timeout_seconds=timeout,
    )
