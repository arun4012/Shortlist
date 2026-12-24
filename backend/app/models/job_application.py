from datetime import date, datetime, timezone
from enum import Enum
from typing import List, Optional

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ApplicationStatus(str, Enum):
    SAVED = "Saved"
    APPLIED = "Applied"
    ASSESSMENT = "Assessment"
    INTERVIEW = "Interview"
    HR_DISCUSSION = "HR Discussion"
    OFFER = "Offer"
    REJECTED = "Rejected"
    WITHDRAWN = "Withdrawn"


ALLOWED_STATUS_VALUES = tuple(status.value for status in ApplicationStatus)
_STATUS_SQL_LIST = ", ".join(f"'{value}'" for value in ALLOWED_STATUS_VALUES)


def utc_now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class JobApplication(Base):
    __tablename__ = "job_applications"
    __table_args__ = (
        CheckConstraint(
            f"status IN ({_STATUS_SQL_LIST})",
            name="ck_job_applications_status",
        ),
        Index("ix_job_applications_company", "company"),
        Index("ix_job_applications_job_title", "job_title"),
        Index("ix_job_applications_status", "status"),
        Index("ix_job_applications_applied_on", "applied_on"),
        Index("ix_job_applications_follow_up_date", "follow_up_date"),
        Index("ix_job_applications_interview_date", "interview_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company: Mapped[str] = mapped_column(String(200), nullable=False)
    job_title: Mapped[str] = mapped_column(String(200), nullable=False)
    job_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    location: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    job_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    employment_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    experience_required: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    current_ctc: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    expected_ctc: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    offered_ctc: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=ApplicationStatus.SAVED.value,
        server_default=ApplicationStatus.SAVED.value,
    )
    applied_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    recruiter_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    recruiter_email: Mapped[Optional[str]] = mapped_column(String(254), nullable=True)
    interview_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    follow_up_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )

    history_entries: Mapped[List["ApplicationHistory"]] = relationship(
        back_populates="job_application",
        cascade="all, delete-orphan",
        order_by="ApplicationHistory.created_at.desc(), ApplicationHistory.id.desc()",
    )


class ApplicationHistory(Base):
    __tablename__ = "application_history"
    __table_args__ = (
        CheckConstraint(
            f"previous_status IS NULL OR previous_status IN ({_STATUS_SQL_LIST})",
            name="ck_application_history_previous_status",
        ),
        CheckConstraint(
            f"new_status IS NULL OR new_status IN ({_STATUS_SQL_LIST})",
            name="ck_application_history_new_status",
        ),
        Index("ix_application_history_job_application_id", "job_application_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_application_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("job_applications.id", ondelete="CASCADE"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    previous_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    new_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    job_application: Mapped[JobApplication] = relationship(back_populates="history_entries")
