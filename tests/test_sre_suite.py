import os
import json
import uuid
from types import SimpleNamespace
from unittest.mock import patch, MagicMock
import pytest
from fastapi.testclient import TestClient

from app.main import app, ADMIN_USER, ADMIN_PASS, process_error_triage
from app.database import init_db, SessionLocal, IncidentModel
from app.services.cache import _MEMORY_CACHE
from app.services.ai_service import analyze_stack_trace

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_test_state():
    """Ensure DB is initialized and clean up any incidents created during each test."""
    init_db()
    db = SessionLocal()
    try:
        before_ids = {row[0] for row in db.query(IncidentModel.id).all()}
    finally:
        db.close()

    _MEMORY_CACHE.clear()
    yield

    db = SessionLocal()
    try:
        created = db.query(IncidentModel).filter(~IncidentModel.id.in_(before_ids)).all()
        for row in created:
            db.delete(row)
        db.commit()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Ingestion Gateway (SRE-INGEST-001 .. 003)
# ---------------------------------------------------------------------------

@patch("app.services.ai_service.analyze_stack_trace")
def test_sre_ingest_001_valid_error_opens_incident(mock_analyze):
    """SRE-INGEST-001: Accept a valid ERROR log and create an incident."""
    mock_analyze.return_value = {
        "root_cause": "PostgreSQL connection pool exhausted",
        "affected_component": "payment-service",
        "severity": "HIGH",
        "suggested_fix": "Increase SQLAlchemy pool_size and max_overflow.",
    }

    before_count = len(client.get("/api/v1/incidents").json())
    unique_msg = f"Connection pool exhausted {uuid.uuid4().hex[:8]}"
    payload = {
        "service_name": "payment-service",
        "level": "ERROR",
        "message": unique_msg,
        "stack_trace": (
            "Traceback (most recent call last):\n"
            "  File 'db.py', line 42, in get_conn\n"
            "OperationalError: Connection pool exhausted"
        ),
    }

    resp = client.post("/api/v1/logs", json=payload)
    assert resp.status_code in (200, 202)
    assert resp.json() == {"status": "accepted"}

    incidents = client.get("/api/v1/incidents").json()
    assert len(incidents) == before_count + 1
    created = next(i for i in incidents if i["message"] == unique_msg)
    assert created["service_name"] == "payment-service"
    assert created["level"] == "ERROR"
    assert created["status"] == "Investigating"
    assert created["ai_analysis"] is not None


def test_sre_ingest_002_missing_required_field_rejected():
    """SRE-INGEST-002: Reject a log payload missing the required 'message' field with HTTP 422."""
    before_count = len(client.get("/api/v1/incidents").json())
    bad_payload = {
        "service_name": "auth-service",
        "level": "ERROR",
        "stack_trace": "Traceback (most recent call last): KeyError",
    }

    resp = client.post("/api/v1/logs", json=bad_payload)
    assert resp.status_code == 422
    body_text = json.dumps(resp.json())
    assert "message" in body_text

    after_count = len(client.get("/api/v1/incidents").json())
    assert after_count == before_count


@patch("app.services.ai_service.analyze_stack_trace")
def test_sre_ingest_003_warning_below_error_threshold(mock_analyze):
    """SRE-INGEST-003: WARNING log increments telemetry without creating an incident."""
    metrics_before = client.get("/api/v1/metrics").json()
    incidents_before = len(client.get("/api/v1/incidents").json())

    warn_payload = {
        "service_name": "order-service",
        "level": "WARNING",
        "message": "Slow response from inventory-service",
        "stack_trace": "",
    }
    warn_resp = client.post("/api/v1/logs", json=warn_payload)
    assert warn_resp.status_code in (200, 202)

    metrics_after = client.get("/api/v1/metrics").json()
    incidents_after = len(client.get("/api/v1/incidents").json())
    assert metrics_after["total_logs_ingested"] == metrics_before["total_logs_ingested"] + 1
    assert incidents_after == incidents_before
    mock_analyze.assert_not_called()

    # Same payload with level ERROR must create an incident
    mock_analyze.return_value = {
        "root_cause": "Slow inventory-service response caused order timeout",
        "affected_component": "order-service",
        "severity": "MEDIUM",
        "suggested_fix": "Increase downstream timeout or add circuit breaker.",
    }
    err_payload = {**warn_payload, "level": "ERROR"}
    err_resp = client.post("/api/v1/logs", json=err_payload)
    assert err_resp.status_code in (200, 202)
    assert len(client.get("/api/v1/incidents").json()) == incidents_before + 1
    mock_analyze.assert_called_once()


