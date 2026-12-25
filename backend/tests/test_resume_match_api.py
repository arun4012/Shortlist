from pathlib import Path
from typing import Any, Generator, Type, TypeVar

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
from app.models import JobApplication, Resume
from app.services.file_storage import LocalFileStorage
from app.services.llm_provider import LLMProvider, validate_structured_output

T = TypeVar("T", bound=BaseModel)


class StubLLMProvider(LLMProvider):
    provider_name = "stub"
    model_name = "stub-model"

    def __init__(self, payload: Any) -> None:
        self.payload = payload

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: Type[T],
    ) -> T:
        return validate_structured_output(self.payload, schema)


def _valid_match_payload() -> dict:
    return {
        "jd_extraction": {
            "summary": "Backend role building APIs with Python, FastAPI, and Kubernetes.",
            "requirements": ["3+ years Python", "Container orchestration experience"],
            "technical_skills": ["Python", "FastAPI", "Kubernetes"],
            "experience_requirements": ["3+ years backend engineering"],
            "responsibilities": ["Design REST APIs", "Maintain cloud deployments"],
            "limitations": [],
        },
        "resume_summary": "Backend engineer with 3 years of Python and FastAPI API delivery.",
        "job_description_summary": "Role focused on FastAPI services and Kubernetes deployments.",
        "matching_skills": [
            {
                "skill": "Python",
                "evidence_level": "demonstrated_experience",
                "evidence": "Built production APIs in Python for 3 years.",
            },
            {
                "skill": "FastAPI",
                "evidence_level": "self_reported",
                "evidence": "Listed under skills section.",
            },
        ],
        "missing_skills": [
            {
                "skill": "Kubernetes",
                "evidence_level": "not_evidenced",
                "reason": "No Kubernetes experience is mentioned in the resume.",
            }
        ],
        "experience_alignment": "Meets the 3+ years Python expectation; container orchestration gap remains.",
        "relevant_keywords": ["Python", "FastAPI", "REST APIs", "Kubernetes"],
        "resume_improvement_suggestions": [
            "Add concrete FastAPI project outcomes if you have built them."
        ],
        "interview_preparation_topics": ["REST API design", "Kubernetes fundamentals"],
        "analysis_limitations": ["Resume does not include deployment metrics."],
    }


@pytest.fixture()
def match_context(tmp_path: Path):
    db_path = tmp_path / "match_test.db"
    upload_dir = tmp_path / "uploads"
    database_url = f"sqlite:///{db_path.as_posix()}"
    alembic_config = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    alembic_config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(alembic_config, "head")

    engine = create_db_engine(database_url)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    storage = LocalFileStorage(base_dir=upload_dir, max_size_mb=1)
    stub_llm = StubLLMProvider(_valid_match_payload())

    app = create_app(
        settings=Settings(
            app_display_name="Test Match Workspace",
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
        resume = Resume(
            file_name="dummy_resume.pdf",
            file_path="resumes/dummy.pdf",
            extracted_text="3 years building Python REST APIs. Skills: FastAPI, SQL.",
            version=1,
        )
        job = JobApplication(
            company="Northstar Corp",
            job_title="Backend Engineer",
            job_description="3+ years Python, FastAPI, Kubernetes. Design REST APIs.",
        )
        db.add_all([resume, job])
        db.commit()
        resume_id = resume.id
        job_id = job.id

    try:
        yield TestClient(app), stub_llm, resume_id, job_id
    finally:
        engine.dispose()


def test_resume_match_persists_report_and_populates_dashboard_activity(match_context) -> None:
    client, _, resume_id, job_id = match_context

    resp = client.post(
        "/api/v1/analyzer/resume-match",
        json={"resume_id": resume_id, "job_application_id": job_id},
    )
    assert resp.status_code == 201
    created = resp.json()
    result_id = created["id"]
    assert created["analysis_type"] == "resume_match"
    assert created["resume_id"] == resume_id
    assert created["job_application_id"] == job_id
    report = created["analysis_result"]
    assert report["matching_skills"][0]["evidence_level"] == "demonstrated_experience"
    assert report["missing_skills"][0]["skill"] == "Kubernetes"
    assert report["jd_extraction"]["technical_skills"] == ["Python", "FastAPI", "Kubernetes"]

    # Retrievable later via GET /results and GET /results/{id}
    listing = client.get("/api/v1/analyzer/results", params={"job_application_id": job_id})
    assert listing.status_code == 200
    assert len(listing.json()) == 1
    assert listing.json()[0]["id"] == result_id

    fetched = client.get(f"/api/v1/analyzer/results/{result_id}")
    assert fetched.status_code == 200
    assert fetched.json()["analysis_result"]["resume_summary"] == report["resume_summary"]

    # Module 1 Dashboard now displays real recent AI analysis activity
    stats = client.get("/api/v1/dashboard/stats").json()
    assert len(stats["recent_ai_activity"]) == 1
    assert stats["recent_ai_activity"][0]["id"] == result_id
    assert stats["recent_ai_activity"][0]["analysis_type"] == "resume_match"
    assert stats["recent_ai_activity"][0]["job_application_id"] == job_id


def test_resume_match_rejects_overlapping_matching_and_missing_skills(match_context) -> None:
    client, stub_llm, resume_id, _ = match_context
    bad_payload = _valid_match_payload()
    bad_payload["missing_skills"] = [
        {
            "skill": "python",
            "evidence_level": "not_evidenced",
            "reason": "Contradictory duplicate skill",
        }
    ]
    stub_llm.payload = bad_payload

    resp = client.post(
        "/api/v1/analyzer/resume-match",
        json={"resume_id": resume_id, "job_description": "Need Python developer."},
    )
    assert resp.status_code == 502
    assert "expected structured schema" in resp.json()["detail"]


def test_resume_match_error_codes_for_missing_inputs(match_context) -> None:
    client, _, resume_id, _ = match_context

    assert (
        client.post(
            "/api/v1/analyzer/resume-match",
            json={"resume_id": 9999, "job_description": "Sample JD"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/analyzer/resume-match",
            json={"resume_id": resume_id, "job_application_id": 9999},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/analyzer/resume-match",
            json={"resume_id": resume_id},
        ).status_code
        == 422
    )
    assert client.get("/api/v1/analyzer/results/9999").status_code == 404
