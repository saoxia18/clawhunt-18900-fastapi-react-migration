import csv
import os
import queue
import threading
import time
import uuid

from ..db import EXPORT_DIR, SessionLocal, ExportHistoryV1, ExportJob, utc_now
from .permission_scope import scoped_orders


def public_job(job):
    return {
        "job_id": job.id, "export_id": job.legacy_id if job.legacy_id is not None else job.id,
        "legacy_id": job.legacy_id, "filename": job.filename, "created_by": job.created_by,
        "department": job.requested_department, "status": job.status, "row_count": job.row_count,
        "created_at": job.created_at, "updated_at": job.updated_at, "error": job.error,
        "download_url": f"/api/exports/{job.id}/download" if job.status == "succeeded" else None,
    }


def create_job(user, department):
    job = ExportJob(
        id=uuid.uuid4().hex, filename=f"report-{uuid.uuid4().hex}.csv", created_by=user["username"],
        requested_department=department, status="queued", created_at=utc_now(), updated_at=utc_now(),
    )
    with SessionLocal.begin() as session:
        session.add(job)
    return job


class ExportWorker:
    def __init__(self):
        self.pending = queue.Queue()
        self.stopping = threading.Event()
        self.thread = None

    def start(self):
        if os.environ.get("EXPORT_WORKER_AUTOSTART") == "0":
            return
        with SessionLocal.begin() as session:
            jobs = session.query(ExportJob).filter(ExportJob.status.in_(["queued", "running"])).all()
            for job in jobs:
                job.status = "queued"
                job.updated_at = utc_now()
            ids = [job.id for job in jobs]
        self.stopping.clear()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        for job_id in ids:
            self.pending.put(job_id)

    def submit(self, job_id):
        if self.thread and self.thread.is_alive():
            self.pending.put(job_id)

    def stop(self):
        self.stopping.set()
        self.pending.put(None)
        if self.thread:
            self.thread.join(timeout=10)

    def _run(self):
        while not self.stopping.is_set():
            job_id = self.pending.get()
            if job_id is None:
                break
            self.process(job_id)

    def fetch_orders(self, job):
        with SessionLocal() as session:
            user = {"username": job.created_by, "role": "admin" if job.created_by == "admin" else "user", "department": job.requested_department}
            return scoped_orders(session, user, job.requested_department).all()

    def write_csv(self, job, orders):
        path = EXPORT_DIR / job.filename
        with path.open("w", newline="") as output:
            writer = csv.writer(output)
            writer.writerow(["order_no", "department", "amount_cents", "units", "created_at"])
            for order in orders:
                writer.writerow([order.order_no, order.department, order.amount_cents, order.units, order.created_at])
        return path

    def process(self, job_id):
        with SessionLocal.begin() as session:
            job = session.get(ExportJob, job_id)
            if not job or job.status == "succeeded":
                return
            job.status = "running"
            job.updated_at = utc_now()
        try:
            time.sleep(float(os.environ.get("EXPORT_JOB_DELAY", "0.2")))
            with SessionLocal() as session:
                job = session.get(ExportJob, job_id)
                orders = self.fetch_orders(job)
                path = self.write_csv(job, orders)
            with SessionLocal.begin() as session:
                job = session.get(ExportJob, job_id)
                job.status = "succeeded"
                job.row_count = len(orders)
                job.file_path = str(path)
                job.updated_at = utc_now()
        except Exception as error:
            with SessionLocal.begin() as session:
                job = session.get(ExportJob, job_id)
                job.status = "failed"
                job.error = str(error)[:500]
                job.updated_at = utc_now()

    def generate_legacy(self, user, department):
        job = create_job(user, department)
        self.process(job.id)
        with SessionLocal.begin() as session:
            job = session.get(ExportJob, job.id)
            if job.status != "succeeded":
                raise RuntimeError(job.error or "export failed")
            history = ExportHistoryV1(filename=job.filename, created_by=job.created_by, row_count=job.row_count, status="completed", created_at=job.created_at)
            session.add(history)
            session.flush()
            job.legacy_id = history.id
            history_id = history.id
        return {"export_id": history_id, "history_id": history_id, "filename": job.filename, "row_count": job.row_count, "status": "completed", "download_url": f"/api/exports/legacy/{history_id}/download"}
