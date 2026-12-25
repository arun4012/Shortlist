from datetime import date, datetime, timezone
import re
from typing import List, Optional
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.job_application import ApplicationStatus

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_DATE_YEAR = 2000


def _max_date_year() -> int:
    return datetime.now(timezone.utc).year + 5


def _validate_date_year(value: Optional[date], field_name: str) -> Optional[date]:
    if value is None:
        return None
    max_year = _max_date_year()
    if value.year < MIN_DATE_YEAR or value.year > max_year:
        raise ValueError(f"{field_name} year must be between {MIN_DATE_YEAR} and {max_year}")
    return value


def _strip_optional_str(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _validate_http_url(value: Optional[str]) -> Optional[str]:
    cleaned = _strip_optional_str(value)
    if cleaned is None:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("job_url must be a valid http or https URL")
    return cleaned


def _validate_email(value: Optional[str]) -> Optional[str]:
    cleaned = _strip_optional_str(value)
    if cleaned is None:
        return None
    if not _EMAIL_PATTERN.match(cleaned):
        raise ValueError("recruiter_email must be a valid email address")
    return cleaned


def _normalize_interview_datetime(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class JobApplicationFields(BaseModel):
    job_description: Optional[str] = Field(default=None, max_length=50000)
    location: Optional[str] = Field(default=None, max_length=200)
    job_url: Optional[str] = Field(default=None, max_length=500)
    employment_type: Optional[str] = Field(default=None, max_length=100)
    experience_required: Optional[str] = Field(default=None, max_length=100)
    current_ctc: Optional[str] = Field(default=None, max_length=100)
    expected_ctc: Optional[str] = Field(default=None, max_length=100)
    offered_ctc: Optional[str] = Field(default=None, max_length=100)
    applied_on: Optional[date] = None
    recruiter_name: Optional[str] = Field(default=None, max_length=200)
    recruiter_email: Optional[str] = Field(default=None, max_length=254)
    interview_date: Optional[datetime] = None
    follow_up_date: Optional[date] = None
    notes: Optional[str] = Field(default=None, max_length=20000)

    @field_validator(
        "job_description",
        "location",
        "employment_type",
        "experience_required",
        "current_ctc",
        "expected_ctc",
        "offered_ctc",
        "recruiter_name",
        "notes",
        mode="before",
    )
    @classmethod
    def _clean_optional_text(cls, value: Optional[str]) -> Optional[str]:
        if isinstance(value, str):
            return _strip_optional_str(value)
        return value

    @field_validator("job_url")
    @classmethod
    def _check_job_url(cls, value: Optional[str]) -> Optional[str]:
        return _validate_http_url(value)

    @field_validator("recruiter_email")
    @classmethod
    def _check_recruiter_email(cls, value: Optional[str]) -> Optional[str]:
        return _validate_email(value)

    @field_validator("interview_date")
    @classmethod
    def _check_interview_date(cls, value: Optional[datetime]) -> Optional[datetime]:
        return _normalize_interview_datetime(value)


class JobApplicationCreate(JobApplicationFields):
    company: str = Field(..., min_length=1, max_length=200)
    job_title: str = Field(..., min_length=1, max_length=200)
    status: ApplicationStatus = ApplicationStatus.SAVED

    @field_validator("applied_on", "follow_up_date")
    @classmethod
    def _check_create_date_years(cls, value: Optional[date], info) -> Optional[date]:
        return _validate_date_year(value, info.field_name)

    @field_validator("interview_date")
    @classmethod
    def _check_create_interview_year(cls, value: Optional[datetime]) -> Optional[datetime]:
        if value is not None:
            _validate_date_year(value.date(), "interview_date")
        return value

    @field_validator("company", "job_title", mode="before")
    @classmethod
    def _require_non_blank(cls, value: str) -> str:
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                raise ValueError("Field cannot be blank")
            return cleaned
        return value


class JobApplicationUpdate(JobApplicationFields):
    company: Optional[str] = Field(default=None, min_length=1, max_length=200)
    job_title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    status: Optional[ApplicationStatus] = None

    @field_validator("applied_on", "follow_up_date")
    @classmethod
    def _check_update_date_years(cls, value: Optional[date], info) -> Optional[date]:
        return _validate_date_year(value, info.field_name)

    @field_validator("interview_date")
    @classmethod
    def _check_update_interview_year(cls, value: Optional[datetime]) -> Optional[datetime]:
        if value is not None:
            _validate_date_year(value.date(), "interview_date")
        return value

    @field_validator("company", "job_title", mode="before")
    @classmethod
    def _reject_blank_if_provided(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                raise ValueError("Field cannot be blank")
            return cleaned
        return value

    @model_validator(mode="after")
    def _reject_explicit_null_required_fields(self) -> "JobApplicationUpdate":
        for field_name in ("company", "job_title", "status"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class ApplicationHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_type: str
    previous_status: Optional[ApplicationStatus] = None
    new_status: Optional[ApplicationStatus] = None
    summary: str
    created_at: datetime


class JobApplicationRead(JobApplicationFields):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company: str
    job_title: str
    status: ApplicationStatus
    created_at: datetime
    updated_at: datetime


class JobApplicationDetailRead(JobApplicationRead):
    history_entries: List[ApplicationHistoryRead] = Field(default_factory=list)


class JobApplicationListResponse(BaseModel):
    items: List[JobApplicationRead]
    total: int
    page: int
    page_size: int
