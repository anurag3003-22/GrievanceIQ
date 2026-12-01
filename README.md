# GrievanceIQ — AI-Powered Root-Cause Intelligence & Repeat-Complaint Prevention

GrievanceIQ is a civic-intelligence platform built for **PromptWars** to help municipal administrators move beyond isolated ticket closure. It ingests citizen grievances, detects semantic + geographic similarity, groups recurring failures into issue clusters, generates evidence-grounded root-cause hypotheses via **Groq AI** (with a transparent deterministic fallback), calculates weighted priority scores, plans preventive interventions, and tracks post-intervention recurrence.

---

## 1. Project Structure

```text
GrievanceIQ/
├── .env.example
├── start-grievanceiq.bat          # One-click Windows launcher
├── README.md
├── backend/
│   ├── app/
│   │   ├── ai/
│   │   │   └── groq_service.py    # Groq LLM structured JSON analysis + honest fallback
│   │   ├── api/
│   │   │   └── routes.py          # FastAPI REST endpoints
│   │   ├── database/
│   │   │   └── db.py              # SQLAlchemy SQLite engine & session
│   │   ├── models/
│   │   │   └── models.py          # Complaint, IssueCluster, RootCauseAnalysis, Intervention, InterventionEvent, MonitoringRecord
│   │   ├── schemas/
│   │   │   └── schemas.py         # Pydantic v2 request/response & AI validation schemas
│   │   ├── services/
│   │   │   ├── early_warning.py      # Deterministic repeat-failure risk index + explanations
│   │   │   ├── priority_scoring.py   # Transparent 0-100 multi-factor priority score
│   │   │   └── similarity_engine.py  # Semantic (all-MiniLM-L6-v2 / TF-IDF) + Haversine geo + category matcher
│   │   ├── config.py
│   │   └── main.py
│   ├── tests/
│   │   └── test_api.py
│   ├── render.yaml
│   ├── requirements.txt
│   └── seed.py                    # ~200 realistic synthetic Indian civic grievances & 12 clusters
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

## 6. Testing Instructions

```bash
cd backend
.venv\Scripts\python.exe -m pytest -v
```
This runs 17 tests against an isolated temporary SQLite database, so the bundled demo database is never mutated. Coverage includes health checks, seeded counts, dashboard aggregations, complaint filters/search, complaint creation + similarity clustering, duplicate flagging, standalone anti-overmerge guardrails, root-cause analysis with evidence validation, invalid/duplicate/fabricated evidence filtering, verbatim excerpt grounding, all-invalid evidence fallback, intervention creation/status lifecycle, audit-history and field-verification endpoints, early-warning scoring/ordering/grounding/determinism, per-intervention monitoring scoping, automatic promotion of a genuinely new recurring pattern, and priority-score determinism.

---

## 7. Deployment Instructions (Render + Vercel)

### Backend on Render
1. Push the repository to GitHub.
2. Create a new **Web Service** on [Render](https://render.com) pointing to `GrievanceIQ/backend` (or use `backend/render.yaml`).
3. Build command: `pip install -r requirements.txt`
4. Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
5. Set environment variables: `GROQ_API_KEY`, `GROQ_MODEL=openai/gpt-oss-120b`, `GROQ_FALLBACK_MODELS=openai/gpt-oss-20b,qwen/qwen3.8-27b`, `CORS_ORIGINS=https://your-app.vercel.app`.

### Frontend on Vercel
1. Import the repository in [Vercel](https://vercel.com) with Root Directory set to `GrievanceIQ/frontend`.
2. Framework Preset: **Vite** (`frontend/vercel.json` is pre-configured for SPA routing).
3. Add Environment Variable: `VITE_API_BASE_URL=https://your-render-backend.onrender.com`.
4. Deploy.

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
- **Action Verification Is Self-Reported**: Verification events record the named officer and outcome supplied through the API. There is no authentication, so treat this as an audit trail for the demo, not an authoritative sign-off.
- **Heuristic Cluster Promotion**: Auto-created clusters are decision support, not official categorization. They require administrator review and can be reassigned via the complaint update API.
- **No Authentication**: The demo API is intentionally open for judging. Add authentication and role-based authorization before any production deployment.
- **Groq Model Catalogue Changes**: Groq periodically retires model IDs. Set `GROQ_MODEL` / `GROQ_FALLBACK_MODELS` to models available to your account; the UI will honestly report fallback mode if none are reachable.
