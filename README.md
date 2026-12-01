# GrievanceIQ — AI-Powered Root-Cause Intelligence & Repeat-Complaint Prevention

GrievanceIQ is a civic-intelligence platform built for **PromptWars** to help municipal administrators move beyond isolated ticket closure. It ingests citizen grievances, detects semantic + geographic similarity, groups recurring failures into issue clusters, generates evidence-grounded root-cause hypotheses via **Groq AI** (with a transparent deterministic fallback), calculates weighted priority scores, plans preventive interventions, and tracks post-intervention recurrence.

---

## 1. Project Structure

```text
GrievanceIQ/
├── .env.example
├── .github/
│   ├── workflows/ci.yml            # Lint, tests, build, dependency audit, secret guard
│   └── dependabot.yml              # Weekly dependency updates
├── SECURITY.md                     # Threat model, controls, deployment checklist
├── render.yaml                     # Render Blueprint (rootDir: backend)
├── start-grievanceiq.bat           # One-click Windows launcher
├── README.md
├── backend/
│   ├── app/
│   │   ├── ai/
│   │   │   └── groq_service.py     # Groq LLM structured JSON analysis + honest fallback
│   │   ├── api/
│   │   │   └── routes.py           # FastAPI REST endpoints
│   │   ├── database/
│   │   │   └── db.py               # SQLAlchemy engine, sessions, SQLite safety pragmas
│   │   ├── models/
│   │   │   └── models.py           # Complaint, IssueCluster, RootCauseAnalysis, Intervention, InterventionEvent, MonitoringRecord
│   │   ├── schemas/
│   │   │   └── schemas.py          # Pydantic v2 validation, enums, text hardening
│   │   ├── services/
│   │   │   ├── early_warning.py      # Deterministic repeat-failure risk index + explanations
│   │   │   ├── priority_scoring.py   # Transparent 0-100 multi-factor priority score
│   │   │   └── similarity_engine.py  # Semantic (all-MiniLM-L6-v2 / TF-IDF) + Haversine geo + category matcher
│   │   ├── api/
│   │   │   ├── auth.py             # Optional JWT login + /api/auth/me
│   │   │   └── routes.py           # Validated, documented REST endpoints
│   │   ├── config.py               # Typed settings + fail-closed security defaults
│   │   ├── middleware.py           # Headers, request IDs, tiered rate limits, body limit, JWT/API key, origin + method guards
│   │   ├── security.py             # PBKDF2 password hashing + signed JWT helpers
│   │   └── main.py                 # Middleware wiring, docs gating, startup checks
│   ├── tests/
│   │   ├── test_api.py
│   │   ├── test_auth.py            # Tokens, RBAC, login, origin/method/HTTPS guards
│   │   ├── test_config.py          # Fail-closed configuration defaults
│   │   └── test_security.py        # Headers, CORS, host validation, limits, validation
│   ├── scripts/
│   │   └── hash_password.py        # Generate AUTH_USERS entries safely
│   ├── pyproject.toml              # Ruff, pytest, coverage, mypy configuration
│   ├── requirements.txt
│   ├── requirements-dev.txt        # Ruff, mypy, pip-audit, pytest-cov
│   └── seed.py                     # ~200 realistic synthetic Indian civic grievances & 12 clusters
└── frontend/
    ├── src/
    │   ├── components/            # Badges, Toast notifications
    │   ├── layouts/               # Dark navy sidebar + light SaaS dashboard shell
    │   ├── pages/                 # All 8 application pages
    │   ├── services/api.ts        # Typed REST client
    │   ├── types/index.ts         # TypeScript interfaces
    │   ├── App.tsx
    │   ├── index.css
    │   └── main.tsx
    ├── index.html
    ├── package.json
    ├── tailwind.config.js
    ├── tsconfig.json
    ├── vercel.json
    └── vite.config.ts
```

---

## 2. Installation Instructions

