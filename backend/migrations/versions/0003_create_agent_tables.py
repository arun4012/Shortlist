"""Create Module 3 Career AI Agent tables.

Revision ID: 0003_create_agent_tables
Revises: 0002_create_analyzer_tables
Create Date: 2026-12-25 00:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_create_agent_tables"
down_revision: Union[str, None] = "0002_create_analyzer_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ai_conversations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_conversations_updated_at", "ai_conversations", ["updated_at"])

    op.create_table(
        "ai_messages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('user', 'assistant', 'system')", name="ck_ai_messages_role"),
        sa.ForeignKeyConstraint(["conversation_id"], ["ai_conversations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_messages_conversation_id", "ai_messages", ["conversation_id"])

    op.create_table(
        "agent_workflow_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("workflow_type", sa.String(length=64), nullable=False),
        sa.Column("workflow_status", sa.String(length=32), server_default="pending", nullable=False),
        sa.Column("input_data", sa.Text(), nullable=False),
        sa.Column("result_data", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "workflow_status IN ('pending', 'running', 'awaiting_approval', 'approved', "
            "'rejected', 'completed', 'failed')",
            name="ck_agent_workflow_runs_status",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_workflow_runs_workflow_type", "agent_workflow_runs", ["workflow_type"])
    op.create_index(
        "ix_agent_workflow_runs_workflow_status",
        "agent_workflow_runs",
        ["workflow_status"],
    )
    op.create_index("ix_agent_workflow_runs_created_at", "agent_workflow_runs", ["created_at"])

    op.create_table(
        "learning_tasks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("related_job_id", sa.Integer(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=32), server_default="pending", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'in_progress', 'completed')",
            name="ck_learning_tasks_status",
        ),
        sa.ForeignKeyConstraint(["related_job_id"], ["job_applications.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_learning_tasks_related_job_id", "learning_tasks", ["related_job_id"])
    op.create_index("ix_learning_tasks_status", "learning_tasks", ["status"])
    op.create_index("ix_learning_tasks_due_date", "learning_tasks", ["due_date"])


def downgrade() -> None:
    op.drop_index("ix_learning_tasks_due_date", table_name="learning_tasks")
    op.drop_index("ix_learning_tasks_status", table_name="learning_tasks")
    op.drop_index("ix_learning_tasks_related_job_id", table_name="learning_tasks")
    op.drop_table("learning_tasks")

    op.drop_index("ix_agent_workflow_runs_created_at", table_name="agent_workflow_runs")
    op.drop_index("ix_agent_workflow_runs_workflow_status", table_name="agent_workflow_runs")
    op.drop_index("ix_agent_workflow_runs_workflow_type", table_name="agent_workflow_runs")
    op.drop_table("agent_workflow_runs")

    op.drop_index("ix_ai_messages_conversation_id", table_name="ai_messages")
    op.drop_table("ai_messages")

    op.drop_index("ix_ai_conversations_updated_at", table_name="ai_conversations")
    op.drop_table("ai_conversations")
