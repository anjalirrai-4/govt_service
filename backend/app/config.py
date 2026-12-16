"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed configuration for the MCC Service Assistant backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM settings
    llm_provider: Literal["fake", "gemini", "groq"] = Field(default="fake", alias="LLM_PROVIDER")
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-3.5-flash-lite", alias="GEMINI_MODEL")
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    groq_model: str = Field(default="qwen/qwen3.8-27b", alias="GROQ_MODEL")

    # Voice settings (STT & TTS)
    voice_provider: Literal["auto", "sarvam", "groq", "fake"] = Field(
        default="auto", alias="VOICE_PROVIDER"
    )
    sarvam_api_key: str = Field(default="", alias="SARVAM_API_KEY")
    sarvam_stt_model: str = Field(default="saaras:v4", alias="SARVAM_STT_MODEL")
    sarvam_tts_model: str = Field(default="bulbul:v3", alias="SARVAM_TTS_MODEL")
    sarvam_tts_speaker: str = Field(default="anand", alias="SARVAM_TTS_SPEAKER")
    sarvam_tts_pace: float = Field(default=0.86, alias="SARVAM_TTS_PACE")
    sarvam_tts_temperature: float = Field(default=0.30, alias="SARVAM_TTS_TEMPERATURE")
    edge_tts_voice_en: str = Field(default="en-US-AndrewNeural", alias="EDGE_TTS_VOICE_EN")
    edge_tts_voice_kn: str = Field(default="kn-IN-GaganNeural", alias="EDGE_TTS_VOICE_KN")
    groq_stt_model: str = Field(default="whisper-large-v3-turbo", alias="GROQ_STT_MODEL")

    # Embedding & vector store
    embed_provider: Literal["e5", "fake"] = Field(default="e5", alias="EMBED_PROVIDER")
    embed_model: str = Field(default="intfloat/multilingual-e5-small", alias="EMBED_MODEL")
    chroma_dir: str = Field(default="/data/chroma", alias="CHROMA_DIR")
    data_dir: str = Field(default="/data", alias="DATA_DIR")

    # Database
    database_url: str = Field(
        default="postgresql://mcc:mcc@db:5432/mcc",
        alias="DATABASE_URL",
    )

    # Engine thresholds
    conf_min: float = Field(default=0.75, alias="CONF_MIN")
    min_retrieval_score: float = Field(default=0.35, alias="MIN_RETRIEVAL_SCORE")
    max_clarify: int = Field(default=2, alias="MAX_CLARIFY")
    window: int = Field(default=6, alias="WINDOW")
    summarise_after: int = Field(default=14, alias="SUMMARISE_AFTER")
    stale_days: int = Field(default=30, alias="STALE_DAYS")

    # Scheduler & API security
    web_refresh_cron: str = Field(default="0 3 * * 0", alias="WEB_REFRESH_CRON")
    admin_key: str = Field(default="", alias="ADMIN_KEY")
    frontend_origin: str = Field(
        default="http://localhost:5173,http://localhost:3000",
        alias="FRONTEND_ORIGIN",
    )
    rate_limit_per_min: int = Field(default=30, alias="RATE_LIMIT_PER_MIN")

    @property
    def allowed_origins(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        return [o.strip() for o in self.frontend_origin.split(",") if o.strip()]

    @property
    def sources_yaml_path(self) -> Path:
        """Path to official sources.yaml."""
        return Path(self.data_dir) / "sources.yaml"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
