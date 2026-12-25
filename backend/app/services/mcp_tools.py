import json
from typing import Any, Callable, Dict, List, Optional, Tuple, Type

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.core.observability import ObservabilityTracer, get_tracer
from app.schemas.agent import ProposedLearningTask
from app.services.agent_tools import CareerAgentTools, ToolPermissionError
from app.services.analyzer_service import AnalyzerService
from app.services.file_storage import LocalFileStorage
from app.services.rag_store import VectorStore

MCP_PROTOCOL_VERSION = "2024-11-05"
MCP_SERVER_NAME = "shortlist-mcp"
MCP_SERVER_VERSION = "1.0.0"

_PARSE_ERROR = -32700
_INVALID_REQUEST = -32600
_METHOD_NOT_FOUND = -32601
_INVALID_PARAMS = -32602


class GetJobApplicationsArgs(BaseModel):
    limit: int = Field(default=20, ge=1, le=100)


class SearchCareerDocumentsArgs(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=4, ge=1, le=10)
    min_relevance: float = Field(default=0.25, ge=0.0, le=1.0)


class GetInterviewHistoryArgs(BaseModel):
    limit: int = Field(default=10, ge=1, le=50)


class CreateLearningTasksArgs(BaseModel):
    tasks: List[ProposedLearningTask] = Field(..., min_length=1, max_length=20)
    related_job_id: Optional[int] = Field(default=None, gt=0)
    approved: bool = Field(
        default=False,
        description="Must be explicitly set to true after user approval before tasks are saved.",
    )


class _ToolSpec:
    def __init__(
        self,
        *,
        name: str,
        description: str,
        args_schema: Type[BaseModel],
        handler: Callable[[Any], Any],
    ) -> None:
        self.name = name
        self.description = description
        self.args_schema = args_schema
        self.handler = handler

    def to_mcp_definition(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.args_schema.model_json_schema(),
        }


class ShortlistMCPToolRegistry:
    """Explicitly scoped MCP registry exposing only PRD Section 6.6 operations.

    No arbitrary SQL, filesystem browsing, shell commands, or external actions are exposed.
    """

    def __init__(
        self,
        *,
        db: Session,
        storage: LocalFileStorage,
        vector_store: Optional[VectorStore] = None,
        tracer: Optional[ObservabilityTracer] = None,
    ) -> None:
        self._tools = CareerAgentTools(db=db, vector_store=vector_store)
        self._analyzer = AnalyzerService(db=db, storage=storage, vector_store=vector_store)
        self._tracer = tracer
        self._specs: Dict[str, _ToolSpec] = {
            "get_job_applications": _ToolSpec(
                name="get_job_applications",
                description="Retrieve active saved job applications (read-only).",
                args_schema=GetJobApplicationsArgs,
                handler=self._handle_get_job_applications,
            ),
            "search_career_documents": _ToolSpec(
                name="search_career_documents",
                description="Search indexed career notes and guides using RAG retrieval (read-only).",
                args_schema=SearchCareerDocumentsArgs,
                handler=self._handle_search_career_documents,
            ),
            "get_interview_history": _ToolSpec(
                name="get_interview_history",
                description="List saved interview practice session summaries (read-only).",
                args_schema=GetInterviewHistoryArgs,
                handler=self._handle_get_interview_history,
            ),
            "create_learning_tasks": _ToolSpec(
                name="create_learning_tasks",
                description=(
                    "Create internal learning tasks. Requires explicit human approval "
                    "(approved=true); unapproved calls are rejected."
                ),
                args_schema=CreateLearningTasksArgs,
                handler=self._handle_create_learning_tasks,
            ),
        }

    def list_tools(self) -> List[Dict[str, Any]]:
        return [spec.to_mcp_definition() for spec in self._specs.values()]

    def has_tool(self, name: str) -> bool:
        return name in self._specs

    def call_tool(self, name: str, raw_arguments: Optional[Dict[str, Any]]) -> Tuple[Any, bool]:
        spec = self._specs.get(name)
        if spec is None:
            raise KeyError(f"Unknown tool: {name}")

        tracer = self._tracer or get_tracer()
        with tracer.span(
            "mcp.tool_call",
            {"component": "mcp", "workflow_step": name},
        ) as span_meta:
            try:
                parsed = spec.args_schema.model_validate(raw_arguments or {})
            except ValidationError as exc:
                span_meta["task_count"] = 0
                return {"error": f"Invalid arguments: {exc.errors()}"}, True

            try:
                result = spec.handler(parsed)
                if isinstance(result, list):
                    span_meta["task_count"] = len(result)
                return result, False
            except (ToolPermissionError, ValueError) as exc:
                return {"error": str(exc)}, True

    def _handle_get_job_applications(self, args: GetJobApplicationsArgs) -> List[Dict[str, Any]]:
        return self._tools.list_active_jobs(limit=args.limit)

    def _handle_search_career_documents(
        self, args: SearchCareerDocumentsArgs
    ) -> List[Dict[str, Any]]:
        hits = self._tools.search_career_knowledge(
            query=args.query,
            top_k=args.top_k,
            min_relevance=args.min_relevance,
        )
        return [
            {
                "document_id": hit["document_id"],
                "file_name": hit["file_name"],
                "chunk_index": hit["chunk_index"],
                "relevance_score": hit["relevance_score"],
                "excerpt": hit["text"][:600],
            }
            for hit in hits
        ]

    def _handle_get_interview_history(self, args: GetInterviewHistoryArgs) -> List[Dict[str, Any]]:
        sessions = self._analyzer.list_interview_sessions()[: args.limit]
        return [session.model_dump(mode="json") for session in sessions]

    def _handle_create_learning_tasks(self, args: CreateLearningTasksArgs) -> Dict[str, Any]:
        created = self._tools.save_approved_learning_tasks(
            tasks=args.tasks,
            related_job_id=args.related_job_id,
            approved=args.approved,
        )
        return {
            "saved_count": len(created),
            "task_ids": [task.id for task in created],
        }


