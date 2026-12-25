from dataclasses import dataclass
from typing import Optional, Tuple

from sqlalchemy.orm import Session

from app.models.job_application import JobApplication
from app.schemas.analyzer import JobDescriptionAnalysisOutput
from app.services.llm_provider import LLMProvider
from app.services.prompts import build_jd_analysis_prompts


class AnalyzerInputError(ValueError):
    """Raised when required analyzer input records are missing or empty."""


@dataclass(frozen=True)
class ResolvedJobDescription:
    text: str
    job_application_id: Optional[int]
    source: str  # "saved_application" or "pasted"
    company: Optional[str] = None
    job_title: Optional[str] = None


def resolve_job_description(
    db: Session,
    *,
    job_application_id: Optional[int] = None,
    pasted_job_description: Optional[str] = None,
) -> ResolvedJobDescription:
    """Resolve a job description from either a pasted string or a saved application."""
    pasted = (pasted_job_description or "").strip()
    if pasted:
        return ResolvedJobDescription(
            text=pasted,
            job_application_id=job_application_id,
            source="pasted",
        )

    if job_application_id is None:
        raise AnalyzerInputError("Provide either job_application_id or job_description.")

    job = db.get(JobApplication, job_application_id)
    if job is None:
        raise AnalyzerInputError("Selected job application was not found.")

    saved_jd = (job.job_description or "").strip()
    if not saved_jd:
        raise AnalyzerInputError(
            "Selected job application does not have a saved job description. "
            "Paste a job description or update the application first."
        )

    return ResolvedJobDescription(
        text=saved_jd,
        job_application_id=job.id,
        source="saved_application",
        company=job.company,
        job_title=job.job_title,
    )


def analyze_job_description(
    db: Session,
    llm_provider: LLMProvider,
    *,
    job_application_id: Optional[int] = None,
    pasted_job_description: Optional[str] = None,
) -> Tuple[ResolvedJobDescription, JobDescriptionAnalysisOutput]:
    """Extract structured requirements, skills, experience, and responsibilities from a JD."""
    resolved = resolve_job_description(
        db,
        job_application_id=job_application_id,
        pasted_job_description=pasted_job_description,
    )
    system_prompt, user_prompt = build_jd_analysis_prompts(resolved.text)
    analysis = llm_provider.generate_structured(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        schema=JobDescriptionAnalysisOutput,
    )
    return resolved, analysis
