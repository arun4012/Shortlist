from sqlalchemy import schema
from sqlalchemy.dialects import postgresql

from app import models  # noqa: F401 - register all ORM tables
from app.core.config import _resolve_database_url
from app.db.base import Base
from app.db.session import create_db_engine


def test_resolve_database_url_normalizes_postgres_scheme() -> None:
    raw = "postgres://user:pass@ep-example.neon.tech/neondb?sslmode=require"
    assert _resolve_database_url(raw) == (
        "postgresql://user:pass@ep-example.neon.tech/neondb?sslmode=require"
    )
    unchanged = "postgresql://user:pass@ep-example.neon.tech/neondb"
    assert _resolve_database_url(unchanged) == unchanged


def test_create_db_engine_enables_pool_pre_ping_for_postgres() -> None:
    pg_engine = create_db_engine("postgresql://user:pass@localhost:5432/careeros_dummy")
    try:
        assert pg_engine.dialect.name == "postgresql"
        assert pg_engine.pool._pre_ping is True
    finally:
        pg_engine.dispose()


def test_create_db_engine_sqlite_does_not_require_pool_pre_ping(tmp_path) -> None:
    sq_engine = create_db_engine(f"sqlite:///{(tmp_path / 'local.db').as_posix()}")
    try:
        assert sq_engine.dialect.name == "sqlite"
    finally:
        sq_engine.dispose()


def test_all_tables_compile_ddl_for_postgresql() -> None:
    pg_dialect = postgresql.dialect()
    table_names = set(Base.metadata.tables.keys())
    assert {
        "job_applications",
        "application_history",
        "resumes",
        "documents",
        "analysis_results",
        "interview_sessions",
        "interview_questions",
        "interview_answers",
        "ai_conversations",
        "ai_messages",
        "agent_workflow_runs",
        "learning_tasks",
    }.issubset(table_names)

    for table in Base.metadata.sorted_tables:
        ddl = str(schema.CreateTable(table).compile(dialect=pg_dialect))
        assert f"CREATE TABLE {table.name}" in ddl
