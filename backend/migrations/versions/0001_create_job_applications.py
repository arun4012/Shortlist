"""Create job_applications and application_history tables.

Revision ID: 0001_create_job_applications
Revises:
Create Date: 2026-12-24 00:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_create_job_applications"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ALLOWED_STATUSES = (
    "'Saved', 'Applied', 'Assessment', 'Interview', "
    "'HR Discussion', 'Offer', 'Rejected', 'Withdrawn'"
)


def upgrade() -> None:
    op.create_table(
        "job_applications",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company", sa.String(length=200), nullable=False),
        sa.Column("job_title", sa.String(length=200), nullable=False),
        sa.Column("job_description", sa.Text(), nullable=True),
        sa.Column("location", sa.String(length=200), nullable=True),
        sa.Column("job_url", sa.String(length=500), nullable=True),
        sa.Column("employment_type", sa.String(length=100), nullable=True),
        sa.Column("experience_required", sa.String(length=100), nullable=True),
        sa.Column("current_ctc", sa.String(length=100), nullable=True),
        sa.Column("expected_ctc", sa.String(length=100), nullable=True),
        sa.Column("offered_ctc", sa.String(length=100), nullable=True),
        sa.Column("status", sa.String(length=32), server_default="Saved", nullable=False),
        sa.Column("applied_on", sa.Date(), nullable=True),
        sa.Column("recruiter_name", sa.String(length=200), nullable=True),
        sa.Column("recruiter_email", sa.String(length=254), nullable=True),
        sa.Column("interview_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("follow_up_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(f"status IN ({_ALLOWED_STATUSES})", name="ck_job_applications_status"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_job_applications_company", "job_applications", ["company"])
    op.create_index("ix_job_applications_job_title", "job_applications", ["job_title"])
    op.create_index("ix_job_applications_status", "job_applications", ["status"])
    op.create_index("ix_job_applications_applied_on", "job_applications", ["applied_on"])
    op.create_index("ix_job_applications_follow_up_date", "job_applications", ["follow_up_date"])
    op.create_index("ix_job_applications_interview_date", "job_applications", ["interview_date"])

    op.create_table(
        "application_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_application_id", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("previous_status", sa.String(length=32), nullable=True),
        sa.Column("new_status", sa.String(length=32), nullable=True),
        sa.Column("summary", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            f"previous_status IS NULL OR previous_status IN ({_ALLOWED_STATUSES})",
            name="ck_application_history_previous_status",
        ),
        sa.CheckConstraint(
            f"new_status IS NULL OR new_status IN ({_ALLOWED_STATUSES})",
            name="ck_application_history_new_status",
        ),
        sa.ForeignKeyConstraint(["job_application_id"], ["job_applications.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_application_history_job_application_id",
        "application_history",
        ["job_application_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_application_history_job_application_id", table_name="application_history")
    op.drop_table("application_history")

    op.drop_index("ix_job_applications_interview_date", table_name="job_applications")
    op.drop_index("ix_job_applications_follow_up_date", table_name="job_applications")
    op.drop_index("ix_job_applications_applied_on", table_name="job_applications")
    op.drop_index("ix_job_applications_status", table_name="job_applications")
    op.drop_index("ix_job_applications_job_title", table_name="job_applications")
    op.drop_index("ix_job_applications_company", table_name="job_applications")
    op.drop_table("job_applications")
