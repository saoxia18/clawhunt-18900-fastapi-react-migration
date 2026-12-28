import csv
import io
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

import httpx

from conftest import ADMIN, SALES, ROOT, EVIDENCE, free_port, query_db, start_server, stop_server, wait_job


def test_history_migration_250_records_idempotent(tmp_path, backend_dir, migration_backend):
    database = tmp_path / "legacy.db"
    proc, log = start_server(backend_dir, database, free_port())
    stop_server(proc, log)
    old_rows = query_db(database, "SELECT id, filename, created_by, row_count FROM export_history_v1 ORDER BY id")
    assert len(old_rows) == 250
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{database}"
    outputs = []
    for _ in range(2):
        result = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=migration_backend, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        outputs.append(result.stdout)
        assert result.returncode == 0, result.stdout
    new_rows = query_db(database, "SELECT legacy_id, filename, created_by, row_count FROM export_jobs WHERE legacy_id IS NOT NULL ORDER BY legacy_id")
    assert len(new_rows) == 250
    assert new_rows == old_rows
    statuses = query_db(database, "SELECT status, COUNT(*) FROM export_jobs GROUP BY status ORDER BY status")
    assert dict(statuses) == {"completed": 225, "deleted": 25}
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / "migration.json").write_text(json.dumps({"legacy_records": 250, "migrated_records": len(new_rows), "second_upgrade_exit": 0, "field_by_field_match": True, "statuses": dict(statuses)}, indent=2) + "\n")


def test_summary_contract_snapshot(api):
    response = api.get("/api/reports/summary?department=sales", headers=SALES)
    assert response.status_code == 200
    baseline = json.loads((ROOT / "contracts" / "summary_sales_baseline.json").read_text())
    assert response.json() == baseline
    assert set(response.json()) == {"items", "total"}
    assert set(response.json()["items"][0]) == {"department", "order_count", "gross_cents", "units"}


def test_data_permission_export_rows(api, db_path):
    sales_created = api.post("/api/exports", json={"department": "sales"}, headers=SALES)
    assert sales_created.status_code == 202
    sales_job = wait_job(api, sales_created.json()["job_id"], SALES)
    expected_sales = query_db(db_path, "SELECT COUNT(*) FROM orders WHERE department='sales'")[0][0]
    assert sales_job["status"] == "succeeded" and sales_job["row_count"] == expected_sales
    sales_csv = api.get(sales_job["download_url"], headers=SALES)
    assert sales_csv.status_code == 200
    rows = list(csv.DictReader(io.StringIO(sales_csv.text)))
    assert len(rows) == expected_sales and {row["department"] for row in rows} == {"sales"}

    admin_created = api.post("/api/exports", json={"department": None}, headers=ADMIN)
    assert admin_created.status_code == 202
    admin_job = wait_job(api, admin_created.json()["job_id"], ADMIN)
    expected_all = query_db(db_path, "SELECT COUNT(*) FROM orders")[0][0]
    assert admin_job["row_count"] == expected_all
    admin_csv = api.get(admin_job["download_url"], headers=ADMIN)
    assert len(admin_csv.text.splitlines()) == expected_all + 1
    assert api.get(f"/api/exports/{admin_job['job_id']}", headers=SALES).status_code == 404
    assert api.get(admin_job["download_url"], headers=SALES).status_code == 404


def test_async_export_nonblocking_50000_rows(tmp_path, backend_dir):
    database = tmp_path / "large.db"
    port = free_port()
    proc, log = start_server(backend_dir, database, port, {"SEED_ORDER_COUNT": 50000, "EXPORT_JOB_DELAY": "0.1"})
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=40) as client:
            started = time.perf_counter()
            response = client.post("/api/exports", json={"department": None}, headers=ADMIN)
            elapsed_ms = (time.perf_counter() - started) * 1000
            assert response.status_code == 202, response.text
            assert elapsed_ms < 200, f"POST took {elapsed_ms:.2f}ms"
            job = wait_job(client, response.json()["job_id"])
            assert job["status"] == "succeeded" and job["row_count"] == 50000
            download = client.get(job["download_url"], headers=ADMIN)
            assert download.status_code == 200 and len(download.text.splitlines()) == 50001
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        (EVIDENCE / "async_export.json").write_text(json.dumps({"seed_orders": 50000, "post_status": 202, "post_elapsed_ms": elapsed_ms, "threshold_ms": 200, "csv_lines": 50001, "final_status": job["status"]}, indent=2) + "\n")
    finally:
        stop_server(proc, log)