# ---------------------------------------------------------------------------
# Signature Cache (SRE-CACHE-001 .. 004)
# ---------------------------------------------------------------------------

@patch("app.services.ai_service.analyze_stack_trace")
def test_sre_cache_001_and_002_and_003_and_004_deduplication(mock_analyze):
    """SRE-CACHE-001..004: Miss -> Hit -> Whitespace normalisation -> Different service miss."""
    mock_analyze.return_value = {
        "root_cause": "JWT signature verification failed due to key mismatch",
        "affected_component": "auth-service",
        "severity": "HIGH",
        "suggested_fix": "Verify JWT signing secret across auth microservices.",
    }

    unique_trace = f"File 'jwt_verify.py', line 27, in decode_{uuid.uuid4().hex[:6]}\nInvalidSignatureError"
    base_payload = {
        "service_name": "auth-service",
        "level": "ERROR",
        "message": "JWT signature verification failed",
        "stack_trace": unique_trace,
    }

    # SRE-CACHE-001: First occurrence -> cache miss, LLM called once
    m0 = client.get("/api/v1/metrics").json()
    r1 = client.post("/api/v1/logs", json=base_payload)
    assert r1.status_code in (200, 202)
    assert mock_analyze.call_count == 1
    m1 = client.get("/api/v1/metrics").json()
    assert m1["cache_misses"] == m0["cache_misses"] + 1

    # SRE-CACHE-002: Identical payload -> cache hit, no new LLM call
    r2 = client.post("/api/v1/logs", json=base_payload)
    assert r2.status_code in (200, 202)
    assert mock_analyze.call_count == 1
    m2 = client.get("/api/v1/metrics").json()
    assert m2["cache_hits"] == m1["cache_hits"] + 1

    # SRE-CACHE-003: Whitespace/tab/newline differences -> still cache hit
    ws_trace = "\n".join(f"  \t{line}   " for line in unique_trace.splitlines()) + "\n\n"
    ws_payload = {**base_payload, "stack_trace": ws_trace}
    r3 = client.post("/api/v1/logs", json=ws_payload)
    assert r3.status_code in (200, 202)
    assert mock_analyze.call_count == 1
    m3 = client.get("/api/v1/metrics").json()
    assert m3["cache_hits"] == m2["cache_hits"] + 1

    # SRE-CACHE-004: Different service name -> cache miss, new LLM call
    other_svc_payload = {**base_payload, "service_name": "payment-service"}
    r4 = client.post("/api/v1/logs", json=other_svc_payload)
    assert r4.status_code in (200, 202)
    assert mock_analyze.call_count == 2
    m4 = client.get("/api/v1/metrics").json()
    assert m4["cache_misses"] == m3["cache_misses"] + 1


# ---------------------------------------------------------------------------
# AI Inference (SRE-AI-001 .. 003)
# ---------------------------------------------------------------------------

