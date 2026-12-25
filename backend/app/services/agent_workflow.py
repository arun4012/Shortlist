from datetime import date, timedelta
import json
from typing import Any, Callable, Dict, List, Optional, Tuple, TypedDict, TypeVar

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.observability import ObservabilityTracer, get_tracer
from app.models.agent import AgentWorkflowRun
from app.models.job_application import utc_now
from app.schemas.agent import (
    PreparationDayPlan,
    ProposedLearningTask,
    WorkflowApprovalRequest,
    WorkflowStartRequest,
)
from app.schemas.analyzer import (
    GeneratedQuestionsOutput,
    JobDescriptionAnalysisOutput,
    ResumeMatchOutput,
)
from app.services.agent_tools import CareerAgentTools
from app.services.jd_analyzer import AnalyzerInputError, resolve_job_description
from app.services.llm_provider import LLMConfigurationError, LLMProvider, LLMProviderError
from app.services.prompts import (
    build_interview_questions_prompts,
    build_jd_analysis_prompts,
    build_prep_plan_prompts,
    build_resume_match_prompts,
)

T = TypeVar("T")


class WorkflowConflictError(ValueError):
    """Raised when approving/rejecting a workflow that is not awaiting approval."""


class PreparationPlanLLMOutput(BaseModel):
    learning_recommendations: List[str] = Field(default_factory=list)
    preparation_plan: List[PreparationDayPlan] = Field(default_factory=list)
    proposed_tasks: List[ProposedLearningTask] = Field(default_factory=list)


class PrepWorkflowState(TypedDict, total=False):
    workflow_id: int
    job_application_id: Optional[int]
    job_description: str
    resume_id: Optional[int]
    resume_text: str
    days: int
    steps_completed: List[str]
    jd_analysis: Dict[str, Any]
    matching_skills: List[Dict[str, Any]]
    missing_skills: List[Dict[str, Any]]
    resume_summary: str
    career_notes_used: List[Dict[str, Any]]
    interview_questions: List[Dict[str, Any]]
    learning_recommendations: List[str]
    preparation_plan: List[Dict[str, Any]]
    proposed_tasks: List[Dict[str, Any]]
    decision: str
    approved_task_indices: Optional[List[int]]
    decision_note: Optional[str]
    saved_task_ids: List[int]
    error: Optional[str]


def _run_with_retry(fn: Callable[[], T], *, max_retries: int) -> T:
    attempts = max(1, int(max_retries))
    last_error: Optional[Exception] = None
    for _ in range(attempts):
        try:
            return fn()
        except (LLMConfigurationError, AnalyzerInputError):
            raise
        except LLMProviderError as exc:
            last_error = exc
    assert last_error is not None
    raise last_error