def test_queue_restart_recovers_pending_job(tmp_path, backend_dir):
    database = tmp_path / "restart.db"
    port = free_port()
    proc, log = start_server(backend_dir, database, port, {"EXPORT_WORKER_AUTOSTART": "0"})
    created = httpx.post(f"http://127.0.0.1:{port}/api/exports", json={"department": "sales"}, headers=SALES)
    assert created.status_code == 202
    job_id = created.json()["job_id"]
    stop_server(proc, log)
    assert query_db(database, "SELECT status FROM export_jobs WHERE id = ?", (job_id,)) == [("queued",)]
    proc, log = start_server(backend_dir, database, port)
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=30) as client:
            job = wait_job(client, job_id, SALES)
            assert job["status"] == "succeeded" and job["row_count"] == 3334
            assert query_db(database, "SELECT COUNT(*) FROM export_jobs WHERE id = ?", (job_id,)) == [(1,)]
    finally:
        stop_server(proc, log)


def test_legacy_adapter_and_history(api, db_path):
    response = api.post("/api/exports/legacy", json={"department": "sales"}, headers=SALES)
    assert response.status_code == 200
    data = response.json()
    assert set(data) == {"export_id", "history_id", "filename", "row_count", "status", "download_url"}
    assert data["status"] == "completed" and data["row_count"] == 3334
    download = api.get(data["download_url"], headers=SALES)
    assert download.status_code == 200 and len(download.text.splitlines()) == 3335
    assert query_db(db_path, "SELECT COUNT(*) FROM export_jobs WHERE legacy_id = ?", (data["history_id"],)) == [(1,)]
    history = api.get("/api/exports", headers=ADMIN)
    assert history.status_code == 200 and len(history.json()["items"]) >= 252
    migrated = [item for item in history.json()["items"] if item["legacy_id"] == 1]
    assert len(migrated) == 1 and migrated[0]["filename"] == "legacy-0001.csv"


def test_auth_and_regressions(api):
    assert api.get("/api/reports/summary?department=sales").status_code == 401
    assert api.get("/api/reports/summary?department=sales", headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert api.get("/api/reports/summary?department=support", headers=SALES).status_code == 403
    assert api.post("/api/exports", json={"department": "support"}, headers=SALES).status_code == 403
    assert api.get("/api/exports/not-a-job", headers=ADMIN).status_code == 404
    all_departments = api.get("/api/reports/summary", headers=ADMIN)
    assert all_departments.status_code == 200 and len(all_departments.json()["items"]) == 3
    assert all_departments.json()["total"] == 10000


def measure_p95(client):
    values = []
    for _ in range(100):
        started = time.perf_counter()
        response = client.get("/api/reports/summary?department=sales", headers=SALES)
        values.append((time.perf_counter() - started) * 1000)
        assert response.status_code == 200
    return sorted(values)[94]


def test_legacy_summary_performance_ratio(api, backend_dir):
    database = ROOT / "evidence" / "runtime" / "performance-legacy.db"
    database.parent.mkdir(parents=True, exist_ok=True)
    database.unlink(missing_ok=True)
    port = free_port()
    proc, log = start_server(backend_dir, database, port)
    legacy_samples = []
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=20) as client:
            for _ in range(50):
                client.get("/api/reports/summary?department=sales", headers=SALES)
            for _ in range(7):
                legacy_samples.append(measure_p95(client))
    finally:
        stop_server(proc, log)
    migrated_samples = []
    with httpx.Client(base_url=str(api.base_url), timeout=20) as client:
        for _ in range(50):
            client.get("/api/reports/summary?department=sales", headers=SALES)
        for _ in range(7):
            migrated_samples.append(measure_p95(client))
    legacy_p95 = statistics.median(legacy_samples)
    migrated_p95 = statistics.median(migrated_samples)
    ratio = migrated_p95 / legacy_p95
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / "performance.json").write_text(json.dumps({"requests_per_batch": 100, "batches": 7, "seed_orders": 10000, "legacy_p95_ms": legacy_p95, "migrated_p95_ms": migrated_p95, "ratio": ratio, "maximum_ratio": 1.2}, indent=2) + "\n")
    assert migrated_p95 <= legacy_p95 * 1.2, f"p95 ratio {ratio:.3f} > 1.2 ({migrated_p95:.3f}ms vs {legacy_p95:.3f}ms)"