@patch("app.services.ai_service.analyze_stack_trace")
def test_sre_ai_001_returns_four_required_rca_fields(mock_analyze):
    """SRE-AI-001: Incident stores root_cause, affected_component, severity, and suggested_fix."""
    mock_analyze.return_value = {
        "root_cause": "Database connection timeout on inventory lookup",
        "affected_component": "sqlalchemy.pool",
        "severity": "CRITICAL",
        "suggested_fix": "Increase connection timeout and check DB network health.",
    }
    unique_msg = f"Database connection timeout {uuid.uuid4().hex[:8]}"
    resp = client.post(
        "/api/v1/logs",
        json={
            "service_name": "inventory-service",
            "level": "CRITICAL",
            "message": unique_msg,
            "stack_trace": "sqlalchemy.exc.TimeoutError: QueuePool limit reached",
        },
    )
    assert resp.status_code in (200, 202)

    inc = next(i for i in client.get("/api/v1/incidents").json() if i["message"] == unique_msg)
    rca = inc["ai_analysis"]
    for field in ("root_cause", "affected_component", "severity", "suggested_fix"):
        assert rca.get(field)
    assert rca["severity"] in {"CRITICAL", "HIGH", "MEDIUM", "LOW"}
    assert inc["status"] == "Investigating"


def test_sre_ai_002_sanitises_markdown_fenced_llm_json(monkeypatch):
    """SRE-AI-002: Markdown ```json fences around LLM output are stripped cleanly."""
    monkeypatch.setenv("GROQ_API_KEY", "test-fake-key")
    raw_obj = {
        "root_cause": "Null pointer in checkout handler",
        "affected_component": "checkout.py",
        "severity": "HIGH",
        "suggested_fix": "Add null check before reading cart.total.",
    }
    fenced_content = f"```json\n{json.dumps(raw_obj)}\n```"
    unfenced_content = json.dumps(raw_obj)

    def _mock_groq_factory(content):
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )
        return mock_client

    with patch("app.services.ai_service.Groq", return_value=_mock_groq_factory(fenced_content)):
        parsed_fenced = analyze_stack_trace("order-service", "TypeError", "line 10")

    with patch("app.services.ai_service.Groq", return_value=_mock_groq_factory(unfenced_content)):
        parsed_plain = analyze_stack_trace("order-service", "TypeError", "line 10")

    assert parsed_fenced == raw_obj
    assert parsed_fenced == parsed_plain


def test_sre_ai_003_groq_failure_handled_gracefully(monkeypatch):
    """SRE-AI-003: Groq API failure does not crash server and falls back gracefully."""
    monkeypatch.setenv("GROQ_API_KEY", "invalid-key")
    unique_msg = f"Upstream timeout {uuid.uuid4().hex[:8]}"

    with patch("app.services.ai_service.Groq") as mock_groq:
        mock_groq.return_value.chat.completions.create.side_effect = RuntimeError("429 Rate Limit")
        resp = client.post(
            "/api/v1/logs",
            json={
                "service_name": "order-service",
                "level": "ERROR",
                "message": unique_msg,
                "stack_trace": "TimeoutError: Upstream timeout at line 99",
            },
        )
        assert resp.status_code in (200, 202)

    inc = next(i for i in client.get("/api/v1/incidents").json() if i["message"] == unique_msg)
    assert inc["ai_analysis"] is not None
    assert inc["ai_analysis"]["root_cause"]

    # Confirm server continues handling subsequent logs normally
    followup = client.post(
        "/api/v1/logs",
        json={"service_name": "order-service", "level": "INFO", "message": "Health OK"},
    )
    assert followup.status_code in (200, 202)


# ---------------------------------------------------------------------------
# Database & Lifecycle (SRE-DB-001 .. 002)
# ---------------------------------------------------------------------------

