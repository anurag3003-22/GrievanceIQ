"""Security regression tests: headers, request limits, auth, and validation.

These tests are intentionally independent of the demo data so they document the
security contract of the API rather than the content of the seed database.
"""

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.main import app
from app.middleware import (
    APIKeyMiddleware,
    BodySizeLimitMiddleware,
    JSONContentTypeMiddleware,
    RateLimitMiddleware,
    _client_ip,
)

VALID_COMPLAINT = {
    "title": "Security test pothole",
    "description": "A deep pothole has reopened on the same stretch of road again.",
    "category": "Roads",
    "ward": "Indiranagar Ward 80",
    "latitude": 12.9785,
    "longitude": 77.6409,
    "severity": "High",
}


def test_security_headers_and_request_id_are_present():
    with TestClient(app) as client:
        response = client.get("/api/health", headers={"X-Request-ID": "test-request-123"})
        assert response.status_code == 200

        headers = {key.lower(): value for key, value in response.headers.items()}
        assert headers["x-content-type-options"] == "nosniff"
        assert headers["x-frame-options"] == "DENY"
        assert headers["referrer-policy"] == "no-referrer"
        assert "camera=()" in headers["permissions-policy"]
        assert "frame-ancestors 'none'" in headers["content-security-policy"]
        assert headers["x-permitted-cross-domain-policies"] == "none"
        assert "max-age=63072000" in headers["strict-transport-security"]
        assert headers["cache-control"] == "no-store"
        assert headers["x-request-id"] == "test-request-123"
        assert "uvicorn" not in headers.get("server", "").lower()


def test_invalid_request_id_is_replaced_instead_of_reflected():
    with TestClient(app) as client:
        response = client.get("/api/health", headers={"X-Request-ID": "../../etc/passwd<script>"})
        request_id = response.headers["x-request-id"]
        assert request_id != "../../etc/passwd<script>"
        assert all(ch.isalnum() or ch in "-_." for ch in request_id)


def test_trusted_host_and_cors_are_enforced():
    with TestClient(app) as client:
        blocked = client.get("/api/health", headers={"Host": "evil.example"})
        assert blocked.status_code == 400

        allowed = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
        assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"

        unknown = client.get("/api/health", headers={"Origin": "https://evil.example"})
        assert "access-control-allow-origin" not in unknown.headers


def test_validation_rejects_control_characters_and_oversized_text():
    with TestClient(app) as client:
        control = dict(VALID_COMPLAINT, description="bad\x00text in the description")
        assert client.post("/api/complaints", json=control).status_code == 422

        oversized = dict(VALID_COMPLAINT, title="x" * 256)
        assert client.post("/api/complaints", json=oversized).status_code == 422

        bad_status = client.patch("/api/complaints/GRV-0001/status", json={"status": "Definitely fixed"})
        assert bad_status.status_code == 422

        long_search = client.get("/api/complaints", params={"search": "x" * 201})
        assert long_search.status_code == 422

        bad_path = client.get("/api/complaints/bad$id")
        assert bad_path.status_code == 422


def test_search_wildcards_are_escaped_not_treated_as_match_all():
    with TestClient(app) as client:
        total = len(client.get("/api/complaints").json())
        percent = client.get("/api/complaints", params={"search": "%"})
        underscore = client.get("/api/complaints", params={"search": "_"})

        assert percent.status_code == underscore.status_code == 200
        # If LIKE metacharacters leaked through unescaped, both would match
        # every row. They must behave as literal characters instead.
        assert len(percent.json()) < total
        assert len(underscore.json()) < total


