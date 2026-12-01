"""Authentication, authorization, and request-integrity regression tests."""

import time

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.auth import router as auth_router
from app.config import settings
from app.middleware import (
    HTTPSRedirectMiddleware,
    JWTAuthMiddleware,
    MethodGuardMiddleware,
    OriginCheckMiddleware,
    RateLimitMiddleware,
)
from app.security import (
    TOKEN_AUDIENCE,
    TOKEN_ISSUER,
    TokenExpired,
    TokenInvalid,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)

SECRET = "s" * 32


def _standalone_app(middleware, **kwargs) -> FastAPI:
    app = FastAPI()
    app.add_middleware(middleware, **kwargs)

    @app.get("/api/items")
    def list_items():
        return {"items": []}

    @app.post("/api/items")
    def create_item():
        return {"created": True}

    @app.post("/api/clusters/CLU-001/analyze")
    def analyze():
        return {"analysed": True}

    return app


def test_password_hashing_round_trip_and_malformed_hashes():
    encoded = hash_password("correct horse battery staple")

    assert encoded.startswith("pbkdf2_sha256$600000$")
    assert verify_password("correct horse battery staple", encoded) is True
    assert verify_password("wrong password", encoded) is False
    assert verify_password("anything", "plaintext-or-garbage") is False
    assert verify_password("anything", "pbkdf2_sha256$10$abc$def") is False


def test_access_token_round_trip_rejects_tampering_and_expiry():
    token, expires_in = create_access_token("alice", "admin", SECRET, minutes=5)
    claims = decode_access_token(token, SECRET)

    assert expires_in == 300
    assert claims["sub"] == "alice"
    assert claims["role"] == "admin"
    assert claims["iss"] == TOKEN_ISSUER
    assert claims["aud"] == TOKEN_AUDIENCE

    with pytest.raises(TokenInvalid):
        decode_access_token(token + "tampered", SECRET)
    with pytest.raises(TokenInvalid):
        decode_access_token(token, "x" * 32)

    now = int(time.time())
    expired = jwt.encode(
        {
            "sub": "alice",
            "role": "admin",
            "iss": TOKEN_ISSUER,
            "aud": TOKEN_AUDIENCE,
            "iat": now - 120,
            "nbf": now - 120,
            "exp": now - 60,
        },
        SECRET,
        algorithm="HS256",
    )
    with pytest.raises(TokenExpired):
        decode_access_token(expired, SECRET)


def test_jwt_middleware_enforces_token_presence_role_and_validity():
    app = _standalone_app(JWTAuthMiddleware, secret=SECRET, enabled=True)

    viewer_token, _ = create_access_token("viewer", "viewer", SECRET, minutes=5)
    officer_token, _ = create_access_token("officer", "officer", SECRET, minutes=5)

    with TestClient(app) as client:
        assert client.get("/api/items").status_code == 200

        missing = client.post("/api/items")
        assert missing.status_code == 401
        assert "Bearer" in missing.headers["www-authenticate"]

        invalid = client.post("/api/items", headers={"Authorization": "Bearer not-a-real-token"})
        assert invalid.status_code == 401

        viewer = client.post("/api/items", headers={"Authorization": f"Bearer {viewer_token}"})
        assert viewer.status_code == 403

        officer = client.post("/api/items", headers={"Authorization": f"Bearer {officer_token}"})
        assert officer.status_code == 200


def test_jwt_middleware_defers_api_key_requests_to_the_key_layer():
    app = _standalone_app(
        JWTAuthMiddleware,
        secret=SECRET,
        enabled=True,
        api_key_enabled=True,
    )

    with TestClient(app) as client:
        deferred = client.post("/api/items", headers={"X-API-Key": "service-secret"})
        assert deferred.status_code == 200


def test_api_key_header_cannot_bypass_jwt_when_key_auth_is_disabled():
    app = _standalone_app(JWTAuthMiddleware, secret=SECRET, enabled=True)

    with TestClient(app) as client:
        bypass = client.post("/api/items", headers={"X-API-Key": "anything"})
        assert bypass.status_code == 401


