# AegisLog AI — Autonomous Log Triage & Root Cause Analysis Engine

An event-driven log ingestion and automated incident triage pipeline built for modern microservice architectures. Powered by **FastAPI**, **Groq LLM**, **SQLAlchemy (SQLite / PostgreSQL)**, and **Redis caching**, it intercepts system telemetry, deduplicates recurring crashes via SHA-256 signatures, diagnoses stack traces asynchronously, and streams remediation steps to a live SRE dashboard.

---

## Features

- **Fast Ingestion Gateway (`POST /api/v1/logs`):** Asynchronous FastAPI endpoint validating incoming telemetry against Pydantic schemas, with optional `X-API-Key` enforcement.
- **Automated Root Cause Analysis (RCA):** Unseen `ERROR` and `CRITICAL` crashes trigger background triage via Groq LLM (with deterministic heuristic fallback if offline or unconfigured).
- **SHA-256 Crash Deduplication & Redis Cache:** Identical stack traces reuse cached diagnoses via Redis (with automatic in-memory fallback), eliminating redundant LLM calls.
- **Interactive SRE Dashboard (`/dashboard`):** Obsidian-Violet & Teal console featuring real-time KPI telemetry, severity/service breakdown filters, expandable stack traces, in-browser log simulator, re-analysis trigger, and lifecycle management (`Open` → `Investigating` → `Resolved`).
- **Alerting Webhooks:** Automatic Discord and Slack webhook alerts for `HIGH` and `CRITICAL` incidents.

---

## Local Development

1. **Create and activate a virtual environment, then install dependencies:**
   ```bash
   python -m venv venv
   # Windows: venv\Scripts\activate
   # macOS/Linux: source venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure environment variables:**
   Copy `.env.example` to `.env` and set your `GROQ_API_KEY` (and optionally `ADMIN_USER`, `ADMIN_PASS`, `SESSION_SECRET`).

3. **Run the server:**
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```

4. **Open the dashboard:**
   Visit `http://localhost:8000/login` (default demo credentials: `admin` / `sre2026`).

5. **Run tests:**
   ```bash
   pytest -v
   ```

---

## Deployment Options

### Option 1: Docker Compose (Recommended Full Stack)
Runs FastAPI + PostgreSQL + Redis together with health checks:

```bash
cp .env.example .env
# Add your GROQ_API_KEY and change ADMIN_PASS / SESSION_SECRET in .env
docker compose up -d --build
```
The API and dashboard will be available on port `8000`.

### Option 2: Render / Railway / Fly.io (Managed PaaS)
The repository includes a `Dockerfile` and `Procfile`:
1. Push this repo to GitHub.
2. Create a new Web Service pointing to your repo (Docker or Python buildpack).
3. Add a managed PostgreSQL and/or Redis addon (optional; defaults to SQLite + in-memory cache if omitted).
4. Set environment variables in the platform dashboard:
   - `GROQ_API_KEY`
   - `ADMIN_USER`, `ADMIN_PASS`, `SESSION_SECRET`
   - `DATABASE_URL` (from managed Postgres)
   - `REDIS_URL` (from managed Redis)
   - `ALERT_WEBHOOK_URL` (optional Slack/Discord webhook)

### Option 3: Linux VPS with systemd + Nginx
1. Clone the repo and install dependencies in `/opt/ai-log-triage/venv`.
2. Run Uvicorn with multiple workers behind Nginx:
   ```bash
   uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 2
   ```
3. Reverse-proxy port `80`/`443` (with Certbot TLS) to `http://127.0.0.1:8000`.

---

## Key API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Root health status |
| `GET` | `/health` | Database & Redis readiness probe |
| `POST` | `/api/v1/logs` | Ingest a microservice log payload |
| `GET` | `/api/v1/incidents` | List incidents (filterable by `status`, `severity`, `service`, `q`) |
| `PATCH` | `/api/v1/incidents/{id}` | Update incident status (`Open`, `Investigating`, `Resolved`) |
| `POST` | `/api/v1/incidents/{id}/reanalyze` | Re-run AI RCA bypassing cache |
| `DELETE` | `/api/v1/incidents/{id}` | Delete an incident |
| `GET` | `/api/v1/metrics` | Telemetry, cache hit ratio, severity & service breakdowns |
