import logging
from typing import List
from unittest.mock import MagicMock

import pytest

from app.core.config import Settings
from app.core.observability import (
    ObservabilityTracer,
    OptionalLangfuseSink,
    StructuredLogSink,
    TelemetrySink,
    TraceEvent,
    build_tracer,
    sanitize_trace_metadata,
)


class CapturingSink(TelemetrySink):
    def __init__(self) -> None:
        self.events: List[TraceEvent] = []

    def emit(self, event: TraceEvent) -> None:
        self.events.append(event)


def test_sanitize_trace_metadata_drops_prompts_documents_and_secrets() -> None:
    cleaned = sanitize_trace_metadata(
        {
            "provider": "gemini",
            "model": "gemini-3.5-flash-lite",
            "chunk_count": 3,
            "top_relevance_score": 0.82,
            "prompt": "TOP_SECRET_USER_RESUME_TEXT",
            "resume_text": "CONFIDENTIAL_SSN_1234",
            "api_key": "sk-secret-key",
            "question": "What is my expected salary?",
            "answer": "Secret answer body",
        }
    )

    assert cleaned == {
        "provider": "gemini",
        "model": "gemini-3.5-flash-lite",
        "chunk_count": 3,
        "top_relevance_score": 0.82,
    }


def test_tracer_records_duration_status_and_redacts_canary_text(caplog) -> None:
    sink = CapturingSink()
    tracer = ObservabilityTracer([sink, StructuredLogSink()])
    canary = "CANARY_DOCUMENT_CONTENT_NEVER_LOG"

    with caplog.at_level(logging.INFO, logger="shortlist.observability"):
        with tracer.span("rag.query_knowledge", {"top_k": 4, "question": canary}) as meta:
            meta["chunk_count"] = 2
            meta["excerpt"] = canary
            meta["has_sufficient_context"] = True

    assert len(sink.events) == 1
    event = sink.events[0]
    assert event.operation == "rag.query_knowledge"
    assert event.status == "ok"
    assert event.error_type is None
    assert event.duration_ms >= 0.0
    assert event.metadata == {
        "top_k": 4,
        "chunk_count": 2,
        "has_sufficient_context": True,
    }
    assert '"event": "telemetry_span"' in caplog.text
    assert canary not in caplog.text


def test_tracer_records_errors_without_swallowing_and_survives_broken_sink() -> None:
    class BrokenSink(TelemetrySink):
        def emit(self, event: TraceEvent) -> None:
            raise RuntimeError("sink crashed")

    capturing = CapturingSink()
    tracer = ObservabilityTracer([BrokenSink(), capturing])

    with pytest.raises(ValueError, match="boom"):
        with tracer.span("llm.generate_structured", {"provider": "gemini"}):
            raise ValueError("boom")

    assert len(capturing.events) == 1
    assert capturing.events[0].status == "error"
    assert capturing.events[0].error_type == "ValueError"


def test_langfuse_sink_emits_metadata_and_falls_back_cleanly_on_error() -> None:
    fake_client = MagicMock()
    sink = OptionalLangfuseSink(
        public_key="pk-test",
        secret_key="sk-test",
        host="https://cloud.langfuse.com",
        client=fake_client,
    )
    event = TraceEvent(
        operation="llm.generate_structured",
        duration_ms=42.5,
        status="ok",
        error_type=None,
        metadata={"provider": "gemini", "model": "gemini-3.5-flash-lite"},
    )
    sink.emit(event)

    fake_client.trace.assert_called_once()
    call_kwargs = fake_client.trace.call_args.kwargs
    assert call_kwargs["name"] == "llm.generate_structured"
    assert call_kwargs["metadata"]["provider"] == "gemini"
    assert call_kwargs["tags"] == ["metadata-only"]

    fake_client.trace.side_effect = RuntimeError("network error")
    # Must not raise even when Langfuse fails.
    sink.emit(event)


def test_langfuse_disabled_by_default_and_missing_keys_warn_safely(caplog) -> None:
    settings = Settings(
        app_display_name="Shortlist",
        api_prefix="/api/v1",
        database_url="sqlite:///:memory:",
        cors_origins=(),
        environment="test",
    )
    assert settings.langfuse_enabled is False
    tracer = build_tracer(settings)
    assert len(tracer._sinks) == 1

    sink = OptionalLangfuseSink(public_key="", secret_key="")
    with caplog.at_level(logging.WARNING, logger="shortlist.observability"):
        sink.emit(
            TraceEvent(
                operation="rag.query_knowledge",
                duration_ms=1.0,
                status="ok",
                error_type=None,
                metadata={},
            )
        )
    assert "missing" in caplog.text.lower()
    assert "LANGFUSE_SECRET_KEY" in caplog.text
