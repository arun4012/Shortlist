from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.analyzer import AnalysisResult
from app.models.job_application import (
    ALLOWED_STATUS_VALUES,
    ApplicationHistory,
    ApplicationStatus,
    JobApplication,
    utc_now,
)
from app.schemas.dashboard import (
    DashboardStatsResponse,
    FollowUpItem,
    FollowUpsResponse,
    RecentAiActivityItem,
)
from app.schemas.job_application import JobApplicationCreate, JobApplicationUpdate

_CLOSED_STATUSES = (
    ApplicationStatus.REJECTED.value,
    ApplicationStatus.WITHDRAWN.value,
)

_FIELD_LABELS = {
    "company": "company",
    "job_title": "job title",
    "job_description": "job description",
    "location": "location",
    "job_url": "job URL",
    "employment_type": "employment type",
    "experience_required": "experience required",
    "current_ctc": "current CTC",
    "expected_ctc": "expected CTC",
    "offered_ctc": "offered CTC",
    "applied_on": "applied date",
    "recruiter_name": "recruiter name",
    "recruiter_email": "recruiter email",
    "interview_date": "interview date",
    "follow_up_date": "follow-up date",
    "notes": "notes",
}


class CareerService:
    """Shared application service for job application persistence and history."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def create_job(self, payload: JobApplicationCreate) -> JobApplication:
        data = payload.model_dump(mode="python")
        data["status"] = payload.status.value

        job = JobApplication(**data)
        job.history_entries.append(
            ApplicationHistory(
                event_type="created",
                previous_status=None,
                new_status=job.status,
                summary=f"Application created with status {job.status}",
            )
        )
        self._db.add(job)
        self._db.commit()
        return self._get_job_or_none(job.id)  # type: ignore[return-value]

    def get_job(self, job_id: int) -> Optional[JobApplication]:
        return self._get_job_or_none(job_id)

    def list_jobs(
        self,
        *,
        search: Optional[str] = None,
        status: Optional[ApplicationStatus] = None,
        sort_order: str = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[JobApplication], int]:
        filters = []

        if search is not None:
            cleaned_search = search.strip()
            if cleaned_search:
                escaped = (
                    cleaned_search.replace("\\", "\\\\")
                    .replace("%", "\\%")
                    .replace("_", "\\_")
                )
                pattern = f"%{escaped}%"
                filters.append(
                    or_(
                        JobApplication.company.ilike(pattern, escape="\\"),
                        JobApplication.job_title.ilike(pattern, escape="\\"),
                    )
                )

        if status is not None:
            filters.append(JobApplication.status == status.value)

        count_stmt = select(func.count(JobApplication.id))
        items_stmt = select(JobApplication)
        if filters:
            count_stmt = count_stmt.where(*filters)
            items_stmt = items_stmt.where(*filters)

        total = int(self._db.execute(count_stmt).scalar_one())

        nulls_last = case((JobApplication.applied_on.is_(None), 1), else_=0)
        date_order = (
            JobApplication.applied_on.asc()
            if sort_order == "asc"
            else JobApplication.applied_on.desc()
        )
        offset = (page - 1) * page_size
        items_stmt = (
            items_stmt.order_by(nulls_last, date_order, JobApplication.id.desc())
            .offset(offset)
            .limit(page_size)
        )
        items = list(self._db.execute(items_stmt).scalars().all())
        return items, total

    def update_job(self, job_id: int, payload: JobApplicationUpdate) -> Optional[JobApplication]:
        job = self._get_job_or_none(job_id)
        if job is None:
            return None

        updates = payload.model_dump(exclude_unset=True, mode="python")
        if not updates:
            return job

        previous_status = job.status
        new_status = previous_status
        changed_other_fields: List[str] = []

        for field_name, new_value in updates.items():
            if field_name == "status":
                status_value = (
                    new_value.value if isinstance(new_value, ApplicationStatus) else new_value
                )
                if status_value != job.status:
                    job.status = status_value
                    new_status = status_value
                continue

            current_value = getattr(job, field_name)
            if not _values_equal(current_value, new_value):
                setattr(job, field_name, new_value)
                changed_other_fields.append(_FIELD_LABELS.get(field_name, field_name))

        status_changed = new_status != previous_status
        if not status_changed and not changed_other_fields:
            return job

        job.updated_at = utc_now()

        if status_changed:
            job.history_entries.append(
                ApplicationHistory(
                    event_type="status_changed",
                    previous_status=previous_status,
                    new_status=new_status,
                    summary=f"Status changed from {previous_status} to {new_status}",
                )
            )

        if changed_other_fields:
            summary = f"Updated {', '.join(changed_other_fields)}"
            job.history_entries.append(
                ApplicationHistory(
                    event_type="updated",
                    previous_status=None,
                    new_status=None,
                    summary=summary[:500],
                )
            )

        self._db.commit()
        return self._get_job_or_none(job.id, populate_existing=True)

    def delete_job(self, job_id: int) -> bool:
        job = self._db.get(JobApplication, job_id)
        if job is None:
            return False
        self._db.delete(job)
        self._db.commit()
        return True

    def get_dashboard_stats(
        self,
        *,
        now: Optional[datetime] = None,
        upcoming_limit: int = 10,
        recent_limit: int = 5,
    ) -> DashboardStatsResponse:
        reference_utc = _to_utc(now) if now is not None else utc_now()
        start_of_today = reference_utc.replace(hour=0, minute=0, second=0, microsecond=0)
        # SQLite stores DateTime values without offset; compare naive UTC when on SQLite.
        bind = self._db.get_bind()
        is_sqlite = bind is not None and bind.dialect.name == "sqlite"
        interview_cutoff = start_of_today.replace(tzinfo=None) if is_sqlite else start_of_today

        counts_by_status: Dict[str, int] = {status: 0 for status in ALLOWED_STATUS_VALUES}
        rows = self._db.execute(
            select(JobApplication.status, func.count(JobApplication.id)).group_by(
                JobApplication.status
            )
        ).all()
        total = 0
        for status_value, count in rows:
            counts_by_status[status_value] = int(count)
            total += int(count)

        upcoming_interviews = list(
            self._db.execute(
                select(JobApplication)
                .where(
                    JobApplication.interview_date.is_not(None),
                    JobApplication.interview_date >= interview_cutoff,
                    JobApplication.status.not_in(_CLOSED_STATUSES),
                )
                .order_by(JobApplication.interview_date.asc(), JobApplication.id.asc())
                .limit(upcoming_limit)
            )
            .scalars()
            .all()
        )

        pending_follow_ups_count = int(
            self._db.execute(
                select(func.count(JobApplication.id)).where(
                    JobApplication.follow_up_date.is_not(None),
                    JobApplication.status.not_in(_CLOSED_STATUSES),
                )
            ).scalar_one()
        )

        recently_added = list(
            self._db.execute(
                select(JobApplication)
                .order_by(JobApplication.created_at.desc(), JobApplication.id.desc())
                .limit(recent_limit)
            )
            .scalars()
            .all()
        )

        recent_ai_rows = list(
            self._db.execute(
                select(AnalysisResult)
                .order_by(AnalysisResult.created_at.desc(), AnalysisResult.id.desc())
                .limit(recent_limit)
            )
            .scalars()
            .all()
        )
        recent_ai_activity = [
            RecentAiActivityItem(
                id=row.id,
                analysis_type=row.analysis_type,
                job_application_id=row.job_application_id,
                created_at=row.created_at,
            )
            for row in recent_ai_rows
        ]

        return DashboardStatsResponse(
            total_applications=total,
            applications_by_status=counts_by_status,
            upcoming_interviews=upcoming_interviews,
            pending_follow_ups_count=pending_follow_ups_count,
            recently_added=recently_added,
            recent_ai_activity=recent_ai_activity,
        )

    def get_follow_ups(self, *, now: Optional[datetime] = None) -> FollowUpsResponse:
        reference_utc = _to_utc(now) if now is not None else utc_now()
        today = reference_utc.date()

        jobs = list(
            self._db.execute(
                select(JobApplication)
                .where(
                    JobApplication.follow_up_date.is_not(None),
                    JobApplication.status.not_in(_CLOSED_STATUSES),
                )
                .order_by(JobApplication.follow_up_date.asc(), JobApplication.id.asc())
            )
            .scalars()
            .all()
        )

        items = [
            FollowUpItem(
                id=job.id,
                company=job.company,
                job_title=job.job_title,
                status=ApplicationStatus(job.status),
                follow_up_date=job.follow_up_date,  # type: ignore[arg-type]
                recruiter_name=job.recruiter_name,
                recruiter_email=job.recruiter_email,
                is_overdue=job.follow_up_date < today,  # type: ignore[operator]
            )
            for job in jobs
        ]
        return FollowUpsResponse(items=items, total=len(items))

    def _get_job_or_none(
        self,
        job_id: int,
        populate_existing: bool = False,
    ) -> Optional[JobApplication]:
        statement = (
            select(JobApplication)
            .where(JobApplication.id == job_id)
            .options(selectinload(JobApplication.history_entries))
        )
        if populate_existing:
            statement = statement.execution_options(populate_existing=True)
        return self._db.execute(statement).scalar_one_or_none()


def _to_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _values_equal(current: Any, incoming: Any) -> bool:
    if isinstance(current, datetime) and isinstance(incoming, datetime):
        return _to_utc(current) == _to_utc(incoming)
    return current == incoming
