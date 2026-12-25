import math
from pathlib import Path
from typing import Any, Generator, List, Type, TypeVar

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import BaseModel
import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1.analyzer import get_file_storage, get_llm_provider, get_vector_store
from app.core.config import BACKEND_DIR, Settings
from app.db.session import create_db_engine, get_db
from app.main import create_app
from app.services.file_storage import LocalFileStorage
from app.services.llm_provider import LLMProvider, validate_structured_output
from app.services.rag_store import ChromaVectorStore, EmbeddingProvider
from app.services.text_chunker import chunk_text

T = TypeVar("T", bound=BaseModel)


class KeywordBagEmbedder(EmbeddingProvider):
    """Lightweight deterministic embedder for fast offline RAG tests."""

    _VOCAB = ("python", "fastapi", "kubernetes", "docker", "sql", "caching", "salary")

    def _embed(self, text: str) -> List[float]:
        lowered = text.lower()
        vec = [1.0 if word in lowered else 0.0 for word in self._VOCAB]
        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0.0:
            # Return orthogonal fallback axis so unrelated queries score near 0 similarity.
            return [0.0] * len(self._VOCAB) + [1.0]
        return [v / norm for v in vec] + [0.0]

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> List[float]:
        return self._embed(text)


class FakeRAGLLM(LLMProvider):
    provider_name = "stub"
    model_name = "stub-model"

    def __init__(self, payload: Any) -> None:
        self.payload = payload
        self.call_count = 0
        self.last_user_prompt = ""

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: Type[T],
    ) -> T:
        self.call_count += 1
        self.last_user_prompt = user_prompt
        return validate_structured_output(self.payload, schema)


def test_chunk_text_splits_with_overlap_and_preserves_content() -> None:
    text = (
        "Paragraph one covers Python API design and validation.\n\n"
        "Paragraph two explains FastAPI dependency injection and testing.\n\n"
        "Paragraph three details SQL indexing strategies for fast queries."
    )
    chunks = chunk_text(text, chunk_size=80, chunk_overlap=20)
    assert len(chunks) >= 3
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    joined = " ".join(c.text for c in chunks)
    assert "Python API" in joined
    assert "FastAPI dependency" in joined
    assert "SQL indexing" in joined


@pytest.fixture()
def rag_context(tmp_path: Path):
    db_path = tmp_path / "rag_test.db"
    upload_dir = tmp_path / "uploads"
    chroma_dir = tmp_path / "chroma"
    database_url = f"sqlite:///{db_path.as_posix()}"

    alembic_config = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    alembic_config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(alembic_config, "head")

    engine = create_db_engine(database_url)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    storage = LocalFileStorage(base_dir=upload_dir, max_size_mb=1)
    vector_store = ChromaVectorStore(
        persist_dir=chroma_dir,
        embedder=KeywordBagEmbedder(),
        collection_name="test_career_docs",
    )
    fake_llm = FakeRAGLLM(
        {
            "answer": "Your notes recommend using Pydantic validation and dependency injection in FastAPI.",
            "has_sufficient_context": True,
            "cited_source_ids": ["S1"],
        }
    )

    app = create_app(
        settings=Settings(
            app_display_name="Test RAG Workspace",
            api_prefix="/api/v1",
            database_url=database_url,
            cors_origins=(),
            environment="test",
            upload_dir=str(upload_dir),
            chroma_dir=str(chroma_dir),
            max_upload_size_mb=1,
        )
    )

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_file_storage] = lambda: storage
    app.dependency_overrides[get_vector_store] = lambda: vector_store
    app.dependency_overrides[get_llm_provider] = lambda: fake_llm

    try:
        yield TestClient(app), fake_llm, vector_store
    finally:
        engine.dispose()


def test_upload_indexes_chunks_query_returns_sources_and_delete_removes_vectors(rag_context) -> None:
    client, fake_llm, vector_store = rag_context

    doc1 = client.post(
        "/api/v1/analyzer/documents/upload",
        files={
            "file": (
                "fastapi_notes.md",
                b"# FastAPI Notes\nUse Pydantic validation and Python dependency injection.",
                "text/markdown",
            )
        },
    )
    assert doc1.status_code == 201
    doc1_id = doc1.json()["id"]

    doc2 = client.post(
        "/api/v1/analyzer/documents/upload",
        files={
            "file": (
                "infra_notes.txt",
                b"Docker containers and Kubernetes readiness probes keep deployments safe.",
                "text/plain",
            )
        },
    )
    assert doc2.status_code == 201

    # Relevant query retrieves fastapi_notes.md and cites source metadata
    query_resp = client.post(
        "/api/v1/analyzer/knowledge/query",
        json={"question": "What do my notes say about Python FastAPI?", "top_k": 2, "min_relevance": 0.4},
    )
    assert query_resp.status_code == 200
    body = query_resp.json()
    assert body["has_sufficient_context"] is True
    assert fake_llm.call_count == 1
    assert "<untrusted_source_chunk>" in fake_llm.last_user_prompt
    assert len(body["sources"]) == 1
    assert body["sources"][0]["document_id"] == doc1_id
    assert body["sources"][0]["file_name"] == "fastapi_notes.md"
    assert body["sources"][0]["relevance_score"] >= 0.4

    # Deleting doc1 removes its vectors from ChromaDB (Sec 12 privacy deletion)
    assert client.delete(f"/api/v1/analyzer/documents/{doc1_id}").status_code == 204
    remaining = vector_store.search(query="Python FastAPI", top_k=5)
    assert all(chunk.document_id != doc1_id for chunk in remaining)


def test_query_refuses_unsupported_questions_without_calling_llm(rag_context) -> None:
    client, fake_llm, _ = rag_context

    # Upload unrelated doc
    client.post(
        "/api/v1/analyzer/documents/upload",
        files={"file": ("sql_notes.txt", b"SQL indexing and caching strategies.", "text/plain")},
    )

    resp = client.post(
        "/api/v1/analyzer/knowledge/query",
        json={"question": "What is my favorite recipe?", "min_relevance": 0.5},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["has_sufficient_context"] is False
    assert body["sources"] == []
    assert "could not find enough relevant information" in body["answer"].lower()
    assert fake_llm.call_count == 0


def test_query_honors_llm_insufficient_context_flag(rag_context) -> None:
    client, fake_llm, _ = rag_context
    client.post(
        "/api/v1/analyzer/documents/upload",
        files={"file": ("notes.txt", b"Python FastAPI basics.", "text/plain")},
    )
    fake_llm.payload = {
        "answer": "Your uploaded notes do not specify your preferred deployment region.",
        "has_sufficient_context": False,
        "cited_source_ids": [],
    }

    resp = client.post(
        "/api/v1/analyzer/knowledge/query",
        json={"question": "Which cloud region do I prefer for Python FastAPI?", "min_relevance": 0.3},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["has_sufficient_context"] is False
    assert body["sources"] == []
    assert "do not specify" in body["answer"]
