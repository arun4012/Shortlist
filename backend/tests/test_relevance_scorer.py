from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.api.v1.analyzer import get_file_storage
from app.core.config import BACKEND_DIR, Settings
from app.db.session import create_db_engine, get_db
from app.main import create_app
from app.models.analyzer import Resume
from app.models.job_application import JobApplication
from app.services.file_storage import LocalFileStorage
from app.services.relevance_scorer import (
    compute_term_recall,
    compute_tfidf_similarity,
    score_resume_against_jd,
    tokenize_terms,
)


def test_tokenize_terms_preserves_technical_tokens() -> None:
    tokens = tokenize_terms("Built Node.js, C++, C#, and CI/CD pipelines with FastAPI.")
    assert "node.js" in tokens
    assert "c++" in tokens
    assert "c#" in tokens
    assert "ci/cd" in tokens
    assert "fastapi" in tokens
    assert "and" not in tokens


def test_strong_match_scores_higher_than_partial_and_unrelated() -> None:
    jd = (
        "Seeking a Python FastAPI backend engineer experienced with PostgreSQL, "
        "Docker containers, Kubernetes deployments, and REST API testing."
    )
    strong_resume = (
        "Senior backend engineer building Python FastAPI REST APIs backed by PostgreSQL, "
        "deployed in Docker and Kubernetes with automated pytest testing."
    )
    partial_resume = (
        "Software engineer working with Python scripts and basic SQL databases."
    )
    unrelated_resume = (
        "Pastry chef specializing in sourdough baking, chocolate tempering, and menu planning."
    )

    strong = score_resume_against_jd(strong_resume, jd)
    partial = score_resume_against_jd(partial_resume, jd)
    unrelated = score_resume_against_jd(unrelated_resume, jd)

    assert strong.similarity_score > partial.similarity_score > unrelated.similarity_score
    assert strong.jd_term_coverage > partial.jd_term_coverage
    assert unrelated.similarity_score == 0.0
    assert unrelated.jd_term_coverage == 0.0
    assert "fastapi" in strong.matched_terms
    assert "kubernetes" in partial.missing_terms
    assert any("baseline" in note.lower() for note in strong.notes)


def test_edge_cases_empty_and_punctuation_only() -> None:
    empty_res = score_resume_against_jd("   !!!   ", "Python FastAPI engineer")
    assert empty_res.similarity_score == 0.0
    assert empty_res.jd_term_coverage == 0.0
    assert empty_res.matched_terms == []
    assert empty_res.missing_terms == []
    assert any("no indexable terms" in note.lower() for note in empty_res.notes)

    assert compute_tfidf_similarity("", "hello world") == 0.0
    assert compute_term_recall("", "python") == 0.0
    assert compute_term_recall("python fastapi sql", "python sql") == pytest.approx(2 / 3, abs=0.001)


def test_scoring_is_deterministic_and_respects_max_terms() -> None:
    jd = "Python FastAPI PostgreSQL Docker Kubernetes Terraform Redis Celery GraphQL gRPC"
    resume = "Python FastAPI Docker Redis"

    first = score_resume_against_jd(resume, jd, max_terms=3)
    second = score_resume_against_jd(resume, jd, max_terms=3)

    assert first == second
    assert len(first.matched_terms) <= 3
    assert len(first.missing_terms) <= 3

    with pytest.raises(ValueError, match="max_terms must be positive"):
        score_resume_against_jd(resume, jd, max_terms=0)


def test_relevance_score_endpoint_works_with_saved_and_pasted_jd(tmp_path: Path) -> None:
    db_path = tmp_path / "rel_api.db"
    database_url = f"sqlite:///{db_path.as_posix()}"

    alembic_config = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    alembic_config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(alembic_config, "head")

    engine = create_db_engine(database_url)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    storage = LocalFileStorage(base_dir=tmp_path / "uploads", max_size_mb=1)

    with SessionLocal() as db:
        resume = Resume(
            file_name="dummy_resume.pdf",
            file_path="resumes/dummy_resume.pdf",
            extracted_text="Python FastAPI PostgreSQL Docker backend engineer.",
            version=1,
        )
        job = JobApplication(
            company="Example Corp",
            job_title="Backend Engineer",
            status="Applied",
            job_description="Looking for Python FastAPI PostgreSQL and Kubernetes experience.",
        )
        db.add_all([resume, job])
        db.commit()
        resume_id = resume.id
        job_id = job.id

    def override_get_db():
        with SessionLocal() as session:
            yield session

    app = create_app(
        Settings(
            app_display_name="Shortlist",
            api_prefix="/api/v1",
            database_url=database_url,
            cors_origins=(),
            environment="test",
            auth_enabled=False,
        )
    )
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_file_storage] = lambda: storage

    client = TestClient(app)
    try:
        saved_resp = client.post(
            "/api/v1/analyzer/relevance-score",
            json={"resume_id": resume_id, "job_application_id": job_id},
        )
        assert saved_resp.status_code == 200
        body = saved_resp.json()
        assert 0.0 < body["similarity_score"] < 1.0
        assert "fastapi" in body["matched_terms"]
        assert "kubernetes" in body["missing_terms"]

        pasted_resp = client.post(
            "/api/v1/analyzer/relevance-score",
            json={"resume_id": resume_id, "job_description": "Python FastAPI Docker"},
        )
        assert pasted_resp.status_code == 200
        assert pasted_resp.json()["jd_term_coverage"] == 1.0

        missing_resume = client.post(
            "/api/v1/analyzer/relevance-score",
            json={"resume_id": 9999, "job_description": "Python FastAPI"},
        )
        assert missing_resume.status_code == 404

        missing_source = client.post(
            "/api/v1/analyzer/relevance-score",
            json={"resume_id": resume_id},
        )
        assert missing_source.status_code == 422
    finally:
        engine.dispose()


def test_pure_python_fallback_matches_tfidf_math() -> None:
    from app.services.relevance_scorer import _pure_python_tfidf_pair

    resume = "Python FastAPI PostgreSQL Docker backend engineer"
    jd = "Seeking Python FastAPI PostgreSQL Kubernetes engineer"
    sim_sklearn = compute_tfidf_similarity(resume, jd)
    sim_fallback, vec_a, vec_b = _pure_python_tfidf_pair(
        tokenize_terms(resume),
        tokenize_terms(jd),
    )

    assert round(sim_fallback, 4) == pytest.approx(sim_sklearn, abs=0.001)
    assert vec_a["fastapi"] > 0.0
    assert vec_b["kubernetes"] > 0.0
    assert vec_a["kubernetes"] == 0.0
