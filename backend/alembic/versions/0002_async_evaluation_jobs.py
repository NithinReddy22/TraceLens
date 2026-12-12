"""Add evaluation_jobs table and async run tracking columns

Revision ID: 0002_async_evaluation_jobs
Revises: 0001_initial
Create Date: 2026-12-12
"""

from alembic import op
import sqlalchemy as sa

revision = "0002_async_evaluation_jobs"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("evaluation_runs") as batch_op:
        batch_op.add_column(sa.Column("use_llm_judge", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.add_column(sa.Column("judge_provider_id", sa.String(length=36), nullable=True))

    with op.batch_alter_table("evaluation_results") as batch_op:
        batch_op.create_unique_constraint("uq_eval_result_run_case", ["run_id", "test_case_id"])

    op.create_table(
        "evaluation_jobs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("run_id", sa.String(length=36), sa.ForeignKey("evaluation_runs.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("worker_id", sa.String(length=64), nullable=True),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("concurrency", sa.Integer(), nullable=False, server_default="4"),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("metrics_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_eval_jobs_run_id", "evaluation_jobs", ["run_id"], unique=True)
    op.create_index("ix_eval_jobs_status", "evaluation_jobs", ["status"], unique=False)
    op.create_index("ix_eval_jobs_status_lease", "evaluation_jobs", ["status", "lease_expires_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_eval_jobs_status_lease", table_name="evaluation_jobs")
    op.drop_index("ix_eval_jobs_status", table_name="evaluation_jobs")
    op.drop_index("ix_eval_jobs_run_id", table_name="evaluation_jobs")
    op.drop_table("evaluation_jobs")

    with op.batch_alter_table("evaluation_results") as batch_op:
        batch_op.drop_constraint("uq_eval_result_run_case", type_="unique")

    with op.batch_alter_table("evaluation_runs") as batch_op:
        batch_op.drop_column("judge_provider_id")
        batch_op.drop_column("use_llm_judge")
