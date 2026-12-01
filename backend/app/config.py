"""Application settings loaded from environment variables / ``.env``.

Every security-sensitive default is intentionally conservative. The public
demo keeps working with no configuration, while production deployments can
opt in to API-key authentication, trusted-host enforcement, stricter CORS,
and reduced documentation exposure through environment variables.
"""

import os
from pathlib import Path
from typing import Dict, List

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.security import MIN_JWT_SECRET_LENGTH, AuthUser, parse_auth_users


class Settings(BaseSettings):
    app_name: str = "GrievanceIQ API"
    app_version: str = "1.1.0"

    # --- Runtime ---
    environment: str = "development"
    log_level: str = "INFO"
    enable_docs: bool = True
    enable_docs_in_production: bool = False

    # --- AI ---
    groq_api_key: str = ""
    # Groq retires models periodically. The primary model plus comma-separated
    # fallbacks below are probed at runtime; the first available one is used.
    groq_model: str = "openai/gpt-oss-120b"
    groq_fallback_models: str = "openai/gpt-oss-20b,qwen/qwen3.8-27b"
    groq_timeout_seconds: float = 45.0

    # --- Database ---
    database_url: str = "sqlite:///./grievanceiq.db"
    auto_seed: bool = True

    # --- HTTP security ---
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    cors_allow_credentials: bool = False
    trusted_hosts: str = "localhost,127.0.0.1,testserver,*.onrender.com,*.vercel.app"
    trust_proxy_headers: bool = False
    security_headers_enabled: bool = True

    # --- Abuse protection ---
    rate_limit_enabled: bool = True
    rate_limit_requests: int = 300
    rate_limit_window_seconds: int = 60
    rate_limit_write_requests: int = 60
    rate_limit_write_window_seconds: int = 60
    rate_limit_sensitive_requests: int = 10
    rate_limit_sensitive_window_seconds: int = 60
    max_request_body_bytes: int = 1_048_576  # 1 MiB
    origin_check_enabled: bool = True
    force_https: bool = False

    # --- Optional API-key auth for state-changing requests ---
    # Leave empty to keep the public demo open. Set in production to require
    # ``X-API-Key`` (or ``Authorization: Bearer <key>``) on writes.
    api_key: str = ""

    # --- Optional JWT auth + RBAC for state-changing requests ---
    # Off by default so the public judging demo stays open. When enabled,
    # ``JWT_SECRET`` (32+ chars) and at least one ``AUTH_USERS`` entry are
    # required; writes then need ``Authorization: Bearer <token>`` unless a
    # valid ``X-API-Key`` is supplied. Generate entries with
    # ``python scripts/hash_password.py``.
    auth_enabled: bool = False
    jwt_secret: str = ""
    auth_users: str = ""
    access_token_minutes: int = 60

    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parents[2] / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def _reject_unsafe_configuration(self) -> "Settings":
        """Fail closed instead of silently weakening a production deployment."""
        key = (self.api_key or "").strip()
        if key and not key.startswith("your_") and len(key) < 16:
            raise ValueError("API_KEY must be at least 16 characters when set")

        if self.auth_enabled:
            if len((self.jwt_secret or "").strip()) < MIN_JWT_SECRET_LENGTH:
                raise ValueError(
                    f"JWT_SECRET must be at least {MIN_JWT_SECRET_LENGTH} characters when AUTH_ENABLED=true"
                )
            if not (self.auth_users or "").strip():
                raise ValueError("AUTH_USERS must define at least one account when AUTH_ENABLED=true")
            try:
                parse_auth_users(self.auth_users)
            except ValueError as exc:
                raise ValueError(str(exc)) from exc

        if self.is_production and self.cors_allow_all_origins:
            raise ValueError("CORS_ORIGINS must not contain '*' in production")
        return self

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def trusted_host_list(self) -> List[str]:
        hosts = [host.strip() for host in self.trusted_hosts.split(",") if host.strip()]
        # Render exposes the service's public hostname at runtime; trust it even
        # if TRUSTED_HOSTS was left at its local default.
        render_host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip()
        if render_host and render_host not in hosts:
            hosts.append(render_host)
        return hosts or ["localhost", "127.0.0.1", "testserver"]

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

    @property
    def api_key_enabled(self) -> bool:
        """True only when a real (non-placeholder) API key is configured."""
        key = (self.api_key or "").strip()
        return bool(key and not key.startswith("your_") and len(key) >= 16)

    @property
    def auth_users_map(self) -> Dict[str, AuthUser]:
        """Parsed accounts for the login endpoint."""
        return parse_auth_users(self.auth_users)

    @property
    def auth_ready(self) -> bool:
        """True when JWT auth is enabled and fully configured."""
        if not self.auth_enabled:
            return False
        if len((self.jwt_secret or "").strip()) < MIN_JWT_SECRET_LENGTH:
            return False
        try:
            return bool(self.auth_users_map)
        except ValueError:
            return False

    @property
    def write_auth_enabled(self) -> bool:
        """Write requests are protected by JWT roles and/or a shared API key."""
        return self.auth_enabled or self.api_key_enabled

    @property
    def is_production(self) -> bool:
        return self.environment.strip().lower() in {"production", "prod"}

    @property
    def cors_allow_all_origins(self) -> bool:
        return "*" in self.cors_origin_list

    @property
    def docs_enabled(self) -> bool:
        """Interactive docs stay available in development; production must opt in."""
        if not self.enable_docs:
            return False
        return not self.is_production or self.enable_docs_in_production


settings = Settings()
