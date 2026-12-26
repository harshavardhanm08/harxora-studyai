"""Environment-driven configuration. Secrets come from the environment only."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class Settings:
    app_env: str = field(default_factory=lambda: os.environ.get("APP_ENV", "development"))
    database_path: str = field(
        default_factory=lambda: os.environ.get("DATABASE_PATH", "data/studyai.db")
    )
    # LLM / embeddings provider (Google Gemini free tier by default).
    gemini_api_key: str = field(default_factory=lambda: os.environ.get("GEMINI_API_KEY", ""))
    gemini_model: str = field(
        default_factory=lambda: os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    )
    gemini_embed_model: str = field(
        default_factory=lambda: os.environ.get("GEMINI_EMBED_MODEL", "gemini-embedding-001")
    )
    # Signs anonymous session tokens. Required (and strong) in production.
    token_secret: str = field(default_factory=lambda: os.environ.get("TOKEN_SECRET", ""))
    # Upload / ingestion limits.
    max_upload_mb: int = field(default_factory=lambda: _int("MAX_UPLOAD_MB", 20))
    max_pages: int = field(default_factory=lambda: _int("MAX_PAGES", 500))
    max_documents_per_session: int = field(
        default_factory=lambda: _int("MAX_DOCUMENTS_PER_SESSION", 25)
    )
    chunk_size: int = field(default_factory=lambda: _int("CHUNK_SIZE", 900))
    chunk_overlap: int = field(default_factory=lambda: _int("CHUNK_OVERLAP", 150))
    top_k: int = field(default_factory=lambda: _int("TOP_K", 6))
    # Rate limits (requests per minute, per IP).
    upload_rate_per_min: int = field(default_factory=lambda: _int("UPLOAD_RATE_PER_MIN", 10))
    chat_rate_per_min: int = field(default_factory=lambda: _int("CHAT_RATE_PER_MIN", 30))
    allowed_origins: str = field(default_factory=lambda: os.environ.get("ALLOWED_ORIGINS", ""))

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def demo_mode(self) -> bool:
        """No API key -> extractive demo answers over the bundled sample notes."""
        return not self.gemini_api_key.strip()

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    def validate(self) -> None:
        if self.is_production:
            secret = self.token_secret.strip()
            weak = {"", "change-me", "secret", "dev-secret", "test"}
            if secret in weak or len(secret) < 32:
                raise RuntimeError(
                    "TOKEN_SECRET must be set to a random value of at least 32 "
                    "characters in production (generate one with: openssl rand -hex 32)."
                )
        if self.chunk_overlap >= self.chunk_size:
            raise RuntimeError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE.")


def load_settings() -> Settings:
    settings = Settings()
    settings.validate()
    return settings