def test_writes_require_json_and_respect_body_limit():
    with TestClient(app) as client:
        wrong_type = client.post(
            "/api/complaints",
            content="title=pothole",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert wrong_type.status_code == 415

        too_large = client.post(
            "/api/complaints",
            content=b"{" + b"x" * (1_048_576 + 10) + b"}",
            headers={"Content-Type": "application/json"},
        )
        assert too_large.status_code == 413


def _standalone_app(**middleware_kwargs):
    test_app = FastAPI()
    test_app.add_middleware(RateLimitMiddleware, **middleware_kwargs)

    @test_app.get("/api/ping")
    def ping():
        return {"ok": True}

    return test_app


def test_rate_limiter_returns_429_with_retry_after():
    test_app = _standalone_app(requests=2, window_seconds=60)
    with TestClient(test_app) as client:
        first = client.get("/api/ping")
        second = client.get("/api/ping")
        third = client.get("/api/ping")

        assert first.status_code == second.status_code == 200
        assert first.headers["x-ratelimit-limit"] == "2"
        assert third.status_code == 429
        assert int(third.headers["retry-after"]) >= 1
        assert "Too many requests" in third.json()["detail"]


def test_forwarded_for_uses_rightmost_valid_ip_and_ignores_spoofing():
    spoofed = {
        "type": "http",
        "headers": [(b"x-forwarded-for", b"1.2.3.4, 203.0.113.9")],
        "client": ("10.0.0.1", 1234),
    }
    # The proxy-appended address wins; the client-supplied prefix is ignored.
    assert _client_ip(spoofed, trust_proxy_headers=True) == "203.0.113.9"
    assert _client_ip(spoofed, trust_proxy_headers=False) == "10.0.0.1"

    invalid = {
        "type": "http",
        "headers": [(b"x-forwarded-for", b"not-an-ip")],
        "client": ("10.0.0.1", 1234),
    }
    assert _client_ip(invalid, trust_proxy_headers=True) == "10.0.0.1"

    # Rotating the spoofed left-most entry must not create a fresh bucket.
    test_app = _standalone_app(
        requests=1,
        window_seconds=60,
        trust_proxy_headers=True,
    )
    with TestClient(test_app) as client:
        first = client.get("/api/ping", headers={"X-Forwarded-For": "1.1.1.1, 203.0.113.9"})
        second = client.get("/api/ping", headers={"X-Forwarded-For": "2.2.2.2, 203.0.113.9"})
        assert first.status_code == 200
        assert second.status_code == 429


def test_api_key_is_required_only_for_writes():
    secret = "s" * 32
    test_app = FastAPI()
    test_app.add_middleware(APIKeyMiddleware, api_key=secret)

    @test_app.get("/api/public")
    def public():
        return {"ok": True}

    @test_app.post("/api/private")
    def private():
        return {"ok": True}

    with TestClient(test_app) as client:
        assert client.get("/api/public").status_code == 200

        missing = client.post("/api/private")
        assert missing.status_code == 401
        assert "ApiKey" in missing.headers["www-authenticate"]

        wrong = client.post("/api/private", headers={"X-API-Key": "wrong"})
        assert wrong.status_code == 401

        direct = client.post("/api/private", headers={"X-API-Key": secret})
        assert direct.status_code == 200

        bearer = client.post("/api/private", headers={"Authorization": f"Bearer {secret}"})
        assert bearer.status_code == 200


def test_body_size_middleware_rejects_large_payloads_standalone():
    test_app = FastAPI()
    test_app.add_middleware(BodySizeLimitMiddleware, max_bytes=50)

    @test_app.post("/api/echo")
    async def echo(request: Request):
        return {"length": len(await request.body())}

    with TestClient(test_app) as client:
        small = client.post("/api/echo", content=b"x" * 20, headers={"Content-Type": "application/json"})
        assert small.status_code == 200

        large = client.post("/api/echo", content=b"x" * 100, headers={"Content-Type": "application/json"})
        assert large.status_code == 413


def test_json_content_type_middleware_rejects_form_writes():
    test_app = FastAPI()
    test_app.add_middleware(JSONContentTypeMiddleware)

    @test_app.post("/api/items")
    def create_item():
        return {"ok": True}

    with TestClient(test_app) as client:
        form = client.post(
            "/api/items",
            content="a=1",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert form.status_code == 415

        as_json = client.post("/api/items", json={"a": 1})
        assert as_json.status_code == 200
