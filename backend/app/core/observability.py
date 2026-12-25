from abc import ABC, abstractmethod
from contextlib import contextmanager
from dataclasses import dataclass
import json
import logging
import time
from typing import Any, Dict, FrozenSet, Generator, List, Optional, Sequence

from app.core.config import Settings, get_settings

logger = logging.getLogger("shortlist.observability")

# Strict metadata allow-list so prompts, resumes, job descriptions, answers,
# excerpts, or API keys can never be emitted to logs or external tracing backends.
_ALLOWED_METADATA_KEYS: FrozenSet[str] = frozenset(
    {
        "provider",
        "model",
        "schema",
        "top_k",
        "chunk_count",
        "relevant_chunk_count",
        "top_relevance_score",
        "has_sufficient_context",
        "cited_source_count",
        "workflow_id",
        "workflow_step",
        "retry_attempt",
        "days",
        "task_count",
        "reindexed_count",
        "component",
    }
)


def sanitize_trace_metadata(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Keep only allow-listed primitive metadata fields; drop all text/secret payloads."""
    if not raw:
        return {}
    cleaned: Dict[str, Any] = {}
    for key, value in raw.items():
        if key not in _ALLOWED_METADATA_KEYS:
            continue
        if isinstance(value, (bool, int, float)) or value is None:
            cleaned[key] = value
        elif isinstance(value, str):
            # Cap identifier strings defensively so arbitrary text cannot slip through.
            cleaned[key] = value[:80]
    return cleaned


@dataclass(frozen=True)
class TraceEvent:
    operation: str
    duration_ms: float
    status: str
    error_type: Optional[str]
    metadata: Dict[str, Any]


class TelemetrySink(ABC):
    @abstractmethod
    def emit(self, event: TraceEvent) -> None:
        """Emit a single privacy-safe metadata trace event."""


class StructuredLogSink(TelemetrySink):
    """Emits single-line JSON metadata logs with zero new dependencies."""

    def emit(self, event: TraceEvent) -> None:
        # Guard against Alembic fileConfig disabling existing loggers in-process.
        logger.disabled = False
        payload = {
            "event": "telemetry_span",
            "operation": event.operation,
            "duration_ms": round(event.duration_ms, 2),
            "status": event.status,
            "error_type": event.error_type,
            "metadata": event.metadata,
        }
        logger.info(json.dumps(payload, sort_keys=True))


class OptionalLangfuseSink(TelemetrySink):
    """Lazy-loading Langfuse adapter (compatible with optional langfuse<5 on Python 3.9)."""

    def __init__(
        self,
        *,
        public_key: str,
        secret_key: str,
        host: str = "https://cloud.langfuse.com",
        client: Optional[object] = None,
    ) -> None:
        self._public_key = public_key.strip()
        self._secret_key = secret_key.strip()
        self._host = host.strip() or "https://cloud.langfuse.com"
        self._client: Optional[object] = client
        self._unavailable = False
        self._warned = False

    def _warn_once(self, message: str) -> None:
        if not self._warned:
            self._warned = True
            logger.disabled = False
            logger.warning(message)

    def _get_client(self) -> Optional[object]:
        if self._unavailable:
            return None
        if self._client is not None:
            return self._client
        if not self._public_key or not self._secret_key:
            self._unavailable = True
            self._warn_once(
                "LANGFUSE_ENABLED=true but LANGFUSE_PUBLIC_KEY or LANGFUSE_SECRET_KEY is missing; "
                "falling back to structured metadata logs."
            )
            return None
        try:
            from langfuse import Langfuse  # type: ignore[import-not-found]
        except ImportError:
            self._unavailable = True
            self._warn_once(
                "LANGFUSE_ENABLED=true but optional package 'langfuse' is not installed "
                "(Python 3.9 requires langfuse<5); falling back to structured metadata logs."
            )
            return None
        try:
            self._client = Langfuse(
                public_key=self._public_key,
                secret_key=self._secret_key,
                host=self._host,
            )
        except Exception as exc:
            self._unavailable = True
            self._warn_once(
                f"Langfuse initialization failed ({type(exc).__name__}); "
                "falling back to structured metadata logs."
            )
            return None
        return self._client

    def emit(self, event: TraceEvent) -> None:
        client = self._get_client()
        if client is None:
            return
        try:
            payload_meta = {
                "duration_ms": round(event.duration_ms, 2),
                "status": event.status,
                "error_type": event.error_type,
                **event.metadata,
            }
            trace_fn = getattr(client, "trace", None)
            if callable(trace_fn):
                trace_fn(
                    name=event.operation,
                    metadata=payload_meta,
                    tags=["metadata-only"],
                )
        except Exception as exc:
            # Tracing errors must never interrupt user requests.
            self._warn_once(
                f"Langfuse trace emit failed ({type(exc).__name__}); continuing without Langfuse."
            )


class ObservabilityTracer:
    """Lightweight metadata tracer dispatching to structured logs and optional Langfuse."""

    def __init__(self, sinks: Sequence[TelemetrySink]) -> None:
        self._sinks: List[TelemetrySink] = list(sinks)

    @contextmanager
    def span(
        self,
        operation: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Generator[Dict[str, Any], None, None]:
        bag: Dict[str, Any] = dict(metadata or {})
        started = time.perf_counter()
        status = "ok"
        error_type: Optional[str] = None
        try:
            yield bag
        except Exception as exc:
            status = "error"
            error_type = type(exc).__name__
            raise
        finally:
            duration_ms = (time.perf_counter() - started) * 1000.0
            event = TraceEvent(
                operation=operation,
                duration_ms=duration_ms,
                status=status,
                error_type=error_type,
                metadata=sanitize_trace_metadata(bag),
            )
            for sink in self._sinks:
                try:
                    sink.emit(event)
                except Exception:
                    # Never let sink failures affect application control flow.
                    continue


_cached_tracer: Optional[ObservabilityTracer] = None


def build_tracer(settings: Optional[Settings] = None) -> ObservabilityTracer:
    active = settings or get_settings()
    sinks: List[TelemetrySink] = [StructuredLogSink()]
    if active.langfuse_enabled:
        sinks.append(
            OptionalLangfuseSink(
                public_key=active.langfuse_public_key,
                secret_key=active.langfuse_secret_key,
                host=active.langfuse_host,
            )
        )
    return ObservabilityTracer(sinks)


def get_tracer(settings: Optional[Settings] = None) -> ObservabilityTracer:
    global _cached_tracer
    if settings is not None:
        return build_tracer(settings)
    if _cached_tracer is None:
        _cached_tracer = build_tracer()
    return _cached_tracer
