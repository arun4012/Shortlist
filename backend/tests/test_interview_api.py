import json
from pathlib import Path
from typing import Any, Generator, List, Type, TypeVar

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import BaseModel
import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1.analyzer import get_file_storage, get_llm_provider
from app.core.config import BACKEND_DIR, Settings
from app.db.session import create_db_engine, get_db
from app.main import create_app
from app.models import AnalysisResult, JobApplication, Resume
from app.services.file_storage import LocalFileStorage
from app.services.llm_provider import LLMProvider, validate_structured_output

T = TypeVar("T", bound=BaseModel)


class SequencedStubLLM(LLMProvider):
    provider_name = "stub"
    model_name = "stub-model"

    def __init__(self, responses: List[Any]) -> None:
        self._responses = list(responses)
        self.user_prompts: List[str] = []

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: Type[T],
    ) -> T:
        self.user_prompts.append(user_prompt)
        payload = self._responses.pop(0)
        return validate_structured_output(payload, schema)


def _sample_questions_payload() -> dict:
    return {
        "questions": [
            {
                "question": "How do you structure validation in FastAPI endpoints?",
                "category": "technical",
                "difficulty": "medium",
            },
            {
                "question": "Describe a time you resolved a production ambiguity with a teammate.",
                "category": "behavioural",
                "difficulty": "medium",
            },
            {
                "question": "A service latency spikes after adding an index. How do you diagnose it?",
                "category": "scenario",
                "difficulty": "hard",
            },
            {
                "question": "Explain how Kubernetes liveness and readiness probes differ.",
                "category": "skill_gap",
                "difficulty": "easy",
            },
        ]
    }


def _sample_evaluation_payload() -> dict:
    criterion = {
        "assessment": "Solid explanation grounded in practical usage.",
        "strengths": ["Directly answers the prompt"],
        "weaknesses": ["Could mention one concrete trade-off"],
    }
    return {
        "relevance": criterion,
        "technical_accuracy": criterion,
        "clarity": criterion,
        "completeness": criterion,
        "practical_knowledge": criterion,
        "strengths": ["Clear Pydantic-first design explanation"],
        "weaknesses": ["Missed error status code details"],
        "improvement_suggestions": ["Include how 422 errors map to frontend validation."],
        "evaluation_score": 4,
    }


@pytest.fixture()
def interview_context(tmp_path: Path):
    db_path = tmp_path / "interview_test.db"
    upload_dir = tmp_path / "uploads"
    database_url = f"sqlite:///{db_path.as_posix()}"

    alembic_config = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    alembic_config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(alembic_config, "head")

    engine = create_db_engine(database_url)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    storage = LocalFileStorage(base_dir=upload_dir, max_size_mb=1)
    stub_llm = SequencedStubLLM([_sample_questions_payload(), _sample_evaluation_payload()])

    app = create_app(
        settings=Settings(
            app_display_name="Test Interview Workspace",
            api_prefix="/api/v1",
            database_url=database_url,
            cors_origins=(),
            environment="test",
            upload_dir=str(upload_dir),
            max_upload_size_mb=1,
        )
    )

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_file_storage] = lambda: storage
    app.dependency_overrides[get_llm_provider] = lambda: stub_llm

    with TestingSession() as db:
        job = JobApplication(
            company="Northstar Corp",
            job_title="Backend Engineer",
            job_description="Build FastAPI APIs and deploy on Kubernetes.",
        )
        resume = Resume(
            file_name="dummy.pdf",
            file_path="resumes/dummy.pdf",
            extracted_text="Built FastAPI services.",
            version=1,
        )
        db.add_all([job, resume])
        db.flush()
        analysis = AnalysisResult(
            resume_id=resume.id,
            job_application_id=job.id,
            analysis_type="resume_match",
            analysis_result=json.dumps(
                {
                    "jd_extraction": {
                        "summary": "Backend role",
                        "requirements": [],
                        "technical_skills": ["FastAPI", "Kubernetes"],
                        "experience_requirements": [],
                        "responsibilities": [],
                        "limitations": [],
                    },
                    "resume_summary": "FastAPI developer",
                    "job_description_summary": "FastAPI + Kubernetes role",
                    "matching_skills": [],
                    "missing_skills": [
                        {
                            "skill": "Kubernetes",
                            "evidence_level": "not_evidenced",
                            "reason": "Not mentioned",
                        }
                    ],
                    "experience_alignment": "Partial",
                    "relevant_keywords": [],
                    "resume_improvement_suggestions": [],
                    "interview_preparation_topics": [],
                    "analysis_limitations": [],
                }
            ),
        )
        db.add(analysis)
        db.commit()
        job_id, resume_id, analysis_id = job.id, resume.id, analysis.id

    try:
        yield TestClient(app), stub_llm, job_id, resume_id, analysis_id
    finally:
        engine.dispose()


def test_generate_questions_evaluate_answer_and_persist_session(interview_context) -> None:
    client, stub_llm, job_id, resume_id, analysis_id = interview_context

    gen_resp = client.post(
        "/api/v1/analyzer/interview/questions",
        json={
            "job_application_id": job_id,
            "resume_id": resume_id,
            "analysis_result_id": analysis_id,
            "question_count": 4,
        },
    )
    assert gen_resp.status_code == 201
    session = gen_resp.json()
    session_id = session["id"]
    assert session["session_type"] == "mixed"
    assert len(session["questions"]) == 4
    assert {q["category"] for q in session["questions"]} == {
        "technical",
        "behavioural",
        "scenario",
        "skill_gap",
    }
    # Skill gaps from saved analysis were passed into the prompt
    assert "<untrusted_skill_gaps>" in stub_llm.user_prompts[0]
    assert "Kubernetes" in stub_llm.user_prompts[0]

    first_q_id = session["questions"][0]["id"]
    eval_resp = client.post(
        "/api/v1/analyzer/interview/evaluate",
        json={
            "question_id": first_q_id,
            "answer": "I validate requests with Pydantic schemas and keep routers thin.",
        },
    )
    assert eval_resp.status_code == 201
    evaluation = eval_resp.json()
    assert evaluation["evaluation_score"] == 4
    assert evaluation["feedback"]["relevance"]["strengths"]
    assert evaluation["feedback"]["technical_accuracy"]["assessment"]
    assert evaluation["feedback"]["clarity"]["assessment"]
    assert evaluation["feedback"]["completeness"]["assessment"]
    assert evaluation["feedback"]["practical_knowledge"]["assessment"]
    assert evaluation["feedback"]["improvement_suggestions"]

    # Saved sessions & answers can be retrieved later
    sessions_list = client.get("/api/v1/analyzer/interview/sessions")
    assert sessions_list.status_code == 200
    assert len(sessions_list.json()) == 1
    assert sessions_list.json()[0]["question_count"] == 4

    fetched = client.get(f"/api/v1/analyzer/interview/sessions/{session_id}")
    assert fetched.status_code == 200
    assert len(fetched.json()["questions"][0]["answers"]) == 1


def test_interview_error_and_validation_handling(interview_context) -> None:
    client, _, _, _, _ = interview_context

    assert (
        client.post(
            "/api/v1/analyzer/interview/questions",
            json={"job_application_id": 9999},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/analyzer/interview/evaluate",
            json={"question_id": 9999, "answer": "Valid answer"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/analyzer/interview/evaluate",
            json={"question_id": 1, "answer": "   "},
        ).status_code
        == 422
    )
    assert client.get("/api/v1/analyzer/interview/sessions/9999").status_code == 404
