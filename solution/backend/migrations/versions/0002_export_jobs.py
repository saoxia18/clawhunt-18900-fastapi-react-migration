from alembic import op
import sqlalchemy as sa

revision = "0002_export_jobs"
down_revision = "0001_legacy"


def upgrade():
    op.create_table(
        "export_jobs",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("legacy_id", sa.Integer(), unique=True, nullable=True),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("requested_department", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=True),
        sa.Column("file_path", sa.String(), nullable=True),
        sa.Column("error", sa.String(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
    )
    op.execute("""
        INSERT INTO export_jobs
        (id, legacy_id, filename, created_by, requested_department, status, row_count, created_at, updated_at)
        SELECT lower(hex(randomblob(16))), id, filename, created_by, NULL, status, row_count, created_at, created_at
        FROM export_history_v1
    """)
    op.create_index("ix_export_jobs_status", "export_jobs", ["status"])


def downgrade():
    op.drop_index("ix_export_jobs_status", table_name="export_jobs")
    op.drop_table("export_jobs")
