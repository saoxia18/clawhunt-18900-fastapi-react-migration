import csv
import sqlite3

from ..db import DATABASE_URL, EXPORT_DIR
from .export_service import ExportWorker


class ExportWorkerAlt(ExportWorker):
    def fetch_orders(self, job):
        return None

    def write_csv(self, job, _orders):
        path = EXPORT_DIR / job.filename
        connection = sqlite3.connect(DATABASE_URL.removeprefix("sqlite:///"))
        try:
            sql = "SELECT order_no, department, amount_cents, units, created_at FROM orders"
            args = []
            if job.created_by != "admin":
                sql += " WHERE department = ?"
                args.append(job.requested_department)
            elif job.requested_department:
                sql += " WHERE department = ?"
                args.append(job.requested_department)
            sql += " ORDER BY id"
            rows = connection.execute(sql, args).fetchall()
            with path.open("w", newline="") as output:
                writer = csv.writer(output)
                writer.writerow(["order_no", "department", "amount_cents", "units", "created_at"])
                writer.writerows(rows)
            return path, len(rows)
        finally:
            connection.close()

    def process(self, job_id):
        from ..db import SessionLocal, ExportJob, utc_now
        with SessionLocal.begin() as session:
            job = session.get(ExportJob, job_id)
            if not job or job.status == "succeeded":
                return
            job.status = "running"
            job.updated_at = utc_now()
        try:
            path, row_count = self.write_csv(job, None)
            with SessionLocal.begin() as session:
                job = session.get(ExportJob, job_id)
                job.status = "succeeded"
                job.row_count = row_count
                job.file_path = str(path)
                job.updated_at = utc_now()
        except Exception as error:
            with SessionLocal.begin() as session:
                job = session.get(ExportJob, job_id)
                job.status = "failed"
                job.error = str(error)[:500]
                job.updated_at = utc_now()