### Prerequisites
- **Python 3.10+**
- **Node.js 18+** and **npm**
- Optional: **Groq API Key** from [console.groq.com](https://console.groq.com/keys) (the app runs fully in Demo/Fallback mode without it)

### Environment Setup
```bash
cp .env.example .env
```
Edit `.env` and optionally add your `GROQ_API_KEY`. Never commit `.env` or expose `GROQ_API_KEY` in frontend code.

The demo works with no configuration and stays open for judging. The
`.env.example` also documents the production hardening switches: `API_KEY`
(shared service key), `AUTH_ENABLED` + `JWT_SECRET` + `AUTH_USERS` (JWT login
with admin/officer/viewer roles), `TRUSTED_HOSTS`, `CORS_ORIGINS`, `FORCE_HTTPS`,
`RATE_LIMIT_*`, `MAX_REQUEST_BODY_BYTES`, and `ENABLE_DOCS`. See
[SECURITY.md](SECURITY.md) for the full threat model and deployment checklist.

### Backend Setup
```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
python seed.py
uvicorn app.main:app --reload --port 8000
```

### Frontend Setup
```bash
cd frontend
npm install
npm run dev
```

---

## 3. One-Click Windows Launch

Double-click **`start-grievanceiq.bat`** in the `GrievanceIQ/` folder, or run it from PowerShell/CMD:
```cmd
start-grievanceiq.bat
```
It automatically creates `.env`, installs Python & Node dependencies if missing, seeds the SQLite database, launches FastAPI (`http://localhost:8000`) and Vite (`http://localhost:5173`), and opens the browser.

---

## 4. Seed Data Instructions

The backend automatically seeds the SQLite database on first startup if empty. To manually seed or reset:
```bash
cd backend
.venv\Scripts\python.exe seed.py          # Seeds only if empty
.venv\Scripts\python.exe seed.py --reset  # Clears database and re-seeds ~200 complaints & 12 clusters
```
All seeded records are tagged `is_demo = True` and monitoring baselines are tagged `is_simulated = True` so demonstration data is clearly distinguished from real user-submitted records.

---

## 5. API Documentation

Interactive Swagger/OpenAPI docs are available at `http://localhost:8000/docs` when the backend is running.

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Service, DB, Groq AI status, and similarity engine info |
| `GET` | `/api/dashboard/stats` | Aggregated KPIs, time-series, category, priority & intervention charts, plus the top early warnings and preventive actions needing attention |
| `GET` | `/api/early-warnings` | Repeat-failure risk ranking with transparent score breakdown, evidence IDs, and recommended next step |
| `GET` | `/api/complaints` | List complaints with `search`, `category`, `status`, `severity`, `cluster_id` filters |
| `POST` | `/api/complaints` | Submit complaint, run AI extraction + similarity matching + auto-cluster check (three strongly similar standalone reports can create a new cluster) |
| `GET` | `/api/complaints/{id}` | Get single complaint details |
| `PUT` | `/api/complaints/{id}` | Edit complaint fields or reassign cluster |
| `PATCH` | `/api/complaints/{id}/status` | Quick status update (recomputes cluster priority score) |
| `GET` | `/api/clusters` | List recurring issue clusters sorted by priority score |
| `GET` | `/api/clusters/{id}` | Full cluster detail, complaints, latest analysis, interventions & weekly pattern |
| `POST` | `/api/clusters/{id}/analyze` | Trigger Groq AI (or labeled fallback) root-cause analysis |
| `GET` | `/api/clusters/{id}/analysis` | Retrieve latest root-cause analysis for a cluster |
| `POST` | `/api/clusters/{id}/interventions` | Create preventive intervention & record actual baseline |
| `GET` | `/api/interventions` | List interventions with optional `status` and `cluster_id` filters |
| `PUT` | `/api/interventions/{id}` | Update intervention details or execution status (writes an audit event) |
| `GET` | `/api/interventions/{id}/history` | Append-only action history: assignment, status changes, verification notes |
| `POST` | `/api/interventions/{id}/verify` | Record a field-verification outcome (Effective / Partially / Not effective / Inconclusive) |
| `GET` | `/api/monitoring` | Pre/post intervention recurrence trends (clearly separating simulated vs measured) |

---

## 5.1 Security & Hardening

Security was deliberately treated as a first-class feature rather than a demo
afterthought. The full policy and deployment checklist live in
[SECURITY.md](SECURITY.md); the controls in code are:

- **Strict security headers** on every response: CSP, HSTS, `nosniff`,
  `X-Frame-Options: DENY`, `Referrer-Policy`, Permissions-Policy, COOP/CORP,
  `Cache-Control: no-store` for API data, and a non-revealing `Server` header.
- **Request IDs + structured access logs** for every request; client-supplied
  IDs are validated and unsafe values are replaced.
- **Tiered rate limiting** per client (sliding window) with separate budgets for
  reads (300/min), writes (60/min), and credential/AI endpoints (10/min), each
  returning `429`, `Retry-After`, and `X-RateLimit-*` headers.
- **1 MiB request-body limit** (`MAX_REQUEST_BODY_BYTES`) with `413` for
  oversized or streamed payloads.
- **JSON-only write requests**, which also blocks simple cross-site form posts.
- **Browser-origin (CSRF) check** on unsafe methods: an `Origin` outside
  `CORS_ORIGINS` is rejected with `403`; non-browser clients are unaffected.
- **Dangerous-method guard** (`TRACE`, `TRACK`, `CONNECT`, WebDAV) and optional
  HTTPS redirect (`FORCE_HTTPS`) behind a trusted proxy.
- **Optional JWT + RBAC auth** for writes: `POST /api/auth/token` issues
  short-lived HS256 tokens; `admin`/`officer` may write, `viewer` is read-only.
  Passwords are stored as salted PBKDF2-SHA256 hashes (600k iterations), and
  unknown usernames still run a dummy verification to prevent timing leaks.
- **Optional API-key auth** for service-to-service writes via `X-API-Key`,
  compared in constant time. Both modes are off by default so the judging demo
  stays open.
- **Trusted Host** validation and an explicit CORS allow-list (credentials off
  by default, wildcard + credentials rejected in production).
- **Fail-closed startup checks**: short API keys, missing JWT secrets/accounts,
  and wildcard production CORS stop the server instead of silently weakening it.
- **Input hardening**: Pydantic length/enum/coordinate/control-character
  validation, path-ID allow-listing, escaped SQL `LIKE` search, and fully
  parameterized SQLAlchemy queries.
- **Evidence grounding** before persistence: invented complaint IDs are removed
  and non-verbatim excerpts are replaced from the real record, with every change
  disclosed in `analysis_limitations`.
- **Frontend CSP and security headers** in `vercel.json` / `public/_headers`,
  no `dangerouslySetInnerHTML`, `eval`, or token storage.
- **CI security gates**: Ruff Bandit rules, `pip-audit`, `npm audit`, CodeQL,
  and checks that `.env`, databases, Groq key material, or real password hashes
  are never committed.

---

## 6. Testing Instructions

```bash
cd backend
.venv\Scripts\python.exe -m pytest -v
```
This runs **46 tests** against an isolated temporary SQLite database, so the bundled demo database is never mutated. Coverage includes health checks, seeded counts, dashboard aggregations, complaint filters/search, complaint creation + similarity clustering, duplicate flagging, standalone anti-overmerge guardrails, root-cause analysis with evidence validation, invalid/duplicate/fabricated evidence filtering, verbatim excerpt grounding, all-invalid evidence fallback, intervention creation/status lifecycle, audit-history and field-verification endpoints, early-warning scoring/ordering/grounding/determinism, per-intervention monitoring scoping, automatic promotion of a genuinely new recurring pattern, priority-score determinism, security configuration defaults (production docs, API-key length, JWT/RBAC requirements, CORS/host allow-lists, automatic Render hostname trust, Groq model dedupe), the security contract (headers, request IDs, CORS, trusted hosts, API-key auth, tiered rate limits, spoof-resistant forwarded-IP handling, body limits, JSON-only writes, SQL `LIKE` escaping, input validation), and the authentication layer (password hashing, token signing/tampering/expiry, login, `/api/auth/me`, RBAC, origin checks, method guard, and HTTPS redirect).

Code quality and security tooling:

```bash
cd backend
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m ruff check app tests seed.py
.venv\Scripts\python.exe -m ruff format --check app tests seed.py
.venv\Scripts\python.exe -m pytest --cov=app --cov-report=term-missing
.venv\Scripts\python.exe -m pip-audit -r requirements.txt
```

The same checks run in GitHub Actions (`.github/workflows/ci.yml`) on every
push and pull request, alongside a frontend typecheck/build and a guard that
fails if `.env`, a database, or Groq key material is ever committed.

---

## 7. Deployment Instructions (Render + Vercel)

The repo ships with everything needed for a one-click Render Blueprint and a
zero-config Vercel SPA build. Deploy the backend first, then point the frontend
at it, then lock CORS to the final frontend origin.

### Backend on Render (Blueprint)
1. Push the repository to GitHub.
2. In [Render](https://render.com), choose **New → Blueprint** and select this
   repository. The root [`render.yaml`](render.yaml) sets `rootDir: backend`,
   the build/start commands, the `/api/health` health check, and non-secret
   environment variables automatically.
3. In the Render dashboard, set:
   - `GROQ_API_KEY` — optional; leave empty for deterministic fallback mode.
   - `CORS_ORIGINS` — the exact frontend origin, e.g.
     `https://grievanceiq.vercel.app` (comma-separated, no trailing slash).
   - `API_KEY` — optional; set a 16+ character random value to require
     `X-API-Key` on writes. Leave unset for the open judging demo.
   - **Or** full JWT auth: set `AUTH_ENABLED=true`, a random `JWT_SECRET`
     (32+ chars), and `AUTH_USERS` generated with
     `python scripts/hash_password.py --username admin --role admin --password`
     (join multiple entries with `;`). `FORCE_HTTPS=true` is already set in
     `render.yaml` for Render's TLS-terminating proxy.
4. Deploy and confirm `https://<service>.onrender.com/api/health` returns
   `200` with `"database_connected": true`.

> **Free-plan storage:** Render's free plan uses ephemeral disk. The demo is
> re-seeded on every deploy, so complaints/actions added by judges disappear on
> redeploy. On a paid plan, attach a disk and set
> `DATABASE_URL=sqlite:////var/data/grievanceiq.db` (see the commented block in
> `render.yaml`), or switch to PostgreSQL.

### Frontend on Vercel
1. Import the repository in [Vercel](https://vercel.com).
2. **Root Directory**: `frontend`. Framework preset: **Vite** (auto-detected;
   `frontend/vercel.json` also declares it and handles SPA routing).
3. Environment variable (Production and Preview):
   `VITE_API_BASE_URL=https://<your-service>.onrender.com`
4. Deploy.
5. Copy the final production URL back into the Render service's
   `CORS_ORIGINS` and redeploy the backend if the origin changed.

### Post-deploy checklist
- [ ] `GET /api/health` on Render returns `200` and `database_connected: true`.
- [ ] The Vercel page loads with no console CSP errors.
- [ ] Submitting a complaint from the deployed UI succeeds (check the Network
      tab for a `201` from the Render origin).
- [ ] CSP `connect-src` in `frontend/vercel.json` and
      `frontend/public/_headers` includes your API host. The default allows
      `https://*.onrender.com`; update it if you host the API elsewhere.
- [ ] `/docs` is disabled on the public API (production default).
- [ ] Optional: set `API_KEY` (or enable JWT) and verify an unauthenticated
      write returns `401`; with JWT, verify `POST /api/auth/token` then
      `GET /api/auth/me` succeed and a `viewer` token gets `403` on writes.
- [ ] Confirm a write with `Origin: https://evil.example` returns `403`.
- [ ] Rotate `GROQ_API_KEY`, `API_KEY`, and `JWT_SECRET` after the demo if shared.

---

## 8. Five-Minute Hackathon Demo Workflow

1. **Executive Dashboard (0:45)**: Show real-time SQLite KPIs (200 grievances, 12 active clusters, recurrence rate), the **Early Warning Alerts** panel, actions to track (overdue first), and 5 interactive charts. Point out the header badge showing either live Groq AI or honest Fallback Mode.
2. **Early Warning Center (1:00)**: Open **Early Warning Center**. Pick the top alert (e.g. `CLU-003`) and walk through its risk ring, “Why this cluster is flagged” breakdown (repeat volume, severity, persistence, reopenings, acceleration, **recurrence after intervention**), the cited evidence IDs, and the recommended next step. Point out the sidebar alert badge.
3. **Complaints Explorer + Live AI Matching (1:15)**: Click **Submit New Complaint**, enter a pothole complaint in *Indiranagar Ward 80* near `12.9785, 77.6409`, and submit. Show immediate AI structured extraction, automatic similarity match linking it to `CLU-001`, and the duplicate-review warning if the text is nearly identical to an existing report.
   - *Optional power move (30s)*: submit three similar standalone reports in a ward/category with no existing cluster (for example a railway-gate signal failure in Yelahanka). The third submission auto-creates a new non-demo cluster and links all three reports — demonstrating that the platform detects emerging patterns rather than only replaying seed data.
4. **Root-Cause Intelligence (1:30)**: Open `CLU-001`. Walk through the transparent 4-factor priority score, **Probable Root-Cause Hypotheses** (explicitly marked as requiring field verification), **Evidence Checked Against Cluster Records** (citation IDs validated against real `GRV-` records, with verified/unverified labels), and click **Save as Intervention** on an AI-recommended preventive action.
5. **Hotspot Map (0:45)**: Switch to **Hotspot Map**, filter by *Critical* or *Roads*, click the Indiranagar hotspot circle, and inspect the spatial cluster panel.
6. **Action Tracking & Verification (1:00)**: In **Preventive Action Planner**, change an action’s stage, then open **Action history** to show the append-only audit trail. Click **Verify outcome**, record *Partially effective* with a field note, and show the verification event added to the history.
7. **Monitoring & Print Report (0:45)**: Open **Recurrence Monitoring** to show before/after trends (highlighting Simulated Demo Data vs Actual Measured Data), then open **Reports** and click **Print / Export PDF**.

---

## 9. Implemented Features

- **8 Complete Pages**: Executive Dashboard, Early Warning Center, Complaints Explorer, Root-Cause Intelligence, Hotspot Map (React Leaflet + OpenStreetMap), Preventive Action Planner, Recurrence Monitoring, and Print-ready Reports.
- **Repeat-Failure Early Warning Engine**: A deterministic 0–100 risk index per cluster built from repeat volume (24), severity profile (18), persistence (14), reopen rate (16), unresolved backlog (10), recent acceleration (6), the existing four-factor priority score (6), and post-intervention relapse (6). Every alert explains its own score, cites up to five real complaint IDs, names an accountable department, and recommends a next step. Clusters with fewer than two complaints are suppressed as insufficient recurrence. It is a prioritisation heuristic, not a prediction or an official grading.
- **Evidence-Validated Root-Cause Analysis**: AI and fallback analyses may only cite complaint IDs that belong to the cluster. Citations are checked before persistence; invalid IDs are dropped and disclosed, and excerpts that are not a verbatim slice of the cited complaint are replaced with text taken directly from that record (never invented). The API returns per-evidence `verified` and `excerpt_verified` flags plus a verified/total count. Hypotheses remain labelled as needing field verification.
- **Preventive Action Management**: Create, assign, reassign, and progress actions; each change writes an append-only `InterventionEvent` audit record. A dedicated verification endpoint records who checked the outcome on site and whether it was Effective, Partially effective, Not effective, or Inconclusive.
- **Actionable Dashboard**: The executive dashboard surfaces the top early warnings and the preventive actions needing attention (overdue first), with direct drill-down into clusters and the planner.
- **AI Engine**: Groq LLM structured JSON extraction & cluster root-cause analysis validated with Pydantic, plus a clearly labeled deterministic fallback when `GROQ_API_KEY` is absent or the model is unreachable. Model IDs are probed at runtime with a configurable fallback chain (`GROQ_MODEL` + `GROQ_FALLBACK_MODELS`) so retired Groq models do not silently break live analysis.
- **Truthful AI Status**: The header badge verifies key + model availability instead of merely checking that a key string exists. If live analysis is unavailable, the UI says `Fallback Mode` rather than claiming `Groq Live`.
- **Hybrid Similarity Engine**: Combines semantic similarity (`sentence-transformers/all-MiniLM-L6-v2` if installed, or pure NumPy TF-IDF n-gram cosine similarity), Haversine geographic proximity, and category compatibility with anti-overmerging guardrails.
- **Emerging-Pattern Clustering**: When three or more strongly similar standalone reports appear in the same ward/category, the platform auto-creates a new reviewable cluster instead of leaving a new recurring failure invisible. Guardrails require unclustered complaints, high semantic similarity, and proximity.
- **Duplicate Review, Not Silent Rejection**: Near-identical submissions are still recorded and linked, with a duplicate warning returned to the UI for administrator review.
- **Transparent Priority Scoring**: Deterministic 0–100 score across Recurrence Frequency (35%), Severity Profile (30%), Persistence Duration (20%), and Public Impact (15%).
- **Lifecycle Consistency**: Intervention status changes automatically advance/revert the parent cluster (`Intervention Planned` → `Monitoring`), and monitoring before/after series are scoped per intervention rather than aggregated across every intervention in the cluster.

---

## 10. Limitations

- **SQLite Persistence on Ephemeral Hosts**: On free-tier Render deployments without a persistent disk, SQLite resets on container redeploy. Use PostgreSQL or a Render Persistent Disk for production.
- **Embeddings Fallback**: In lightweight environments without `sentence-transformers` / PyTorch installed, similarity matching uses TF-IDF n-gram cosine similarity + geographic distance.
- **Simulated Monitoring Baselines**: Pre-seeded pre/post-intervention time series are synthetic demonstration data (`is_simulated=True`) and do not represent causal proof of intervention effectiveness. New interventions record actual measured baselines only; post-intervention data must accumulate over time.
- **Physical Verification Required**: AI-generated root causes are analytical hypotheses and must be verified on-site by municipal engineers. Evidence validation confirms that a cited complaint ID exists in the cluster and that the excerpt is verbatim record text; it cannot confirm that the AI interpretation or the hypothesis itself is correct.
- **Risk Index Is a Heuristic**: The early-warning score weights observable complaint signals, including the existing priority score. It prioritises inspection; it does not predict future complaints or prove causation, and it is not an official municipal assessment.
- **Action Verification Is Self-Reported**: Verification events record the named officer and outcome supplied through the API. In the default open demo there is no authentication, so treat this as an audit trail for the demo, not an authoritative sign-off. Enabling JWT auth at least attributes writes to an authenticated account, but the outcome itself is still operator-reported.
- **Heuristic Cluster Promotion**: Auto-created clusters are decision support, not official categorization. They require administrator review and can be reassigned via the complaint update API.
- **Optional, Demo-Grade Authentication**: The public demo is intentionally open for judging. Production deployments can set `API_KEY` (a shared service secret) or enable the built-in JWT + RBAC mode with environment-provisioned accounts. The JWT mode covers admin/officer/viewer roles and short-lived tokens, but it is not a full identity system: there is no MFA, password reset, self-service registration, token revocation list, or per-department scope. Use an OIDC/SSO provider with centralized audit before handling real citizen data at scale. The in-memory rate limiter should also move to Redis or a platform WAF when running more than one instance.
- **Groq Model Catalogue Changes**: Groq periodically retires model IDs. Set `GROQ_MODEL` / `GROQ_FALLBACK_MODELS` to models available to your account; the UI will honestly report fallback mode if none are reachable.
