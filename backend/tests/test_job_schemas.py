from datetime import date, datetime, timezone

from pydantic import ValidationError
import pytest

from app.models import ApplicationStatus
from app.schemas import (
    ApplicationHistoryRead,
    JobApplicationCreate,
    JobApplicationDetailRead,
    JobApplicationUpdate,
)


@pytest.mark.parametrize(
    "status",
    [
        "Saved",
        "Applied",
        "Assessment",
        "Interview",
        "HR Discussion",
        "Offer",
        "Rejected",
        "Withdrawn",
    ],
)
def test_create_accepts_all_prd_statuses(status: str) -> None:
    payload = JobApplicationCreate(
        company="Example Corp",
        job_title="Software Engineer",
        status=status,
    )
    assert payload.status == ApplicationStatus(status)


def test_create_defaults_status_and_trims_fields() -> None:
    payload = JobApplicationCreate(
        company="  Example Corp  ",
        job_title="  ML Engineer  ",
        location="  Remote  ",
        notes="   ",
        experience_required="2-4 years",
        current_ctc="10 LPA",
        expected_ctc="14 LPA",
        offered_ctc="",
        job_url="https://example.test/jobs/123",
        recruiter_email="recruiter@example.test",
        applied_on=date(2026, 12, 20),
        follow_up_date=date(2026, 12, 27),
        interview_date=datetime(2026, 12, 30, 9, 30),
    )

    assert payload.company == "Example Corp"
    assert payload.job_title == "ML Engineer"
    assert payload.status == ApplicationStatus.SAVED
    assert payload.location == "Remote"
    assert payload.notes is None
    assert payload.offered_ctc is None
    assert payload.interview_date == datetime(2026, 12, 30, 9, 30, tzinfo=timezone.utc)


def test_create_rejects_invalid_data() -> None:
    with pytest.raises(ValidationError):
        JobApplicationCreate(company="   ", job_title="Engineer")

    with pytest.raises(ValidationError):
        JobApplicationCreate(company="Example Corp", job_title="Engineer", status="Archived")

    with pytest.raises(ValidationError):
        JobApplicationCreate(
            company="Example Corp",
            job_title="Engineer",
            job_url="javascript:alert(1)",
        )

    with pytest.raises(ValidationError):
        JobApplicationCreate(
            company="Example Corp",
            job_title="Engineer",
            job_url="not-a-url",
        )

    with pytest.raises(ValidationError):
        JobApplicationCreate(
            company="Example Corp",
            job_title="Engineer",
            recruiter_email="invalid-email",
        )


def test_update_allows_partial_fields_and_rejects_blank_required_names() -> None:
    update = JobApplicationUpdate(status="Interview", notes="Prepare system design")
    assert update.status == ApplicationStatus.INTERVIEW
    assert update.company is None

    with pytest.raises(ValidationError):
        JobApplicationUpdate(company="   ")

    with pytest.raises(ValidationError):
        JobApplicationUpdate(job_title="")


def test_detail_schema_includes_history_entries() -> None:
    now = datetime.now(timezone.utc)
    detail = JobApplicationDetailRead(
        id=1,
        company="Example Corp",
        job_title="Backend Developer",
        status=ApplicationStatus.APPLIED,
        created_at=now,
        updated_at=now,
        history_entries=[
            ApplicationHistoryRead(
                id=10,
                event_type="status_changed",
                previous_status=ApplicationStatus.SAVED,
                new_status=ApplicationStatus.APPLIED,
                summary="Status changed from Saved to Applied",
                created_at=now,
            )
        ],
    )
    assert len(detail.history_entries) == 1
    assert detail.history_entries[0].new_status == ApplicationStatus.APPLIED


def test_create_and_update_reject_out_of_range_years_but_read_allows_legacy() -> None:
    with pytest.raises(ValidationError, match="applied_on year"):
        JobApplicationCreate(
            company="Example Corp",
            job_title="Engineer",
            applied_on=date(2723, 4, 23),
        )

    with pytest.raises(ValidationError, match="interview_date year"):
        JobApplicationCreate(
            company="Example Corp",
            job_title="Engineer",
            interview_date=datetime(9922, 3, 12, 10, 0),
        )

    with pytest.raises(ValidationError, match="follow_up_date year"):
        JobApplicationUpdate(follow_up_date=date(1999, 12, 31))

    now = datetime.now(timezone.utc)
    legacy = JobApplicationDetailRead(
        id=2,
        company="Example Corp",
        job_title="Engineer",
        status=ApplicationStatus.SAVED,
        applied_on=date(2723, 4, 23),
        created_at=now,
        updated_at=now,
        history_entries=[],
    )
    assert legacy.applied_on == date(2723, 4, 23)
