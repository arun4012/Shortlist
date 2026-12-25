from pathlib import Path

from alembic import command
from alembic.config import Config
from pydantic import ValidationError
import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.config import BACKEND_DIR, build_settings
from app.db.session import create_db_engine
from app.models import (
    AgentWorkflowRun,
    AiConversation,
    AiMessage,
    JobApplication,
    LearningTask,
)
from app.schemas.agent import (
    AgentChatRequest,
    LearningTaskStatusUpdate,
    WorkflowStartRequest,
)


def _make_alembic_config(database_url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.set_main_option("sqlalchemy.url", database_url)
    return config


def test_agent_migration_upgrade_and_downgrade(tmp_path: Path) -> None:
    db_path = tmp_path / "agent_migration.db"
    database_url = f"sqlite:///{db_path.as_posix()}"
    alembic_config = _make_alembic_config(database_url)

    command.upgrade(alembic_config, "head")
    engine = create_db_engine(database_url)
    try:
        tables = set(inspect(engine).get_table_names())
        expected = {
            "ai_conversations",
            "ai_messages",
            "agent_workflow_runs",
            "learning_tasks",
        }
        assert expected.issubset(tables)
    finally:
        engine.dispose()

    command.downgrade(alembic_config, "0002_create_analyzer_tables")
    engine = create_db_engine(database_url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert "resumes" in tables
        assert "ai_conversations" not in tables
        assert "ai_messages" not in tables
        assert "agent_workflow_runs" not in tables
        assert "learning_tasks" not in tables
    finally:
        engine.dispose()


def test_agent_model_constraints_cascades_and_set_null(tmp_path: Path) -> None:
    db_path = tmp_path / "agent_models.db"
    database_url = f"sqlite:///{db_path.as_posix()}"
    command.upgrade(_make_alembic_config(database_url), "head")

    engine = create_db_engine(database_url)
    Session = sessionmaker(bind=engine, expire_on_commit=False)

    try:
        with Session() as session:
            job = JobApplication(company="Example Corp", job_title="AI Engineer")
            convo = AiConversation(title="Prep Chat")
            convo.messages.append(AiMessage(role="user", message="Show my active jobs."))
            convo.messages.append(AiMessage(role="assistant", message="Here are your active jobs."))
            run = AgentWorkflowRun(
                workflow_type="job_opportunity_preparation",
                workflow_status="awaiting_approval",
                input_data='{"job_application_id": 1}',
            )
            session.add_all([job, convo, run])
            session.flush()

            task = LearningTask(
                title="Practice system design",
                description="Review caching and indexing.",
                related_job_id=job.id,
            )
            session.add(task)
            session.commit()

            convo_id, job_id, task_id = convo.id, job.id, task.id
            assert task.status == "pending"

        # Invalid role rejected
        with Session() as session:
            session.add(AiMessage(conversation_id=convo_id, role="invalid", message="nope"))
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

        # Invalid workflow status rejected
        with Session() as session:
            session.add(
                AgentWorkflowRun(
                    workflow_type="job_opportunity_preparation",
                    workflow_status="mystery",
                    input_data="{}",
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

        # Invalid learning task status rejected
        with Session() as session:
            session.add(LearningTask(title="Bad", status="archived"))
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

        # Deleting conversation cascades messages
        with Session() as session:
            session.delete(session.get(AiConversation, convo_id))
            session.commit()
        with Session() as session:
            assert session.query(AiMessage).all() == []

        # Deleting job sets learning_tasks.related_job_id to NULL
        with Session() as session:
            session.delete(session.get(JobApplication, job_id))
            session.commit()
        with Session() as session:
            saved_task = session.get(LearningTask, task_id)
            assert saved_task is not None
            assert saved_task.related_job_id is None
    finally:
        engine.dispose()


def test_agent_config_and_schema_validation(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("AGENT_MAX_RETRIES", "3")
    settings = build_settings(env_file=tmp_path / "missing.env")
    assert settings.agent_max_retries == 3

    chat = AgentChatRequest(message="  Show follow-ups  ")
    assert chat.message == "Show follow-ups"

    with pytest.raises(ValidationError):
        AgentChatRequest(message="   ")

    with pytest.raises(ValidationError):
        WorkflowStartRequest(job_application_id=None, job_description="  ")

    req = WorkflowStartRequest(job_description="FastAPI role", days=7)
    assert req.workflow_type == "job_opportunity_preparation"

    assert LearningTaskStatusUpdate(status="completed").status == "completed"
    with pytest.raises(ValidationError):
        LearningTaskStatusUpdate(status="done")
