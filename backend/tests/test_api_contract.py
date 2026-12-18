"""API contract tests: OpenAPI shape, schemas, headers and refusal of unsafe routes."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app

EXPECTED_PATHS = {
    "/": {"get"},
    "/api/health": {"get"},
    "/api/system/info": {"get"},
    "/api/system/metrics": {"get"},
    "/api/system/metrics/history": {"get"},
    "/api/system/uptime": {"get"},
    "/api/system/overview": {"get"},
    "/api/processes": {"get"},
    "/api/processes/{pid}": {"get"},
    "/api/telemetry/history": {"get"},
    "/api/telemetry/stats": {"get"},
    "/api/anomalies": {"get"},
    "/api/anomalies/evaluate": {"post"},
    "/api/anomalies/{anomaly_id}": {"get"},
    "/api/reliability/status": {"get"},
    "/api/reliability/refresh": {"post"},
    "/api/reliability/events": {"get"},
    "/api/reliability/events/{event_db_id}": {"get"},
    "/api/benchmarks": {"get"},
    "/api/benchmarks/run": {"post"},
    "/api/benchmarks/compare": {"get"},
    "/api/benchmarks/{run_id}": {"get"},
    "/api/reports": {"get"},
    "/api/reports/generate": {"post"},
    "/api/reports/{report_id}": {"get"},
    "/api/reports/{report_id}/download": {"get"},
    "/api/settings": {"get", "put"},
}


def test_openapi_has_exactly_the_expected_routes():
    schema = app.openapi()
    paths = {path: set(item.keys()) for path, item in schema["paths"].items()}
    assert paths == EXPECTED_PATHS


def test_no_process_termination_or_modification_route_exists():
    schema = app.openapi()
    forbidden = ("terminate", "kill", "suspend", "resume", "priority", "delete", "patch")
    for path, item in schema["paths"].items():
        for method in item:
            assert method.lower() not in forbidden
            for word in ("terminate", "kill", "suspend", "set-priority"):
                assert word not in path.lower(), (method, path)


def test_openapi_declares_security_and_validation_constraints():
    schema = app.openapi()
    params = schema["paths"]["/api/processes"]["get"]["parameters"]
    limit = next(p for p in params if p["name"] == "limit")
    assert limit["schema"]["minimum"] == 1
    assert limit["schema"]["maximum"] == 500
    hours = next(
        p for p in schema["paths"]["/api/telemetry/history"]["get"]["parameters"]
        if p["name"] == "hours"
    )
    assert hours["schema"]["maximum"] == 720


def test_health_response_matches_contract(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    expected = {
        "status", "app", "version", "environment", "platform",
        "database", "monitor", "server_time",
    }
    assert expected <= set(body)
    assert set(body["platform"]) == {
        "platform", "windows_features", "event_log", "process_termination", "message",
    }
    monitor_keys = {
        "running", "enabled", "sampling_interval_seconds", "started_at",
        "last_sample_at", "samples_collected", "consecutive_errors", "last_error",
    }
    assert monitor_keys <= set(body["monitor"])
    assert body["platform"]["process_termination"] == (body["platform"]["platform"] == "windows")


def test_system_info_response_matches_contract(client):
    body = client.get("/api/system/info").json()
    assert set(body["os"]) >= {
        "name", "version", "release", "build", "display_version",
        "architecture", "hostname", "is_windows",
    }
    assert set(body["cpu"]) >= {
        "model", "architecture", "logical_count", "physical_count",
        "max_frequency_mhz", "current_frequency_mhz",
    }
    assert isinstance(body["disks"], list)
    assert isinstance(body["network"], list)
    for interface in body["network"]:
        assert "mac" not in " ".join(interface.keys()).lower()
        assert set(interface) == {"name", "addresses", "is_up", "speed_mbps"}


def test_process_list_response_matches_contract(client):
    body = client.get("/api/processes?limit=3").json()
    assert set(body) == {
        "items", "total", "limit", "offset", "sort_by", "order", "platform",
        "access_denied_count",
    }
    assert set(body["items"][0]) == {
        "pid", "name", "cpu_percent", "memory_mb", "memory_percent",
        "num_threads", "status", "started_at", "username", "exe",
        "access_denied", "is_critical",
    }


def test_error_response_shapes(client):
    not_found = client.get("/api/processes/999999")
    assert not_found.status_code == 404
    assert isinstance(not_found.json()["detail"], str)

    invalid = client.get("/api/processes?sort_by=banana")
    assert invalid.status_code == 422
    assert isinstance(invalid.json()["detail"], list)
    assert {"loc", "msg", "type"} <= set(invalid.json()["detail"][0])

    assert client.get("/api/processes/1").status_code in (200, 404)


def test_method_not_allowed_and_unknown_route(client):
    assert client.delete("/api/processes").status_code == 405
    assert client.post("/api/processes", json={}).status_code == 405
    assert client.get("/api/nope").status_code == 404
    assert client.get("/api/processes/1/terminate").status_code == 404


def test_request_id_header_is_returned_and_echoed(client):
    response = client.get("/api/health", headers={"X-Request-ID": "contract-test"})
    assert response.headers["X-Request-ID"] == "contract-test"
    generated = client.get("/api/health")
    assert generated.headers.get("X-Request-ID")


def test_cors_preflight_allows_local_frontend_only(client):
    allowed = client.options(
        "/api/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3000"

    denied = client.options(
        "/api/health",
        headers={
            "Origin": "http://evil.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert denied.headers.get("access-control-allow-origin") is None


def test_root_index_and_docs_are_served(client):
    root = client.get("/")
    assert root.status_code == 200
    body = root.json()
    assert body["name"] == "WindowsPulse"
    assert body["health"] == "/api/health"
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/docs").status_code == 200


def test_validation_error_does_not_echo_internal_state(client):
    # GET on the POST-only route resolves to /api/reports/{report_id} and fails validation.
    assert client.get("/api/reports/generate").status_code == 422
    response = client.post(
        "/api/reports/generate",
        content=b"{not json",
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    assert "input" not in response.text


def test_nan_json_body_returns_422_not_500(client):
    # Regression: NaN made FastAPI's default validation handler crash while encoding.
    response = client.put(
        "/api/settings",
        content='{"thresholds": {"cpu_high_percent": NaN}}',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)


def test_openapi_is_available_without_starting_lifespan():
    schema = TestClient(app).get("/openapi.json")
    assert schema.status_code == 200
    assert schema.json()["info"]["title"] == "WindowsPulse API"
