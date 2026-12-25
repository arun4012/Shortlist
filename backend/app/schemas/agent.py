from datetime import date, datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

WorkflowStatus = Literal[
    "pending",
    "running",
    "awaiting_approval",
    "approved",
    "rejected",
    "completed",
    "failed",
]
LearningTaskStatus = Literal["pending", "in_progress", "completed"]
MessageRole = Literal["user", "assistant", "system"]


class AgentChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[int] = Field(default=None, gt=0)

    @field_validator("message", mode="before")
    @classmethod
    def _strip_message(cls, value: str) -> str:
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                raise ValueError("Message cannot be blank.")
            return cleaned
        return value


class AiMessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_id: int
    role: MessageRole
    message: str
    created_at: datetime


class AiConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    created_at: datetime
    updated_at: datetime


class AiConversationDetail(AiConversationSummary):
    messages: List[AiMessageRead] = Field(default_factory=list)


class AgentChatResponse(BaseModel):
    conversation_id: int
    user_message: AiMessageRead
    assistant_message: AiMessageRead
    tools_used: List[str] = Field(default_factory=list)


class ProposedLearningTask(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field(..., min_length=1, max_length=2000)
    due_date: Optional[date] = None


class PreparationDayPlan(BaseModel):
    day: int = Field(..., ge=1, le=30)
    focus: str = Field(..., min_length=1, max_length=200)
    activities: List[str] = Field(..., min_length=1)


class WorkflowStartRequest(BaseModel):
    workflow_type: Literal["job_opportunity_preparation"] = "job_opportunity_preparation"
    job_application_id: Optional[int] = Field(default=None, gt=0)
    job_description: Optional[str] = Field(default=None, max_length=50000)
    resume_id: Optional[int] = Field(default=None, gt=0)
    days: int = Field(default=7, ge=1, le=14)

    @model_validator(mode="after")
    def _require_job_source(self) -> "WorkflowStartRequest":
        pasted = (self.job_description or "").strip()
        self.job_description = pasted or None
        if self.job_application_id is None and self.job_description is None:
            raise ValueError("Provide either job_application_id or job_description.")
        return self


class WorkflowApprovalRequest(BaseModel):
    approved_task_indices: Optional[List[int]] = None
    decision_note: Optional[str] = Field(default=None, max_length=500)


class AgentWorkflowRunSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    workflow_type: str
    workflow_status: WorkflowStatus
    created_at: datetime
    completed_at: Optional[datetime] = None


class AgentWorkflowRunRead(AgentWorkflowRunSummary):
    input_data: Dict[str, Any]
    result_data: Optional[Dict[str, Any]] = None


class LearningTaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: Optional[str] = None
    related_job_id: Optional[int] = None
    due_date: Optional[date] = None
    status: LearningTaskStatus
    created_at: datetime
    completed_at: Optional[datetime] = None


class LearningTaskStatusUpdate(BaseModel):
    status: LearningTaskStatus
