"""Safe MCP projections over the existing versioned training-knowledge corpus."""

from __future__ import annotations

from collections.abc import Callable
import json
from server.mcp.catalog import CHANGESET_ARGUMENTS, CHANGESET_SCOPE

from server.knowledge_retrieval.corpus_service import KnowledgeCorpusService
from server.knowledge_retrieval.errors import KnowledgeCorpusError, KnowledgeNotFoundError
from server.knowledge_retrieval.schemas import ID_PATTERN
from server.observability.tracing import active_trace_handle, active_tracer
from server.mcp.catalog import EXPLICIT_SYNC_ARGUMENTS, EXPLICIT_SYNC_SCOPE, INTELLIGENCE_ARGUMENTS, MANAGEMENT_READ_ARGUMENTS, MANAGEMENT_SCOPE, MANAGEMENT_WRITE_ARGUMENTS, PRODUCT_VERSION, MCP_SERVER_VERSION, PLAN_DIRECT_SCOPE, PLAN_WRITE_ARGUMENTS, PLAN_WRITE_SCOPE, PLAN_WRITE_SCOPED, TOOL_ARGUMENTS


CorpusFactory = Callable[[], KnowledgeCorpusService]


class McpKnowledgeResourceService:
    """Expose published corpus projections, never filesystem paths or indexes."""

    def __init__(self, corpus_factory: CorpusFactory = KnowledgeCorpusService) -> None:
        self._corpus_factory = corpus_factory

    @staticmethod
    def _safe_failure(code: str) -> dict[str, object]:
        return {"status": "FAILED", "error": {"code": code}}

    def _read(
        self,
        resource_type: str,
        operation: Callable[[], dict[str, object]],
        *,
        primitive: str = "resource",
        span_operation: str = "resource",
    ) -> dict[str, object]:
        tracer = active_tracer()
        handle = active_trace_handle()
        if tracer is None or handle is None:
            return operation()
        with tracer.span(
            handle,
            component="mcp",
            operation=span_operation,
            metadata={"primitive": primitive, "resource_type": resource_type},
        ) as span:
            result = operation()
            if result.get("status") == "FAILED":
                code = str(result["error"]["code"])
                span.set_status("FAILED", error_code=code)
                span.add_metadata(status="FAILED", failure_category=code)
            else:
                data = result.get("data")
                count = len(data) if isinstance(data, list) else 1
                span.add_metadata(status="SUCCEEDED", result_count=count)
            return result

    def catalog(self) -> dict[str, object]:
        def operation() -> dict[str, object]:
            try:
                return {"status": "SUCCEEDED", "data": self._corpus_factory().public_catalog()}
            except KnowledgeCorpusError:
                return self._safe_failure("DATA_UNAVAILABLE")

        return self._read("knowledge_catalog", operation)

    def document(self, document_key: str) -> dict[str, object]:
        if not ID_PATTERN.fullmatch(document_key):
            return self._safe_failure("RESOURCE_NOT_FOUND")

        def operation() -> dict[str, object]:
            try:
                return {
                    "status": "SUCCEEDED",
                    "data": self._corpus_factory().read_public_document(document_key),
                }
            except KnowledgeNotFoundError:
                return self._safe_failure("RESOURCE_NOT_FOUND")
            except KnowledgeCorpusError:
                return self._safe_failure("DATA_UNAVAILABLE")

        return self._read("knowledge_document", operation)

    def capabilities(self, *, plan_write: bool = False, direct_write: bool = False, intelligence: bool = False,
                     management: bool = False, management_write: bool = False, explicit_sync: bool = False,
                     changes: bool = False) -> dict[str, object]:
        tool_names = tuple(TOOL_ARGUMENTS) + (tuple(name for name in PLAN_WRITE_ARGUMENTS
                                                   if direct_write or name != "write_training_plan") if plan_write else ())
        if intelligence:
            tool_names += tuple(INTELLIGENCE_ARGUMENTS)
        if management:
            tool_names += tuple(MANAGEMENT_READ_ARGUMENTS)
        if management_write:
            tool_names += tuple(MANAGEMENT_WRITE_ARGUMENTS)
        if explicit_sync:
            tool_names += tuple(EXPLICIT_SYNC_ARGUMENTS)
        if changes:
            tool_names += tuple(CHANGESET_ARGUMENTS)
        return self._read(
            "capabilities",
            lambda: {
                "status": "SUCCEEDED",
                "data": {
                    "exposed_tools": list(tool_names),
                    "supported_resources": [
                        "gaitlogic://knowledge/catalog",
                        "gaitlogic://knowledge/docs/{document_key}",
                        "gaitlogic://capabilities",
                    ],
                    "read_only": False,
                    'business_plan_read_only': not plan_write,
                    'external_cache_updates_possible': True,
                    'contract_revision': 'facts-v3.4-quality',
                    "protocol": "MCP SDK 2.0 Streamable HTTP and stdio",
                    "product_version": PRODUCT_VERSION,
                    "mcp_server_version": MCP_SERVER_VERSION,
                    "tool_scopes": {name: CHANGESET_SCOPE if name in CHANGESET_ARGUMENTS else EXPLICIT_SYNC_SCOPE if name in EXPLICIT_SYNC_ARGUMENTS else MANAGEMENT_SCOPE if name in MANAGEMENT_WRITE_ARGUMENTS else PLAN_DIRECT_SCOPE if name == "write_training_plan" else PLAN_WRITE_SCOPE if name in PLAN_WRITE_SCOPED else
                                    'mcp:recovery:read' if name == 'get_recovery_trend' else 'mcp:read' for name in tool_names},
                    'sync_side_effect_tools': ['get_recent_training', 'get_runner_state', 'get_training_detail', 'get_recovery_trend'],
                    'explicit_sync_tool': 'request_training_sync' if explicit_sync else None,
                    "pagination": {'tool': 'get_recent_training', 'first_cursor': 'first', 'max_page_size': 20,
                                   'summary_scope': 'FULL_QUERY_WINDOW', 'max_days': 90},
                    "client_refresh_required": 'Refresh or reconnect to rediscover tools and input/output schemas. Schema refresh does not grant recovery scope; new recovery scope requires separate consent.',
                },
            },
        )

    def prompt(self, prompt_name: str, renderer: Callable[[], str]) -> str:
        """Trace a prompt fetch without recording its topic or rendered text."""

        result = self._read(
            prompt_name,
            lambda: {"status": "SUCCEEDED", "data": {"text": renderer()}},
            primitive="prompt",
            span_operation="prompt",
        )
        # Prompt renderers are static templates; this fallback is intentionally
        # generic and never exposes an exception body.
        if result.get("status") == "FAILED":
            return "This prompt template is temporarily unavailable."
        return str(result["data"]["text"])


