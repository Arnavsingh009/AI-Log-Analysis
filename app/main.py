import os
import uuid
import json
import hmac
import hashlib
from pathlib import Path
from typing import Optional
from collections import Counter

from dotenv import load_dotenv
from fastapi import FastAPI, BackgroundTasks, HTTPException, Request, Form, Header, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import text

from app.models import LogPayload, IncidentStatusUpdate
from app.database import init_db, SessionLocal, IncidentModel
from app.services import ai_service
from app.services.cache import (
    generate_signature,
    get_cached_rca,
    set_cached_rca,
    is_redis_connected,
)
from app.services.alerting import send_alert_webhook

load_dotenv()

APP_VERSION = "1.2.0"
BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

ADMIN_USER = os.getenv("ADMIN_USER", "admin")
ADMIN_PASS = os.getenv("ADMIN_PASS", "sre2026")
SESSION_SECRET = os.getenv("SESSION_SECRET", "sre-log-triage-session-secret-change-in-prod")
INGEST_API_KEY = os.getenv("INGEST_API_KEY", "").strip()

app = FastAPI(title="AI Log Triage Engine", version=APP_VERSION)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize database schema
init_db()

# Telemetry counters
metrics_db = {
    "total_logs": 0,
    "cache_hits": 0,
    "cache_misses": 0,
}


