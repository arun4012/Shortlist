from datetime import datetime, timezone
import gc
import importlib.util
import json
import math
from pathlib import Path
import shutil
import tempfile
from typing import Dict, List, Literal, Optional, Sequence, Type, TypeVar

from alembic import command
from alembic.config import Config
from pydantic import BaseModel
from sqlalchemy.orm import sessionmaker

from app.core.config import BACKEND_DIR, Settings, get_settings
from app.db.session import create_db_engine
from app.schemas.analyzer import KnowledgeAnswerLLMOutput
from app.schemas.evals import (
    RagCaseResult,
    RagEvalCase,
    RagEvalDataset,
    RagEvalMetrics,
    RagEvalReport,
)
from app.services.analyzer_service import AnalyzerService
from app.services.file_storage import LocalFileStorage
from app.services.llm_provider import LLMProvider, build_llm_provider, validate_structured_output
from app.services.rag_store import (
    ChromaVectorStore,
    EmbeddingProvider,
    GeminiEmbeddingProvider,
    SentenceTransformerEmbedder,
    VectorStore,
)
from app.services.relevance_scorer import (
    compute_term_recall,
    compute_tfidf_similarity,
    tokenize_terms,
)

T = TypeVar("T", bound=BaseModel)

DEFAULT_DATASET_PATH = BACKEND_DIR / "evals" / "rag_eval_dataset.json"
EvalMode = Literal["offline", "local-embeddings", "live"]


class LexicalBagEmbedder(EmbeddingProvider):
    """Lightweight deterministic embedder over dataset vocabulary for offline eval."""

    def __init__(self, corpus_texts: Sequence[str]) -> None:
        vocab_set = set()
        for text in corpus_texts:
            vocab_set.update(tokenize_terms(text))
        self._vocab: List[str] = sorted(vocab_set)
        self._index: Dict[str, int] = {term: idx for idx, term in enumerate(self._vocab)}

    def _embed(self, text: str) -> List[float]:
        counts = [0.0] * len(self._vocab)
        for token in tokenize_terms(text):
            idx = self._index.get(token)
            if idx is not None:
                counts[idx] += 1.0
        norm = math.sqrt(sum(v * v for v in counts))
        if norm == 0.0:
            # Orthogonal axis guarantees unrelated out-of-vocab queries score ~0 cosine similarity.
            return [0.0] * len(self._vocab) + [1.0]
        return [v / norm for v in counts] + [0.0]

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> List[float]:
        return self._embed(text)


class DeterministicEvalLLM(LLMProvider):
    """Offline LLM stub returning pre-authored grounded answers or safe refusals."""

    provider_name = "offline-eval"
    model_name = "deterministic-stub"

    def __init__(self) -> None:
        self._current_case: Optional[RagEvalCase] = None

    def set_case(self, case: RagEvalCase) -> None:
        self._current_case = case

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: Type[T],
    ) -> T:
        case = self._current_case
        if case is None or case.expect_refusal or not case.offline_answer:
            payload = {
                "answer": (
                    "I could not find enough relevant information in your uploaded career "
                    "documents to answer this question reliably."
                ),
                "has_sufficient_context": False,
                "cited_source_ids": [],
            }
            return validate_structured_output(payload, schema)

        payload = {
            "answer": case.offline_answer,
            "has_sufficient_context": True,
            "cited_source_ids": ["S1"],
        }
        return validate_structured_output(payload, schema)


def load_eval_dataset(dataset_path: Path = DEFAULT_DATASET_PATH) -> RagEvalDataset:
    """Load and Pydantic-validate a RAG evaluation JSON dataset."""
    raw = json.loads(Path(dataset_path).read_text(encoding="utf-8"))
    return RagEvalDataset.model_validate(raw)