def register_knowledge_primitives(mcp, resources: McpKnowledgeResourceService, *, plan_write: bool = False,
                                  direct_write: bool = False, intelligence: bool = False,
                                  management: bool = False, management_write: bool = False, explicit_sync: bool = False,
                                  changes: bool = False) -> None:
    """Register resources and prompt templates without adding a second RAG system."""

    @mcp.resource(
        "gaitlogic://knowledge/catalog",
        name="training_knowledge_catalog",
        description="Published training-knowledge catalog without filesystem or index details.",
        mime_type="application/json",
    )
    def training_knowledge_catalog() -> str:
        return json.dumps(resources.catalog(), ensure_ascii=False, separators=(",", ":"))

    @mcp.resource(
        "gaitlogic://knowledge/docs/{document_key}",
        name="training_knowledge_document",
        description="One published allowlisted training-knowledge document by catalog key.",
        mime_type="application/json",
    )
    def training_knowledge_document(document_key: str) -> str:
        return json.dumps(resources.document(document_key), ensure_ascii=False, separators=(",", ":"))

    @mcp.resource(
        "gaitlogic://capabilities",
        name="gaitlogic_capabilities",
        description="Read current public MCP capability metadata.",
        mime_type="application/json",
    )
    def gaitlogic_capabilities() -> str:
        capabilities = resources.capabilities(plan_write=plan_write, direct_write=direct_write, intelligence=intelligence,
                                               management=management, management_write=management_write, explicit_sync=explicit_sync, changes=changes) if (
            plan_write or intelligence or management or explicit_sync) else resources.capabilities()
        return json.dumps(capabilities, ensure_ascii=False, separators=(",", ":"))

    @mcp.prompt(
        name="training_knowledge_explain",
        description="Ask the Host to retrieve canonical training knowledge before explaining a topic.",
    )
    def training_knowledge_explain(topic: str) -> str:
        return resources.prompt(
            "training_knowledge_explain",
            lambda: (
                "Explain the selected training topic using retrieve_training_knowledge first. "
                "Use only returned canonical sources, state limitations, do not invent runner facts, "
                "and do not provide medical diagnosis. Topic: " + topic
            ),
        )

    @mcp.prompt(
        name="review_my_training",
        description="A reusable Host workflow for a read-only training review.",
    )
    def review_my_training() -> str:
        return resources.prompt(
            "review_my_training",
            lambda: (
                "First call get_recent_training and get_runner_state. When training theory is needed, "
                "call retrieve_training_knowledge. Explain only returned facts and references; do not "
                "modify a plan, create a proposal, or make a medical diagnosis."
            ),
        )