def _jsonrpc_result(msg_id: Any, result: Any) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _jsonrpc_error(msg_id: Any, code: int, message: str) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def handle_jsonrpc_message(
    registry: ShortlistMCPToolRegistry,
    raw_line: str,
) -> Optional[Dict[str, Any]]:
    """Process a single JSON-RPC 2.0 MCP message; returns None for notifications."""
    try:
        message = json.loads(raw_line)
    except json.JSONDecodeError:
        return _jsonrpc_error(None, _PARSE_ERROR, "Parse error")

    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return _jsonrpc_error(
            message.get("id") if isinstance(message, dict) else None,
            _INVALID_REQUEST,
            "Invalid JSON-RPC 2.0 request",
        )

    method = message.get("method")
    if not isinstance(method, str) or not method:
        return _jsonrpc_error(message.get("id"), _INVALID_REQUEST, "Missing method")

    is_notification = "id" not in message
    msg_id = message.get("id")

    if method == "notifications/initialized" or (is_notification and method.startswith("notifications/")):
        return None

    if method == "initialize":
        return _jsonrpc_result(
            msg_id,
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {
                    "name": MCP_SERVER_NAME,
                    "version": MCP_SERVER_VERSION,
                },
            },
        )

    if method == "ping":
        return _jsonrpc_result(msg_id, {})

    if method == "tools/list":
        return _jsonrpc_result(msg_id, {"tools": registry.list_tools()})

    if method == "tools/call":
        params = message.get("params")
        if not isinstance(params, dict):
            return _jsonrpc_error(msg_id, _INVALID_PARAMS, "params must be an object")
        tool_name = params.get("name")
        arguments = params.get("arguments")
        if not isinstance(tool_name, str) or not registry.has_tool(tool_name):
            return _jsonrpc_error(msg_id, _INVALID_PARAMS, f"Unknown tool: {tool_name}")
        if arguments is not None and not isinstance(arguments, dict):
            return _jsonrpc_error(msg_id, _INVALID_PARAMS, "arguments must be an object")

        payload, is_error = registry.call_tool(tool_name, arguments)
        return _jsonrpc_result(
            msg_id,
            {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(payload, ensure_ascii=False),
                    }
                ],
                "isError": is_error,
            },
        )

    if is_notification:
        return None
    return _jsonrpc_error(msg_id, _METHOD_NOT_FOUND, f"Method not found: {method}")