def _sign_session(username: str) -> str:
    sig = hmac.new(
        SESSION_SECRET.encode("utf-8"),
        username.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{username}:{sig}"


def _verify_session(cookie_val: Optional[str]) -> bool:
    if not cookie_val or ":" not in cookie_val:
        return False
    username, _ = cookie_val.split(":", 1)
    expected = _sign_session(username)
    return hmac.compare_digest(cookie_val, expected) and username == ADMIN_USER


def process_error_triage(payload_dict: dict, incident_id: str, bypass_cache: bool = False):
    """Executes AI triage in background, saves to DB, and fires alerts."""
    service = payload_dict.get("service_name", "unknown")
    msg = payload_dict.get("message", "")
    stack = payload_dict.get("stack_trace") or msg

    print(f"🚀 [WORKER STARTED] Triage started for {service} (ID: {incident_id[:8]})")
    was_cache_hit = False
    sig = generate_signature(service, msg, stack)

    try:
        cached = None if bypass_cache else get_cached_rca(sig)

        if cached:
            print(f"⚡ [CACHE HIT] Using cached diagnosis for {service}")
            metrics_db["cache_hits"] += 1
            was_cache_hit = True
            analysis = cached
        else:
            print(f"🔍 [AI TRIAGE] Calling Groq LLM for {service}...")
            metrics_db["cache_misses"] += 1
            analysis = ai_service.analyze_stack_trace(service, msg, stack)
            set_cached_rca(sig, analysis)

    except Exception as exc:
        print(f"❌ [WORKER EXCEPTION]: {exc}")
        analysis = {
            "root_cause": f"Triage worker failure: {str(exc)}",
            "affected_component": service,
            "severity": "CRITICAL",
            "suggested_fix": "Inspect LLM configuration and background logs.",
        }

    db = SessionLocal()
    try:
        incident = db.query(IncidentModel).filter(IncidentModel.id == incident_id).first()
        if incident:
            incident.ai_analysis_json = json.dumps(analysis)
            incident.signature_hash = sig
            incident.cache_hit = was_cache_hit
            if incident.status == "Open":
                incident.status = "Investigating"
            db.commit()
            print(f"✅ [SUCCESS] Incident {incident_id[:8]} updated in DB.")
    finally:
        db.close()

    if analysis.get("severity") in ["CRITICAL", "HIGH"]:
        send_alert_webhook(service, msg, analysis)


@app.get("/")
async def root_health():
    return {
        "status": "healthy",
        "service": "AI Log Triage Engine",
        "version": APP_VERSION,
        "dashboard": "/dashboard",
    }


@app.get("/health")
async def detailed_health():
    db_ok = False
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    finally:
        db.close()

    redis_ok = is_redis_connected()
    return {
        "status": "healthy" if db_ok else "degraded",
        "database": "connected" if db_ok else "error",
        "redis": "connected" if redis_ok else "memory-fallback",
        "version": APP_VERSION,
    }


@app.post("/api/v1/logs")
async def ingest_log(
    payload: LogPayload,
    background_tasks: BackgroundTasks,
    x_api_key: Optional[str] = Header(default=None),
):
    if INGEST_API_KEY and x_api_key != INGEST_API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")

    metrics_db["total_logs"] += 1
    log_dict = payload.model_dump()

    lvl = str(getattr(payload.level, "value", payload.level)).strip().upper()

    if lvl in ["ERROR", "CRITICAL"]:
        incident_id = str(uuid.uuid4())
        stack = payload.stack_trace or ""
        sig = generate_signature(payload.service_name, payload.message, stack or payload.message)
        db = SessionLocal()
        try:
            new_incident = IncidentModel(
                id=incident_id,
                service_name=payload.service_name,
                level=lvl,
                message=payload.message,
                stack_trace=stack,
                timestamp=payload.timestamp.strftime("%I:%M:%S %p"),
                status="Open",
                ai_analysis_json=None,
                signature_hash=sig,
                cache_hit=False,
                occurrences=1,
            )
            db.add(new_incident)
            db.commit()
        finally:
            db.close()

        background_tasks.add_task(process_error_triage, log_dict, incident_id)

    return {"status": "accepted"}


@app.get("/api/v1/incidents")
async def get_incidents(
    status: Optional[str] = Query(default=None),
    service: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
):
    db = SessionLocal()
    try:
        query = db.query(IncidentModel)
        if status and status.upper() != "ALL":
            query = query.filter(IncidentModel.status == status)
        if service and service.upper() != "ALL":
            query = query.filter(IncidentModel.service_name == service)

        incidents = query.order_by(IncidentModel.created_at.desc()).limit(limit).all()
        results = [i.to_dict() for i in incidents]

        if severity and severity.upper() != "ALL":
            sev_upper = severity.upper()
            results = [
                r for r in results
                if (r.get("ai_analysis") or {}).get("severity", "").upper() == sev_upper
            ]

        if q:
            q_lower = q.lower()
            results = [
                r for r in results
                if q_lower in (r.get("service_name") or "").lower()
                or q_lower in (r.get("message") or "").lower()
                or q_lower in ((r.get("ai_analysis") or {}).get("root_cause") or "").lower()
            ]

        return results
    finally:
        db.close()


def _update_incident_status(incident_id: str, status_value: str) -> dict:
    allowed = {"Open", "Investigating", "Resolved"}
    if status_value not in allowed:
        raise HTTPException(status_code=422, detail=f"Invalid status. Must be one of: {sorted(allowed)}")
    db = SessionLocal()
    try:
        incident = db.query(IncidentModel).filter(IncidentModel.id == incident_id).first()
        if not incident:
            raise HTTPException(status_code=404, detail="Incident not found")
        incident.status = status_value
        db.commit()
        return incident.to_dict()
    finally:
        db.close()


@app.patch("/api/v1/incidents/{incident_id}")
async def update_status(incident_id: str, body: IncidentStatusUpdate):
    return _update_incident_status(incident_id, body.status)


@app.patch("/api/v1/incidents/{incident_id}/status")
async def update_status_alias(incident_id: str, body: IncidentStatusUpdate):
    return _update_incident_status(incident_id, body.status)


@app.post("/api/v1/incidents/{incident_id}/reanalyze")
async def reanalyze_incident(incident_id: str, background_tasks: BackgroundTasks):
    db = SessionLocal()
    try:
        incident = db.query(IncidentModel).filter(IncidentModel.id == incident_id).first()
        if not incident:
            raise HTTPException(status_code=404, detail="Incident not found")
        payload_dict = {
            "service_name": incident.service_name,
            "message": incident.message,
            "stack_trace": incident.stack_trace,
        }
        incident.ai_analysis_json = None
        incident.status = "Open"
        db.commit()
    finally:
        db.close()

    background_tasks.add_task(process_error_triage, payload_dict, incident_id, True)
    return {"status": "reanalyzing", "incident_id": incident_id}


@app.delete("/api/v1/incidents/{incident_id}")
async def delete_incident(incident_id: str):
    db = SessionLocal()
    try:
        incident = db.query(IncidentModel).filter(IncidentModel.id == incident_id).first()
        if not incident:
            raise HTTPException(status_code=404, detail="Incident not found")
        db.delete(incident)
        db.commit()
        return {"status": "deleted", "id": incident_id}
    finally:
        db.close()


@app.delete("/api/v1/incidents")
async def clear_incidents(scope: str = Query(default="resolved")):
    db = SessionLocal()
    try:
        if scope == "all":
            deleted = db.query(IncidentModel).delete()
        else:
            deleted = db.query(IncidentModel).filter(IncidentModel.status == "Resolved").delete()
        db.commit()
        return {"status": "cleared", "deleted_count": deleted, "scope": scope}
    finally:
        db.close()


@app.get("/api/v1/metrics")
async def get_metrics():
    db = SessionLocal()
    try:
        all_incidents = db.query(IncidentModel).all()
        total_incidents = len(all_incidents)
        resolved_incidents = sum(1 for i in all_incidents if i.status == "Resolved")
        investigating_incidents = sum(1 for i in all_incidents if i.status == "Investigating")
        open_incidents = total_incidents - resolved_incidents

        severity_counts = Counter({"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0})
        service_counts = Counter()

        for inc in all_incidents:
            service_counts[inc.service_name or "unknown"] += 1
            if inc.ai_analysis_json:
                try:
                    sev = json.loads(inc.ai_analysis_json).get("severity", "HIGH").upper()
                    if sev in severity_counts:
                        severity_counts[sev] += 1
                except json.JSONDecodeError:
                    pass

        cache_total = metrics_db["cache_hits"] + metrics_db["cache_misses"]
        cache_ratio = round((metrics_db["cache_hits"] / cache_total) * 100, 2) if cache_total > 0 else 0.0

        return {
            "total_logs_ingested": metrics_db["total_logs"],
            "total_incidents": total_incidents,
            "open_incidents": open_incidents,
            "investigating_incidents": investigating_incidents,
            "resolved_incidents": resolved_incidents,
            "cache_hits": metrics_db["cache_hits"],
            "cache_misses": metrics_db["cache_misses"],
            "cache_hit_ratio_percent": cache_ratio,
            "redis_connected": is_redis_connected(),
            "severity_breakdown": dict(severity_counts),
            "service_breakdown": dict(service_counts.most_common(6)),
        }
    finally:
        db.close()


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    if _verify_session(request.cookies.get("sre_session")):
        return RedirectResponse(url="/dashboard", status_code=303)
    return templates.TemplateResponse(request, "login.html")


@app.post("/login")
async def login_submit(request: Request, username: str = Form(...), password: str = Form(...)):
    if hmac.compare_digest(username, ADMIN_USER) and hmac.compare_digest(password, ADMIN_PASS):
        response = RedirectResponse(url="/dashboard", status_code=303)
        response.set_cookie(
            key="sre_session",
            value=_sign_session(username),
            httponly=True,
            samesite="lax",
            max_age=86400,
        )
        return response
    return templates.TemplateResponse(
        request,
        "login.html",
        {"error": "Invalid operator credentials."},
        status_code=401,
    )


@app.get("/logout")
async def logout():
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie("sre_session")
    return response


@app.get("/dashboard", response_class=HTMLResponse)
async def get_dashboard(request: Request):
    if not _verify_session(request.cookies.get("sre_session")):
        return RedirectResponse(url="/login", status_code=303)
    return templates.TemplateResponse(request, "index.html")
