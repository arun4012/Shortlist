from pathlib import Path
from typing import Any, List, Type, TypeVar

from alembic import command
from alembic.config import Config
from pydantic import BaseModel
import pytest
from sqlalchemy.orm import sessionmaker

from app.core.config import BACKEND_DIR
from app.db.session import create_db_engine
from app.models import AgentWorkflowRun, JobApplication, LearningTask, Resume
from app.schemas.agent import WorkflowApprovalRequest, WorkflowStartRequest
from app.services.agent_tools import CareerAgentTools
from app.services.agent_workflow import JobPreparationWorkflowService, WorkflowConflictError
from app.services.llm_provider import LLMProvider, LLMProviderError, validate_structured_output
from app.services.rag_store import RetrievedChunk, VectorStore
from app.services.text_chunker import TextChunk

T = TypeVar("T", bound=BaseModel)


class StubWorkflowLLM(LLMProvider):
    provider_name = "stub"
    model_name = "stub-model"

    def __init__(self, fail_times_first: int = 0, always_fail: bool = False) -> None:
        self._fail_times_first = fail_times_first
        self._always_fail = always_fail
        self.calls = 0

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: Type[T],
    ) -> T:
        self.calls += 1
        if self._always_fail:
            raise LLMProviderError("Transient upstream outage")
        if self._fail_times_first > 0:
            self._fail_times_first -= 1
            raise LLMProviderError("Temporary rate limit")

        name = schema.__name__
        if name == "JobDescriptionAnalysisOutput":
            return validate_structured_output(
                {
                    "summary": "GenAI role building LangGraph workflows.",
                    "requirements": ["Python", "LangGraph"],
                    "technical_skills": ["Python", "FastAPI", "LangGraph"],
                    "experience_requirements": ["2+ years"],
                    "responsibilities": ["Build agent workflows"],
                    "limitations": [],
                },
                schema,
            )
        if name == "ResumeMatchOutput":
            return validate_structured_output(
                {
                    "jd_extraction": {
                        "summary": "GenAI role.",
                        "requirements": ["Python", "LangGraph"],
                        "technical_skills": ["Python", "LangGraph"],
                        "experience_requirements": ["2+ years"],
                        "responsibilities": ["Build agent workflows"],
                        "limitations": [],
                    },
                    "resume_summary": "Python backend engineer.",
                    "job_description_summary": "GenAI agent role.",
                    "matching_skills": [
                        {
                            "skill": "Python",
                            "evidence_level": "demonstrated_experience",
                            "evidence": "Built APIs.",
                        }
                    ],
                    "missing_skills": [
                        {
                            "skill": "LangGraph",
                            "evidence_level": "not_evidenced",
                            "reason": "Not listed.",
                        }
                    ],
                    "experience_alignment": "Partial alignment.",
                    "relevant_keywords": ["Python", "LangGraph"],
                    "resume_improvement_suggestions": ["Add workflow project details."],
                    "interview_preparation_topics": ["Human-in-the-loop interrupts"],
                    "analysis_limitations": [],
                },
                schema,
            )
        if name == "GeneratedQuestionsOutput":
            return validate_structured_output(
                {
                    "questions": [
                        {
                            "question": "How do interrupts preserve state in LangGraph?",
                            "category": "skill_gap",
                            "difficulty": "medium",
                        }
                    ]
                },
                schema,
            )
        if name == "PreparationPlanLLMOutput":
            return validate_structured_output(
                {
                    "learning_recommendations": ["Study LangGraph checkpointing"],
                    "preparation_plan": [
                        {
                            "day": 1,
                            "focus": "LangGraph Basics",
                            "activities": ["Build a 2-node StateGraph"],
                        }
                    ],
                    "proposed_tasks": [
                        {
                            "title": "Build a StateGraph demo",
                            "description": "Practice conditional edges and state.",
                        },
                        {
                            "title": "Review HITL interrupts",
                            "description": "Test approve and reject paths.",
                        },
                    ],
                },
                schema,
            )
        raise AssertionError(f"Unexpected schema: {name}")


class StaticVectorStore(VectorStore):
    def upsert_document_chunks(
        self,
        *,
        document_id: int,
        file_name: str,
        file_type: str,
        chunks: List[TextChunk],
    ) -> int:
        return 0

    def delete_document_chunks(self, document_id: int) -> None:
        return None

    def search(self, *, query: str, top_k: int = 4) -> List[RetrievedChunk]:
        return [
            RetrievedChunk(
                chunk_id="doc-1-chunk-0",
                document_id=1,
                file_name="agent_notes.md",
                file_type="md",
                chunk_index=0,
                text="Always gate writes behind human approval.",
                relevance_score=0.91,
            )
        ]


