"""Unit tests for security-relevant configuration defaults."""

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.security import hash_password


def test_public_demo_defaults_stay_open_and_safe():
    settings = Settings(
        environment="development",
        api_key="",
        cors_origins="http://localhost:5173",
        trusted_hosts="",
    )

    assert settings.docs_enabled is True
    assert settings.api_key_enabled is False
    assert settings.auth_enabled is False
    assert settings.write_auth_enabled is False
    assert settings.is_production is False
    assert settings.cors_origin_list == ["http://localhost:5173"]
    # An empty allow-list must never fall back to a wildcard.
    assert settings.trusted_host_list == ["localhost", "127.0.0.1", "testserver"]
    assert "*" not in settings.cors_origin_list


def test_production_hides_docs_unless_explicitly_enabled():
    locked_down = Settings(
        environment="production",
        enable_docs=True,
        enable_docs_in_production=False,
    )
    assert locked_down.is_production is True
    assert locked_down.docs_enabled is False

    opted_in = Settings(
        environment="production",
        enable_docs=True,
        enable_docs_in_production=True,
    )
    assert opted_in.docs_enabled is True

    disabled = Settings(environment="development", enable_docs=False)
    assert disabled.docs_enabled is False


def test_production_rejects_wildcard_cors_origin():
    with pytest.raises(ValidationError):
        Settings(environment="production", cors_origins="*")


def test_api_key_must_be_real_and_long_enough():
    assert Settings(api_key="").api_key_enabled is False
    assert Settings(api_key="your_api_key_here").api_key_enabled is False
    assert Settings(api_key="s" * 16).api_key_enabled is True
    assert Settings(api_key="s" * 16).write_auth_enabled is True

    with pytest.raises(ValidationError):
        Settings(api_key="short-key")


def test_jwt_auth_requires_secret_and_accounts():
    password_hash = hash_password("correct horse battery staple")
    users = f"Admin:admin:{password_hash}"

    with pytest.raises(ValidationError):
        Settings(auth_enabled=True, jwt_secret="too-short", auth_users=users)

    with pytest.raises(ValidationError):
        Settings(auth_enabled=True, jwt_secret="s" * 32, auth_users="")

    with pytest.raises(ValidationError):
        Settings(auth_enabled=True, jwt_secret="s" * 32, auth_users="broken-entry")

    with pytest.raises(ValidationError):
        Settings(
            auth_enabled=True,
            jwt_secret="s" * 32,
            auth_users=f"admin:superuser:{password_hash}",
        )

    configured = Settings(auth_enabled=True, jwt_secret="s" * 32, auth_users=users)
    assert configured.auth_ready is True
    assert configured.write_auth_enabled is True
    accounts = configured.auth_users_map
    assert accounts["admin"].role == "admin"


def test_render_hostname_is_trusted_at_runtime(monkeypatch):
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "grievanceiq-api.onrender.com")
    settings = Settings(trusted_hosts="localhost,127.0.0.1,testserver")

    hosts = settings.trusted_host_list
    assert "grievanceiq-api.onrender.com" in hosts
    assert hosts.count("grievanceiq-api.onrender.com") == 1


def test_groq_model_candidates_are_deduplicated_in_order():
    settings = Settings(
        groq_model="primary/model",
        groq_fallback_models=" fallback/one , primary/model ,fallback/two, ",
    )

    assert settings.groq_model_candidates == [
        "primary/model",
        "fallback/one",
        "fallback/two",
    ]
