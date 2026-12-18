from __future__ import annotations

import tempfile
from pathlib import Path

from app.services.benchmark_service import _file_io_benchmark


def test_run_cpu_benchmark(client):
    response = client.post("/api/benchmarks/run", json={"tests": ["cpu"], "scale": 1, "label": "ci"})
    assert response.status_code == 201
    body = response.json()
    assert len(body) == 1
    run = body[0]
    assert run["test_name"] == "cpu"
    assert run["status"] == "completed"
    assert run["duration_seconds"] > 0
    assert run["metrics"]["iterations"] == 250_000
    assert run["metrics"]["sha256_chain_ops_per_second"] > 0
    assert run["environment"]["logical_cpus"] >= 1
    assert run["configuration"]["label"] == "ci"


def test_benchmark_list_and_detail_and_compare(client):
    created = client.post("/api/benchmarks/run", json={"tests": ["memory"], "scale": 1}).json()
    run_id = created[0]["id"]
    listing = client.get("/api/benchmarks")
    assert listing.status_code == 200
    assert listing.json()["total"] >= 1
    detail = client.get(f"/api/benchmarks/{run_id}")
    assert detail.status_code == 200
    assert detail.json()["test_name"] == "memory"
    compare = client.get(f"/api/benchmarks/compare?ids={run_id}")
    assert compare.status_code == 200
    assert len(compare.json()["runs"]) == 1
    assert client.get("/api/benchmarks/compare?ids=abc").status_code == 422
    assert client.get("/api/benchmarks/compare?ids=999999").status_code == 404
    assert client.get("/api/benchmarks/999999").status_code == 404


def test_invalid_benchmark_request(client):
    assert client.post("/api/benchmarks/run", json={"tests": []}).status_code == 422
    assert client.post("/api/benchmarks/run", json={"tests": ["cpu"], "scale": 0}).status_code == 422
    assert client.post("/api/benchmarks/run", json={"tests": ["unknown"]}).status_code == 422


def test_file_io_benchmark_cleans_temp_file():
    before = set(Path(tempfile.gettempdir()).glob("windowspulse_bench_*"))
    metrics = _file_io_benchmark(1)
    after = set(Path(tempfile.gettempdir()).glob("windowspulse_bench_*"))
    assert metrics["file_size_mb"] == 16
    assert metrics["write_mb_per_second"] > 0
    assert after == before
