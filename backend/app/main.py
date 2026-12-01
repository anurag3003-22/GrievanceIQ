"""FastAPI application entry point.

Middleware order (outermost first): CORS, request context/logging, security
headers, method guard, trusted hosts, HTTPS redirect, tiered rate limiting,
body-size limit, JSON content-type check, browser-origin check, optional JWT
auth, optional API-key auth.
"""

import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.auth import router as auth_router
from app.api.routes import router
from app.config import settings
from app.database.db import SessionLocal, init_db
from app.middleware import (
    APIKeyMiddleware,
    BodySizeLimitMiddleware,
    HTTPSRedirectMiddleware,
    JSONContentTypeMiddleware,
    JWTAuthMiddleware,
    MethodGuardMiddleware,
    OriginCheckMiddleware,
    RateLimitMiddleware,
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
)
from seed import seed_database

logger = logging.getLogger("grievanceiq")


def _configure_logging() -> None:
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        stream=sys.stdout,
        force=True,
    )
    # Do not let third-party libraries log the full request body or keys.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("groq").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if settings.auto_seed:
        db = SessionLocal()
        try:
            seed_database(db, reset=False)
        finally:
            db.close()
    auth_mode = "jwt-rbac" if settings.auth_enabled else ("api-key" if settings.api_key_enabled else "open-demo")
    logger.info(
        "GrievanceIQ API %s started (environment=%s, ai=%s, write_auth=%s, https_redirect=%s)",
        settings.app_version,
        settings.environment,
        "enabled" if settings.ai_enabled else "fallback",
        auth_mode,
        "on" if settings.force_https else "off",
    )
    yield


_configure_logging()

if settings.auth_enabled and not settings.auth_ready:
    raise RuntimeError("AUTH_ENABLED requires JWT_SECRET (32+ chars) and a valid AUTH_USERS entry")

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=("AI-Powered Civic Grievance Root-Cause Intelligence & Repeat-Complaint Prevention Platform"),
    lifespan=lifespan,
    docs_url="/docs" if settings.docs_enabled else None,
    redoc_url="/redoc" if settings.docs_enabled else None,
    openapi_url="/openapi.json" if settings.docs_enabled else None,
)

# --- Middleware (added inner-to-outer; last added is executed first) ---
# Write auth: a valid JWT is required unless an API key is supplied (the key
# middleware below performs the constant-time comparison).
app.add_middleware(APIKeyMiddleware, api_key=settings.api_key)
app.add_middleware(
    JWTAuthMiddleware,
    secret=settings.jwt_secret,
    enabled=settings.auth_enabled,
    api_key_enabled=settings.api_key_enabled,
)
app.add_middleware(
    OriginCheckMiddleware,
    allowed_origins=settings.cors_origin_list,
    enabled=settings.origin_check_enabled,
)
app.add_middleware(JSONContentTypeMiddleware)
app.add_middleware(
    BodySizeLimitMiddleware,
    max_bytes=settings.max_request_body_bytes,
)
app.add_middleware(
    RateLimitMiddleware,
    requests=settings.rate_limit_requests,
    window_seconds=settings.rate_limit_window_seconds,
    write_requests=settings.rate_limit_write_requests,
    write_window_seconds=settings.rate_limit_write_window_seconds,
    sensitive_requests=settings.rate_limit_sensitive_requests,
    sensitive_window_seconds=settings.rate_limit_sensitive_window_seconds,
    enabled=settings.rate_limit_enabled,
    trust_proxy_headers=settings.trust_proxy_headers,
)
app.add_middleware(
    HTTPSRedirectMiddleware,
    enabled=settings.force_https,
    trust_proxy_headers=settings.trust_proxy_headers,
)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=settings.trusted_host_list,
)
app.add_middleware(MethodGuardMiddleware)
app.add_middleware(
    SecurityHeadersMiddleware,
    enabled=settings.security_headers_enabled,
)
app.add_middleware(RequestContextMiddleware)

# CORS is outermost so browser preflight requests and error responses still
# carry the correct CORS headers.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=(settings.cors_allow_credentials and not settings.cors_allow_all_origins),
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-API-Key", "X-Request-ID"],
    expose_headers=[
        "X-Request-ID",
        "X-RateLimit-Limit",
        "X-RateLimit-Remaining",
        "X-RateLimit-Reset",
    ],
    max_age=600,
)

app.include_router(router)
app.include_router(auth_router)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Return a generic error body; never leak stack traces or internals."""
    request_id = getattr(request.state, "request_id", None)
    logger.error(
        "Unhandled exception on %s %s (request_id=%s): %s",
        request.method,
        request.url.path,
        request_id,
        type(exc).__name__,
    )
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error. Please contact the administrator with the request ID.",
            "request_id": request_id,
        },
    )


@app.get("/")
def root():
    """Small, safe service-discovery endpoint (no internals exposed)."""
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs" if settings.docs_enabled else None,
        "health": "/api/health",
    }
