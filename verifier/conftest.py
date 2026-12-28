import os
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
TARGET = os.environ.get("TARGET", "solution")
BACKEND_DIR = Path(os.environ.get("BACKEND_DIR", ROOT / TARGET / "backend"))
MIGRATION_BACKEND = Path(os.environ.get("MIGRATION_BACKEND", BACKEND_DIR))
DB_PATH = Path(os.environ.get("TEST_DB_PATH", ROOT / "evidence" / "runtime" / f"{TARGET}-api.db"))
API_PORT = int(os.environ.get("API_PORT", "8765"))
BASE_URL = f"http://127.0.0.1:{API_PORT}"
EVIDENCE = Path(os.environ.get("EVIDENCE_DIR", ROOT / "evidence"))
ADMIN = {"Authorization": "Bearer admin-token"}
SALES = {"Authorization": "Bearer sales-token"}


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def start_server(backend, db_path, port, extra_env=None):
    env = os.environ.copy()
    env.update({
        "DATABASE_URL": f"sqlite:///{Path(db_path).resolve()}",
        "EXPORT_DIR": str(Path(db_path).resolve().with_suffix("").parent / f"{Path(db_path).stem}_exports"),
        "EXPORT_IMPLEMENTATION": os.environ.get("EXPORT_IMPLEMENTATION", "reference"),
    })
    if extra_env:
        env.update({key: str(value) for key, value in extra_env.items()})
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    log_path = Path(db_path).with_suffix(f".{port}.server.log")
    log = log_path.open("w")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=backend, env=env, stdout=log, stderr=subprocess.STDOUT,
    )
    for _ in range(600):
        if proc.poll() is not None:
            break
        try:
            if httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=.3).status_code == 200:
                return proc, log
        except Exception:
            pass
        time.sleep(.1)
    stop_server(proc, log)
    raise RuntimeError(f"Backend failed to start; see {log_path}")


def stop_server(proc, log):
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)
    log.close()


def wait_job(client, job_id, headers=ADMIN, timeout=40):
    deadline = time.time() + timeout
    while time.time() < deadline:
        response = client.get(f"/api/exports/{job_id}", headers=headers)
        assert response.status_code == 200, response.text
        data = response.json()
        if data["status"] in ("succeeded", "failed"):
            return data
        time.sleep(.05)
    raise AssertionError(f"Export {job_id} did not reach a terminal state")


def query_db(db_path, sql, args=()):
    with sqlite3.connect(db_path) as connection:
        return connection.execute(sql, args).fetchall()


@pytest.fixture(scope="session")
def server():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    DB_PATH.unlink(missing_ok=True)
    proc, log = start_server(BACKEND_DIR, DB_PATH, API_PORT)
    yield BASE_URL
    stop_server(proc, log)


@pytest.fixture()
def api(server):
    with httpx.Client(base_url=server, timeout=30) as client:
        yield client


@pytest.fixture()
def db_path():
    return DB_PATH


@pytest.fixture()
def backend_dir():
    return BACKEND_DIR


@pytest.fixture()
def migration_backend():
    return MIGRATION_BACKEND
