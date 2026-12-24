from datetime import datetime, timedelta, timezone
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
from app.models import ALLOWED_STATUS_VALUES
from app.schemas.job_application import JobApplicationCreate
from app.services.career_service import CareerService


@pytest.fixture()
def dashboard_context(tmp_path: Path):
    db_path = tmp_path / "dashboard_test.db"
    database_url = f"sqlite:///{db_path.as_posix()}"
    alembic_config = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    alembic_config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(alembic_config, "head")

    engine = create_db_engine(database_url)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    app = create_app(
        settings=Settings(
            app_display_name="Test Dashboard Workspace",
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
        yield TestClient(app), TestingSession
    finally:
        engine.dispose()


def test_dashboard_empty_database(dashboard_context) -> None:
    client, _ = dashboard_context

    stats_resp = client.get("/api/v1/dashboard/stats")
    assert stats_resp.status_code == 200
    stats = stats_resp.json()

    assert stats["total_applications"] == 0
    assert set(stats["applications_by_status"].keys()) == set(ALLOWED_STATUS_VALUES)
    assert all(count == 0 for count in stats["applications_by_status"].values())
    assert stats["upcoming_interviews"] == []
    assert stats["pending_follow_ups_count"] == 0
    assert stats["recently_added"] == []
    assert stats["recent_ai_activity"] == []

    follow_ups_resp = client.get("/api/v1/dashboard/follow-ups")
    assert follow_ups_resp.status_code == 200
    assert follow_ups_resp.json() == {"items": [], "total": 0}


def test_dashboard_stats_and_follow_ups_reflect_database_records(dashboard_context) -> None:
    client, _ = dashboard_context
    now = datetime.now(timezone.utc)
    today = now.date()

    records = [
        {
            "company": "Alpha Corp",
            "job_title": "Backend Engineer",
            "status": "Interview",
            "interview_date": (now + timedelta(days=2)).isoformat(),
            "follow_up_date": (today - timedelta(days=1)).isoformat(),
            "recruiter_name": "Sam Lee",
            "recruiter_email": "sam@example.test",
        },
        {
            "company": "Beta Corp",
            "job_title": "AI Engineer",
            "status": "Interview",
            "interview_date": now.replace(hour=0, minute=30, second=0, microsecond=0).isoformat(),
            "follow_up_date": today.isoformat(),
        },
        {
            "company": "Gamma Corp",
            "job_title": "ML Engineer",
            "status": "Applied",
            "interview_date": (now - timedelta(days=2)).isoformat(),
            "follow_up_date": (today + timedelta(days=3)).isoformat(),
        },
        {
            "company": "Delta Corp",
            "job_title": "Platform Engineer",
            "status": "Rejected",
            "interview_date": (now + timedelta(days=5)).isoformat(),
            "follow_up_date": (today - timedelta(days=2)).isoformat(),
        },
        {
            "company": "Epsilon Corp",
            "job_title": "Data Engineer",
            "status": "Withdrawn",
            "interview_date": (now + timedelta(days=1)).isoformat(),
            "follow_up_date": today.isoformat(),
        },
        {
            "company": "Zeta Corp",
            "job_title": "Full Stack Engineer",
            "status": "Saved",
        },
    ]
    for record in records:
        resp = client.post("/api/v1/jobs", json=record)
        assert resp.status_code == 201

    stats = client.get("/api/v1/dashboard/stats").json()
    assert stats["total_applications"] == 6
    assert stats["applications_by_status"]["Interview"] == 2
    assert stats["applications_by_status"]["Applied"] == 1
    assert stats["applications_by_status"]["Rejected"] == 1
    assert stats["applications_by_status"]["Withdrawn"] == 1
    assert stats["applications_by_status"]["Saved"] == 1
    assert stats["applications_by_status"]["Offer"] == 0

    # Today's & future active interviews ordered ascending; past & closed excluded
    assert [item["company"] for item in stats["upcoming_interviews"]] == [
        "Beta Corp",
        "Alpha Corp",
    ]
    # Most recently added limited to 5, newest first
    assert len(stats["recently_added"]) == 5
    assert stats["recently_added"][0]["company"] == "Zeta Corp"
    assert stats["pending_follow_ups_count"] == 3
    assert stats["recent_ai_activity"] == []

    follow_ups = client.get("/api/v1/dashboard/follow-ups").json()
    assert follow_ups["total"] == 3
    assert [item["company"] for item in follow_ups["items"]] == [
        "Alpha Corp",
        "Beta Corp",
        "Gamma Corp",
    ]
    assert [item["is_overdue"] for item in follow_ups["items"]] == [True, False, False]
    assert follow_ups["items"][0]["recruiter_name"] == "Sam Lee"
    assert follow_ups["items"][0]["recruiter_email"] == "sam@example.test"


def test_dashboard_service_boundary_dates_deterministic(dashboard_context) -> None:
    _, testing_session = dashboard_context
    fixed_now = datetime(2026, 12, 24, 15, 0, tzinfo=timezone.utc)

    with testing_session() as db:
        service = CareerService(db)
        service.create_job(
            JobApplicationCreate(
                company="Past Interview Co",
                job_title="Engineer",
                status="Interview",
                interview_date=datetime(2026, 12, 23, 23, 59, tzinfo=timezone.utc),
                follow_up_date=datetime(2026, 12, 23, tzinfo=timezone.utc).date(),
            )
        )
        service.create_job(
            JobApplicationCreate(
                company="Today Interview Co",
                job_title="Engineer",
                status="Interview",
                interview_date=datetime(2026, 12, 24, 0, 0, tzinfo=timezone.utc),
                follow_up_date=datetime(2026, 12, 24, tzinfo=timezone.utc).date(),
            )
        )

        stats = service.get_dashboard_stats(now=fixed_now)
        follow_ups = service.get_follow_ups(now=fixed_now)

    assert [item.company for item in stats.upcoming_interviews] == ["Today Interview Co"]
    assert [(item.company, item.is_overdue) for item in follow_ups.items] == [
        ("Past Interview Co", True),
        ("Today Interview Co", False),
    ]
