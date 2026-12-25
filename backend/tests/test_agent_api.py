from datetime import date, timedelta
from pathlib import Path
from typing import Generator, Type, TypeVar

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import BaseModel
import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1.agent import get_optional_llm_provider, get_required_llm_provider
from app.api.v1.analyzer import get_vector_store
from app.core.config import BACKEND_DIR, Settings
from app.db.session import create_db_engine, get_db
from app.main import create_app
from app.models import JobApplication, Resume
from app.services.llm_provider import LLMProvider, validate_structured_output

T = TypeVar("T", bound=BaseModel)


class StubAgentLLM(LLMProvider):
    provider_name = "stub"
    model_name = "stub-model"

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: Type[T],
    ) -> T:
        name = schema.__name__
        if name == "AgentReplyLLMOutput":
            return validate_structured_output(
                {"reply": "You have 1 active application (Meridian AI) and 1 pending follow-up."},
                schema,
            )
        if name == "JobDescriptionAnalysisOutput":
            return validate_structured_output(
                {
                    "summary": "GenAI role.",
                    "requirements": ["Python"],
                    "technical_skills": ["Python", "LangGraph"],
                    "experience_requirements": ["2+ years"],
                    "responsibilities": ["Build agents"],
                    "limitations": [],
                },
                schema,
            )
        if name == "ResumeMatchOutput":
            return validate_structured_output(
                {
                    "jd_extraction": {
                        "summary": "GenAI role.",
                        "requirements": ["Python"],
                        "technical_skills": ["Python", "LangGraph"],
                        "experience_requirements": ["2+ years"],
                        "responsibilities": ["Build agents"],
                        "limitations": [],
                    },
                    "resume_summary": "Python developer.",
                    "job_description_summary": "GenAI role.",
                    "matching_skills": [
                        {"skill": "Python", "evidence_level": "demonstrated_experience", "evidence": "APIs"}
                    ],
                    "missing_skills": [
                        {"skill": "LangGraph", "evidence_level": "not_evidenced", "reason": "Not listed"}
                    ],
                    "experience_alignment": "Partial.",
                    "relevant_keywords": ["Python", "LangGraph"],
                    "resume_improvement_suggestions": ["Add LangGraph demo."],
                    "interview_preparation_topics": ["HITL workflows"],
                    "analysis_limitations": [],
                },
                schema,
            )
        if name == "GeneratedQuestionsOutput":
            return validate_structured_output(
                {
                    "questions": [
                        {
                            "question": "How do HITL interrupts work?",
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
                    "learning_recommendations": ["Learn LangGraph"],
                    "preparation_plan": [
                        {"day": 1, "focus": "Graphs", "activities": ["Build StateGraph"]}
                    ],
                    "proposed_tasks": [
                        {"title": "Read LangGraph docs", "description": "Focus on interrupts."},
                        {"title": "Build demo workflow", "description": "Test approve/reject."},
                    ],
                },
                schema,
            )
        raise AssertionError(f"Unexpected schema {name}")


@pytest.fixture()
def agent_context(tmp_path: Path):
    db_path = tmp_path / "agent_api_test.db"
    database_url = f"sqlite:///{db_path.as_posix()}"
    alembic_config = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    alembic_config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(alembic_config, "head")

    engine = create_db_engine(database_url)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    app = create_app(
        settings=Settings(
            app_display_name="Test Agent Workspace",
            api_prefix="/api/v1",
            database_url=database_url,
            cors_origins=(),
            environment="test",
        )
    )

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    stub_llm = StubAgentLLM()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_vector_store] = lambda: None
    app.dependency_overrides[get_optional_llm_provider] = lambda: stub_llm
    app.dependency_overrides[get_required_llm_provider] = lambda: stub_llm

    with TestingSession() as db:
        job = JobApplication(
            company="Meridian AI",
            job_title="GenAI Engineer",
            status="Interview",
            job_description="Build LangGraph agents.",
            follow_up_date=date.today() + timedelta(days=1),
        )
        resume = Resume(
            file_name="resume.pdf",
            file_path="resumes/resume.pdf",
            extracted_text="Python API developer.",
            version=1,
        )
        db.add_all([job, resume])
        db.commit()
        job_id, resume_id = job.id, resume.id

    try:
        yield TestClient(app), app, job_id, resume_id
    finally:
        engine.dispose()


def test_agent_chat_persists_multi_turn_context_and_supports_offline_fallback(agent_context) -> None:
    client, app, _, _ = agent_context

    r1 = client.post("/api/v1/agent/chat", json={"message": "Show my active job applications."})
    assert r1.status_code == 200
    body1 = r1.json()
    convo_id = body1["conversation_id"]
    assert "list_active_jobs" in body1["tools_used"]

    r2 = client.post(
        "/api/v1/agent/chat",
        json={"conversation_id": convo_id, "message": "Show applications requiring follow-up."},
    )
    assert r2.status_code == 200
    assert r2.json()["conversation_id"] == convo_id
    assert "get_follow_ups" in r2.json()["tools_used"]

    convos = client.get("/api/v1/agent/conversations").json()
    assert len(convos) == 1
    detail = client.get(f"/api/v1/agent/conversations/{convo_id}").json()
    assert len(detail["messages"]) == 4

    # Deterministic offline fallback when no LLM provider is configured
    app.dependency_overrides[get_optional_llm_provider] = lambda: None
    offline = client.post("/api/v1/agent/chat", json={"message": "Show my active jobs"})
    assert offline.status_code == 200
    assert "Meridian AI" in offline.json()["assistant_message"]["message"]

    assert client.post("/api/v1/agent/chat", json={"message": "   "}).status_code == 422
    assert client.get("/api/v1/agent/conversations/9999").status_code == 404


def test_workflow_approve_reject_and_learning_tasks_lifecycle(agent_context) -> None:
    client, _, job_id, resume_id = agent_context

    # Start workflow -> pauses awaiting approval
    start_resp = client.post(
        "/api/v1/agent/workflows",
        json={"job_application_id": job_id, "resume_id": resume_id, "days": 7},
    )
    assert start_resp.status_code == 201
    wf = start_resp.json()
    wf_id = wf["id"]
    assert wf["workflow_status"] == "awaiting_approval"
    assert len(wf["result_data"]["proposed_tasks"]) == 2
    assert client.get("/api/v1/agent/tasks").json() == []

    # Approve first task only
    approve_resp = client.post(
        f"/api/v1/agent/workflows/{wf_id}/approve",
        json={"approved_task_indices": [0], "decision_note": "Looks good"},
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["workflow_status"] == "completed"

    # Re-approving returns 409 Conflict
    assert client.post(f"/api/v1/agent/workflows/{wf_id}/approve").status_code == 409

    tasks = client.get("/api/v1/agent/tasks").json()
    assert len(tasks) == 1
    task_id = tasks[0]["id"]
    assert tasks[0]["status"] == "pending"

    # Mark task completed
    patch_resp = client.patch(f"/api/v1/agent/tasks/{task_id}", json={"status": "completed"})
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "completed"
    assert patch_resp.json()["completed_at"] is not None

    # Second workflow rejected -> creates zero extra tasks
    wf2_id = client.post(
        "/api/v1/agent/workflows",
        json={"job_application_id": job_id, "resume_id": resume_id},
    ).json()["id"]
    reject_resp = client.post(f"/api/v1/agent/workflows/{wf2_id}/reject")
    assert reject_resp.status_code == 200
    assert reject_resp.json()["workflow_status"] == "rejected"
    assert len(client.get("/api/v1/agent/tasks").json()) == 1

    assert len(client.get("/api/v1/agent/workflows").json()) == 2
    assert client.get("/api/v1/agent/workflows/9999").status_code == 404
    assert client.patch("/api/v1/agent/tasks/9999", json={"status": "completed"}).status_code == 404
