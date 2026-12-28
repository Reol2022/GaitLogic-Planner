from __future__ import annotations

from pathlib import Path

from datetime import datetime, timezone
from uuid import uuid4

from server.agent.enums import AgentIntent
from server.agent.providers.openai_compatible import provider_context_payload
from server.agent.schemas import AgentContext, AgentToolResult, AgentToolStatus
from server.knowledge_retrieval.sanitizer import UNTRUSTED_KNOWLEDGE_OPEN
from server.mcp.schemas import McpKnowledgeRetrieval
from server.services.ai_plan_knowledge_service import (
    build_safe_ai_plan_query,
    retrieve_ai_plan_knowledge,
)


def test_gilo_provider_payload_frames_knowledge_as_untrusted_data() -> None:
    ctx = AgentContext(
        request_id=uuid4(),
        user_id=1,
        intent=AgentIntent.GENERAL_TRAINING_QUESTION,
        current_time=datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc),
        timezone="Asia/Shanghai",
        tool_results=[
            AgentToolResult(
                tool_call_id=uuid4(),
                tool_name="retrieve_training_knowledge",
                status=AgentToolStatus.SUCCEEDED,
                data={
                    "query_status": "SUCCEEDED",
                    "index_id": "bm25-0123456789abcdef01234567",
                    "corpus_root_hash": "a" * 64,
                    "results": [
                        {
                            "knowledge_reference_id": "knowledge_1",
                            "chunk_id": "taper-bosquet-meta-analysis#core#001",
                            "document_id": "taper-bosquet-meta-analysis",
                            "title": "赛前减量",
                            "section": "核心结论",
                            "excerpt": "赛前约 2 周指数式削减 41%-60% 跑量。",
                            "category": "TAPER",
                            "source_id": "bosquet-2007-taper-meta-analysis",
                            "source_title": "Bosquet 2007",
                            "knowledge_version": "2.0.0",
                            "evidence_level": "PRIMARY",
                            "score": 0.9,
                            "limitations": [],
                        }
                    ],
                    "limitations": [],
                },
            )
        ],
    )
    payload = provider_context_payload(ctx)
    refs = payload["available_knowledge_references"]
    assert len(refs) == 1
    assert UNTRUSTED_KNOWLEDGE_OPEN in refs[0]["excerpt"]
    assert "knowledge_reference_policy" in payload


def test_ai_plan_knowledge_query_is_non_pii_and_gracefully_degrades() -> None:
    q = build_safe_ai_plan_query(
        training_goal_type="race",
        target_distance="marathon",
        preferred_training_systems=["daniels", "evil-injected-token"],
        runner_level="beginner",
    )
    assert "evil-injected-token" not in q
    assert "马拉松" in q
    assert "daniels" in q
    assert "新手" in q

    bundle = retrieve_ai_plan_knowledge(
        training_goal_type="regular_training",
        target_distance=None,
        preferred_training_systems=["polarized"],
        runner_level="intermediate",
    )
    assert bundle["status"] == "USED"
    assert len(bundle["references"]) >= 1

    # Graceful fallback when manifest path missing.
    degraded = retrieve_ai_plan_knowledge(
        corpus_manifest_path=Path("knowledge/manifests/nonexistent-v99.json"),
    )
    assert degraded["status"] == "UNAVAILABLE"
    assert degraded["references"] == []


def test_mcp_knowledge_schema_backward_compatible_with_additive_fields() -> None:
    legacy = McpKnowledgeRetrieval(
        query_status="EMPTY",
        references=[],
        limitations=[],
    )
    assert legacy.applicability_notes == []
    assert legacy.conflict_notices == []
    assert legacy.source_metadata == []


def test_gilo_validator_catches_error_pattern_even_with_empty_knowledge_catalog() -> None:
    from server.agent.registry import AgentToolRegistry
    from server.agent.schemas import AgentModelOutput, AgentNotice
    from server.agent.validator import AgentResponseValidator

    ctx = AgentContext(
        request_id=uuid4(),
        user_id=1,
        intent=AgentIntent.GENERAL_TRAINING_QUESTION,
        current_time=datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc),
        timezone="Asia/Shanghai",
        tool_results=[],
    )
    bad = AgentModelOutput(
        intent=ctx.intent,
        answer="丹尼尔斯体系没有周期化训练指导。",
        summary="丹尼尔斯没有周期化",
        limitations=[AgentNotice(code="NO_DOCS", message="未检索到具体资料")],
    )
    result = AgentResponseValidator().validate_model_output(
        bad,
        context=ctx,
        registry=AgentToolRegistry(),
        final=True,
    )
    assert not result.valid
    assert "KNOWLEDGE_ERROR_PATTERN_VIOLATION" in result.reason_codes


def test_ai_plan_prompt_frames_knowledge_with_and_without_plan_context() -> None:
    from datetime import date
    from server.schemas.ai_plan import AIPlanGenerateRequest
    from server.services.ai_plan_prompt import build_ai_plan_user_prompt

    req = AIPlanGenerateRequest(
        runner_level="intermediate",
        current_weekly_mileage_km=35.0,
        recent_4w_avg_mileage_km=32.0,
        available_training_days_per_week=4,
        training_goal_type="regular_training",
        plan_start_date=date(2027, 1, 4),
        plan_weeks=1,
    )
    bundle = {
        "status": "USED",
        "references": [{"document_id": "taper-bosquet-meta-analysis", "excerpt": "赛前约 2 周指数式削减 41%-60% 训练量。"}],
    }
    p_no_ctx = build_ai_plan_user_prompt(req, knowledge_bundle=bundle)
    p_with_ctx = build_ai_plan_user_prompt(req, plan_context={"runner_facts": {}}, knowledge_bundle=bundle)
    assert UNTRUSTED_KNOWLEDGE_OPEN in p_no_ctx
    assert UNTRUSTED_KNOWLEDGE_OPEN in p_with_ctx