def test_login_issues_a_role_scoped_token_and_me_returns_identity(monkeypatch):
    password = "correct horse battery staple"
    accounts = f"Officer.One:officer:{hash_password(password)}"
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "jwt_secret", SECRET)
    monkeypatch.setattr(settings, "auth_users", accounts)
    monkeypatch.setattr(settings, "access_token_minutes", 5)

    app = FastAPI()
    app.include_router(auth_router)

    with TestClient(app) as client:
        issued = client.post(
            "/api/auth/token",
            json={"username": "officer.one", "password": password},
        )
        assert issued.status_code == 200
        body = issued.json()
        assert body["token_type"] == "bearer"
        assert body["role"] == "officer"
        assert body["subject"] == "officer.one"
        assert body["expires_in"] == 300

        claims = decode_access_token(body["access_token"], SECRET)
        assert claims["role"] == "officer"

        me = client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {body['access_token']}"},
        )
        assert me.status_code == 200
        assert me.json()["username"] == "officer.one"
        assert me.json()["role"] == "officer"

        wrong = client.post(
            "/api/auth/token",
            json={"username": "officer.one", "password": "wrong-password"},
        )
        assert wrong.status_code == 401
        assert "Bearer" in wrong.headers["www-authenticate"]

        unknown = client.post(
            "/api/auth/token",
            json={"username": "does-not-exist", "password": password},
        )
        assert unknown.status_code == 401

        assert client.get("/api/auth/me").status_code == 401


def test_login_is_unavailable_when_auth_is_disabled():
    app = FastAPI()
    app.include_router(auth_router)

    with TestClient(app) as client:
        response = client.post(
            "/api/auth/token",
            json={"username": "admin", "password": "irrelevant"},
        )
        assert response.status_code == 503


def test_origin_check_blocks_cross_site_writes_but_allows_api_clients():
    app = _standalone_app(
        OriginCheckMiddleware,
        allowed_origins=["https://app.example"],
        enabled=True,
    )

    with TestClient(app) as client:
        assert client.post("/api/items").status_code == 200
        assert client.post("/api/items", headers={"Origin": "https://app.example"}).status_code == 200
        assert client.post("/api/items", headers={"Origin": "https://evil.example"}).status_code == 403
        assert client.post("/api/items", headers={"Origin": "null"}).status_code == 403
        # Safe methods are unaffected even from another origin.
        assert client.get("/api/items", headers={"Origin": "https://evil.example"}).status_code == 200


def test_method_guard_blocks_trace():
    app = _standalone_app(MethodGuardMiddleware)

    with TestClient(app) as client:
        response = client.request("TRACE", "/api/items")
        assert response.status_code == 405
        assert "GET" in response.headers["allow"]


def test_https_redirect_only_for_forwarded_http():
    app = _standalone_app(
        HTTPSRedirectMiddleware,
        enabled=True,
        trust_proxy_headers=True,
    )

    with TestClient(app) as client:
        redirected = client.get(
            "/api/items?page=2",
            headers={"X-Forwarded-Proto": "http"},
            follow_redirects=False,
        )
        assert redirected.status_code == 308
        assert redirected.headers["location"] == "https://testserver/api/items?page=2"

        assert client.get("/api/items", headers={"X-Forwarded-Proto": "https"}).status_code == 200
        # No proxy header means an internal call behind TLS termination.
        assert client.get("/api/items").status_code == 200


def test_write_and_sensitive_rate_limits_are_stricter_than_reads():
    app = _standalone_app(
        RateLimitMiddleware,
        requests=100,
        window_seconds=60,
        write_requests=2,
        write_window_seconds=60,
        sensitive_requests=1,
        sensitive_window_seconds=60,
    )

    with TestClient(app) as client:
        first = client.post("/api/items")
        second = client.post("/api/items")
        third = client.post("/api/items")

        assert first.status_code == second.status_code == 200
        assert first.headers["x-ratelimit-limit"] == "2"
        assert third.status_code == 429
        assert int(third.headers["retry-after"]) >= 1

        # Read traffic keeps its own, larger budget.
        assert client.get("/api/items").status_code == 200

        assert client.post("/api/clusters/CLU-001/analyze").status_code == 200
        limited = client.post("/api/clusters/CLU-001/analyze")
        assert limited.status_code == 429
        assert limited.headers["x-ratelimit-limit"] == "1"