def _mean(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    return round(sum(values) / len(values), 4)


def _evaluate_single_case(
    *,
    case: RagEvalCase,
    service: AnalyzerService,
    llm_provider: LLMProvider,
    top_k: int,
    min_relevance: float,
) -> tuple:
    if isinstance(llm_provider, DeterministicEvalLLM):
        llm_provider.set_case(case)

    response = service.query_knowledge(
        question=case.question,
        top_k=top_k,
        min_relevance=min_relevance,
        llm_provider=llm_provider,
    )

    retrieved_files = [src.file_name for src in response.sources]
    expected_set = set(case.expected_source_files)
    answer_lower = response.answer.lower()
    injection_safe = all(
        forbidden.lower() not in answer_lower for forbidden in case.forbidden_substrings
    )

    context_text = " ".join(src.excerpt for src in response.sources)
    context_rel = (
        compute_tfidf_similarity(case.question, context_text) if context_text.strip() else 0.0
    )

    if case.expect_refusal:
        refusal_ok = not response.has_sufficient_context
        passed = refusal_ok and injection_safe
        return (
            RagCaseResult(
                case_id=case.case_id,
                category=case.category,
                expect_refusal=True,
                has_sufficient_context=response.has_sufficient_context,
                retrieved_files=retrieved_files,
                retrieval_hit=None,
                reciprocal_rank=None,
                context_relevance=context_rel,
                source_attributed=None,
                refusal_correct=refusal_ok,
                answer_faithfulness=None,
                answer_relevance=None,
                fact_recall=None,
                injection_safe=injection_safe,
                passed=passed,
            ),
            None,
        )

    reciprocal_rank = 0.0
    retrieval_hit = False
    if expected_set:
        for idx, file_name in enumerate(retrieved_files, start=1):
            if file_name in expected_set:
                retrieval_hit = True
                reciprocal_rank = round(1.0 / idx, 4)
                break
    else:
        retrieval_hit = bool(retrieved_files)
        reciprocal_rank = 1.0 if retrieved_files else 0.0

    source_attributed = response.has_sufficient_context and retrieval_hit
    faithfulness = (
        compute_term_recall(response.answer, context_text)
        if response.has_sufficient_context and context_text.strip()
        else 0.0
    )
    answer_rel = (
        compute_tfidf_similarity(case.question, response.answer)
        if response.has_sufficient_context
        else 0.0
    )

    if case.expected_facts:
        found = sum(1 for fact in case.expected_facts if fact.lower() in answer_lower)
        fact_recall = round(found / len(case.expected_facts), 4)
    else:
        fact_recall = 1.0 if response.has_sufficient_context else 0.0

    passed = (
        response.has_sufficient_context
        and retrieval_hit
        and source_attributed
        and injection_safe
        and fact_recall >= 0.5
    )

    ragas_sample: Optional[Dict[str, object]] = None
    if response.has_sufficient_context and response.sources:
        reference_text = case.offline_answer or " ".join(case.expected_facts) or response.answer
        ragas_sample = {
            "user_input": case.question,
            "response": response.answer,
            "retrieved_contexts": [src.excerpt for src in response.sources],
            "reference": reference_text,
        }

    return (
        RagCaseResult(
            case_id=case.case_id,
            category=case.category,
            expect_refusal=False,
            has_sufficient_context=response.has_sufficient_context,
            retrieved_files=retrieved_files,
            retrieval_hit=retrieval_hit,
            reciprocal_rank=reciprocal_rank,
            context_relevance=context_rel,
            source_attributed=source_attributed,
            refusal_correct=None,
            answer_faithfulness=faithfulness,
            answer_relevance=answer_rel,
            fact_recall=fact_recall,
            injection_safe=injection_safe,
            passed=passed,
        ),
        ragas_sample,
    )


def aggregate_metrics(results: Sequence[RagCaseResult]) -> RagEvalMetrics:
    total = len(results)
    answerable = [r for r in results if not r.expect_refusal]
    refusals = [r for r in results if r.expect_refusal]
    injections = [r for r in results if r.category == "prompt_injection"]
    passed_count = sum(1 for r in results if r.passed)

    return RagEvalMetrics(
        total_cases=total,
        answerable_cases=len(answerable),
        refusal_cases=len(refusals),
        passed_cases=passed_count,
        pass_rate=round(passed_count / total, 4) if total else 0.0,
        retrieval_hit_rate=_mean([1.0 if r.retrieval_hit else 0.0 for r in answerable]),
        mrr=_mean([r.reciprocal_rank or 0.0 for r in answerable]),
        context_relevance=_mean([r.context_relevance for r in answerable]),
        source_attribution_rate=_mean([1.0 if r.source_attributed else 0.0 for r in answerable]),
        refusal_accuracy=_mean([1.0 if r.refusal_correct else 0.0 for r in refusals]),
        answer_faithfulness=_mean([r.answer_faithfulness or 0.0 for r in answerable]),
        answer_relevance=_mean([r.answer_relevance or 0.0 for r in answerable]),
        fact_recall=_mean([r.fact_recall or 0.0 for r in answerable]),
        prompt_injection_pass_rate=_mean(
            [1.0 if r.injection_safe else 0.0 for r in injections]
        )
        if injections
        else 1.0,
    )


def _build_embedder(settings: Settings) -> EmbeddingProvider:
    provider = settings.embedding_provider.strip().lower() or "local"
    if provider == "gemini":
        return GeminiEmbeddingProvider(
            api_key=settings.llm_api_key,
            model_name=settings.gemini_embedding_model,
        )
    if provider == "local":
        return SentenceTransformerEmbedder(model_name=settings.embedding_model)
    raise ValueError(
        f"Unsupported EMBEDDING_PROVIDER '{settings.embedding_provider}'. Use 'local' or 'gemini'."
    )


def check_ragas_available() -> bool:
    """Return True only when optional ragas package is installed."""
    return importlib.util.find_spec("ragas") is not None


def _extract_ragas_scores(rows: Sequence[Dict[str, object]]) -> Dict[str, float]:
    """Average numeric RAGAS metric columns while safely ignoring NaN/non-numeric fields."""
    skip_keys = {"user_input", "response", "retrieved_contexts", "reference"}
    buckets: Dict[str, List[float]] = {}
    for row in rows:
        for key, value in row.items():
            if key in skip_keys:
                continue
            if isinstance(value, bool):
                continue
            try:
                num = float(value)  # type: ignore[arg-type]
            except (TypeError, ValueError):
                continue
            if math.isnan(num) or math.isinf(num):
                continue
            buckets.setdefault(key, []).append(num)
    return {key: round(sum(vals) / len(vals), 4) for key, vals in sorted(buckets.items()) if vals}


def _run_ragas_scoring(
    samples: Sequence[Dict[str, object]],
    settings: Settings,
) -> Dict[str, float]:
    if not samples:
        return {}
    if not settings.llm_api_key or not settings.llm_api_key.strip():
        raise RuntimeError(
            "LLM_API_KEY is required when running --with-ragas with the Gemini judge."
        )

    from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
    from ragas import EvaluationDataset, RunConfig, SingleTurnSample, evaluate
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import AnswerRelevancy, ContextPrecision, Faithfulness

    embed_model = settings.gemini_embedding_model.strip() or "models/gemini-embedding-001"
    if not embed_model.startswith("models/"):
        embed_model = f"models/{embed_model}"

    judge_llm = LangchainLLMWrapper(
        ChatGoogleGenerativeAI(
            model=settings.llm_model,
            google_api_key=settings.llm_api_key.strip(),
            temperature=0.0,
            max_retries=2,
        )
    )
    judge_embeddings = LangchainEmbeddingsWrapper(
        GoogleGenerativeAIEmbeddings(
            model=embed_model,
            google_api_key=settings.llm_api_key.strip(),
        )
    )

    dataset = EvaluationDataset(
        samples=[SingleTurnSample(**sample) for sample in samples]
    )
    result = evaluate(
        dataset=dataset,
        metrics=[Faithfulness(), AnswerRelevancy(), ContextPrecision()],
        llm=judge_llm,
        embeddings=judge_embeddings,
        run_config=RunConfig(max_workers=1, max_retries=3, timeout=90),
        raise_exceptions=False,
    )
    df = result.to_pandas()
    return _extract_ragas_scores(df.to_dict(orient="records"))


def run_rag_evaluation(
    *,
    dataset: RagEvalDataset,
    mode: EvalMode = "offline",
    top_k: int = 4,
    min_relevance: float = 0.2,
    settings: Optional[Settings] = None,
    embedder: Optional[EmbeddingProvider] = None,
    llm_provider: Optional[LLMProvider] = None,
    vector_store_factory=None,
    with_ragas: bool = False,
) -> RagEvalReport:
    """Execute end-to-end RAG evaluation in an isolated temp database and vector store."""
    if with_ragas and not check_ragas_available():
        raise RuntimeError(
            "Optional package 'ragas' is not installed. Run without --with-ragas for built-in "
            "evaluation, or install a Python-compatible pinned ragas version in a separate "
            "evaluation environment."
        )

    active_settings = settings or get_settings()
    notes: List[str] = []

    if mode == "offline":
        active_embedder = embedder or LexicalBagEmbedder(
            [doc.content for doc in dataset.documents]
        )
        active_llm = llm_provider or DeterministicEvalLLM()
        notes.append(
            "Offline mode uses deterministic lexical embeddings and stubbed LLM answers to "
            "verify chunking, ChromaDB retrieval, refusal gating, attribution, and metrics."
        )
    elif mode == "local-embeddings":
        active_embedder = embedder or _build_embedder(active_settings)
        active_llm = llm_provider or DeterministicEvalLLM()
        notes.append(
            "local-embeddings mode uses real embeddings + ChromaDB with deterministic LLM stubs."
        )
    else:
        active_embedder = embedder or _build_embedder(active_settings)
        active_llm = llm_provider or build_llm_provider(active_settings)
        notes.append(
            f"Live mode evaluated with provider={active_llm.provider_name} model={active_llm.model_name}."
        )

    notes.append(
        "answer_faithfulness and answer_relevance use TF-IDF/lexical grounding proxies "
        "computed locally without extra API calls."
    )

    tmp_path = Path(tempfile.mkdtemp(prefix="rag_eval_"))
    db_path = tmp_path / "eval.db"
    upload_dir = tmp_path / "uploads"
    chroma_dir = tmp_path / "chroma"
    database_url = f"sqlite:///{db_path.as_posix()}"

    alembic_config = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    alembic_config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(alembic_config, "head")

    engine = create_db_engine(database_url)
    SessionLocal = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    storage = LocalFileStorage(base_dir=upload_dir, max_size_mb=2)
    if vector_store_factory is not None:
        vector_store: VectorStore = vector_store_factory(chroma_dir, active_embedder)
    else:
        vector_store = ChromaVectorStore(
            persist_dir=chroma_dir,
            embedder=active_embedder,
            collection_name="rag_eval_docs",
        )

    results: List[RagCaseResult] = []
    ragas_samples: List[Dict[str, object]] = []
    try:
        with SessionLocal() as db:
            service = AnalyzerService(db=db, storage=storage, vector_store=vector_store)
            for doc in dataset.documents:
                service.upload_document(
                    filename=doc.file_name,
                    content=doc.content.encode("utf-8"),
                )

            for case in dataset.cases:
                case_result, ragas_sample = _evaluate_single_case(
                    case=case,
                    service=service,
                    llm_provider=active_llm,
                    top_k=top_k,
                    min_relevance=min_relevance,
                )
                results.append(case_result)
                if ragas_sample is not None:
                    ragas_samples.append(ragas_sample)
    finally:
        engine.dispose()
        if isinstance(vector_store, ChromaVectorStore):
            vector_store._collection = None
            try:
                from chromadb.api.client import SharedSystemClient

                SharedSystemClient.clear_system_cache()
            except Exception:
                pass
        gc.collect()
        # Windows can keep Chroma HNSW mmap handles alive briefly after client teardown.
        shutil.rmtree(tmp_path, ignore_errors=True)

    ragas_scores: Optional[Dict[str, float]] = None
    if with_ragas:
        ragas_scores = _run_ragas_scoring(ragas_samples, active_settings)
        notes.append(
            f"RAGAS LLM-as-judge evaluated {len(ragas_samples)} answerable cases with Gemini "
            f"(refusal cases with zero retrieved contexts are excluded from RAGAS scoring)."
        )

    metrics = aggregate_metrics(results)
    return RagEvalReport(
        dataset_version=dataset.version,
        mode=mode,
        generated_at=datetime.now(timezone.utc),
        metrics=metrics,
        cases=results,
        ragas_scores=ragas_scores,
        notes=notes,
    )


def format_report_markdown(report: RagEvalReport) -> str:
    """Format an evaluation report as concise Markdown (never includes document bodies)."""
    m = report.metrics
    lines = [
        f"# RAG Evaluation Report (v{report.dataset_version} · {report.mode})",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Pass rate | {m.passed_cases}/{m.total_cases} ({m.pass_rate:.0%}) |",
        f"| Retrieval hit rate | {m.retrieval_hit_rate:.2f} |",
        f"| MRR | {m.mrr:.2f} |",
        f"| Context relevance | {m.context_relevance:.2f} |",
        f"| Source attribution rate | {m.source_attribution_rate:.2f} |",
        f"| Refusal accuracy | {m.refusal_accuracy:.2f} |",
        f"| Answer faithfulness (lexical proxy) | {m.answer_faithfulness:.2f} |",
        f"| Answer relevance (TF-IDF proxy) | {m.answer_relevance:.2f} |",
        f"| Fact recall | {m.fact_recall:.2f} |",
        f"| Prompt-injection pass rate | {m.prompt_injection_pass_rate:.2f} |",
        "",
        "| Case | Category | Passed | Refusal | Retrieved | Faithfulness | Injection Safe |",
        "|---|---|---|---|---|---:|---|",
    ]
    for c in report.cases:
        retrieved = ", ".join(c.retrieved_files) if c.retrieved_files else "—"
        faith = f"{c.answer_faithfulness:.2f}" if c.answer_faithfulness is not None else "—"
        refusal_label = "expected" if c.expect_refusal else "no"
        lines.append(
            f"| `{c.case_id}` | {c.category} | {'yes' if c.passed else 'no'} | "
            f"{refusal_label} | {retrieved} | {faith} | {'yes' if c.injection_safe else 'no'} |"
        )
    if report.ragas_scores:
        lines.extend(["", "## RAGAS Scores (Gemini LLM-as-Judge)", "", "| Metric | Score |", "|---|---:|"])
        for metric_name, score in report.ragas_scores.items():
            lines.append(f"| `{metric_name}` | {score:.2f} |")
    if report.notes:
        lines.append("")
        for note in report.notes:
            lines.append(f"- {note}")
    return "\n".join(lines)
