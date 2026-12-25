from pathlib import Path

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.config import BACKEND_DIR
from app.db.session import create_db_engine
from app.models import (
    AnalysisResult,
    Document,
    InterviewAnswer,
    InterviewQuestion,
    InterviewSession,
    JobApplication,
    Resume,
)


def _make_alembic_config(database_url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.set_main_option("sqlalchemy.url", database_url)
    return config


def test_analyzer_migration_upgrade_and_downgrade(tmp_path: Path) -> None:
    db_path = tmp_path / "analyzer_migration.db"
    database_url = f"sqlite:///{db_path.as_posix()}"
    alembic_config = _make_alembic_config(database_url)

    command.upgrade(alembic_config, "head")
    engine = create_db_engine(database_url)
    try:
        tables = set(inspect(engine).get_table_names())
        expected = {
            "job_applications",
            "application_history",
            "resumes",
            "documents",
            "analysis_results",
            "interview_sessions",
            "interview_questions",
            "interview_answers",
        }
        assert expected.issubset(tables)
    finally:
        engine.dispose()

    command.downgrade(alembic_config, "0001_create_job_applications")
    engine = create_db_engine(database_url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert "job_applications" in tables
        assert "resumes" not in tables
        assert "documents" not in tables
        assert "analysis_results" not in tables
        assert "interview_sessions" not in tables
        assert "interview_questions" not in tables
        assert "interview_answers" not in tables
    finally:
        engine.dispose()


def test_analyzer_constraints_set_null_and_cascades(tmp_path: Path) -> None:
    db_path = tmp_path / "analyzer_models.db"
    database_url = f"sqlite:///{db_path.as_posix()}"
    command.upgrade(_make_alembic_config(database_url), "head")

    engine = create_db_engine(database_url)
    Session = sessionmaker(bind=engine, expire_on_commit=False)

    try:
        with Session() as session:
            job = JobApplication(company="Example Corp", job_title="AI Engineer")
            resume = Resume(
                file_name="resume.pdf",
                file_path="resumes/dummy-1.pdf",
                extracted_text="Dummy resume text.",
                version=1,
            )
            doc = Document(
                file_name="notes.md",
                file_type="md",
                file_path="documents/dummy-1.md",
                extracted_text="Dummy career notes.",
            )
            session.add_all([job, resume, doc])
            session.flush()

            analysis = AnalysisResult(
                resume_id=resume.id,
                job_application_id=job.id,
                analysis_type="resume_match",
                analysis_result='{"summary":"ok"}',
            )
            interview = InterviewSession(
                job_application_id=job.id,
                session_type="mixed",
            )
            question = InterviewQuestion(
                question="Explain dependency injection.",
                category="technical",
                difficulty="medium",
            )
            question.answers.append(
                InterviewAnswer(
                    answer="Pass collaborators explicitly.",
                    feedback='{"strengths":["clear"]}',
                    evaluation_score=4,
                )
            )
            interview.questions.append(question)
            session.add_all([analysis, interview])
            session.commit()

            analysis_id = analysis.id
            resume_id = resume.id
            job_id = job.id
            interview_id = interview.id

        # Invalid document file_type rejected by CHECK constraint
        with Session() as session:
            session.add(
                Document(
                    file_name="bad.exe",
                    file_type="exe",
                    file_path="documents/bad.exe",
                    extracted_text="nope",
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

        # Invalid evaluation_score rejected by CHECK constraint
        with Session() as session:
            q = session.query(InterviewQuestion).first()
            assert q is not None
            session.add(
                InterviewAnswer(
                    question_id=q.id,
                    answer="Test",
                    feedback="{}",
                    evaluation_score=6,
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

        # Deleting Resume and JobApplication sets analysis foreign keys to NULL
        with Session() as session:
            session.delete(session.get(Resume, resume_id))
            session.delete(session.get(JobApplication, job_id))
            session.commit()

        with Session() as session:
            saved_analysis = session.get(AnalysisResult, analysis_id)
            assert saved_analysis is not None
            assert saved_analysis.resume_id is None
            assert saved_analysis.job_application_id is None

        # Deleting InterviewSession cascades questions and answers
        with Session() as session:
            session.delete(session.get(InterviewSession, interview_id))
            session.commit()

        with Session() as session:
            assert session.query(InterviewQuestion).all() == []
            assert session.query(InterviewAnswer).all() == []
    finally:
        engine.dispose()
