"""HTTP hardening middleware.

The application is a public demo, but it should still behave like a real
service. These middlewares add defence-in-depth controls that do not change
the API contract:

* request IDs + structured access/audit logging
* strict security response headers (CSP, HSTS, nosniff, frame denial, ...)
* per-client sliding-window rate limiting (separate read/write/login budgets)
* request body size limits
* JSON-only write requests (also blocks simple cross-site form posts)
* optional API-key authentication for state-changing requests
* optional JWT authentication with role-based access control
* browser-origin validation for unsafe requests (CSRF defence in depth)
* dangerous HTTP method blocking and optional HTTPS redirects
"""

from __future__ import annotations

import ipaddress
import json
import logging
import re
import secrets
import time
import uuid
from collections import defaultdict, deque
from typing import Deque, Dict, Iterable, Optional, Tuple
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.security import WRITE_ROLES, TokenExpired, TokenInvalid, decode_access_token

logger = logging.getLogger("grievanceiq.http")

REQUEST_ID_HEADER = "X-Request-ID"
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

# The API never needs to render HTML, scripts, or frames.
_API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'"
# Swagger UI / ReDoc need their CDN assets and an inline bootstrap script.
_DOCS_CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
    "img-src 'self' data: https://fastapi.tiangolo.com https://cdn.jsdelivr.net; "
    "font-src 'self' data: https://cdn.jsdelivr.net https://fonts.gstatic.com; "
    "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; "
    "form-action 'self'; object-src 'none'"
)
_DOC_PATHS = ("/docs", "/redoc", "/openapi.json")


def _is_docs_path(path: str) -> bool:
    return any(path == prefix or path.startswith(prefix + "/") for prefix in _DOC_PATHS)


async def _send_json(
    send: Send,
    status_code: int,
    payload: dict,
    headers: Optional[Iterable[Tuple[bytes, bytes]]] = None,
) -> None:
    body = json.dumps(payload).encode("utf-8")
    base_headers = [
        (b"content-type", b"application/json; charset=utf-8"),
        (b"content-length", str(len(body)).encode("ascii")),
    ]
    base_headers.extend(headers or [])
    await send({"type": "http.response.start", "status": status_code, "headers": base_headers})
    await send({"type": "http.response.body", "body": body})


def _client_ip(scope: Scope, trust_proxy_headers: bool) -> str:
    """Return a validated client IP, trusting a proxy only when configured.

    When a trusted proxy is in front of the app, the right-most ``X-Forwarded-For``
    entry is the address the proxy actually observed. Looking at the left-most
    entry would let a client prepend a fake address and rotate rate-limit keys,
    so every candidate is validated and the right-most valid IP wins.
    """
    if trust_proxy_headers:
        forwarded = Headers(scope=scope).get("x-forwarded-for")
        if forwarded:
            candidates = [part.strip() for part in forwarded.split(",") if part.strip()]
            for candidate in reversed(candidates):
                try:
                    return str(ipaddress.ip_address(candidate))
                except ValueError:
                    continue
    client = scope.get("client")
    if client:
        try:
            return str(ipaddress.ip_address(str(client[0])))
        except ValueError:
            return str(client[0])[:64]
    return "unknown"


