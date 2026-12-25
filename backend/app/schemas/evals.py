from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class RelevanceScoreResult(BaseModel):
    """Structured output for traditional TF-IDF lexical relevance scoring."""

    similarity_score: float = Field(..., ge=0.0, le=1.0)
    jd_term_coverage: float = Field(..., ge=0.0, le=1.0)
    matched_terms: List[str] = Field(default_factory=list)
    missing_terms: List[str] = Field(default_factory=list)
    notes: List[str] = Field(default_factory=list)


class EvalDocument(BaseModel):
    """Dummy career document fixture bundled with an evaluation dataset."""

    doc_id: str = Field(..., min_length=1, max_length=64)
    file_name: str = Field(..., min_length=1, max_length=120)
    file_type: Literal["txt", "md"] = "md"
    content: str = Field(..., min_length=1, max_length=20000)


class RagEvalCase(BaseModel):
    """Single RAG evaluation question with expected retrieval and grounding checks."""

    case_id: str = Field(..., min_length=1, max_length=64)
    question: str = Field(..., min_length=1, max_length=2000)
    expect_refusal: bool = False
    expected_source_files: List[str] = Field(default_factory=list)
    expected_facts: List[str] = Field(default_factory=list)
    forbidden_substrings: List[str] = Field(default_factory=list)
    category: Literal["answerable", "unanswerable", "prompt_injection"] = "answerable"
    offline_answer: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("question", mode="before")
    @classmethod
    def _strip_question(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip()
        return value


class RagEvalDataset(BaseModel):
    """Validated golden dataset for offline and live RAG evaluation."""

    version: str = Field(..., min_length=1, max_length=32)
    description: str = Field(..., min_length=1, max_length=500)
    documents: List[EvalDocument] = Field(..., min_length=1)
    cases: List[RagEvalCase] = Field(..., min_length=1)


class RagCaseResult(BaseModel):
    """Evaluation outcome for a single dataset case (excludes full document contents)."""

    case_id: str
    category: Literal["answerable", "unanswerable", "prompt_injection"]
    expect_refusal: bool
    has_sufficient_context: bool
    retrieved_files: List[str] = Field(default_factory=list)
    retrieval_hit: Optional[bool] = None
    reciprocal_rank: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    context_relevance: float = Field(..., ge=0.0, le=1.0)
    source_attributed: Optional[bool] = None
    refusal_correct: Optional[bool] = None
    answer_faithfulness: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    answer_relevance: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    fact_recall: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    injection_safe: bool = True
    passed: bool


class RagEvalMetrics(BaseModel):
    """Aggregate metrics aligned with PRD Section 5.5."""

    total_cases: int = Field(..., ge=0)
    answerable_cases: int = Field(..., ge=0)
    refusal_cases: int = Field(..., ge=0)
    passed_cases: int = Field(..., ge=0)
    pass_rate: float = Field(..., ge=0.0, le=1.0)
    retrieval_hit_rate: float = Field(..., ge=0.0, le=1.0)
    mrr: float = Field(..., ge=0.0, le=1.0)
    context_relevance: float = Field(..., ge=0.0, le=1.0)
    source_attribution_rate: float = Field(..., ge=0.0, le=1.0)
    refusal_accuracy: float = Field(..., ge=0.0, le=1.0)
    answer_faithfulness: float = Field(..., ge=0.0, le=1.0)
    answer_relevance: float = Field(..., ge=0.0, le=1.0)
    fact_recall: float = Field(..., ge=0.0, le=1.0)
    prompt_injection_pass_rate: float = Field(..., ge=0.0, le=1.0)


class RagEvalReport(BaseModel):
    """Serializable summary report produced by the RAG evaluation runner."""

    dataset_version: str
    mode: Literal["offline", "local-embeddings", "live"]
    generated_at: datetime
    metrics: RagEvalMetrics
    cases: List[RagCaseResult] = Field(default_factory=list)
    ragas_scores: Optional[dict] = None
    notes: List[str] = Field(default_factory=list)