@patch("app.services.ai_service.analyze_stack_trace")
def test_sre_db_001_status_transitions_open_investigating_resolved(mock_analyze):
    """SRE-DB-001: Incident transitions Open -> Investigating -> Resolved in DB."""
    mock_analyze.return_value = {
        "root_cause": "Payment gateway timeout",
        "affected_component": "payment-service",
        "severity": "HIGH",
        "suggested_fix": "Retry with backoff.",
    }
    incident_id = str(uuid.uuid4())
    db = SessionLocal()
    try:
        db.add(
            IncidentModel(
                id=incident_id,
                service_name="payment-service",
                level="ERROR",
                message="Payment gateway timeout",
                stack_trace="TimeoutError at line 12",
                timestamp="10:00:00 AM",
                status="Open",
            )
        )
        db.commit()
    finally:
        db.close()

    # Step 1: Verify Open at creation
    created = next(i for i in client.get("/api/v1/incidents").json() if i["id"] == incident_id)
    assert created["status"] == "Open"

    # Step 2: Run triage -> status becomes Investigating
    process_error_triage(
        {"service_name": "payment-service", "message": "Payment gateway timeout", "stack_trace": "TimeoutError at line 12"},
        incident_id,
    )
    investigating = next(i for i in client.get("/api/v1/incidents").json() if i["id"] == incident_id)
    assert investigating["status"] == "Investigating"

    # Step 3: Engineer resolves -> status becomes Resolved
    patch_resp = client.patch(f"/api/v1/incidents/{incident_id}", json={"status": "Resolved"})
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "Resolved"


def test_sre_db_002_incidents_survive_restart():
    """SRE-DB-002: Incidents (including Resolved) persist across DB re-initialization."""
    ids = [str(uuid.uuid4()) for _ in range(3)]
    statuses = ["Open", "Investigating", "Resolved"]
    sample_rca = {
        "root_cause": "Persisted RCA",
        "affected_component": "db-layer",
        "severity": "MEDIUM",
        "suggested_fix": "No action needed.",
    }

    db = SessionLocal()
    try:
        for inc_id, st in zip(ids, statuses):
            db.add(
                IncidentModel(
                    id=inc_id,
                    service_name="order-service",
                    level="ERROR",
                    message=f"Persisted incident {inc_id[:6]}",
                    stack_trace="trace",
                    timestamp="10:05:00 AM",
                    status=st,
                    ai_analysis_json=json.dumps(sample_rca),
                )
            )
        db.commit()
    finally:
        db.close()

    # Simulate restart by re-initializing DB metadata and querying via a fresh session & API
    init_db()
    incidents = client.get("/api/v1/incidents").json()
    by_id = {i["id"]: i for i in incidents}
    for inc_id, st in zip(ids, statuses):
        assert inc_id in by_id
        assert by_id[inc_id]["status"] == st
        assert by_id[inc_id]["ai_analysis"] == sample_rca


# ---------------------------------------------------------------------------
# Webhook Dispatcher (SRE-HOOK-001 .. 002)
# ---------------------------------------------------------------------------

@patch("app.services.alerting.requests.post")
@patch("app.services.ai_service.analyze_stack_trace")
def test_sre_hook_001_alert_sent_for_critical_incident(mock_analyze, mock_webhook_post, monkeypatch):
    """SRE-HOOK-001: Webhook fires once for CRITICAL/HIGH incident with RCA details."""
    monkeypatch.setenv("ALERT_WEBHOOK_URL", "https://discord.com/api/webhooks/test/token")
    mock_analyze.return_value = {
        "root_cause": "Authorization service unavailable",
        "affected_component": "auth-service",
        "severity": "CRITICAL",
        "suggested_fix": "Restart auth pods and check Redis.",
    }

    resp = client.post(
        "/api/v1/logs",
        json={
            "service_name": "auth-service",
            "level": "CRITICAL",
            "message": f"Authorization service unavailable {uuid.uuid4().hex[:6]}",
            "stack_trace": "ConnectionRefusedError: auth-service down",
        },
    )
    assert resp.status_code in (200, 202)
    assert mock_webhook_post.call_count == 1
    sent_json = mock_webhook_post.call_args.kwargs["json"]
    serialized = json.dumps(sent_json)
    assert "auth-service" in serialized
    assert "CRITICAL" in serialized
    assert "Authorization service unavailable" in serialized


