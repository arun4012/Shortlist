from datetime import date, timedelta
import json
from pathlib import Path
from typing import List

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy.orm import sessionmaker

from app.core.config import BACKEND_DIR
from app.db.session import create_db_engine
from app.models import AnalysisResult, JobApplication, LearningTask, Resume
from app.schemas.agent import ProposedLearningTask
from app.services.agent_tools import (
    READ_ONLY_TOOL_NAMES,
    WRITE_TOOL_NAMES,
    CareerAgentTools,
    ToolPermissionError,
)
from app.services.rag_store import RetrievedChunk, VectorStore
from app.services.text_chunker import TextChunk


class FakeVectorStore(VectorStore):
    def __init__(self, chunks: List[RetrievedChunk]) -> None:
        self._chunks = chunks

    def upsert_document_chunks(
        self,
        *,
        document_id: int,
        file_name: str,
        file_type: str,
        chunks: List[TextChunk],
    ) -> int:
        return len(chunks)

    def delete_document_chunks(self, document_id: int) -> None:
        return None

    def search(self, *, query: str, top_k: int = 4) -> List[RetrievedChunk]:
        return self._chunks[:top_k]


@pytest.fixture()
def tool_session(tmp_path: Path):
    db_path = tmp_path / "tools_test.db"
    database_url = f"sqlite:///{db_path.as_posix()}"
    alembic_config = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    alembic_config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(alembic_config, "head")

    engine = create_db_engine(database_url)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with TestingSession() as session:
        yield session
    engine.dispose()


def test_read_only_tools_scope_records_and_filter_rag(tool_session) -> None:
    today = date.today()
    active_job = JobApplication(
        company="Alpha Corp",
        job_title="GenAI Engineer",
        status="Interview",
        job_description="Build LangGraph workflows and RAG systems.",
        follow_up_date=today + timedelta(days=2),
    )
    rejected_job = JobApplication(
        company="Old Corp",
        job_title="Backend Engineer",
        status="Rejected",
    )
    resume_v1 = Resume(
        file_name="v1.pdf",
        file_path="resumes/v1.pdf",
        extracted_text="Old resume text",
        version=1,
    )
    resume_v2 = Resume(
        file_name="v2.pdf",
        file_path="resumes/v2.pdf",
        extracted_text="Latest resume with Python and FastAPI",
        version=2,
    )
    tool_session.add_all([active_job, rejected_job, resume_v1, resume_v2])
    tool_session.flush()

    tool_session.add(
        AnalysisResult(
            resume_id=resume_v2.id,
            job_application_id=active_job.id,
            analysis_type="resume_match",
            analysis_result=json.dumps(
                {
                    "resume_summary": "Python API engineer.",
                    "missing_skills": [{"skill": "Kubernetes", "evidence_level": "not_evidenced", "reason": "Missing"}],
                }
            ),
        )
    )
    tool_session.commit()

    fake_vs = FakeVectorStore(
        [
            RetrievedChunk(
                chunk_id="doc-1-chunk-0",
                document_id=1,
                file_name="notes.md",
                file_type="md",
                chunk_index=0,
                text="LangGraph uses state graphs.",
                relevance_score=0.82,
            ),
            RetrievedChunk(
                chunk_id="doc-2-chunk-0",
                document_id=2,
                file_name="other.txt",
                file_type="txt",
                chunk_index=0,
                text="Unrelated low score chunk.",
                relevance_score=0.10,
            ),
        ]
    )
    tools = CareerAgentTools(tool_session, vector_store=fake_vs)

    # No arbitrary SQL or shell tools exist in allowed list
    allowed = set(tools.allowed_tool_names())
    assert allowed == set(READ_ONLY_TOOL_NAMES) | set(WRITE_TOOL_NAMES)
    assert not any("sql" in name or "exec" in name or "shell" in name for name in allowed)

    active = tools.list_active_jobs()
    assert [j["company"] for j in active] == ["Alpha Corp"]

    follow_ups = tools.get_follow_ups()
    assert len(follow_ups) == 1
    assert follow_ups[0]["company"] == "Alpha Corp"

    details = tools.get_job_details(active_job.id)
    assert details is not None and "LangGraph" in details["job_description"]
    assert tools.get_job_details(9999) is None

    latest = tools.get_latest_resume()
    assert latest is not None and latest["version"] == 2

    analyses = tools.get_analysis_results(job_application_id=active_job.id)
    assert len(analyses) == 1
    assert analyses[0]["missing_skills"] == ["Kubernetes"]

    rag_hits = tools.search_career_knowledge(query="LangGraph", min_relevance=0.25)
    assert len(rag_hits) == 1
    assert rag_hits[0]["file_name"] == "notes.md"


def test_write_tool_blocks_unapproved_writes_and_saves_when_approved(tool_session) -> None:
    job = JobApplication(company="Northstar", job_title="AI Engineer", status="Applied")
    tool_session.add(job)
    tool_session.commit()

    tools = CareerAgentTools(tool_session)
    proposed = [
        ProposedLearningTask(
            title="Study Kubernetes probes",
            description="Practice liveness and readiness probe configs.",
            due_date=date.today() + timedelta(days=3),
        ),
        ProposedLearningTask(
            title="Build LangGraph sample",
            description="Implement an approval-paused workflow.",
        ),
    ]

    with pytest.raises(ToolPermissionError, match="Human approval"):
        tools.save_approved_learning_tasks(
            tasks=proposed,
            related_job_id=job.id,
            approved=False,
        )
    assert tool_session.query(LearningTask).all() == []

    saved = tools.save_approved_learning_tasks(
        tasks=proposed,
        related_job_id=job.id,
        approved=True,
    )
    assert len(saved) == 2
    assert all(task.status == "pending" for task in saved)
    assert all(task.related_job_id == job.id for task in saved)