@pytest.fixture()
def workflow_db(tmp_path: Path):
    db_path = tmp_path / "workflow_test.db"
    database_url = f"sqlite:///{db_path.as_posix()}"
    alembic_config = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    alembic_config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(alembic_config, "head")

    engine = create_db_engine(database_url)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with TestingSession() as db:
        job = JobApplication(
            company="Meridian AI",
            job_title="GenAI Engineer",
            job_description="Build LangGraph workflows with Python and FastAPI.",
        )
        resume = Resume(
            file_name="resume.pdf",
            file_path="resumes/resume.pdf",
            extracted_text="Python FastAPI backend engineer.",
            version=1,
        )
        db.add_all([job, resume])
        db.commit()
        job_id, resume_id = job.id, resume.id

    try:
        yield TestingSession, job_id, resume_id
    finally:
        engine.dispose()


def test_workflow_pauses_survives_restart_and_saves_approved_tasks(workflow_db) -> None:
    TestingSession, job_id, resume_id = workflow_db

    # First service instance starts and pauses at human approval
    with TestingSession() as db:
        service1 = JobPreparationWorkflowService(
            db=db,
            tools=CareerAgentTools(db, vector_store=StaticVectorStore()),
            llm_provider=StubWorkflowLLM(),
        )
        run = service1.start_workflow(
            WorkflowStartRequest(job_application_id=job_id, resume_id=resume_id, days=7)
        )
        assert run.workflow_status == "awaiting_approval"
        assert db.query(LearningTask).all() == []
        run_id = run.id

    # Simulate process restart with a brand-new service instance (empty MemorySaver!)
    with TestingSession() as db:
        service2 = JobPreparationWorkflowService(
            db=db,
            tools=CareerAgentTools(db, vector_store=StaticVectorStore()),
            llm_provider=StubWorkflowLLM(),
        )
        completed = service2.approve_workflow(
            run_id,
            WorkflowApprovalRequest(approved_task_indices=[0], decision_note="Start with demo"),
        )
        assert completed is not None
        assert completed.workflow_status == "completed"
        assert completed.completed_at is not None

        tasks = db.query(LearningTask).all()
        assert len(tasks) == 1
        assert tasks[0].title == "Build a StateGraph demo"
        assert tasks[0].related_job_id == job_id

        # Second approval attempt raises conflict
        with pytest.raises(WorkflowConflictError):
            service2.approve_workflow(run_id)


def test_workflow_reject_creates_no_learning_tasks(workflow_db) -> None:
    TestingSession, job_id, resume_id = workflow_db
    with TestingSession() as db:
        service = JobPreparationWorkflowService(
            db=db,
            tools=CareerAgentTools(db),
            llm_provider=StubWorkflowLLM(),
        )
        run = service.start_workflow(
            WorkflowStartRequest(job_application_id=job_id, resume_id=resume_id)
        )
        assert run.workflow_status == "awaiting_approval"

        rejected = service.reject_workflow(
            run.id,
            WorkflowApprovalRequest(decision_note="Not prioritizing this role right now"),
        )
        assert rejected is not None
        assert rejected.workflow_status == "rejected"
        assert db.query(LearningTask).all() == []


def test_workflow_retries_transient_error_and_marks_permanent_failure(workflow_db) -> None:
    TestingSession, job_id, resume_id = workflow_db

    # Succeeds when first call fails transiently
    with TestingSession() as db:
        flaky_llm = StubWorkflowLLM(fail_times_first=1)
        service = JobPreparationWorkflowService(
            db=db,
            tools=CareerAgentTools(db),
            llm_provider=flaky_llm,
            max_retries=2,
        )
        run = service.start_workflow(
            WorkflowStartRequest(job_application_id=job_id, resume_id=resume_id)
        )
        assert run.workflow_status == "awaiting_approval"
        assert flaky_llm.calls >= 5

    # Fails cleanly when upstream permanently fails
    with TestingSession() as db:
        broken_llm = StubWorkflowLLM(always_fail=True)
        service = JobPreparationWorkflowService(
            db=db,
            tools=CareerAgentTools(db),
            llm_provider=broken_llm,
            max_retries=2,
        )
        failed = service.start_workflow(
            WorkflowStartRequest(job_application_id=job_id, resume_id=resume_id)
        )
        assert failed.workflow_status == "failed"
        assert failed.completed_at is not None
        assert "Transient upstream outage" in (failed.result_data or "")
        assert broken_llm.calls == 2
