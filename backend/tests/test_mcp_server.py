import json
from pathlib import Path
from typing import List

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy.orm import sessionmaker

from app.core.config import BACKEND_DIR
from app.db.session import create_db_engine
from app.models.agent import LearningTask
from app.models.analyzer import InterviewSession
from app.models.job_application import JobApplication
from app.services.file_storage import LocalFileStorage
from app.services.mcp_tools import (
    MCP_PROTOCOL_VERSION,
    ShortlistMCPToolRegistry,
    handle_jsonrpc_message,
)
from app.services.rag_store import RetrievedChunk, VectorStore
from app.services.text_chunker import TextChunk


class StubVectorStore(VectorStore):
    def upsert_document_chunks(
        self,
        *,
        document_id: int,
        file_name: str,
        file_type: str,
        chunks: List[TextChunk],
    ) -> int:
        return len(chunks)

    def delete_document_chunks(self, document_id: int) -> None:
        return None

    def count(self) -> int:
        return 1

    def search(self, *, query: str, top_k: int = 4) -> List[RetrievedChunk]:
        if "caching" not in query.lower():
            return []
        return [
            RetrievedChunk(
                chunk_id="doc-1-chunk-0",
                document_id=1,
                file_name="design_notes.md",
                file_type="md",
                chunk_index=0,
                text="Use Redis cache-aside with a 300s TTL for read-heavy endpoints.",
                relevance_score=0.91,
            )
        ]


@pytest.fixture()
def mcp_env(tmp_path: Path):
    db_path = tmp_path / "mcp_test.db"
    database_url = f"sqlite:///{db_path.as_posix()}"

    alembic_config = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    alembic_config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(alembic_config, "head")

    engine = create_db_engine(database_url)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    storage = LocalFileStorage(base_dir=tmp_path / "uploads", max_size_mb=1)

    with SessionLocal() as db:
        job = JobApplication(
            company="Example Corp",
            job_title="Backend Engineer",
            status="Interview",
        )
        rejected_job = JobApplication(
            company="Closed Corp",
            job_title="Old Role",
            status="Rejected",
        )
        db.add_all([job, rejected_job])
        db.flush()
        db.add(InterviewSession(job_application_id=job.id, session_type="mixed"))
        db.commit()
        registry = ShortlistMCPToolRegistry(
            db=db,
            storage=storage,
            vector_store=StubVectorStore(),
        )
        yield registry, db

    engine.dispose()


def test_initialize_ping_notification_and_tools_list(mcp_env) -> None:
    registry, _ = mcp_env

    init_resp = handle_jsonrpc_message(
        registry,
        json.dumps({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}}),
    )
    assert init_resp is not None
    assert init_resp["id"] == 0
    assert init_resp["result"]["protocolVersion"] == MCP_PROTOCOL_VERSION

    notif_resp = handle_jsonrpc_message(
        registry,
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
    )
    assert notif_resp is None

    ping_resp = handle_jsonrpc_message(
        registry,
        json.dumps({"jsonrpc": "2.0", "id": "p1", "method": "ping"}),
    )
    assert ping_resp == {"jsonrpc": "2.0", "id": "p1", "result": {}}

    list_resp = handle_jsonrpc_message(
        registry,
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
    )
    tool_names = [t["name"] for t in list_resp["result"]["tools"]]
    assert set(tool_names) == {
        "get_job_applications",
        "search_career_documents",
        "get_interview_history",
        "create_learning_tasks",
    }


def test_read_only_tools_return_scoped_data(mcp_env) -> None:
    registry, _ = mcp_env

    jobs_resp = handle_jsonrpc_message(
        registry,
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "get_job_applications", "arguments": {"limit": 10}},
            }
        ),
    )
    assert jobs_resp["result"]["isError"] is False
    jobs = json.loads(jobs_resp["result"]["content"][0]["text"])
    assert len(jobs) == 1
    assert jobs[0]["company"] == "Example Corp"

    rag_resp = handle_jsonrpc_message(
        registry,
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "search_career_documents",
                    "arguments": {"query": "Redis caching"},
                },
            }
        ),
    )
    assert rag_resp["result"]["isError"] is False
    hits = json.loads(rag_resp["result"]["content"][0]["text"])
    assert len(hits) == 1
    assert hits[0]["file_name"] == "design_notes.md"

    history_resp = handle_jsonrpc_message(
        registry,
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "get_interview_history", "arguments": {"limit": 5}},
            }
        ),
    )
    assert history_resp["result"]["isError"] is False
    sessions = json.loads(history_resp["result"]["content"][0]["text"])
    assert len(sessions) == 1
    assert sessions[0]["session_type"] == "mixed"


def test_create_learning_tasks_enforces_approval_gate(mcp_env) -> None:
    registry, db = mcp_env

    denied = handle_jsonrpc_message(
        registry,
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "create_learning_tasks",
                    "arguments": {
                        "tasks": [
                            {"title": "Study Redis", "description": "Review TTL patterns."}
                        ],
                        "approved": False,
                    },
                },
            }
        ),
    )
    assert denied["result"]["isError"] is True
    assert "approval" in denied["result"]["content"][0]["text"].lower()
    assert db.query(LearningTask).count() == 0

    allowed = handle_jsonrpc_message(
        registry,
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "create_learning_tasks",
                    "arguments": {
                        "tasks": [
                            {"title": "Study Redis", "description": "Review TTL patterns."}
                        ],
                        "approved": True,
                    },
                },
            }
        ),
    )
    assert allowed["result"]["isError"] is False
    body = json.loads(allowed["result"]["content"][0]["text"])
    assert body["saved_count"] == 1
    assert db.query(LearningTask).count() == 1


def test_protocol_errors_and_invalid_arguments(mcp_env) -> None:
    registry, _ = mcp_env

    bad_json = handle_jsonrpc_message(registry, "{not-json")
    assert bad_json["error"]["code"] == -32700

    unknown_method = handle_jsonrpc_message(
        registry,
        json.dumps({"jsonrpc": "2.0", "id": 5, "method": "sql/execute"}),
    )
    assert unknown_method["error"]["code"] == -32601

    unknown_tool = handle_jsonrpc_message(
        registry,
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {"name": "run_shell", "arguments": {}},
            }
        ),
    )
    assert unknown_tool["error"]["code"] == -32602

    invalid_args = handle_jsonrpc_message(
        registry,
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {"name": "get_job_applications", "arguments": {"limit": 999}},
            }
        ),
    )
    assert invalid_args["result"]["isError"] is True
