from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "GrievanceIQ API"
    app_version: str = "1.0.0"
    groq_api_key: str = ""
    # Groq retires models periodically. The primary model plus comma-separated
    # fallbacks below are probed at runtime; the first available one is used.
    groq_model: str = "openai/gpt-oss-120b"
    groq_fallback_models: str = "openai/gpt-oss-20b,qwen/qwen3.8-27b"
    groq_timeout_seconds: float = 45.0
    database_url: str = "sqlite:///./grievanceiq.db"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parents[2] / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def groq_model_candidates(self) -> List[str]:
        candidates = [self.groq_model]
        candidates.extend(self.groq_fallback_models.split(","))
        seen = set()
        ordered: List[str] = []
        for model in candidates:
            model = (model or "").strip()
            if model and model not in seen:
                seen.add(model)
                ordered.append(model)
        return ordered

    @property
    def ai_enabled(self) -> bool:
        return bool(self.groq_api_key and self.groq_api_key.strip() and not self.groq_api_key.startswith("your_"))


settings = Settings()
