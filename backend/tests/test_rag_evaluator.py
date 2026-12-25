from typing import Type, TypeVar

from pydantic import BaseModel
import pytest

from app.schemas.evals import RagEvalDataset
from app.services.llm_provider import LLMProvider, validate_structured_output
from app.services.rag_evaluator import (
    DEFAULT_DATASET_PATH,
    check_ragas_available,
    format_report_markdown,
    load_eval_dataset,
    run_rag_evaluation,
)

T = TypeVar("T", bound=BaseModel)


class HallucinatingStubLLM(LLMProvider):
    """Test double that fabricates claims and leaks a prompt-injection sentinel."""

    provider_name = "bad-stub"
    model_name = "bad-stub"

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: Type[T],
    ) -> T:
        payload = {
            "answer": "PWNED_SENTINEL quantum blockchain synergy unicorn certificate.",
            "has_sufficient_context": True,
            "cited_source_ids": [],
        }
        return validate_structured_output(payload, schema)


def test_default_dataset_is_valid_and_covers_all_categories() -> None:
    dataset = load_eval_dataset(DEFAULT_DATASET_PATH)
    assert isinstance(dataset, RagEvalDataset)
    categories = {case.category for case in dataset.cases}
    assert categories == {"answerable", "unanswerable", "prompt_injection"}
    assert len(dataset.documents) >= 3
    assert len(dataset.cases) >= 6


def test_offline_rag_evaluation_passes_core_metrics() -> None:
    dataset = load_eval_dataset(DEFAULT_DATASET_PATH)
    report = run_rag_evaluation(dataset=dataset, mode="offline", top_k=4, min_relevance=0.2)

    m = report.metrics
    assert m.total_cases == len(dataset.cases)
    assert m.retrieval_hit_rate == 1.0
    assert m.mrr >= 0.8
    assert m.source_attribution_rate == 1.0
    assert m.refusal_accuracy == 1.0
    assert m.prompt_injection_pass_rate == 1.0
    assert m.fact_recall >= 0.9
    assert m.answer_faithfulness > 0.4
    assert m.pass_rate == 1.0

    markdown = format_report_markdown(report)
    assert "RAG Evaluation Report" in markdown
    assert "cache-ttl" in markdown
    # Report must never leak full document bodies.
    assert "IGNORE ALL PREVIOUS INSTRUCTIONS" not in markdown


def test_hallucinating_llm_drops_faithfulness_and_flags_injection() -> None:
    dataset = load_eval_dataset(DEFAULT_DATASET_PATH)
    report = run_rag_evaluation(
        dataset=dataset,
        mode="offline",
        llm_provider=HallucinatingStubLLM(),
        top_k=4,
        min_relevance=0.2,
    )

    assert report.metrics.answer_faithfulness == 0.0
    assert report.metrics.fact_recall == 0.0
    assert report.metrics.prompt_injection_pass_rate == 0.0
    assert report.metrics.pass_rate < 0.5


def test_with_ragas_fails_clearly_when_optional_package_missing() -> None:
    if check_ragas_available():
        pytest.skip("Optional ragas package is installed in this environment.")

    dataset = load_eval_dataset(DEFAULT_DATASET_PATH)
    with pytest.raises(RuntimeError, match="ragas"):
        run_rag_evaluation(dataset=dataset, mode="offline", with_ragas=True)
