import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse

from .db import EXPORT_DIR, SessionLocal, ExportHistoryV1, ExportJob, current_user, init_db
from .services.export_service import ExportWorker, create_job, public_job
from .services.export_service_alt import ExportWorkerAlt
from .services.permission_scope import summarize

worker = ExportWorkerAlt() if os.environ.get("EXPORT_IMPLEMENTATION") == "alt" else ExportWorker()


@asynccontextmanager
async def lifespan(_app):
    init_db()
    worker.start()
    yield
    worker.stop()


app = FastAPI(title="Northwind Layered Reports", lifespan=lifespan)


def check_job_access(user, job):
    if user["role"] != "admin" and (job.created_by != user["username"] or job.requested_department not in (None, user["department"])):
        raise HTTPException(404, "export not found")


@app.get("/api/health")
def health():
    return {"status": "ok", "architecture": "layered_services_sqlite_queue"}


@app.get("/api/reports/summary")
def report_summary(department: str | None = None, user=Depends(current_user)):
    with SessionLocal() as session:
        return summarize(session, user, department)


@app.post("/api/exports", status_code=202)
def create_export(payload: dict, user=Depends(current_user)):
    department = payload.get("department")
    from .services.permission_scope import check_department
    check_department(user, department)
    job = create_job(user, department)
    worker.submit(job.id)
    return {"job_id": job.id, "status": "queued", "status_url": f"/api/exports/{job.id}"}


@app.post("/api/exports/legacy")
def export_legacy(payload: dict, user=Depends(current_user)):
    department = payload.get("department")
    from .services.permission_scope import check_department
    check_department(user, department)
    return worker.generate_legacy(user, department)


@app.get("/api/exports")
def export_history(user=Depends(current_user)):
    with SessionLocal() as session:
        query = session.query(ExportJob)
        if user["role"] != "admin":
            query = query.filter(ExportJob.created_by == user["username"])
        rows = query.order_by(ExportJob.created_at.desc(), ExportJob.legacy_id.desc()).all()
        return {"items": [public_job(row) for row in rows]}


@app.get("/api/exports/legacy/{history_id}/download")
def download_legacy(history_id: int, user=Depends(current_user)):
    with SessionLocal() as session:
        row = session.get(ExportHistoryV1, history_id)
        if not row:
            raise HTTPException(404, "export not found")
        if user["role"] != "admin" and row.created_by != user["username"]:
            raise HTTPException(404, "export not found")
        path = EXPORT_DIR / row.filename
        if not path.exists():
            raise HTTPException(404, "legacy artifact was not retained in this demo")
        return FileResponse(path, filename=row.filename)


@app.get("/api/exports/{job_id}/download")
def download_export(job_id: str, user=Depends(current_user)):
    with SessionLocal() as session:
        job = session.get(ExportJob, job_id)
        if not job or job.status != "succeeded" or not job.file_path:
            raise HTTPException(404, "export artifact not ready")
        check_job_access(user, job)
        return FileResponse(Path(job.file_path), filename=job.filename)


@app.get("/api/exports/{job_id}")
def export_detail(job_id: str, user=Depends(current_user)):
    with SessionLocal() as session:
        job = session.get(ExportJob, job_id)
        if not job and job_id.isdigit():
            job = session.query(ExportJob).filter(ExportJob.legacy_id == int(job_id)).first()
        if not job:
            raise HTTPException(404, "export not found")
        check_job_access(user, job)
        return public_job(job)
