import json
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.analyzer import get_vector_store
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.agent import AgentWorkflowRun, LearningTask
from app.models.job_application import utc_now
from app.schemas.agent import (
    AgentChatRequest,
    AgentChatResponse,
    AgentWorkflowRunRead,
    AgentWorkflowRunSummary,
    AiConversationDetail,
    AiConversationSummary,
    LearningTaskRead,
    LearningTaskStatus,
    LearningTaskStatusUpdate,
    WorkflowApprovalRequest,
    WorkflowStartRequest,
)
from app.services.agent_chat import CareerAgentChatService, ConversationNotFoundError
from app.services.agent_tools import CareerAgentTools
from app.services.agent_workflow import JobPreparationWorkflowService, WorkflowConflictError
from app.services.llm_provider import LLMConfigurationError, LLMProvider, build_llm_provider
from app.services.rag_store import VectorStore

router = APIRouter(prefix="/agent", tags=["agent"])


def get_optional_llm_provider(settings: Settings = Depends(get_settings)) -> Optional[LLMProvider]:
    """Return configured LLM provider or None when LLM_API_KEY is unset."""
    try:
        return build_llm_provider(settings)
    except LLMConfigurationError:
        return None


def get_required_llm_provider(settings: Settings = Depends(get_settings)) -> LLMProvider:
    try:
        return build_llm_provider(settings)
    except LLMConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


def _to_workflow_read(run: AgentWorkflowRun) -> AgentWorkflowRunRead:
    return AgentWorkflowRunRead(
        id=run.id,
        workflow_type=run.workflow_type,
        workflow_status=run.workflow_status,  # type: ignore[arg-type]
        created_at=run.created_at,
        completed_at=run.completed_at,
        input_data=json.loads(run.input_data) if run.input_data else {},
        result_data=json.loads(run.result_data) if run.result_data else None,
    )


@router.post("/chat", response_model=AgentChatResponse)
def agent_chat(
    payload: AgentChatRequest,
    db: Session = Depends(get_db),
    vector_store: VectorStore = Depends(get_vector_store),
    llm_provider: Optional[LLMProvider] = Depends(get_optional_llm_provider),
) -> AgentChatResponse:
    tools = CareerAgentTools(db, vector_store=vector_store)
    service = CareerAgentChatService(db=db, tools=tools, llm_provider=llm_provider)
    try:
        convo, user_msg, assistant_msg, tools_used = service.send_message(
            message=payload.message,
            conversation_id=payload.conversation_id,
        )
    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return AgentChatResponse(
        conversation_id=convo.id,
        user_message=user_msg,
        assistant_message=assistant_msg,
        tools_used=tools_used,
    )


@router.get("/conversations", response_model=List[AiConversationSummary])
def list_conversations(db: Session = Depends(get_db)) -> List[AiConversationSummary]:
    service = CareerAgentChatService(db=db, tools=CareerAgentTools(db))
    return service.list_conversations()


@router.get("/conversations/{conversation_id}", response_model=AiConversationDetail)
def get_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
) -> AiConversationDetail:
    service = CareerAgentChatService(db=db, tools=CareerAgentTools(db))
    convo = service.get_conversation(conversation_id)
    if convo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    return convo


@router.post(
    "/workflows",
    response_model=AgentWorkflowRunRead,
    status_code=status.HTTP_201_CREATED,
)
def start_workflow(
    payload: WorkflowStartRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    vector_store: VectorStore = Depends(get_vector_store),
    llm_provider: LLMProvider = Depends(get_required_llm_provider),
) -> AgentWorkflowRunRead:
    tools = CareerAgentTools(db, vector_store=vector_store)
    service = JobPreparationWorkflowService(
        db=db,
        tools=tools,
        llm_provider=llm_provider,
        max_retries=settings.agent_max_retries,
    )
    run = service.start_workflow(payload)
    return _to_workflow_read(run)


@router.get("/workflows", response_model=List[AgentWorkflowRunSummary])
def list_workflows(db: Session = Depends(get_db)) -> List[AgentWorkflowRunSummary]:
    runs = list(
        db.execute(
            select(AgentWorkflowRun).order_by(
                AgentWorkflowRun.created_at.desc(),
                AgentWorkflowRun.id.desc(),
            )
        )
        .scalars()
        .all()
    )
    return [AgentWorkflowRunSummary.model_validate(run) for run in runs]


@router.get("/workflows/{workflow_id}", response_model=AgentWorkflowRunRead)
def get_workflow(
    workflow_id: int,
    db: Session = Depends(get_db),
) -> AgentWorkflowRunRead:
    run = db.get(AgentWorkflowRun, workflow_id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workflow run not found",
        )
    return _to_workflow_read(run)


@router.post("/workflows/{workflow_id}/approve", response_model=AgentWorkflowRunRead)
def approve_workflow(
    workflow_id: int,
    payload: Optional[WorkflowApprovalRequest] = None,
    db: Session = Depends(get_db),
    llm_provider: Optional[LLMProvider] = Depends(get_optional_llm_provider),
) -> AgentWorkflowRunRead:
    tools = CareerAgentTools(db)
    # Approval step only persists approved tasks; LLM is not invoked during apply_decision.
    service = JobPreparationWorkflowService(
        db=db,
        tools=tools,
        llm_provider=llm_provider,  # type: ignore[arg-type]
    )
    try:
        run = service.approve_workflow(workflow_id, payload)
    except WorkflowConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workflow run not found",
        )
    return _to_workflow_read(run)


@router.post("/workflows/{workflow_id}/reject", response_model=AgentWorkflowRunRead)
def reject_workflow(
    workflow_id: int,
    payload: Optional[WorkflowApprovalRequest] = None,
    db: Session = Depends(get_db),
    llm_provider: Optional[LLMProvider] = Depends(get_optional_llm_provider),
) -> AgentWorkflowRunRead:
    tools = CareerAgentTools(db)
    service = JobPreparationWorkflowService(
        db=db,
        tools=tools,
        llm_provider=llm_provider,  # type: ignore[arg-type]
    )
    try:
        run = service.reject_workflow(workflow_id, payload)
    except WorkflowConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workflow run not found",
        )
    return _to_workflow_read(run)


@router.get("/tasks", response_model=List[LearningTaskRead])
def list_learning_tasks(
    status_filter: Optional[LearningTaskStatus] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> List[LearningTaskRead]:
    stmt = select(LearningTask)
    if status_filter is not None:
        stmt = stmt.where(LearningTask.status == status_filter)
    stmt = stmt.order_by(LearningTask.created_at.desc(), LearningTask.id.desc())
    rows = list(db.execute(stmt).scalars().all())
    return [LearningTaskRead.model_validate(row) for row in rows]


@router.patch("/tasks/{task_id}", response_model=LearningTaskRead)
def update_learning_task_status(
    task_id: int,
    payload: LearningTaskStatusUpdate,
    db: Session = Depends(get_db),
) -> LearningTaskRead:
    task = db.get(LearningTask, task_id)
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Learning task not found",
        )
    task.status = payload.status
    task.completed_at = utc_now() if payload.status == "completed" else None
    db.commit()
    db.refresh(task)
    return LearningTaskRead.model_validate(task)
