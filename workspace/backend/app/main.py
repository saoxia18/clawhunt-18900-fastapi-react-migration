import csv
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from .db import EXPORT_DIR, SessionLocal, ExportHistoryV1, Order, current_user, init_db, utc_now


@asynccontextmanager
async def lifespan(_app):
    init_db()
    yield


app = FastAPI(title="Northwind Legacy Reports", lifespan=lifespan)


def summary(department, user):
    if user["role"] != "admin" and department != user["department"]:
        raise HTTPException(403, "department outside permission scope")
    with SessionLocal() as session:
        query = session.query(Order.department, func.count(Order.id), func.sum(Order.amount_cents), func.sum(Order.units))
        if department:
            query = query.filter(Order.department == department)
        rows = query.group_by(Order.department).order_by(Order.department).all()
        return {"items": [{"department": d, "order_count": count, "gross_cents": gross, "units": units} for d, count, gross, units in rows], "total": sum(row[1] for row in rows)}


def legacy_export(department, user):
    if user["role"] != "admin" and department != user["department"]:
        raise HTTPException(403, "department outside permission scope")
    with SessionLocal() as session:
        query = session.query(Order).order_by(Order.id)
        if department:
            query = query.filter(Order.department == department)
        orders = query.all()
        filename = f"legacy-export-{uuid.uuid4().hex}.csv"
        path = EXPORT_DIR / filename
        with path.open("w", newline="") as output:
            writer = csv.writer(output)
            writer.writerow(["order_no", "department", "amount_cents", "units", "created_at"])
            for order in orders:
                writer.writerow([order.order_no, order.department, order.amount_cents, order.units, order.created_at])
        history = ExportHistoryV1(filename=filename, created_by=user["username"], row_count=len(orders), status="completed", created_at=utc_now())
        session.add(history)
        session.commit()
        session.refresh(history)
        return {"export_id": history.id, "history_id": history.id, "filename": filename, "row_count": len(orders), "status": "completed", "download_url": f"/api/exports/legacy/{history.id}/download"}


@app.get("/api/health")
def health():
    return {"status": "ok", "architecture": "legacy_monolith"}


@app.get("/api/reports/summary")
def report_summary(department: str | None = None, user=Depends(current_user)):
    return summary(department, user)


@app.post("/api/exports/legacy")
def export_legacy(payload: dict, user=Depends(current_user)):
    return legacy_export(payload.get("department"), user)


@app.post("/api/exports")
def export_new_path(payload: dict, user=Depends(current_user)):
    return legacy_export(payload.get("department"), user)


@app.get("/api/exports")
def export_history(user=Depends(current_user)):
    with SessionLocal() as session:
        rows = session.query(ExportHistoryV1).order_by(ExportHistoryV1.id.desc()).all()
        return {"items": [{"export_id": row.id, "filename": row.filename, "created_by": row.created_by, "row_count": row.row_count, "status": row.status, "created_at": row.created_at} for row in rows]}


@app.get("/api/exports/{job_id}")
def export_detail(job_id: str, user=Depends(current_user)):
    if not job_id.isdigit():
        raise HTTPException(404, "export not found")
    with SessionLocal() as session:
        row = session.get(ExportHistoryV1, int(job_id))
        if not row:
            raise HTTPException(404, "export not found")
        return {"export_id": row.id, "filename": row.filename, "row_count": row.row_count, "status": row.status, "created_at": row.created_at}


@app.get("/api/exports/legacy/{history_id}/download")
def download_legacy(history_id: int, user=Depends(current_user)):
    with SessionLocal() as session:
        row = session.get(ExportHistoryV1, history_id)
        if not row:
            raise HTTPException(404, "export not found")
        path = EXPORT_DIR / row.filename
        if not path.exists():
            raise HTTPException(404, "legacy artifact was not retained in this demo")
        return FileResponse(path, filename=row.filename)
