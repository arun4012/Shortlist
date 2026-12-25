from pathlib import Path

import pytest

from app.core.config import Settings
from app.services.rag_store import (
    GeminiEmbeddingProvider,
    SentenceTransformerEmbedder,
    _cached_chroma_store,
    build_vector_store,
)


def _settings(tmp_path: Path, **overrides) -> Settings:
    defaults = dict(
        app_display_name="CareerOS AI",
        api_prefix="/api/v1",
        database_url=f"sqlite:///{(tmp_path / 't.db').as_posix()}",
        cors_origins=("http://localhost:4200",),
        environment="test",
        upload_dir=str(tmp_path / "uploads"),
        chroma_dir=str(tmp_path / "chroma"),
        llm_provider="gemini",
        llm_api_key="dummy-key",
        llm_model="gemini-3.5-flash-lite",
        embedding_provider="local",
        embedding_model="all-MiniLM-L6-v2",
        gemini_embedding_model="models/gemini-embedding-001",
    )
    defaults.update(overrides)
    return Settings(**defaults)


def test_gemini_embedding_provider_requires_key() -> None:
    with pytest.raises(RuntimeError, match="LLM_API_KEY"):
        GeminiEmbeddingProvider(api_key="", model_name="gemini-embedding-001")


def test_gemini_embedding_provider_normalizes_prefix_and_delegates() -> None:
    class FakeClient:
        def embed_documents(self, texts):
            return [[0.1, 0.2] for _ in texts]

        def embed_query(self, text):
            return [0.3, 0.4]

    provider = GeminiEmbeddingProvider(api_key="dummy", model_name="gemini-embedding-001")
    assert provider._model_name == "models/gemini-embedding-001"
    provider._client = FakeClient()
    assert provider.embed_documents([]) == []
    assert provider.embed_documents(["a", "b"]) == [[0.1, 0.2], [0.1, 0.2]]
    assert provider.embed_query("q") == [0.3, 0.4]


def test_build_vector_store_uses_separate_collections_per_provider(tmp_path: Path) -> None:
    _cached_chroma_store.cache_clear()
    local_store = build_vector_store(_settings(tmp_path, embedding_provider="local"))
    gemini_store = build_vector_store(_settings(tmp_path, embedding_provider="gemini"))
    assert isinstance(local_store._embedder, SentenceTransformerEmbedder)
    assert isinstance(gemini_store._embedder, GeminiEmbeddingProvider)
    assert local_store._collection_name == "career_documents"
    assert gemini_store._collection_name == "career_documents_gemini"

    with pytest.raises(ValueError, match="Unsupported EMBEDDING_PROVIDER"):
        build_vector_store(_settings(tmp_path, embedding_provider="unknown"))
