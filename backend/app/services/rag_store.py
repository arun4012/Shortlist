from abc import ABC, abstractmethod
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from app.core.config import Settings, get_settings
from app.services.text_chunker import TextChunk


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str
    document_id: int
    file_name: str
    file_type: str
    chunk_index: int
    text: str
    relevance_score: float


class EmbeddingProvider(ABC):
    """Abstract embedding generator keeping the model replaceable."""

    @abstractmethod
    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """Embed a batch of document chunk texts."""

    @abstractmethod
    def embed_query(self, text: str) -> List[float]:
        """Embed a single user question."""


class SentenceTransformerEmbedder(EmbeddingProvider):
    """Lazy-loading Sentence Transformers embedder (avoids RAM spike at server boot)."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self._model_name = model_name
        self._model: Optional[object] = None

    def _get_model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self._model_name)
        return self._model

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        model = self._get_model()
        vectors = model.encode(texts, normalize_embeddings=True)
        return [vec.tolist() for vec in vectors]

    def embed_query(self, text: str) -> List[float]:
        model = self._get_model()
        vector = model.encode([text], normalize_embeddings=True)[0]
        return vector.tolist()


class GeminiEmbeddingProvider(EmbeddingProvider):
    """Lightweight cloud embedding provider using Gemini (avoids local PyTorch RAM usage)."""

    def __init__(self, *, api_key: str, model_name: str = "models/gemini-embedding-001") -> None:
        if not api_key or not api_key.strip():
            raise RuntimeError(
                "LLM_API_KEY is required when EMBEDDING_PROVIDER=gemini."
            )
        normalized = model_name.strip() or "models/gemini-embedding-001"
        if not normalized.startswith("models/"):
            normalized = f"models/{normalized}"
        self._api_key = api_key.strip()
        self._model_name = normalized
        self._client: Optional[object] = None

    def _get_client(self):
        if self._client is None:
            from langchain_google_genai import GoogleGenerativeAIEmbeddings

            self._client = GoogleGenerativeAIEmbeddings(
                model=self._model_name,
                google_api_key=self._api_key,
            )
        return self._client

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        return self._get_client().embed_documents(texts)

    def embed_query(self, text: str) -> List[float]:
        return self._get_client().embed_query(text)


class VectorStore(ABC):
    """Abstract vector database interface for RAG indexing and retrieval."""

    @abstractmethod
    def upsert_document_chunks(
        self,
        *,
        document_id: int,
        file_name: str,
        file_type: str,
        chunks: List[TextChunk],
    ) -> int:
        """Index all chunks belonging to a document and return indexed count."""

    @abstractmethod
    def delete_document_chunks(self, document_id: int) -> None:
        """Delete all stored vectors associated with the given document ID."""

    def count(self) -> int:
        """Return total indexed chunk count, or -1 if unsupported by a store double."""
        return -1

    @abstractmethod
    def search(self, *, query: str, top_k: int = 4) -> List[RetrievedChunk]:
        """Retrieve the top_k most relevant chunks ordered by descending relevance."""


class ChromaVectorStore(VectorStore):
    """Persistent ChromaDB-backed vector store using cosine similarity."""

    def __init__(
        self,
        *,
        persist_dir: Path,
        embedder: EmbeddingProvider,
        collection_name: str = "career_documents",
    ) -> None:
        self._persist_dir = Path(persist_dir).resolve()
        self._embedder = embedder
        self._collection_name = collection_name
        self._collection: Optional[object] = None

    def _get_collection(self):
        if self._collection is None:
            import chromadb

            self._persist_dir.mkdir(parents=True, exist_ok=True)
            client = chromadb.PersistentClient(path=str(self._persist_dir))
            self._collection = client.get_or_create_collection(
                name=self._collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collection

    def upsert_document_chunks(
        self,
        *,
        document_id: int,
        file_name: str,
        file_type: str,
        chunks: List[TextChunk],
    ) -> int:
        if not chunks:
            return 0
        collection = self._get_collection()
        # Replace any previous vectors for this document cleanly.
        collection.delete(where={"document_id": document_id})
        texts = [chunk.text for chunk in chunks]
        embeddings = self._embedder.embed_documents(texts)
        ids = [f"doc-{document_id}-chunk-{chunk.chunk_index}" for chunk in chunks]
        metadatas = [
            {
                "document_id": document_id,
                "file_name": file_name,
                "file_type": file_type,
                "chunk_index": chunk.chunk_index,
            }
            for chunk in chunks
        ]
        collection.upsert(ids=ids, documents=texts, embeddings=embeddings, metadatas=metadatas)
        return len(chunks)

    def delete_document_chunks(self, document_id: int) -> None:
        collection = self._get_collection()
        collection.delete(where={"document_id": document_id})

    def count(self) -> int:
        return int(self._get_collection().count())

    def search(self, *, query: str, top_k: int = 4) -> List[RetrievedChunk]:
        collection = self._get_collection()
        total = int(collection.count())
        if total == 0:
            return []
        limit = min(max(top_k, 1), total)
        query_embedding = self._embedder.embed_query(query)
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=limit,
            include=["documents", "metadatas", "distances"],
        )

        ids = (results.get("ids") or [[]])[0]
        documents = (results.get("documents") or [[]])[0]
        metadatas = (results.get("metadatas") or [[]])[0]
        distances = (results.get("distances") or [[]])[0]

        retrieved: List[RetrievedChunk] = []
        for chunk_id, doc_text, meta, distance in zip(ids, documents, metadatas, distances):
            # Cosine distance is in [0, 2]; convert to similarity score in [0, 1].
            similarity = max(0.0, min(1.0, 1.0 - float(distance)))
            retrieved.append(
                RetrievedChunk(
                    chunk_id=str(chunk_id),
                    document_id=int(meta["document_id"]),
                    file_name=str(meta["file_name"]),
                    file_type=str(meta["file_type"]),
                    chunk_index=int(meta["chunk_index"]),
                    text=str(doc_text),
                    relevance_score=round(similarity, 4),
                )
            )
        retrieved.sort(key=lambda item: item.relevance_score, reverse=True)
        return retrieved


@lru_cache(maxsize=2)
def _cached_chroma_store(
    persist_dir: str,
    embedding_provider: str,
    embedding_model: str,
    api_key: str,
) -> ChromaVectorStore:
    if embedding_provider == "gemini":
        embedder: EmbeddingProvider = GeminiEmbeddingProvider(
            api_key=api_key,
            model_name=embedding_model,
        )
        collection_name = "career_documents_gemini"
    elif embedding_provider == "local":
        embedder = SentenceTransformerEmbedder(model_name=embedding_model)
        collection_name = "career_documents"
    else:
        raise ValueError(
            f"Unsupported EMBEDDING_PROVIDER '{embedding_provider}'. Use 'local' or 'gemini'."
        )
    return ChromaVectorStore(
        persist_dir=Path(persist_dir),
        embedder=embedder,
        collection_name=collection_name,
    )


def build_vector_store(settings: Optional[Settings] = None) -> VectorStore:
    active = settings or get_settings()
    provider = active.embedding_provider.strip().lower() or "local"
    if provider == "gemini":
        return _cached_chroma_store(
            active.chroma_dir,
            provider,
            active.gemini_embedding_model,
            active.llm_api_key,
        )
    return _cached_chroma_store(
        active.chroma_dir,
        provider,
        active.embedding_model,
        "",
    )


def reindex_missing_documents(db: object, vector_store: VectorStore) -> int:
    """Re-index documents from DB when vector storage is empty (e.g. after ephemeral disk reset)."""
    if vector_store.count() != 0:
        return 0
    from sqlalchemy import select

    from app.models.analyzer import Document
    from app.services.text_chunker import chunk_text

    rows = list(db.execute(select(Document).order_by(Document.id.asc())).scalars().all())  # type: ignore[attr-defined]
    reindexed = 0
    for doc in rows:
        chunks = chunk_text(doc.extracted_text)
        if not chunks:
            continue
        vector_store.upsert_document_chunks(
            document_id=doc.id,
            file_name=doc.file_name,
            file_type=doc.file_type,
            chunks=chunks,
        )
        reindexed += 1
    return reindexed