class RequestContextMiddleware:
    """Attach a request ID, measure latency, and emit one structured log line."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        supplied_id = headers.get(REQUEST_ID_HEADER, "")
        request_id = supplied_id if _REQUEST_ID_RE.match(supplied_id) else uuid.uuid4().hex
        state = scope.setdefault("state", {})
        state["request_id"] = request_id

        started = time.perf_counter()
        status_code = 500

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                raw_headers = list(message.get("headers", []))
                raw_headers.append((b"x-request-id", request_id.encode("ascii")))
                message = {**message, "headers": raw_headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception:
            logger.exception(
                "request id=%s method=%s path=%s status=500 duration_ms=%.2f client=%s",
                request_id,
                scope.get("method"),
                scope.get("path"),
                (time.perf_counter() - started) * 1000,
                _client_ip(scope, False),
            )
            raise
        else:
            logger.info(
                "request id=%s method=%s path=%s status=%s duration_ms=%.2f client=%s",
                request_id,
                scope.get("method"),
                scope.get("path"),
                status_code,
                (time.perf_counter() - started) * 1000,
                _client_ip(scope, False),
            )


class SecurityHeadersMiddleware:
    """Apply conservative browser security headers to every response."""

    def __init__(self, app: ASGIApp, enabled: bool = True) -> None:
        self.app = app
        self.enabled = enabled

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self.enabled:
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        csp = _DOCS_CSP if _is_docs_path(path) else _API_CSP
        is_api = path.startswith("/api")

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                raw_headers = [
                    (key, value)
                    for key, value in message.get("headers", [])
                    if key.lower() not in {b"server", b"x-powered-by"}
                ]
                raw_headers.extend(
                    [
                        (b"x-content-type-options", b"nosniff"),
                        (b"x-frame-options", b"DENY"),
                        (b"referrer-policy", b"no-referrer"),
                        (
                            b"permissions-policy",
                            b"camera=(), microphone=(), geolocation=(), payment=(), usb=()",
                        ),
                        (b"cross-origin-opener-policy", b"same-origin"),
                        (b"cross-origin-resource-policy", b"cross-origin"),
                        (b"x-permitted-cross-domain-policies", b"none"),
                        (b"x-xss-protection", b"0"),
                        (b"content-security-policy", csp.encode("ascii")),
                        (b"strict-transport-security", b"max-age=63072000; includeSubDomains; preload"),
                        (b"server", b"GrievanceIQ"),
                    ]
                )
                if is_api:
                    raw_headers.append((b"cache-control", b"no-store"))
                message = {**message, "headers": raw_headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)


class RateLimitMiddleware:
    """In-memory sliding-window limiter keyed by client IP and request tier.

    Reads, writes, and credential/AI endpoints get separate budgets so a
    compromised or scripted client cannot burn Groq credits or brute-force a
    login without hitting a much smaller ceiling. Suitable for a single
    instance; move the state to Redis for multi-instance deployments
    (documented in SECURITY.md).
    """

    _WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
    _SENSITIVE_EXACT = {"/api/auth/token"}

    def __init__(
        self,
        app: ASGIApp,
        requests: int = 300,
        window_seconds: int = 60,
        enabled: bool = True,
        trust_proxy_headers: bool = False,
        write_requests: Optional[int] = None,
        write_window_seconds: Optional[int] = None,
        sensitive_requests: Optional[int] = None,
        sensitive_window_seconds: Optional[int] = None,
    ) -> None:
        self.app = app
        self.limit = max(1, int(requests))
        self.window = max(1, int(window_seconds))
        self.write_limit = max(1, int(write_requests if write_requests is not None else requests))
        self.write_window = max(
            1,
            int(write_window_seconds if write_window_seconds is not None else window_seconds),
        )
        self.sensitive_limit = max(1, int(sensitive_requests if sensitive_requests is not None else requests))
        self.sensitive_window = max(
            1,
            int(sensitive_window_seconds if sensitive_window_seconds is not None else window_seconds),
        )
        self.enabled = enabled
        self.trust_proxy_headers = trust_proxy_headers
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def _tier(self, path: str, method: str) -> Tuple[str, int, int]:
        normalized = path.rstrip("/") or "/"
        if normalized in self._SENSITIVE_EXACT or normalized.endswith("/analyze"):
            return "sensitive", self.sensitive_limit, self.sensitive_window
        if method in self._WRITE_METHODS:
            return "write", self.write_limit, self.write_window
        return "read", self.limit, self.window

    def _prune(self, now: float) -> None:
        cutoff = now - max(self.window, self.write_window, self.sensitive_window)
        for key in list(self._hits.keys()):
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if not bucket:
                self._hits.pop(key, None)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self.enabled:
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        method = scope.get("method", "GET")
        if not path.startswith("/api") or method == "OPTIONS" or path == "/api/health":
            await self.app(scope, receive, send)
            return

        now = time.monotonic()
        client = _client_ip(scope, self.trust_proxy_headers)
        if len(self._hits) > 10_000:
            self._prune(now)

        tier, limit, window = self._tier(path, method)
        key = f"{client}|{tier}"
        bucket = self._hits[key]
        cutoff = now - window
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= limit:
            retry_after = max(1, int(window - (now - bucket[0])) + 1)
            logger.warning(
                "rate limit exceeded tier=%s path=%s method=%s client=%s",
                tier,
                path,
                method,
                client,
            )
            await _send_json(
                send,
                429,
                {"detail": "Too many requests. Please retry later."},
                [
                    (b"retry-after", str(retry_after).encode("ascii")),
                    (b"x-ratelimit-limit", str(limit).encode("ascii")),
                    (b"x-ratelimit-remaining", b"0"),
                    (b"x-ratelimit-reset", str(retry_after).encode("ascii")),
                ],
            )
            return

        bucket.append(now)
        remaining = max(0, limit - len(bucket))
        reset_after = max(1, int(window - (now - bucket[0])) + 1)

        async def send_with_rate_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                raw_headers = list(message.get("headers", []))
                raw_headers.extend(
                    [
                        (b"x-ratelimit-limit", str(limit).encode("ascii")),
                        (b"x-ratelimit-remaining", str(remaining).encode("ascii")),
                        (b"x-ratelimit-reset", str(reset_after).encode("ascii")),
                    ]
                )
                message = {**message, "headers": raw_headers}
            await send(message)

        await self.app(scope, receive, send_with_rate_headers)


class BodySizeLimitMiddleware:
    """Reject oversized request bodies before they reach the application."""

    def __init__(self, app: ASGIApp, max_bytes: int = 1_048_576) -> None:
        self.app = app
        self.max_bytes = max(1, int(max_bytes))

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        declared = Headers(scope=scope).get("content-length")
        if declared is not None:
            try:
                if int(declared) > self.max_bytes:
                    await self._reject(scope, send)
                    return
            except ValueError:
                await self._reject(scope, send)
                return

        received = 0
        response_started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        async def receive_wrapper() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise _PayloadTooLarge()
            return message

        try:
            await self.app(scope, receive_wrapper, send_wrapper)
        except _PayloadTooLarge:
            if response_started:
                raise
            await self._reject(scope, send)

    async def _reject(self, scope: Scope, send: Send) -> None:
        logger.warning(
            "request body rejected (too large) path=%s method=%s client=%s",
            scope.get("path"),
            scope.get("method"),
            _client_ip(scope, False),
        )
        await _send_json(send, 413, {"detail": "Request body too large."})


class _PayloadTooLarge(Exception):
    """Internal signal used when a streamed body crosses the size limit."""


class JSONContentTypeMiddleware:
    """Require JSON for writes, which also defeats simple CSRF form posts."""

    _WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("method", "GET") not in self._WRITE_METHODS:
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        content_type = (headers.get("content-type") or "").lower()
        content_length = headers.get("content-length")

        has_declared_body = False
        if content_length is not None:
            try:
                has_declared_body = int(content_length) > 0
            except ValueError:
                has_declared_body = True

        is_json = content_type.startswith("application/json") or content_type.endswith("+json")
        if (has_declared_body or content_type) and not is_json:
            logger.warning(
                "write rejected (non-JSON content type=%r) path=%s method=%s client=%s",
                content_type.split(";")[0],
                scope.get("path"),
                scope.get("method"),
                _client_ip(scope, False),
            )
            await _send_json(
                send,
                415,
                {"detail": "Content-Type must be application/json."},
            )
            return

        await self.app(scope, receive, send)


class APIKeyMiddleware:
    """Optional constant-time API-key check for state-changing requests.

    Disabled by default so the public demo and automated tests stay open.
    Enable it by setting ``API_KEY`` to a random value (at least 16 chars).
    """

    _WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

    def __init__(self, app: ASGIApp, api_key: str = "") -> None:
        self.app = app
        self.api_key = (api_key or "").strip()

    @property
    def enabled(self) -> bool:
        return bool(self.api_key and not self.api_key.startswith("your_"))

    def _provided_key(self, scope: Scope) -> str:
        headers = Headers(scope=scope)
        direct = headers.get("x-api-key")
        if direct:
            return direct.strip()
        authorization = headers.get("authorization", "")
        if authorization.lower().startswith("bearer "):
            return authorization[7:].strip()
        return ""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if not self.enabled or scope["type"] != "http" or scope.get("method", "GET") not in self._WRITE_METHODS:
            await self.app(scope, receive, send)
            return

        provided = self._provided_key(scope)
        if provided and secrets.compare_digest(provided, self.api_key):
            scope.setdefault("state", {})["api_key_authenticated"] = True
            await self.app(scope, receive, send)
            return

        logger.warning(
            "api key rejected path=%s method=%s client=%s",
            scope.get("path"),
            scope.get("method"),
            _client_ip(scope, False),
        )
        await _send_json(
            send,
            401,
            {"detail": "A valid API key is required for this operation."},
            [(b"www-authenticate", b'ApiKey realm="GrievanceIQ"')],
        )


class JWTAuthMiddleware:
    """Optional Bearer-token authentication and role checks for writes.

    Disabled by default. When enabled, unsafe requests need a valid, unexpired
    token whose role is allowed to write. Requests carrying ``X-API-Key`` are
    delegated to :class:`APIKeyMiddleware` so service-to-service callers keep
    working without a token.
    """

    _WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
    _EXEMPT_PATHS = {"/api/auth/token"}

    def __init__(
        self,
        app: ASGIApp,
        secret: str = "",
        enabled: bool = False,
        allowed_roles: Tuple[str, ...] = WRITE_ROLES,
        api_key_enabled: bool = False,
    ) -> None:
        self.app = app
        self.secret = (secret or "").strip()
        self.enabled = bool(enabled and self.secret)
        self.allowed_roles = allowed_roles
        # Only hand a request to APIKeyMiddleware when key auth is actually
        # configured. Otherwise any X-API-Key header would bypass JWT checks.
        self.api_key_enabled = api_key_enabled

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self.enabled:
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET")
        path = scope.get("path", "")
        if method not in self._WRITE_METHODS or path in self._EXEMPT_PATHS:
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        if self.api_key_enabled and headers.get("x-api-key"):
            # APIKeyMiddleware performs the constant-time comparison.
            await self.app(scope, receive, send)
            return

        authorization = headers.get("authorization", "")
        if not authorization.lower().startswith("bearer "):
            logger.warning(
                "authentication required path=%s method=%s client=%s",
                path,
                method,
                _client_ip(scope, False),
            )
            await _send_json(
                send,
                401,
                {"detail": "Authentication required for this operation."},
                [(b"www-authenticate", b'Bearer realm="GrievanceIQ"')],
            )
            return

        token = authorization[7:].strip()
        try:
            claims = decode_access_token(token, self.secret)
        except TokenExpired:
            logger.warning(
                "access token expired path=%s method=%s client=%s",
                path,
                method,
                _client_ip(scope, False),
            )
            await _send_json(
                send,
                401,
                {"detail": "Access token has expired."},
                [(b"www-authenticate", b'Bearer realm="GrievanceIQ", error="invalid_token"')],
            )
            return
        except TokenInvalid:
            logger.warning(
                "access token rejected path=%s method=%s client=%s",
                path,
                method,
                _client_ip(scope, False),
            )
            await _send_json(
                send,
                401,
                {"detail": "Access token is invalid."},
                [(b"www-authenticate", b'Bearer realm="GrievanceIQ", error="invalid_token"')],
            )
            return

        role = str(claims.get("role", ""))
        if role not in self.allowed_roles:
            logger.warning(
                "authorization denied role=%s path=%s method=%s client=%s",
                role,
                path,
                method,
                _client_ip(scope, False),
            )
            await _send_json(
                send,
                403,
                {"detail": "This account does not have permission for this operation."},
            )
            return

        scope.setdefault("state", {})["auth_user"] = {
            "username": claims.get("sub"),
            "role": role,
        }
        await self.app(scope, receive, send)


class OriginCheckMiddleware:
    """Reject browser-originated writes from origins outside the allow-list.

    CORS stops a page from *reading* a cross-origin response, but a simple
    cross-site request can still reach the server. Checking ``Origin`` on
    unsafe methods closes that gap. Non-browser clients (curl, scripts) send no
    Origin header and are unaffected.
    """

    _UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

    def __init__(
        self,
        app: ASGIApp,
        allowed_origins: Iterable[str] = (),
        enabled: bool = True,
    ) -> None:
        self.app = app
        self.enabled = enabled
        self.allow_any = False
        allowed = set()
        for origin in allowed_origins:
            normalized = (origin or "").strip().rstrip("/").lower()
            if not normalized:
                continue
            if normalized == "*":
                self.allow_any = True
            else:
                allowed.add(normalized)
        self.allowed_origins = allowed

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self.enabled or scope.get("method", "GET") not in self._UNSAFE_METHODS:
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        origin = headers.get("origin")
        if origin:
            normalized = origin.strip().rstrip("/").lower()
            # Same-origin browser requests are always legitimate: the Origin
            # host matches the already validated Host header.
            origin_host = urlsplit(normalized).netloc
            request_host = (headers.get("host") or "").strip().lower()
            same_origin = bool(origin_host and request_host and origin_host == request_host)
            if normalized == "null" or (
                not same_origin and not self.allow_any and normalized not in self.allowed_origins
            ):
                logger.warning(
                    "origin rejected origin=%r path=%s method=%s client=%s",
                    normalized[:120],
                    scope.get("path"),
                    scope.get("method"),
                    _client_ip(scope, False),
                )
                await _send_json(
                    send,
                    403,
                    {"detail": "This request origin is not allowed."},
                )
                return

        await self.app(scope, receive, send)


class MethodGuardMiddleware:
    """Reject HTTP methods the API never supports (TRACE, TRACK, ...)."""

    _BLOCKED = {
        "TRACE",
        "TRACK",
        "CONNECT",
        "PROPFIND",
        "PROPPATCH",
        "MKCOL",
        "COPY",
        "MOVE",
        "LOCK",
        "UNLOCK",
    }
    _ALLOW = "GET, HEAD, POST, PUT, PATCH, DELETE, OPTIONS"

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope.get("method", "GET") in self._BLOCKED:
            logger.warning(
                "blocked method=%s path=%s client=%s",
                scope.get("method"),
                scope.get("path"),
                _client_ip(scope, False),
            )
            await _send_json(
                send,
                405,
                {"detail": "This HTTP method is not supported."},
                [(b"allow", self._ALLOW.encode("ascii"))],
            )
            return
        await self.app(scope, receive, send)


class HTTPSRedirectMiddleware:
    """Optionally redirect plain-HTTP requests to HTTPS.

    Only enable this behind a trusted proxy that sets ``X-Forwarded-Proto``
    (Render does). The redirect is built from an already validated ``Host``
    header, so it cannot be abused as an open redirect.
    """

    def __init__(
        self,
        app: ASGIApp,
        enabled: bool = False,
        trust_proxy_headers: bool = False,
    ) -> None:
        self.app = app
        self.enabled = enabled
        self.trust_proxy_headers = trust_proxy_headers

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if not self.enabled or scope["type"] != "http" or scope.get("method") == "OPTIONS":
            await self.app(scope, receive, send)
            return

        scheme = scope.get("scheme", "http")
        if self.trust_proxy_headers:
            proto = Headers(scope=scope).get("x-forwarded-proto", "").split(",")[0].strip().lower()
            # With no proxy header (e.g. an internal health check) assume TLS
            # termination in front of us and do not redirect.
            scheme = proto or "https"

        if scheme != "http":
            await self.app(scope, receive, send)
            return

        host = Headers(scope=scope).get("host", "")
        if not host:
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "/")
        query = scope.get("query_string", b"").decode("latin-1")
        location = f"https://{host}{path}" + (f"?{query}" if query else "")
        await send(
            {
                "type": "http.response.start",
                "status": 308,
                "headers": [
                    (b"location", location.encode("latin-1")),
                    (b"content-length", b"0"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": b""})