@patch("app.services.alerting.requests.post")
@patch("app.services.ai_service.analyze_stack_trace")
def test_sre_hook_002_no_alert_below_high_severity(mock_analyze, mock_webhook_post, monkeypatch):
    """SRE-HOOK-002: MEDIUM severity incident is saved but does NOT fire webhook; HIGH does."""
    monkeypatch.setenv("ALERT_WEBHOOK_URL", "https://discord.com/api/webhooks/test/token")

    # MEDIUM -> no webhook
    med_msg = f"Retry limit reached {uuid.uuid4().hex[:6]}"
    mock_analyze.return_value = {
        "root_cause": "Temporary warehouse rate limit",
        "affected_component": "inventory-service",
        "severity": "MEDIUM",
        "suggested_fix": "Enable exponential backoff.",
    }
    resp_med = client.post(
        "/api/v1/logs",
        json={
            "service_name": "inventory-service",
            "level": "ERROR",
            "message": med_msg,
            "stack_trace": f"RateLimitError {uuid.uuid4().hex[:6]}",
        },
    )
    assert resp_med.status_code in (200, 202)
    mock_webhook_post.assert_not_called()

    med_inc = next(i for i in client.get("/api/v1/incidents").json() if i["message"] == med_msg)
    assert med_inc["ai_analysis"]["severity"] == "MEDIUM"

    # HIGH -> webhook fires
    mock_analyze.return_value = {
        "root_cause": "Inventory DB unreachable",
        "affected_component": "inventory-service",
        "severity": "HIGH",
        "suggested_fix": "Failover DB replica.",
    }
    resp_high = client.post(
        "/api/v1/logs",
        json={
            "service_name": "inventory-service",
            "level": "ERROR",
            "message": f"Inventory DB unreachable {uuid.uuid4().hex[:6]}",
            "stack_trace": f"OperationalError {uuid.uuid4().hex[:6]}",
        },
    )
    assert resp_high.status_code in (200, 202)
    assert mock_webhook_post.call_count == 1


# ---------------------------------------------------------------------------
# Dashboard Polling & Resolve (SRE-DASH-001)
# ---------------------------------------------------------------------------

@patch("app.services.ai_service.analyze_stack_trace")
def test_sre_dash_001_dashboard_polling_and_resolve_persists(mock_analyze):
    """SRE-DASH-001: Authenticated dashboard configures 3s polling and persists Resolve."""
    mock_analyze.return_value = {
        "root_cause": "Order queue worker stalled",
        "affected_component": "order-service",
        "severity": "HIGH",
        "suggested_fix": "Restart Celery/queue consumer.",
    }

    dash_client = TestClient(app)
    login_resp = dash_client.post(
        "/login",
        data={"username": ADMIN_USER, "password": ADMIN_PASS},
        follow_redirects=False,
    )
    assert login_resp.status_code == 303

    dash_html = dash_client.get("/dashboard")
    assert dash_html.status_code == 200
    assert "3000" in dash_html.text
    assert "/api/v1/incidents" in dash_html.text

    unique_msg = f"Order queue stalled {uuid.uuid4().hex[:8]}"
    dash_client.post(
        "/api/v1/logs",
        json={
            "service_name": "order-service",
            "level": "ERROR",
            "message": unique_msg,
            "stack_trace": f"QueueStallError {uuid.uuid4().hex[:6]}",
        },
    )

    inc = next(i for i in dash_client.get("/api/v1/incidents").json() if i["message"] == unique_msg)
    resolve_resp = dash_client.patch(f"/api/v1/incidents/{inc['id']}", json={"status": "Resolved"})
    assert resolve_resp.status_code == 200

    # Confirm Resolved persists on subsequent poll ("reload")
    reloaded = next(i for i in dash_client.get("/api/v1/incidents").json() if i["id"] == inc["id"])
    assert reloaded["status"] == "Resolved"
