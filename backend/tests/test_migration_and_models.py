from pathlib import Path

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.config import BACKEND_DIR
from app.db.session import create_db_engine
from app.models import ApplicationHistory, ApplicationStatus, JobApplication


def _make_alembic_config(database_url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.set_main_option("sqlalchemy.url", database_url)
    return config


def test_migration_upgrade_and_downgrade_cycle(tmp_path: Path) -> None:
    db_path = tmp_path / "migration_test.db"
    database_url = f"sqlite:///{db_path.as_posix()}"
    alembic_config = _make_alembic_config(database_url)

    command.upgrade(alembic_config, "head")
    engine = create_db_engine(database_url)
    try:
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        assert "job_applications" in tables
        assert "application_history" in tables

        job_columns = {column["name"] for column in inspector.get_columns("job_applications")}
        expected_columns = {
            "id",
            "company",
            "job_title",
            "job_description",
            "location",
            "job_url",
            "employment_type",
            "experience_required",
            "current_ctc",
            "expected_ctc",
            "offered_ctc",
            "status",
            "applied_on",
            "recruiter_name",
            "recruiter_email",
            "interview_date",
            "follow_up_date",
            "notes",
            "created_at",
            "updated_at",
        }
        assert expected_columns.issubset(job_columns)

        job_indexes = {index["name"] for index in inspector.get_indexes("job_applications")}
        assert "ix_job_applications_company" in job_indexes
        assert "ix_job_applications_job_title" in job_indexes
        assert "ix_job_applications_status" in job_indexes
        assert "ix_job_applications_applied_on" in job_indexes
    finally:
        engine.dispose()

    command.downgrade(alembic_config, "base")
    engine = create_db_engine(database_url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert "job_applications" not in tables
        assert "application_history" not in tables
    finally:
        engine.dispose()


def test_model_constraints_and_cascade_delete(tmp_path: Path) -> None:
    db_path = tmp_path / "models_test.db"
    database_url = f"sqlite:///{db_path.as_posix()}"
    command.upgrade(_make_alembic_config(database_url), "head")

    engine = create_db_engine(database_url)
    Session = sessionmaker(bind=engine, expire_on_commit=False)

    try:
        with Session() as session:
            job = JobApplication(
                company="Example Corp",
                job_title="Backend Engineer",
                experience_required="3+ years",
            )
            job.history_entries.append(
                ApplicationHistory(
                    event_type="created",
                    previous_status=None,
                    new_status=ApplicationStatus.SAVED.value,
                    summary="Application saved",
                )
            )
            session.add(job)
            session.commit()

            assert job.status == ApplicationStatus.SAVED.value
            assert job.id is not None
            job_id = job.id

        # Invalid status rejected by DB CHECK constraint
        with Session() as session:
            bad_job = JobApplication(
                company="Bad Status Inc",
                job_title="QA Engineer",
                status="NotAValidStatus",
            )
            session.add(bad_job)
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

        # Deleting job cascades to application_history via FK ON DELETE CASCADE
        with Session() as session:
            saved_job = session.get(JobApplication, job_id)
            assert saved_job is not None
            assert len(saved_job.history_entries) == 1
            session.delete(saved_job)
            session.commit()

        with Session() as session:
            remaining_history = session.query(ApplicationHistory).all()
            assert remaining_history == []
    finally:
        engine.dispose()
