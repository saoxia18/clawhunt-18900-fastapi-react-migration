import os
from datetime import datetime, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi import Header, HTTPException
from sqlalchemy import create_engine, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

BACKEND = Path(__file__).resolve().parents[1]
DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{BACKEND / 'legacy.db'}")
EXPORT_DIR = Path(os.environ.get("EXPORT_DIR", BACKEND / "exports"))
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_no: Mapped[str] = mapped_column(unique=True)
    department: Mapped[str]
    amount_cents: Mapped[int]
    units: Mapped[int]
    created_at: Mapped[str]


class ExportHistoryV1(Base):
    __tablename__ = "export_history_v1"
    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str]
    created_by: Mapped[str]
    row_count: Mapped[int]
    status: Mapped[str]
    created_at: Mapped[str]


class ExportJob(Base):
    __tablename__ = "export_jobs"
    id: Mapped[str] = mapped_column(primary_key=True)
    legacy_id: Mapped[int | None] = mapped_column(unique=True)
    filename: Mapped[str]
    created_by: Mapped[str]
    requested_department: Mapped[str | None]
    status: Mapped[str]
    row_count: Mapped[int | None]
    file_path: Mapped[str | None]
    error: Mapped[str | None]
    created_at: Mapped[str]
    updated_at: Mapped[str]


def migrate(revision="head"):
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    command.upgrade(config, revision)


def seed():
    count = int(os.environ.get("SEED_ORDER_COUNT", "10000"))
    with SessionLocal.begin() as session:
        if session.query(func.count(Order.id)).scalar() == 0:
            departments = ("sales", "support", "finance")
            rows = []
            for index in range(1, count + 1):
                rows.append(Order(
                    order_no=f"NW-{index:06d}", department=departments[(index - 1) % 3],
                    amount_cents=1000 + (index * 37) % 90000, units=1 + index % 9,
                    created_at=f"2026-{1 + (index - 1) % 12:02d}-{1 + (index - 1) % 28:02d}T00:00:00Z",
                ))
                if len(rows) == 1000:
                    session.add_all(rows)
                    rows = []
            session.add_all(rows)
        if session.query(func.count(ExportHistoryV1.id)).scalar() == 0:
            session.add_all([ExportHistoryV1(
                filename=f"legacy-{index:04d}.csv", created_by="sales" if index % 2 else "admin",
                row_count=100 + index, status="deleted" if index % 10 == 0 else "completed",
                created_at=f"2025-12-{1 + (index - 1) % 28:02d}T{(index - 1) % 24:02d}:00:00Z",
            ) for index in range(1, 251)])


def init_db():
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    migrate("0001_legacy")
    seed()
    migrate("head")


def current_user(authorization: str | None = Header(default=None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "missing bearer token")
    token = authorization.removeprefix("Bearer ")
    users = {"sales-token": {"username": "sales", "role": "user", "department": "sales"}, "admin-token": {"username": "admin", "role": "admin", "department": None}}
    if token not in users:
        raise HTTPException(401, "unknown bearer token")
    return users[token]


def utc_now():
    return datetime.now(timezone.utc).isoformat()
