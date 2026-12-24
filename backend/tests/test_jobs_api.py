from pathlib import Path
from typing import Generator

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import BACKEND_DIR, Settings
from app.db.session import create_db_engine, get_db
from app.main import create_app
from app.models import ApplicationHistory


def _make_client_and_sessionmaker(tmp_path: Path):
    db_path = tmp_path / "crud_test.db"
    database_url = f"sqlite:///{db_path.as_posix()}"
    alembic_config = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    alembic_config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(alembic_config, "head")

    engine = create_db_engine(database_url)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    settings = Settings(
        app_display_name="Test Career Workspace",
        api_prefix="/api/v1",
        database_url=database_url,
        cors_origins=("http://localhost:4200",),
        environment="test",
    )
    app = create_app(settings=settings)

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), TestingSession, engine, database_url


@pytest.fixture()
def api_context(tmp_path: Path):
    client, testing_session, engine, database_url = _make_client_and_sessionmaker(tmp_path)
    try:
        yield client, testing_session, database_url
    finally:
        engine.dispose()


def test_create_and_get_job_with_all_fields_and_history(api_context) -> None:
    client, _, _ = api_context

    payload = {
        "company": "Example Corp",
        "job_title": "AI Engineer",
        "job_description": "Build APIs and evaluate prompts.",
        "location": "Bengaluru / Hybrid",
        "job_url": "https://example.test/careers/ai-engineer",
        "employment_type": "Full-time",
        "experience_required": "2-4 years",
        "current_ctc": "10 LPA",
        "expected_ctc": "16 LPA",
        "offered_ctc": None,
        "status": "Applied",
        "applied_on": "2026-12-20",
        "recruiter_name": "Alex Doe",
        "recruiter_email": "alex.doe@example.test",
        "interview_date": "2026-12-30T10:00:00Z",
        "follow_up_date": "2026-12-27",
        "notes": "Referred by a former teammate.",
    }

    create_resp = client.post("/api/v1/jobs", json=payload)
    assert create_resp.status_code == 201
    created = create_resp.json()
    job_id = created["id"]

    assert created["company"] == "Example Corp"
    assert created["job_title"] == "AI Engineer"
    assert created["status"] == "Applied"
    assert created["experience_required"] == "2-4 years"
    assert created["recruiter_email"] == "alex.doe@example.test"
    assert len(created["history_entries"]) == 1
    assert created["history_entries"][0]["event_type"] == "created"
    assert created["history_entries"][0]["new_status"] == "Applied"

    get_resp = client.get(f"/api/v1/jobs/{job_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == job_id
    assert get_resp.json()["job_description"] == "Build APIs and evaluate prompts."


def test_update_tracks_status_and_field_history_without_copying_contents(api_context) -> None:
    client, _, _ = api_context

    create_resp = client.post(
        "/api/v1/jobs",
        json={
            "company": "Acme Labs",
            "job_title": "Backend Developer",
            "interview_date": "2026-12-30T10:00:00Z",
        },
    )
    assert create_resp.status_code == 201
    job_id = create_resp.json()["id"]

    # Same interview_date + empty changes should not produce spurious history
    noop_resp = client.put(
        f"/api/v1/jobs/{job_id}",
        json={"interview_date": "2026-12-30T10:00:00Z"},
    )
    assert noop_resp.status_code == 200
    assert len(noop_resp.json()["history_entries"]) == 1

    # Update status and sensitive/free-text fields
    secret_like_note = "PRIVATE_NOTE_TEXT_SHOULD_NOT_BE_IN_HISTORY"
    update_resp = client.put(
        f"/api/v1/jobs/{job_id}",
        json={
            "status": "Interview",
            "notes": secret_like_note,
            "job_description": "Full dummy JD text.",
            "offered_ctc": "18 LPA",
        },
    )
    assert update_resp.status_code == 200
    updated = update_resp.json()
    assert updated["status"] == "Interview"
    assert updated["notes"] == secret_like_note
    assert updated["offered_ctc"] == "18 LPA"

    history = updated["history_entries"]
    assert len(history) == 3
    event_types = {entry["event_type"] for entry in history}
    assert event_types == {"created", "status_changed", "updated"}

    status_entry = next(entry for entry in history if entry["event_type"] == "status_changed")
    assert status_entry["previous_status"] == "Saved"
    assert status_entry["new_status"] == "Interview"

    field_entry = next(entry for entry in history if entry["event_type"] == "updated")
    assert secret_like_note not in field_entry["summary"]
    assert "notes" in field_entry["summary"]
    assert "job description" in field_entry["summary"]

    # Clearing an optional field with null is allowed
    clear_resp = client.put(f"/api/v1/jobs/{job_id}", json={"offered_ctc": None})
    assert clear_resp.status_code == 200
    assert clear_resp.json()["offered_ctc"] is None


def test_delete_job_cascades_history_and_returns_404_afterward(api_context) -> None:
    client, testing_session, _ = api_context

    create_resp = client.post(
        "/api/v1/jobs",
        json={"company": "Delete Me Corp", "job_title": "Data Engineer"},
    )
    job_id = create_resp.json()["id"]

    delete_resp = client.delete(f"/api/v1/jobs/{job_id}")
    assert delete_resp.status_code == 204
    assert delete_resp.content == b""

    assert client.get(f"/api/v1/jobs/{job_id}").status_code == 404
    assert client.delete(f"/api/v1/jobs/{job_id}").status_code == 404

    with testing_session() as db:
        assert db.query(ApplicationHistory).filter_by(job_application_id=job_id).all() == []


def test_missing_job_and_validation_errors(api_context) -> None:
    client, _, _ = api_context

    assert client.get("/api/v1/jobs/999").status_code == 404
    assert client.put("/api/v1/jobs/999", json={"notes": "test"}).status_code == 404
    assert client.delete("/api/v1/jobs/999").status_code == 404

    # Invalid create payloads
    assert client.post("/api/v1/jobs", json={"company": "   ", "job_title": "Dev"}).status_code == 422
    assert (
        client.post(
            "/api/v1/jobs",
            json={"company": "Acme", "job_title": "Dev", "status": "Invalid"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/jobs",
            json={"company": "Acme", "job_title": "Dev", "job_url": "ftp://example.test/job"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/jobs",
            json={"company": "Acme", "job_title": "Dev", "recruiter_email": "not-an-email"},
        ).status_code
        == 422
    )

    # Explicit null for required fields on update is rejected
    created_id = client.post(
        "/api/v1/jobs",
        json={"company": "Acme", "job_title": "Dev"},
    ).json()["id"]
    assert client.put(f"/api/v1/jobs/{created_id}", json={"company": None}).status_code == 422
    assert client.put(f"/api/v1/jobs/{created_id}", json={"job_title": None}).status_code == 422
    assert client.put(f"/api/v1/jobs/{created_id}", json={"status": None}).status_code == 422


def test_records_persist_across_recreated_engine_and_app(api_context) -> None:
    client, _, database_url = api_context

    created_id = client.post(
        "/api/v1/jobs",
        json={"company": "Persist Corp", "job_title": "Platform Engineer", "status": "Offer"},
    ).json()["id"]

    # Simulate application restart with a fresh engine, session factory, and FastAPI app
    new_engine = create_db_engine(database_url)
    NewSession = sessionmaker(bind=new_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    try:
        fresh_app = create_app(
            settings=Settings(
                app_display_name="Restarted Workspace",
                api_prefix="/api/v1",
                database_url=database_url,
                cors_origins=(),
                environment="test",
            )
        )

        def override_db():
            db = NewSession()
            try:
                yield db
            finally:
                db.close()

        fresh_app.dependency_overrides[get_db] = override_db
        fresh_client = TestClient(fresh_app)

        resp = fresh_client.get(f"/api/v1/jobs/{created_id}")
        assert resp.status_code == 200
        assert resp.json()["company"] == "Persist Corp"
        assert resp.json()["status"] == "Offer"
        assert len(resp.json()["history_entries"]) == 1
    finally:
        new_engine.dispose()
