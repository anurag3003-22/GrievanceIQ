# Security Policy

GrievanceIQ is a civic-intelligence demo. It handles citizen-submitted text and
administrative workflow data, so the codebase applies defence-in-depth controls
even though the public demo is intentionally open for judging.

## Supported versions

| Version | Supported |
| :--- | :--- |
| `main` (latest) | Yes |
| Older demo snapshots | Best effort |

## Reporting a vulnerability

Please **do not** open a public issue for a security problem.

1. Use GitHub's private vulnerability reporting:
   <https://github.com/anurag3003-22/GrievanceIQ/security/advisories/new>.
2. Include the affected endpoint or file, reproduction steps, and impact.
3. Do not include real personal data, API keys, or production database dumps.
4. Expect an acknowledgement within 72 hours and a remediation plan within 7 days.

A machine-readable `security.txt` is served from
`frontend/public/.well-known/security.txt`.

## Implemented controls

### API and transport

- **Security headers** on every response: CSP, HSTS, `X-Content-Type-Options`,
  `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, Permissions-Policy,
  COOP/CORP, `X-Permitted-Cross-Domain-Policies: none`, and
  `Cache-Control: no-store` for API responses.
- **CORS allow-list** with explicit methods and headers. Credentials are off by
  default and cannot be combined with a wildcard origin.
- **Trusted Host** validation to reduce Host-header attacks
  (`TRUSTED_HOSTS`, wildcard subdomains supported).
- **Request IDs** (`X-Request-ID`) and one structured access log line per
  request for auditability. Client-supplied IDs are validated before use.
- **Tiered rate limiting**: per-client sliding windows with separate budgets for
  reads (300/min), writes (60/min), and credential/AI endpoints (10/min), each
  returning `429`, `Retry-After`, and `X-RateLimit-*` headers. This caps login
  brute-force attempts and Groq spend abuse. When `TRUST_PROXY_HEADERS=true`,
  the right-most, IP-validated `X-Forwarded-For` entry is used so a client
  cannot rotate spoofed prefixes to dodge the limiter.
- **Browser-origin (CSRF) check**: unsafe methods whose `Origin` is present and
  not in `CORS_ORIGINS` are rejected with `403`. Non-browser clients that send
  no `Origin` are unaffected.
- **Dangerous-method guard**: `TRACE`, `TRACK`, `CONNECT`, WebDAV, and similar
  methods are rejected with `405`.
- **Optional HTTPS redirect**: `FORCE_HTTPS=true` issues a `308` from plain
  HTTP to HTTPS behind a trusted proxy, using the already validated `Host`.
- **Body-size limit**: 1 MiB by default (`MAX_REQUEST_BODY_BYTES`) with `413`
  for oversized requests, including streamed/chunked bodies.
- **JSON-only writes**: `POST`/`PUT`/`PATCH`/`DELETE` with a body must use
  `application/json`, which also blocks simple cross-site form posts.
- **Security event logging**: rejected origins, blocked methods, rate limits,
  oversized bodies, non-JSON writes, failed logins, and token/key rejections
  produce a structured warning line without logging secrets or tokens.

### Authentication and authorization

Three modes are supported; the mode is chosen by configuration and fails closed
if misconfigured.

1. **Open demo (default).** No authentication, by design, so hackathon judges
   can exercise the full workflow. All hardening above still applies.
2. **API key (service-to-service).** Set `API_KEY` to 16+ random characters.
   Writes then require `X-API-Key`. Keys shorter than 16 characters are rejected
   at startup instead of silently disabling auth, and comparison uses
   `secrets.compare_digest` (constant time).
3. **JWT + role-based access control.** Set `AUTH_ENABLED=true`, a random
   `JWT_SECRET` (32+ characters), and one or more `AUTH_USERS` entries generated
   by `backend/scripts/hash_password.py`:
   - Passwords are stored as salted **PBKDF2-HMAC-SHA256** hashes with 600,000
     iterations. Plaintext passwords are never written or logged.
   - Unknown usernames still run a PBKDF2 verification against a dummy hash so
     response timing does not disclose account existence.
   - `POST /api/auth/token` accepts a JSON username/password and returns an
     HS256 token with `sub`, `role`, `iss`, `aud`, `iat`, `nbf`, `exp`, and `jti`
     claims. Tokens expire after `ACCESS_TOKEN_MINUTES` (default 60).
   - Roles are `admin`, `officer`, and `viewer`; only `admin`/`officer` may
     perform writes. `GET /api/auth/me` returns the caller's verified identity.
   - The login endpoint is rate-limited to 10 requests/minute per client and
     returns a generic `Invalid username or password` response.
   - JWT and API-key modes can coexist: a valid API key still works for trusted
     services, while interactive users use short-lived tokens.

- **Never embed `API_KEY` or `JWT_SECRET` in the frontend bundle.** `VITE_*`
  variables are public. A browser UI that must write to a protected deployment
  should sit behind an authenticating reverse proxy or SSO gateway that performs
  the token exchange server-side. Tokens are not stored in `localStorage`.
- Read-only endpoints remain public unless a reverse proxy adds authentication.
  For a real multi-tenant deployment, move accounts into an identity provider
  (OIDC/SSO) with per-department scopes and centralized audit.

### Input and output safety

- Pydantic schemas enforce length, enum, coordinate, and control-character
  validation on every write.
- Path identifiers are restricted to an alphanumeric/dash/underscore pattern,
  and list-search input is length-limited.
- SQL access uses SQLAlchemy parameters; free-text search escapes `LIKE`
  wildcards instead of interpolating SQL.
- AI output is validated against real complaint records before persistence:
  unknown complaint IDs are removed and unsupported excerpts are replaced with
  verbatim record text. Every adjustment is disclosed.
- The React frontend escapes all rendered text; there is no
  `dangerouslySetInnerHTML`, `eval`, or token storage in `localStorage`.
- A strict frontend Content-Security-Policy restricts scripts to self, frames to
  none, and network calls to the API/OSM-tile hosts, with `object-src 'none'`.

### Configuration safety

- Startup rejects unsafe combinations instead of failing open:
  - `API_KEY` shorter than 16 characters.
  - `AUTH_ENABLED=true` without a 32+ character `JWT_SECRET`.
  - `AUTH_ENABLED=true` with no accounts or malformed `AUTH_USERS`.
  - Wildcard `CORS_ORIGINS` in production.
- `TRUSTED_HOSTS` is enforced, with Render's own hostname added automatically
  from `RENDER_EXTERNAL_HOSTNAME`.
- Interactive docs (`/docs`, `/redoc`, `/openapi.json`) are disabled in
  production unless explicitly opted in.

### Data and secrets

- `.env`, SQLite databases, virtual environments, and build output are
  git-ignored. Only `.env.example` is committed.
- The backend never returns stack traces or internal exception text to clients.
- SQLite runs with foreign-key enforcement, WAL journaling, and a busy timeout.
- Seeded demo data is explicitly tagged (`is_demo`, `is_simulated`) so it is not
  confused with live citizen records.

### Supply chain and automated checks

- CI runs Ruff with Bandit (`S`) rules, `pytest` with coverage, `pip-audit`,
  frontend typecheck/build, and `npm audit`.
- CodeQL analyses Python and TypeScript on every push, pull request, and weekly.
- Dependabot proposes weekly pip/npm updates and monthly GitHub Actions updates.
- CI fails if `.env`, a database file, or Groq key material is committed.

## Deployment checklist

- [ ] Set `ENVIRONMENT=production`.
- [ ] Choose an auth mode: open demo, strong `API_KEY` (16+ chars), or
      `AUTH_ENABLED=true` with `JWT_SECRET` + `AUTH_USERS`.
- [ ] Generate JWT accounts with `python scripts/hash_password.py` and store
      them only in the deployment dashboard, never in git.
- [ ] Set `CORS_ORIGINS` to the exact frontend origin(s); never `*`.
- [ ] Set `TRUSTED_HOSTS` to your real API host(s).
- [ ] Set `TRUST_PROXY_HEADERS=true` only behind a trusted proxy.
- [ ] Set `FORCE_HTTPS=true` behind a TLS-terminating proxy.
- [ ] Keep `ENABLE_DOCS=false` on public production deployments.
- [ ] Use PostgreSQL or a persistent disk instead of ephemeral SQLite.
- [ ] Serve the API and frontend over HTTPS.
- [ ] Put the in-memory rate limiter behind Redis (or use the platform's WAF)
      when running more than one instance.
- [ ] Rotate `GROQ_API_KEY`, `API_KEY`, and `JWT_SECRET` after any suspected
      exposure; rotating the JWT secret invalidates all outstanding tokens.
- [ ] Run `pip audit` / `npm audit`, CodeQL, and the test suite in CI before
      deploying.
- [ ] Confirm `POST /api/auth/token` is rate-limited and `/api/auth/me` rejects
      missing/expired tokens if JWT mode is enabled.

## Known limitations

- The in-memory rate limiter, shared API key, and environment-backed JWT
  accounts are single-tenant demo controls, not a replacement for an identity
  provider, WAF, or centralized audit service. JWT tokens are stateless, so
  revoking one user before expiry requires rotating `JWT_SECRET` or adding a
  revocation list.
- Password reset, MFA, and self-service account creation are intentionally not
  implemented; accounts are provisioned by the operator.
- Verification events are self-reported by the named officer; the audit trail
  records what was submitted, not independently validated field evidence.
- The early-warning and priority scores are prioritisation heuristics, not
  predictions or official municipal assessments.
- Root-cause hypotheses require physical verification by municipal engineers.
