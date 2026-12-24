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


@pytest.fixture()
def seeded_client(tmp_path: Path):
    db_path = tmp_path / "list_test.db"
    database_url = f"sqlite:///{db_path.as_posix()}"
    alembic_config = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    alembic_config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(alembic_config, "head")

    engine = create_db_engine(database_url)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    app = create_app(
        settings=Settings(
            app_display_name="Test List Workspace",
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

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    records = [
        {
            "company": "Alpha Tech",
            "job_title": "Python Backend Engineer",
            "status": "Applied",
            "applied_on": "2026-12-01",
        },
        {
            "company": "Beta AI",
            "job_title": "GenAI Engineer",
            "status": "Interview",
            "applied_on": "2026-12-15",
        },
        {
            "company": "Alpha Tech",
            "job_title": "Platform Architect",
            "status": "Saved",
            "applied_on": None,
        },
        {
            "company": "Gamma Systems",
            "job_title": "Python Data Engineer",
            "status": "Interview",
            "applied_on": "2026-12-10",
        },
        {
            "company": "Delta 100% Corp",
            "job_title": "QA Automation_Lead",
            "status": "Applied",
            "applied_on": "2026-12-05",
        },
    ]
    for record in records:
        resp = client.post("/api/v1/jobs", json=record)
        assert resp.status_code == 201

    try:
        yield client
    finally:
        engine.dispose()


def test_list_jobs_empty_database(tmp_path: Path) -> None:
    db_path = tmp_path / "empty_list.db"
    database_url = f"sqlite:///{db_path.as_posix()}"
    alembic_config = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    alembic_config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(alembic_config, "head")

    engine = create_db_engine(database_url)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app(
        settings=Settings(
            app_display_name="Empty Workspace",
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

    app.dependency_overrides[get_db] = override_get_db
    try:
        resp = TestClient(app).get("/api/v1/jobs")
        assert resp.status_code == 200
        assert resp.json() == {"items": [], "total": 0, "page": 1, "page_size": 20}
    finally:
        engine.dispose()


def test_list_jobs_default_sort_desc_with_nulls_last(seeded_client: TestClient) -> None:
    resp = seeded_client.get("/api/v1/jobs")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 5
    assert body["page"] == 1
    assert body["page_size"] == 20
    assert [item["applied_on"] for item in body["items"]] == [
        "2026-12-15",
        "2026-12-10",
        "2026-12-05",
        "2026-12-01",
        None,
    ]


def test_list_jobs_sort_asc_keeps_nulls_last(seeded_client: TestClient) -> None:
    resp = seeded_client.get("/api/v1/jobs", params={"sort_order": "asc"})
    assert resp.status_code == 200
    assert [item["applied_on"] for item in resp.json()["items"]] == [
        "2026-12-01",
        "2026-12-05",
        "2026-12-10",
        "2026-12-15",
        None,
    ]


def test_search_by_company_or_title_and_filter_by_status_together(seeded_client: TestClient) -> None:
    # Search matches company (case-insensitive)
    company_resp = seeded_client.get("/api/v1/jobs", params={"search": "alpha"})
    assert company_resp.status_code == 200
    assert company_resp.json()["total"] == 2

    # Search matches title (case-insensitive)
    title_resp = seeded_client.get("/api/v1/jobs", params={"search": "python"})
    assert title_resp.status_code == 200
    assert title_resp.json()["total"] == 2

    # Combined search + status filter
    combined_resp = seeded_client.get(
        "/api/v1/jobs",
        params={"search": "python", "status": "Interview"},
    )
    assert combined_resp.status_code == 200
    body = combined_resp.json()
    assert body["total"] == 1
    assert body["items"][0]["company"] == "Gamma Systems"

    # Literal LIKE wildcards are escaped safely
    percent_resp = seeded_client.get("/api/v1/jobs", params={"search": "100%"})
    assert percent_resp.status_code == 200
    assert percent_resp.json()["total"] == 1
    assert percent_resp.json()["items"][0]["company"] == "Delta 100% Corp"

    underscore_resp = seeded_client.get("/api/v1/jobs", params={"search": "Automation_Lead"})
    assert underscore_resp.status_code == 200
    assert underscore_resp.json()["total"] == 1


def test_pagination_and_invalid_query_params(seeded_client: TestClient) -> None:
    page1 = seeded_client.get("/api/v1/jobs", params={"page": 1, "page_size": 2})
    assert page1.status_code == 200
    b1 = page1.json()
    assert b1["total"] == 5
    assert b1["page"] == 1
    assert b1["page_size"] == 2
    assert len(b1["items"]) == 2

    page3 = seeded_client.get("/api/v1/jobs", params={"page": 3, "page_size": 2})
    assert page3.status_code == 200
    b3 = page3.json()
    assert b3["total"] == 5
    assert len(b3["items"]) == 1
    assert b3["items"][0]["applied_on"] is None

    beyond = seeded_client.get("/api/v1/jobs", params={"page": 4, "page_size": 2})
    assert beyond.status_code == 200
    assert beyond.json()["items"] == []
    assert beyond.json()["total"] == 5

    assert seeded_client.get("/api/v1/jobs", params={"status": "Invalid"}).status_code == 422
    assert seeded_client.get("/api/v1/jobs", params={"sort_order": "random"}).status_code == 422
    assert seeded_client.get("/api/v1/jobs", params={"page": 0}).status_code == 422
    assert seeded_client.get("/api/v1/jobs", params={"page_size": 101}).status_code == 422
