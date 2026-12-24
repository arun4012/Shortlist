from datetime import date, datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.models.job_application import ApplicationStatus
from app.schemas.job_application import JobApplicationRead


class RecentAiActivityItem(BaseModel):
    """Placeholder schema for Module 2 recent AI analysis activity entries."""

    id: int
    analysis_type: str
    job_application_id: Optional[int] = None
    created_at: datetime


class FollowUpItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company: str
    job_title: str
    status: ApplicationStatus
    follow_up_date: date
    recruiter_name: Optional[str] = None
    recruiter_email: Optional[str] = None
    is_overdue: bool


class FollowUpsResponse(BaseModel):
    items: List[FollowUpItem]
    total: int


class DashboardStatsResponse(BaseModel):
    total_applications: int
    applications_by_status: Dict[str, int]
    upcoming_interviews: List[JobApplicationRead]
    pending_follow_ups_count: int
    recently_added: List[JobApplicationRead]
    recent_ai_activity: List[RecentAiActivityItem] = Field(default_factory=list)
