from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ResumeRead(BaseModel):
    """Metadata returned for uploaded resumes (internal storage path omitted)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    file_name: str
    version: int
    uploaded_at: datetime
    character_count: int


class DocumentRead(BaseModel):
    """Metadata returned for uploaded career documents (internal storage path omitted)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    file_name: str
    file_type: str
    uploaded_at: datetime
    character_count: int


class JobDescriptionSourceInput(BaseModel):
    """Select either a saved job application or paste a job description."""

    job_application_id: Optional[int] = Field(default=None, gt=0)
    job_description: Optional[str] = Field(default=None, max_length=50000)

    @model_validator(mode="after")
    def _validate_source(self) -> "JobDescriptionSourceInput":
        pasted = (self.job_description or "").strip()
        if pasted:
            self.job_description = pasted
        else:
            self.job_description = None
        if self.job_application_id is None and self.job_description is None:
            raise ValueError("Provide either job_application_id or job_description.")
        return self


class JobDescriptionAnalysisOutput(BaseModel):
    """Structured facts extracted from a job description (FR-ACA-008 to FR-ACA-011)."""

    summary: str = Field(..., min_length=1, max_length=2000)
    requirements: List[str] = Field(default_factory=list)
    technical_skills: List[str] = Field(default_factory=list)
    experience_requirements: List[str] = Field(default_factory=list)
    responsibilities: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)


class SkillMatchItem(BaseModel):
    skill: str = Field(..., min_length=1, max_length=120)
    evidence_level: Literal["demonstrated_experience", "self_reported", "currently_learning"]
    evidence: str = Field(..., min_length=1, max_length=500)


class MissingSkillItem(BaseModel):
    skill: str = Field(..., min_length=1, max_length=120)
    evidence_level: Literal["not_evidenced", "insufficiently_evidenced"]
    reason: str = Field(..., min_length=1, max_length=500)


class ResumeMatchOutput(BaseModel):
    """Structured 9-section resume vs JD report (FR-ACA-012 to FR-ACA-017, Sec 5.3)."""

    jd_extraction: JobDescriptionAnalysisOutput
    resume_summary: str = Field(..., min_length=1, max_length=2000)
    job_description_summary: str = Field(..., min_length=1, max_length=2000)
    matching_skills: List[SkillMatchItem] = Field(default_factory=list)
    missing_skills: List[MissingSkillItem] = Field(default_factory=list)
    experience_alignment: str = Field(..., min_length=1, max_length=2000)
    relevant_keywords: List[str] = Field(default_factory=list)
    resume_improvement_suggestions: List[str] = Field(default_factory=list)
    interview_preparation_topics: List[str] = Field(default_factory=list)
    analysis_limitations: List[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _ensure_no_skill_overlap(self) -> "ResumeMatchOutput":
        matched = {item.skill.strip().lower() for item in self.matching_skills}
        missing = {item.skill.strip().lower() for item in self.missing_skills}
        overlap = matched.intersection(missing)
        if overlap:
            names = ", ".join(sorted(overlap))
            raise ValueError(
                f"Skills cannot appear in both matching_skills and missing_skills: {names}"
            )
        return self


class ResumeMatchRequest(JobDescriptionSourceInput):
    resume_id: int = Field(..., gt=0)


class AnalysisResultSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    resume_id: Optional[int] = None
    job_application_id: Optional[int] = None
    analysis_type: str
    created_at: datetime


class AnalysisResultRead(AnalysisResultSummary):
    analysis_result: ResumeMatchOutput


QuestionCategory = Literal["technical", "behavioural", "scenario", "skill_gap"]
QuestionDifficulty = Literal["easy", "medium", "hard"]

DEFAULT_QUESTION_CATEGORIES: List[QuestionCategory] = [
    "technical",
    "behavioural",
    "scenario",
    "skill_gap",
]


class InterviewQuestionsRequest(JobDescriptionSourceInput):
    resume_id: Optional[int] = Field(default=None, gt=0)
    analysis_result_id: Optional[int] = Field(default=None, gt=0)
    categories: List[QuestionCategory] = Field(
        default_factory=lambda: list(DEFAULT_QUESTION_CATEGORIES),
        min_length=1,
    )
    question_count: int = Field(default=6, ge=1, le=12)

    @field_validator("categories")
    @classmethod
    def _deduplicate_categories(cls, value: List[QuestionCategory]) -> List[QuestionCategory]:
        return list(dict.fromkeys(value))


class GeneratedQuestionItem(BaseModel):
    question: str = Field(..., min_length=5, max_length=1000)
    category: QuestionCategory
    difficulty: QuestionDifficulty


class GeneratedQuestionsOutput(BaseModel):
    questions: List[GeneratedQuestionItem] = Field(..., min_length=1, max_length=12)


class CriterionFeedback(BaseModel):
    assessment: str = Field(..., min_length=1, max_length=800)
    strengths: List[str] = Field(default_factory=list)
    weaknesses: List[str] = Field(default_factory=list)


class InterviewEvaluationOutput(BaseModel):
    """5-criterion rubric evaluation (FR-ACA-024, FR-ACA-025, Sec 5.4)."""

    relevance: CriterionFeedback
    technical_accuracy: CriterionFeedback
    clarity: CriterionFeedback
    completeness: CriterionFeedback
    practical_knowledge: CriterionFeedback
    strengths: List[str] = Field(..., min_length=1)
    weaknesses: List[str] = Field(default_factory=list)
    improvement_suggestions: List[str] = Field(..., min_length=1)
    evaluation_score: Optional[int] = Field(default=None, ge=1, le=5)


class InterviewEvaluateRequest(BaseModel):
    question_id: int = Field(..., gt=0)
    answer: str = Field(..., min_length=1, max_length=10000)

    @field_validator("answer", mode="before")
    @classmethod
    def _strip_answer(cls, value: str) -> str:
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                raise ValueError("Answer cannot be blank.")
            return cleaned
        return value


class InterviewAnswerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    question_id: int
    answer: str
    feedback: InterviewEvaluationOutput
    evaluation_score: Optional[int] = None
    created_at: datetime


class InterviewQuestionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    question: str
    category: QuestionCategory
    difficulty: QuestionDifficulty
    answers: List[InterviewAnswerRead] = Field(default_factory=list)


class InterviewSessionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_application_id: Optional[int] = None
    session_type: str
    question_count: int
    created_at: datetime


class InterviewSessionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_application_id: Optional[int] = None
    session_type: str
    created_at: datetime
    questions: List[InterviewQuestionRead] = Field(default_factory=list)


class KnowledgeQueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=4, ge=1, le=10)
    min_relevance: float = Field(default=0.25, ge=0.0, le=1.0)

    @field_validator("question", mode="before")
    @classmethod
    def _strip_question(cls, value: str) -> str:
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                raise ValueError("Question cannot be blank.")
            return cleaned
        return value


class KnowledgeAnswerLLMOutput(BaseModel):
    answer: str = Field(..., min_length=1, max_length=4000)
    has_sufficient_context: bool
    cited_source_ids: List[str] = Field(default_factory=list)


class KnowledgeSourceReference(BaseModel):
    source_id: str
    document_id: int
    file_name: str
    file_type: str
    chunk_index: int
    relevance_score: float
    excerpt: str


class KnowledgeQueryResponse(BaseModel):
    question: str
    answer: str
    has_sufficient_context: bool
    sources: List[KnowledgeSourceReference] = Field(default_factory=list)
