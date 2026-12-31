from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent
SHARED_DIR = REPO_DIR / "shared"


@dataclass(frozen=True)
class Settings:
    tickets_file: Path
    region: str = "us-east-1"
    bedrock_model_id: str = "amazon.nova-lite-v1:0"
    bedrock_api_key: str = ""
    cors_origins: tuple[str, ...] = ()


def _env(name: str, default: str = "") -> str:
    """An empty value in .env means "not set", so a copied .env.example keeps the defaults."""
    return os.getenv(name, "").strip() or default


def load_settings() -> Settings:
    return Settings(
        tickets_file=Path(_env("TICKETS_FILE", str(BACKEND_DIR / "data" / "tickets.json"))),
        region=_env("AWS_REGION", Settings.region),
        bedrock_model_id=_env("BEDROCK_MODEL_ID", Settings.bedrock_model_id),
        # AWS_BEARER_TOKEN_BEDROCK is the name AWS uses. AWS_BEDROCK_KEY is this project's older name for it.
        bedrock_api_key=_env("AWS_BEARER_TOKEN_BEDROCK") or _env("AWS_BEDROCK_KEY"),
        cors_origins=tuple(o.strip() for o in _env("CORS_ORIGINS").split(",") if o.strip()),
    )
