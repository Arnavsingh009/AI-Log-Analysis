from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app, ADMIN_USER, ADMIN_PASS

client = TestClient(app)


def test_health_check():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_detailed_health():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"


def test_log_ingestion_info():
    payload = {
        "service_name": "test-service",
        "level": "INFO",
        "message": "User login successful",
    }
    response = client.post("/api/v1/logs", json=payload)
    assert response.status_code == 200
    assert response.json() == {"status": "accepted"}


@patch("app.services.ai_service.analyze_stack_trace")
def test_log_ingestion_error_and_lifecycle(mock_analyze):
    mock_analyze.return_value = {
        "root_cause": "Stripe API connection timed out",
        "affected_component": "payment-service",
        "severity": "CRITICAL",
        "suggested_fix": "Add retry with exponential backoff",
    }

    payload = {
        "service_name": "payment-service",
        "level": "ERROR",
        "message": "Gateway timeout unique-test-msg",
        "stack_trace": "TimeoutError: Stripe API unreachable at line 55",
    }
    response = client.post("/api/v1/logs", json=payload)
    assert response.status_code == 200
    assert response.json() == {"status": "accepted"}

    incidents_resp = client.get("/api/v1/incidents", params={"q": "unique-test-msg"})
    assert incidents_resp.status_code == 200
    incidents = incidents_resp.json()
    assert len(incidents) >= 1
    inc = incidents[0]
    assert inc["ai_analysis"]["severity"] == "CRITICAL"

    # Update via /status alias
    patch_resp = client.patch(
        f"/api/v1/incidents/{inc['id']}/status",
        json={"status": "Resolved"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "Resolved"

    # Re-analyze endpoint
    reanalyze_resp = client.post(f"/api/v1/incidents/{inc['id']}/reanalyze")
    assert reanalyze_resp.status_code == 200
    assert reanalyze_resp.json()["status"] == "reanalyzing"

    # Delete endpoint
    del_resp = client.delete(f"/api/v1/incidents/{inc['id']}")
    assert del_resp.status_code == 200
    assert del_resp.json()["status"] == "deleted"


def test_dashboard_auth_flow():
    auth_client = TestClient(app)

    # Unauthenticated request redirects to /login
    unauth = auth_client.get("/dashboard", follow_redirects=False)
    assert unauth.status_code == 303
    assert unauth.headers["location"] == "/login"

    # Login page renders properly
    login_page = auth_client.get("/login")
    assert login_page.status_code == 200
    assert "AegisLog AI" in login_page.text

    # Invalid credentials return 401
    bad_login = auth_client.post(
        "/login",
        data={"username": ADMIN_USER, "password": "wrong-password"},
        follow_redirects=False,
    )
    assert bad_login.status_code == 401
    assert "Invalid operator credentials." in bad_login.text

    # Authenticate and load dashboard
    login_resp = auth_client.post(
        "/login",
        data={"username": ADMIN_USER, "password": ADMIN_PASS},
        follow_redirects=False,
    )
    assert login_resp.status_code == 303
    assert login_resp.headers["location"] == "/dashboard"

    dash = auth_client.get("/dashboard")
    assert dash.status_code == 200
    assert "AegisLog AI" in dash.text