class JobPreparationWorkflowService:
    """Single orchestrated LangGraph workflow with human-in-the-loop approval and SQLite persistence."""

    def __init__(
        self,
        *,
        db: Session,
        tools: CareerAgentTools,
        llm_provider: LLMProvider,
        max_retries: int = 2,
        tracer: Optional[ObservabilityTracer] = None,
    ) -> None:
        self._db = db
        self._tools = tools
        self._llm = llm_provider
        self._max_retries = max(1, int(max_retries))
        self._tracer = tracer
        self._checkpointer = MemorySaver()

    def _trace_node(
        self,
        step_name: str,
        fn: Callable[[PrepWorkflowState], Dict[str, Any]],
    ) -> Callable[[PrepWorkflowState], Dict[str, Any]]:
        def _wrapped(state: PrepWorkflowState) -> Dict[str, Any]:
            tracer = self._tracer or get_tracer()
            with tracer.span(
                "agent.workflow_node",
                {
                    "component": "agent_workflow",
                    "workflow_id": state.get("workflow_id"),
                    "workflow_step": step_name,
                    "days": state.get("days"),
                },
            ):
                return fn(state)

        return _wrapped

    def _build_graph(self):
        graph = StateGraph(PrepWorkflowState)

        graph.add_node("retrieve_context", self._trace_node("retrieve_context", self._node_retrieve_context))
        graph.add_node("analyze_requirements", self._trace_node("analyze_requirements", self._node_analyze_requirements))
        graph.add_node("identify_skill_gaps", self._trace_node("identify_skill_gaps", self._node_identify_skill_gaps))
        graph.add_node("retrieve_rag_notes", self._trace_node("retrieve_rag_notes", self._node_retrieve_rag_notes))
        graph.add_node("generate_questions", self._trace_node("generate_questions", self._node_generate_questions))
        graph.add_node("generate_plan", self._trace_node("generate_plan", self._node_generate_plan))
        # Leave await_approval unwrapped so LangGraph GraphInterrupt is not logged as an error.
        graph.add_node("await_approval", self._node_await_approval)
        graph.add_node("apply_decision", self._trace_node("apply_decision", self._node_apply_decision))

        graph.add_edge(START, "retrieve_context")
        graph.add_edge("retrieve_context", "analyze_requirements")
        graph.add_edge("analyze_requirements", "identify_skill_gaps")
        graph.add_edge("identify_skill_gaps", "retrieve_rag_notes")
        graph.add_edge("retrieve_rag_notes", "generate_questions")
        graph.add_edge("generate_questions", "generate_plan")
        graph.add_edge("generate_plan", "await_approval")
        graph.add_edge("await_approval", "apply_decision")
        graph.add_edge("apply_decision", END)

        return graph.compile(checkpointer=self._checkpointer)

    def _node_retrieve_context(self, state: PrepWorkflowState) -> Dict[str, Any]:
        resolved_jd = resolve_job_description(
            self._db,
            job_application_id=state.get("job_application_id"),
            pasted_job_description=state.get("job_description"),
        )
        resume_record = self._tools.get_latest_resume(resume_id=state.get("resume_id"))
        steps = list(state.get("steps_completed", []))
        steps.extend(["retrieve_job_description", "retrieve_resume"])
        return {
            "job_application_id": resolved_jd.job_application_id,
            "job_description": resolved_jd.text,
            "resume_id": resume_record["id"] if resume_record else None,
            "resume_text": resume_record["extracted_text"] if resume_record else "",
            "steps_completed": steps,
        }

    def _node_analyze_requirements(self, state: PrepWorkflowState) -> Dict[str, Any]:
        system_prompt, user_prompt = build_jd_analysis_prompts(state["job_description"])
        analysis = _run_with_retry(
            lambda: self._llm.generate_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                schema=JobDescriptionAnalysisOutput,
            ),
            max_retries=self._max_retries,
        )
        steps = list(state.get("steps_completed", [])) + ["analyze_job_requirements"]
        return {
            "jd_analysis": analysis.model_dump(mode="json"),
            "steps_completed": steps,
        }

    def _node_identify_skill_gaps(self, state: PrepWorkflowState) -> Dict[str, Any]:
        steps = list(state.get("steps_completed", [])) + ["identify_skill_gaps"]
        resume_text = state.get("resume_text", "")
        if not resume_text.strip():
            # Honest fallback when user has not uploaded a resume yet.
            jd_skills = state.get("jd_analysis", {}).get("technical_skills", [])
            missing = [
                {
                    "skill": skill,
                    "evidence_level": "not_evidenced",
                    "reason": "No resume was provided for comparison.",
                }
                for skill in jd_skills[:10]
            ]
            return {
                "resume_summary": "No resume uploaded yet; skills listed from job description for review.",
                "matching_skills": [],
                "missing_skills": missing,
                "steps_completed": steps,
            }

        system_prompt, user_prompt = build_resume_match_prompts(
            resume_text,
            state["job_description"],
        )
        report = _run_with_retry(
            lambda: self._llm.generate_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                schema=ResumeMatchOutput,
            ),
            max_retries=self._max_retries,
        )
        return {
            "resume_summary": report.resume_summary,
            "matching_skills": [item.model_dump(mode="json") for item in report.matching_skills],
            "missing_skills": [item.model_dump(mode="json") for item in report.missing_skills],
            "steps_completed": steps,
        }

    def _node_retrieve_rag_notes(self, state: PrepWorkflowState) -> Dict[str, Any]:
        missing_names = [item["skill"] for item in state.get("missing_skills", []) if item.get("skill")]
        jd_summary = state.get("jd_analysis", {}).get("summary", "")
        query = " ".join(missing_names[:5]) or jd_summary[:200]
        hits = self._tools.search_career_knowledge(query=query, top_k=4, min_relevance=0.25)
        steps = list(state.get("steps_completed", [])) + ["retrieve_career_notes"]
        return {
            "career_notes_used": [
                {
                    "document_id": h["document_id"],
                    "file_name": h["file_name"],
                    "relevance_score": h["relevance_score"],
                    "excerpt": h["text"][:240],
                }
                for h in hits
            ],
            "steps_completed": steps,
        }

    def _node_generate_questions(self, state: PrepWorkflowState) -> Dict[str, Any]:
        missing_names = [item["skill"] for item in state.get("missing_skills", []) if item.get("skill")]
        system_prompt, user_prompt = build_interview_questions_prompts(
            job_description=state["job_description"],
            categories=["technical", "behavioural", "scenario", "skill_gap"],
            question_count=6,
            resume_text=state.get("resume_text", ""),
            skill_gaps=missing_names,
        )
        generated = _run_with_retry(
            lambda: self._llm.generate_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                schema=GeneratedQuestionsOutput,
            ),
            max_retries=self._max_retries,
        )
        steps = list(state.get("steps_completed", [])) + ["generate_interview_questions"]
        return {
            "interview_questions": [q.model_dump(mode="json") for q in generated.questions],
            "steps_completed": steps,
        }

    def _node_generate_plan(self, state: PrepWorkflowState) -> Dict[str, Any]:
        jd_summary = state.get("jd_analysis", {}).get("summary", "")
        missing_names = [item["skill"] for item in state.get("missing_skills", []) if item.get("skill")]
        notes_text = [n["excerpt"] for n in state.get("career_notes_used", [])]
        days = int(state.get("days", 7))

        system_prompt, user_prompt = build_prep_plan_prompts(
            job_summary=jd_summary,
            missing_skills=missing_names,
            career_notes=notes_text,
            days=days,
        )
        plan_output = _run_with_retry(
            lambda: self._llm.generate_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                schema=PreparationPlanLLMOutput,
            ),
            max_retries=self._max_retries,
        )

        # Ensure every proposed task has a sensible ISO due date within the prep window if omitted.
        today = date.today()
        serialized_tasks: List[Dict[str, Any]] = []
        for idx, task in enumerate(plan_output.proposed_tasks):
            due = task.due_date or (today + timedelta(days=min(idx + 1, days)))
            serialized_tasks.append(
                {
                    "title": task.title,
                    "description": task.description,
                    "due_date": due.isoformat(),
                }
            )

        steps = list(state.get("steps_completed", [])) + [
            "generate_preparation_plan",
            "propose_learning_tasks",
        ]
        return {
            "learning_recommendations": plan_output.learning_recommendations,
            "preparation_plan": [day.model_dump(mode="json") for day in plan_output.preparation_plan],
            "proposed_tasks": serialized_tasks,
            "steps_completed": steps,
        }

    def _node_await_approval(self, state: PrepWorkflowState) -> Dict[str, Any]:
        decision_payload = interrupt(
            {
                "workflow_id": state["workflow_id"],
                "proposed_tasks": state.get("proposed_tasks", []),
            }
        )
        return {
            "decision": decision_payload.get("decision", "reject"),
            "approved_task_indices": decision_payload.get("approved_task_indices"),
            "decision_note": decision_payload.get("decision_note"),
        }

    def _node_apply_decision(self, state: PrepWorkflowState) -> Dict[str, Any]:
        steps = list(state.get("steps_completed", []))
        if state.get("decision") != "approve":
            steps.append("rejected_by_user")
            return {"saved_task_ids": [], "steps_completed": steps}

        all_tasks = state.get("proposed_tasks", [])
        indices = state.get("approved_task_indices")
        if indices is None:
            selected_raw = all_tasks
        else:
            selected_raw = [
                all_tasks[idx]
                for idx in sorted(set(indices))
                if 0 <= idx < len(all_tasks)
            ]

        validated_tasks = [ProposedLearningTask.model_validate(item) for item in selected_raw]
        saved = self._tools.save_approved_learning_tasks(
            tasks=validated_tasks,
            related_job_id=state.get("job_application_id"),
            approved=True,
        )
        steps.extend(["approved_by_user", "saved_learning_tasks"])
        return {
            "saved_task_ids": [item.id for item in saved],
            "steps_completed": steps,
        }

    def start_workflow(self, payload: WorkflowStartRequest) -> AgentWorkflowRun:
        run = AgentWorkflowRun(
            workflow_type=payload.workflow_type,
            workflow_status="running",
            input_data=payload.model_dump_json(),
        )
        self._db.add(run)
        self._db.commit()
        self._db.refresh(run)

        initial_state: PrepWorkflowState = {
            "workflow_id": run.id,
            "job_application_id": payload.job_application_id,
            "job_description": payload.job_description or "",
            "resume_id": payload.resume_id,
            "days": payload.days,
            "steps_completed": ["received_request"],
        }

        compiled = self._build_graph()
        config = {"configurable": {"thread_id": f"workflow-{run.id}"}}

        try:
            final_state = compiled.invoke(initial_state, config=config)
        except (AnalyzerInputError, LLMConfigurationError, LLMProviderError) as exc:
            run.workflow_status = "failed"
            run.result_data = json.dumps({"error": str(exc), "steps_completed": ["received_request"]})
            run.completed_at = utc_now()
            self._db.commit()
            self._db.refresh(run)
            return run

        if "__interrupt__" in final_state:
            persisted = _extract_result_snapshot(final_state)
            run.workflow_status = "awaiting_approval"
            run.result_data = json.dumps(persisted)
            self._db.commit()
            self._db.refresh(run)
            return run

        # Defensive fallback (graph always interrupts before apply_decision)
        run.workflow_status = "completed"
        run.result_data = json.dumps(_extract_result_snapshot(final_state))
        run.completed_at = utc_now()
        self._db.commit()
        self._db.refresh(run)
        return run

    def approve_workflow(
        self,
        workflow_id: int,
        approval: Optional[WorkflowApprovalRequest] = None,
    ) -> Optional[AgentWorkflowRun]:
        return self._resolve_decision(
            workflow_id=workflow_id,
            decision="approve",
            approved_task_indices=approval.approved_task_indices if approval else None,
            decision_note=approval.decision_note if approval else None,
        )

    def reject_workflow(
        self,
        workflow_id: int,
        rejection: Optional[WorkflowApprovalRequest] = None,
    ) -> Optional[AgentWorkflowRun]:
        return self._resolve_decision(
            workflow_id=workflow_id,
            decision="reject",
            approved_task_indices=None,
            decision_note=rejection.decision_note if rejection else None,
        )

    def _resolve_decision(
        self,
        *,
        workflow_id: int,
        decision: str,
        approved_task_indices: Optional[List[int]],
        decision_note: Optional[str],
    ) -> Optional[AgentWorkflowRun]:
        run = self._db.get(AgentWorkflowRun, workflow_id)
        if run is None:
            return None
        if run.workflow_status != "awaiting_approval":
            raise WorkflowConflictError(
                f"Workflow is '{run.workflow_status}' and cannot be {decision}d."
            )

        snapshot = json.loads(run.result_data) if run.result_data else {}
        compiled = self._build_graph()
        config = {"configurable": {"thread_id": f"workflow-{run.id}"}}

        # Check whether the in-memory LangGraph checkpoint is still present.
        graph_state = compiled.get_state(config)
        if graph_state.next:
            resumed = compiled.invoke(
                Command(
                    resume={
                        "decision": decision,
                        "approved_task_indices": approved_task_indices,
                        "decision_note": decision_note,
                    }
                ),
                config=config,
            )
            updated_snapshot = _extract_result_snapshot(resumed)
        else:
            # Restart-safe recovery path: resume approval step directly from SQLite snapshot.
            apply_state: PrepWorkflowState = {
                **snapshot,
                "workflow_id": run.id,
                "decision": decision,
                "approved_task_indices": approved_task_indices,
                "decision_note": decision_note,
            }
            delta = self._node_apply_decision(apply_state)
            updated_snapshot = {**snapshot, **delta}

        updated_snapshot["decision_note"] = decision_note
        run.workflow_status = "completed" if decision == "approve" else "rejected"
        run.result_data = json.dumps(updated_snapshot)
        run.completed_at = utc_now()
        self._db.commit()
        self._db.refresh(run)
        return run


def _extract_result_snapshot(state: Dict[str, Any]) -> Dict[str, Any]:
    keys = (
        "job_application_id",
        "resume_id",
        "days",
        "steps_completed",
        "jd_analysis",
        "resume_summary",
        "matching_skills",
        "missing_skills",
        "career_notes_used",
        "interview_questions",
        "learning_recommendations",
        "preparation_plan",
        "proposed_tasks",
        "saved_task_ids",
        "decision_note",
        "error",
    )
    return {key: state[key] for key in keys if key in state}
