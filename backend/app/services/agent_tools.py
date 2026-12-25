import json
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.agent import LearningTask
from app.models.analyzer import AnalysisResult, Resume
from app.models.job_application import ApplicationStatus, JobApplication
from app.schemas.agent import ProposedLearningTask
from app.services.career_service import CareerService
from app.services.rag_store import VectorStore

_CLOSED_STATUSES = {
    ApplicationStatus.REJECTED.value,
    ApplicationStatus.WITHDRAWN.value,
}

READ_ONLY_TOOL_NAMES: Tuple[str, ...] = (
    "list_active_jobs",
    "get_follow_ups",
    "get_job_details",
    "get_latest_resume",
    "get_analysis_results",
    "search_career_knowledge",
)
WRITE_TOOL_NAMES: Tuple[str, ...] = ("save_approved_learning_tasks",)


class ToolPermissionError(PermissionError):
    """Raised when an agent attempts a restricted or unapproved write operation."""


class CareerAgentTools:
    """Explicitly scoped tools for the Career AI Agent.

    No arbitrary SQL, filesystem traversal, or shell execution is exposed.
    All write operations require an explicit approved=True gate.
    """

    def __init__(
        self,
        db: Session,
        vector_store: Optional[VectorStore] = None,
    ) -> None:
        self._db = db
        self._career_service = CareerService(db)
        self._vector_store = vector_store

    @staticmethod
    def allowed_tool_names() -> Tuple[str, ...]:
        return READ_ONLY_TOOL_NAMES + WRITE_TOOL_NAMES

    def list_active_jobs(self, *, limit: int = 20) -> List[Dict[str, Any]]:
        safe_limit = min(max(int(limit), 1), 100)
        items, _ = self._career_service.list_jobs(sort_order="desc", page=1, page_size=100)
        active = [job for job in items if job.status not in _CLOSED_STATUSES][:safe_limit]
        return [
            {
                "id": job.id,
                "company": job.company,
                "job_title": job.job_title,
                "status": job.status,
                "applied_on": job.applied_on.isoformat() if job.applied_on else None,
                "interview_date": job.interview_date.isoformat() if job.interview_date else None,
                "follow_up_date": job.follow_up_date.isoformat() if job.follow_up_date else None,
            }
            for job in active
        ]

    def get_follow_ups(self) -> List[Dict[str, Any]]:
        response = self._career_service.get_follow_ups()
        return [
            {
                "id": item.id,
                "company": item.company,
                "job_title": item.job_title,
                "status": item.status.value,
                "follow_up_date": item.follow_up_date.isoformat(),
                "recruiter_name": item.recruiter_name,
                "recruiter_email": item.recruiter_email,
                "is_overdue": item.is_overdue,
            }
            for item in response.items
        ]

    def get_job_details(self, job_id: int) -> Optional[Dict[str, Any]]:
        job = self._career_service.get_job(int(job_id))
        if job is None:
            return None
        return {
            "id": job.id,
            "company": job.company,
            "job_title": job.job_title,
            "status": job.status,
            "location": job.location,
            "experience_required": job.experience_required,
            "job_description": job.job_description,
            "applied_on": job.applied_on.isoformat() if job.applied_on else None,
            "interview_date": job.interview_date.isoformat() if job.interview_date else None,
            "follow_up_date": job.follow_up_date.isoformat() if job.follow_up_date else None,
        }

    def get_latest_resume(self, resume_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
        if resume_id is not None:
            resume = self._db.get(Resume, int(resume_id))
        else:
            resume = (
                self._db.execute(
                    select(Resume)
                    .order_by(Resume.uploaded_at.desc(), Resume.id.desc())
                    .limit(1)
                )
                .scalars()
                .first()
            )
        if resume is None:
            return None
        return {
            "id": resume.id,
            "file_name": resume.file_name,
            "version": resume.version,
            "extracted_text": resume.extracted_text,
        }

    def get_analysis_results(
        self,
        *,
        job_application_id: Optional[int] = None,
        limit: int = 5,
    ) -> List[Dict[str, Any]]:
        safe_limit = min(max(int(limit), 1), 20)
        stmt = select(AnalysisResult)
        if job_application_id is not None:
            stmt = stmt.where(AnalysisResult.job_application_id == int(job_application_id))
        stmt = stmt.order_by(AnalysisResult.created_at.desc(), AnalysisResult.id.desc()).limit(
            safe_limit
        )
        rows = list(self._db.execute(stmt).scalars().all())
        summaries: List[Dict[str, Any]] = []
        for row in rows:
            parsed = json.loads(row.analysis_result)
            summaries.append(
                {
                    "id": row.id,
                    "resume_id": row.resume_id,
                    "job_application_id": row.job_application_id,
                    "analysis_type": row.analysis_type,
                    "resume_summary": parsed.get("resume_summary", ""),
                    "missing_skills": [
                        item.get("skill", "")
                        for item in parsed.get("missing_skills", [])
                        if isinstance(item, dict) and item.get("skill")
                    ],
                    "created_at": row.created_at.isoformat(),
                }
            )
        return summaries

    def search_career_knowledge(
        self,
        *,
        query: str,
        top_k: int = 4,
        min_relevance: float = 0.25,
    ) -> List[Dict[str, Any]]:
        if self._vector_store is None or not query.strip():
            return []
        from app.services.rag_store import reindex_missing_documents

        reindex_missing_documents(self._db, self._vector_store)
        safe_k = min(max(int(top_k), 1), 10)
        chunks = self._vector_store.search(query=query.strip(), top_k=safe_k)
        return [
            {
                "document_id": chunk.document_id,
                "file_name": chunk.file_name,
                "file_type": chunk.file_type,
                "chunk_index": chunk.chunk_index,
                "relevance_score": chunk.relevance_score,
                "text": chunk.text,
            }
            for chunk in chunks
            if chunk.relevance_score >= min_relevance
        ]

    def save_approved_learning_tasks(
        self,
        *,
        tasks: List[ProposedLearningTask],
        related_job_id: Optional[int] = None,
        approved: bool = False,
    ) -> List[LearningTask]:
        if approved is not True:
            raise ToolPermissionError(
                "Human approval is required before creating learning tasks."
            )
        if not tasks:
            return []

        valid_job_id: Optional[int] = None
        if related_job_id is not None:
            job = self._db.get(JobApplication, int(related_job_id))
            if job is None:
                raise ValueError("Related job application was not found.")
            valid_job_id = job.id

        created: List[LearningTask] = []
        for raw_task in tasks:
            validated = ProposedLearningTask.model_validate(raw_task)
            record = LearningTask(
                title=validated.title.strip(),
                description=validated.description.strip(),
                related_job_id=valid_job_id,
                due_date=validated.due_date,
                status="pending",
            )
            self._db.add(record)
            created.append(record)

        self._db.commit()
        for record in created:
            self._db.refresh(record)
        return created
