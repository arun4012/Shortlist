from pathlib import Path
from typing import List

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import models  # noqa: F401
from app.db.base import Base
from app.models.analyzer import Document
from app.services.agent_tools import CareerAgentTools
from app.services.rag_store import (
    ChromaVectorStore,
    EmbeddingProvider,
    RetrievedChunk,
    VectorStore,
    reindex_missing_documents,
)
from app.services.text_chunker import TextChunk


class CountingFakeEmbedder(EmbeddingProvider):
    def __init__(self) -> None:
        self.doc_calls = 0

    def _vec(self, text: str) -> List[float]:
        lowered = text.lower()
        return [
            1.0 if "fastapi" in lowered else 0.0,
            1.0 if "docker" in lowered else 0.0,
            0.1,
        ]

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        self.doc_calls += 1
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> List[float]:
        return self._vec(text)


def _make_session(tmp_path: Path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'reindex.db').as_posix()}")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_reindex_missing_documents_restores_empty_chroma_once(tmp_path: Path) -> None:
    db = _make_session(tmp_path)
    db.add(
        Document(
            file_name="fastapi_notes.md",
            file_type="md",
            file_path="uploads/dummy.md",
            extracted_text="FastAPI uses Pydantic models for validation.",
        )
    )
    db.commit()

    embedder = CountingFakeEmbedder()
    store = ChromaVectorStore(persist_dir=tmp_path / "chroma", embedder=embedder)
    assert store.count() == 0

    # First search via agent tool auto-restores vectors from DB.
    tools = CareerAgentTools(db, vector_store=store)
    hits = tools.search_career_knowledge(query="fastapi validation", top_k=2, min_relevance=0.25)
    assert len(hits) == 1
    assert hits[0]["file_name"] == "fastapi_notes.md"
    assert store.count() == 1
    assert embedder.doc_calls == 1

    # Subsequent call sees non-empty store and does NOT re-embed.
    assert reindex_missing_documents(db, store) == 0
    assert embedder.doc_calls == 1


def test_reindex_skips_store_double_with_unknown_count(tmp_path: Path) -> None:
    db = _make_session(tmp_path)

    class DummyStore(VectorStore):
        def upsert_document_chunks(self, *, document_id, file_name, file_type, chunks: List[TextChunk]) -> int:
            raise AssertionError("Should not be called when count() is -1")

        def delete_document_chunks(self, document_id: int) -> None:
            return None

        def search(self, *, query: str, top_k: int = 4) -> List[RetrievedChunk]:
            return []

    assert reindex_missing_documents(db, DummyStore()) == 0
