"""Create Module 2 AI Career Analyzer tables.

Revision ID: 0002_create_analyzer_tables
Revises: 0001_create_job_applications
Create Date: 2026-12-25 00:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_create_analyzer_tables"
down_revision: Union[str, None] = "0001_create_job_applications"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "resumes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_path", sa.String(length=500), nullable=False),
        sa.Column("extracted_text", sa.Text(), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("file_path"),
    )
    op.create_index("ix_resumes_uploaded_at", "resumes", ["uploaded_at"])

    op.create_table(
        "documents",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_type", sa.String(length=32), nullable=False),
        sa.Column("file_path", sa.String(length=500), nullable=False),
        sa.Column("extracted_text", sa.Text(), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("file_type IN ('pdf', 'docx', 'txt', 'md')", name="ck_documents_file_type"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("file_path"),
    )
    op.create_index("ix_documents_uploaded_at", "documents", ["uploaded_at"])

    op.create_table(
        "analysis_results",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("resume_id", sa.Integer(), nullable=True),
        sa.Column("job_application_id", sa.Integer(), nullable=True),
        sa.Column("analysis_type", sa.String(length=64), nullable=False),
        sa.Column("analysis_result", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["job_application_id"], ["job_applications.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["resume_id"], ["resumes.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_analysis_results_resume_id", "analysis_results", ["resume_id"])
    op.create_index(
        "ix_analysis_results_job_application_id",
        "analysis_results",
        ["job_application_id"],
    )
    op.create_index("ix_analysis_results_analysis_type", "analysis_results", ["analysis_type"])
    op.create_index("ix_analysis_results_created_at", "analysis_results", ["created_at"])

    op.create_table(
        "interview_sessions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_application_id", sa.Integer(), nullable=True),
        sa.Column("session_type", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["job_application_id"], ["job_applications.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_interview_sessions_job_application_id",
        "interview_sessions",
        ["job_application_id"],
    )
    op.create_index("ix_interview_sessions_created_at", "interview_sessions", ["created_at"])

    op.create_table(
        "interview_questions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("difficulty", sa.String(length=32), nullable=False),
        sa.CheckConstraint(
            "category IN ('technical', 'behavioural', 'scenario', 'skill_gap')",
            name="ck_interview_questions_category",
        ),
        sa.CheckConstraint(
            "difficulty IN ('easy', 'medium', 'hard')",
            name="ck_interview_questions_difficulty",
        ),
        sa.ForeignKeyConstraint(["session_id"], ["interview_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_interview_questions_session_id", "interview_questions", ["session_id"])

    op.create_table(
        "interview_answers",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("question_id", sa.Integer(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("feedback", sa.Text(), nullable=False),
        sa.Column("evaluation_score", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "evaluation_score IS NULL OR (evaluation_score >= 1 AND evaluation_score <= 5)",
            name="ck_interview_answers_evaluation_score",
        ),
        sa.ForeignKeyConstraint(["question_id"], ["interview_questions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_interview_answers_question_id", "interview_answers", ["question_id"])


def downgrade() -> None:
    op.drop_index("ix_interview_answers_question_id", table_name="interview_answers")
    op.drop_table("interview_answers")

    op.drop_index("ix_interview_questions_session_id", table_name="interview_questions")
    op.drop_table("interview_questions")

    op.drop_index("ix_interview_sessions_created_at", table_name="interview_sessions")
    op.drop_index("ix_interview_sessions_job_application_id", table_name="interview_sessions")
    op.drop_table("interview_sessions")

    op.drop_index("ix_analysis_results_created_at", table_name="analysis_results")
    op.drop_index("ix_analysis_results_analysis_type", table_name="analysis_results")
    op.drop_index("ix_analysis_results_job_application_id", table_name="analysis_results")
    op.drop_index("ix_analysis_results_resume_id", table_name="analysis_results")
    op.drop_table("analysis_results")

    op.drop_index("ix_documents_uploaded_at", table_name="documents")
    op.drop_table("documents")

    op.drop_index("ix_resumes_uploaded_at", table_name="resumes")
    op.drop_table("resumes")
