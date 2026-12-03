from __future__ import annotations

from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    paper_search_url: str = "http://localhost:8003"

    kb_root: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parent.parent / "knowledge-base"
    )
    research_db_path: Optional[Path] = None

    grobid_url: str = "http://localhost:8070"

    github_token: Optional[str] = None


config = Config()
