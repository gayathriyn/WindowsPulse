from __future__ import annotations

import json
from datetime import timedelta

from app.database.session import SessionLocal
from app.services import telemetry_service
from app.utils.time_utils import utcnow


def _seed() -> None:
    with SessionLocal() as db:
        for index in range(3):
            telemetry_service.store_sample(
                db,
                {
                    "timestamp": utcnow() - timedelta(minutes=3 - index),
                    "cpu_percent": 20.0 + index,
                    "memory_percent": 45.0,
                    "memory_available_mb": 4096.0,
                    "disk_percent": 55.0,
                },
            )


def test_generate_json_report(client):
    _seed()
    response = client.post(
        "/api/reports/generate",
        json={"format": "json", "title": "Test diagnostic", "hours": 24},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["format"] == "json"
    assert body["summary"]["telemetry_samples"] >= 3
    download = client.get(f"/api/reports/{body['id']}/download")
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("application/json")
    data = json.loads(download.content)
    assert data["title"] == "Test diagnostic"
    assert data["system"]["os"]["hostname"]
    assert data["recommendations"]
    assert data["utilization_summary"]["sample_count"] >= 3


def test_generate_pdf_report(client):
    _seed()
    response = client.post(
        "/api/reports/generate",
        json={"format": "pdf", "title": "PDF diagnostic", "hours": 24},
    )
    assert response.status_code == 201
    report_id = response.json()["id"]
    download = client.get(f"/api/reports/{report_id}/download")
    assert download.status_code == 200
    assert download.content.startswith(b"%PDF")
    assert len(download.content) > 2000


def test_report_list_and_missing(client):
    listing = client.get("/api/reports")
    assert listing.status_code == 200
    assert "items" in listing.json()
    assert client.get("/api/reports/999999").status_code == 404
    assert client.get("/api/reports/999999/download").status_code == 404


def test_report_validation(client):
    assert client.post("/api/reports/generate", json={"format": "docx"}).status_code == 422
    assert client.post("/api/reports/generate", json={"format": "pdf", "hours": 0}).status_code == 422
    assert client.post("/api/reports/generate", json={"format": "pdf", "hours": 9999}).status_code == 422
