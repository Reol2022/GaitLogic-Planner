from __future__ import annotations

from datetime import datetime
import logging
from functools import lru_cache
from time import perf_counter
from typing import Any, Callable

from sqlalchemy.orm import Session

from planner_core.config import Settings, get_settings
from server.agent.coach_task_classifier import CoachTaskClassifier
from server.agent.execution_path import execution_path, glossary_answer
from server.agent.coach_analysis_task import is_non_owner_training_subject
from server.agent.enums import AgentIntent, AgentRiskLevel, AgentRunStatus, AgentToolStatus
from server.agent.errors import AgentErrorCode
from server.agent.fallback import DeterministicCoachFallback
from server.agent.gateway import AgentLLMGateway
from server.agent.orchestrator import GaitLogicCoachAgent
from server.agent.providers.errors import AgentProviderError
from server.agent.providers.openai_compatible import OpenAICompatibleAgentGateway
from server.agent.providers.schemas import AgentProviderUsage
from server.agent.schemas import AgentContext, AgentLimits, AgentNotice, AgentRequest
from server.agent.registry import AgentToolRegistry
from server.agent.tools.dependencies import CoachAgentToolDependencies
from server.agent.tools.factory import build_coach_agent_tool_registry
from server.agent.tools.knowledge_tools import build_configured_knowledge_tool
from server.agent.today_recommendation import render_today_answer
from server.services.coach_presentation import build_presentation
from server.services.coaching_decision import build_coaching_decision
from server.domain.training_science_policy import serious_symptom_report
from server.schemas.coaching_decision import CoachingDecision
from server.domain.decision_context import task_from_decision, verified_decision
from server.agent.training_context_builder import AgentTrainingContextBuilder
from server.services.runner_memory import context_memory
from server.services.runner_ability_assessment import assess_runner_ability
from server.services.personal_response_presentation import is_shadow_request, shadow_response
from server.agent.trace import AgentTrace
from server.schemas.coach_agent import (
    CoachKnowledgeReferenceRead,
    CoachQueryRequest,
    StoredCoachQueryRequest,
    CoachQueryResponse,
    CoachToolCallRead,
    CoachTrainingFactContextRead,
)
from server.services.coach_agent_usage_service import (
    CoachAgentRateLimiter,
    CoachAgentUsageRecorder,
)
from server.services.weekly_review_stats_service import APP_TIMEZONE
from server.services.weekly_review_skill_runtime import build_weekly_review_skill_runner
from server.observability.tracing import NOOP_TRACER, SafeTracer, active_trace_handle

_PUBLIC_INTENTS = {
    AgentIntent.CASUAL_CONVERSATION,
    AgentIntent.COACH_CAPABILITY_QUERY,
    AgentIntent.TODAY_RECOMMENDATION,
    AgentIntent.EXPLAIN_RUNNER_STATE,
    AgentIntent.GENERAL_TRAINING_QUESTION,
    AgentIntent.PERSONAL_TRAINING_ANALYSIS,
    AgentIntent.PLAN_ADJUSTMENT_ANALYSIS,
    AgentIntent.PERSONAL_TRAINING_FACT_QUERY,
    AgentIntent.PERSONAL_TRAINING_STATUS,
    AgentIntent.WEEKLY_REVIEW,
}

_DIRECT_PUBLIC_INTENTS = _PUBLIC_INTENTS - {AgentIntent.WEEKLY_REVIEW}

logger = logging.getLogger(__name__)


def _training_fact_context(context: AgentContext | None) -> CoachTrainingFactContextRead | None:
    if context is None or not isinstance(context.recent_training, dict):
        return None
    data = context.recent_training
    try:
        issues = [
            AgentNotice(code=str(item["code"]), message=str(item["message"]))
            for item in data.get("fact_issues", [])
            if isinstance(item, dict) and item.get("code") and item.get("message")
        ]
        quality = data.get("data_quality") if isinstance(data.get("data_quality"), dict) else {}
        sources = sorted({
            str(item.get("source"))
            for item in data.get("items", [])
            if isinstance(item, dict) and item.get("source")
        })
        return CoachTrainingFactContextRead(
            range_start=data["range_start"],
            range_end=data["range_end"],
            range_label=str(data.get("range_label") or "训练统计区间"),
            as_of=data.get("as_of") or data["range_end"],
            sources=sources,
            gaps=[str(value) for value in quality.get("missing_fields", [])],
            issues=issues,
        )
    except (KeyError, TypeError, ValueError):
        return None


def _deduplicate_notices(
    warnings: list[AgentNotice], limitations: list[AgentNotice]
) -> tuple[list[AgentNotice], list[AgentNotice]]:
    unique_warnings = list({item.code: item for item in warnings}.values())
    warning_codes = {item.code for item in unique_warnings}
    unique_limitations = list(
        {
            item.code: item
            for item in limitations
            if item.code not in warning_codes
        }.values()
    )
    return unique_warnings[:20], unique_limitations[:20]


@lru_cache(maxsize=16)
def _shared_rate_limiter(daily_limit: int, cooldown_seconds: int) -> CoachAgentRateLimiter:
    return CoachAgentRateLimiter(
        daily_limit=daily_limit,
        cooldown_seconds=cooldown_seconds,
    )


class _UnavailableGateway(AgentLLMGateway):
    def __init__(self, code: AgentErrorCode) -> None:
        self.code = code
        self.last_usage = AgentProviderUsage(status="NOT_CALLED", safe_error_code=code.value)

    def generate(self, **_kwargs):
        raise AgentProviderError(self.code)


class CoachAgentQueryService:
    """Request-scoped composition boundary for public Coach queries."""

    def __init__(
        self,
        db: Session,
        *,
        settings: Settings | None = None,
        gateway: AgentLLMGateway | None = None,
        rate_limiter: CoachAgentRateLimiter | None = None,
        usage_recorder: CoachAgentUsageRecorder | None = None,
        clock=None,
        tracer: SafeTracer | None = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.gateway_override = gateway
        self.rate_limiter = rate_limiter or _shared_rate_limiter(
            self.settings.coach_agent_daily_limit,
            self.settings.coach_agent_cooldown_seconds,
        )
        self.usage_recorder = usage_recorder or CoachAgentUsageRecorder()
        self.clock = clock or (lambda: datetime.now(APP_TIMEZONE))
        self.tracer = tracer or NOOP_TRACER

    @staticmethod
    def _infer_intent(
        message: str, conversation_context=None, conversation_summary: str | None = None
    ) -> AgentIntent:
        return CoachTaskClassifier.classify(message, conversation_context, conversation_summary)

    def _limits(self) -> AgentLimits:
        return AgentLimits(
            max_model_calls=self.settings.agent_max_model_calls,
            max_execution_seconds=min(self.settings.agent_max_execution_seconds, self.settings.coach_conversation_turn_timeout_seconds - 2),
            max_run_input_tokens=self.settings.agent_max_run_input_tokens,
            max_run_output_tokens=self.settings.agent_max_run_output_tokens,
            max_tool_rounds=self.settings.agent_max_tool_rounds,
            max_tool_calls=self.settings.agent_max_tool_calls,
            max_same_tool_calls=self.settings.agent_max_same_tool_calls,
            max_message_length=self.settings.agent_max_message_length,
            max_context_items=self.settings.agent_max_context_items,
            max_context_chars=self.settings.agent_max_context_chars,
            max_recent_training_items=self.settings.agent_max_recent_training_items,
            max_history_items=self.settings.agent_max_history_items,
            max_evidence_items=self.settings.agent_max_evidence_items,
            max_rule_items=self.settings.agent_max_rule_items,
            max_answer_length=self.settings.agent_max_answer_length,
            max_reflect_rounds=self.settings.evidence_max_reflect_rounds,
        )

    def _gateway(self) -> tuple[AgentLLMGateway, str]:
        if self.gateway_override is not None:
            return self.gateway_override, "SUCCEEDED"
        if not self.settings.coach_agent_enabled:
            return _UnavailableGateway(AgentErrorCode.AGENT_PROVIDER_DISABLED), "DISABLED"
        if not self.settings.coach_agent_api_key:
            return _UnavailableGateway(AgentErrorCode.AGENT_PROVIDER_UNCONFIGURED), "UNCONFIGURED"
        return OpenAICompatibleAgentGateway(self.settings), "SUCCEEDED"

    def _rejected(
        self,
        request: AgentRequest,
        intent: AgentIntent,
    ) -> CoachQueryResponse:
        trace = AgentTrace(request_id=request.request_id)
        return CoachQueryResponse(
            request_id=request.request_id,
            trace_id=trace.trace_id,
            status="REJECTED",
            intent=intent,
            answer=None,
            summary=None,
            risk_level=AgentRiskLevel.UNKNOWN,
            warnings=[],
            limitations=[
                AgentNotice(
                    code=AgentErrorCode.AGENT_UNSUPPORTED_INTENT.value,
                    message="当前版本尚未开放该教练能力。",
                )
            ],
            provider_status="NOT_CALLED",
            generated_at=self.clock(),
        )

    def query(
        self,
        *,
        user_id: int,
        payload: CoachQueryRequest,
        progress_callback: Callable[[str, list[Any] | None], None] | None = None,
    ) -> CoachQueryResponse:
        # Only the declared intent reaches the trace boundary.  The message,
        # authenticated user, context and response remain in business memory.
        intent = payload.intent or self._infer_intent(
            payload.message, payload.conversation_context, payload.conversation_summary
        )
        decision = payload.decision_context if isinstance(payload, StoredCoachQueryRequest) and not is_shadow_request(payload.message) else None
        # An ambiguous continuation is not a personal-data search.
        if decision and (decision.status in {"NEEDS_CLARIFICATION","CANCELLED"}):
            from uuid import uuid4
            answer = decision.unresolved_questions[0] if decision.unresolved_questions else "已取消这项讨论建议。正式计划与目标未改变。"
            return CoachQueryResponse(request_id=uuid4(),trace_id=uuid4(),status="SUCCEEDED",
                intent=intent,answer=answer,risk_level=AgentRiskLevel.UNKNOWN,provider_status="NOT_CALLED",
                generated_at=self.clock(),decision_context=decision)
        task = task_from_decision(decision,self.clock()) if decision and decision.revision > 1 else None
        if task:
            intent = (AgentIntent.PERSONAL_TRAINING_ANALYSIS if task.kind=="ACTIVITY_ANALYSIS" else
                AgentIntent.PERSONAL_TRAINING_FACT_QUERY if task.kind=="PLAN_FACT" else AgentIntent.PLAN_ADJUSTMENT_ANALYSIS)
        elif decision and decision.task_type=="DAY_PLAN" and decision.user_intent=="recommend" and decision.range_start==self.clock().date():
            intent=AgentIntent.TODAY_RECOMMENDATION
        elif decision and decision.task_type=="RACE" and decision.revision>1:
            intent = AgentIntent.PLAN_ADJUSTMENT_ANALYSIS
        existing_handle = active_trace_handle()
        handle = existing_handle or self.tracer.start_trace()
        with self.tracer.span(
            handle,
            component="coach_api",
            operation="query",
            metadata={"intent": intent.value},
            root=existing_handle is None,
        ) as span:
            if is_non_owner_training_subject(payload.message):
                from uuid import uuid4
                return CoachQueryResponse(
                    request_id=uuid4(), trace_id=uuid4(), status="SUCCEEDED",
                    intent=AgentIntent.CASUAL_CONVERSATION, risk_level=AgentRiskLevel.UNKNOWN,
                    answer="这是其他跑者或假设案例，我不会套用你的训练数据。请先提供可分享、不含身份信息的训练背景。",
                    provider_status="NOT_CALLED", generated_at=self.clock(),
                )
            response = self._query(
                user_id=user_id,
                payload=payload,
                intent=intent,
                progress_callback=progress_callback,
            )
            if response.status != "SUCCEEDED":
                error_code = response.limitations[0].code if response.limitations else "COACH_RESPONSE_DEGRADED"
                span.set_status(
                    "REJECTED" if response.status == "REJECTED" else "FAILED",
                    error_code=error_code,
                )
            return response

    def reject_direct_public_intent(
        self, *, user_id: int, payload: CoachQueryRequest
    ) -> CoachQueryResponse | None:
        """Keep the legacy HTTP endpoint closed to workflow-only intents.

        Weekly review remains an internal Coach capability used by its existing
        workflow. The standalone one-shot endpoint must not bypass that workflow.
        """
        intent = payload.intent or self._infer_intent(
            payload.message, payload.conversation_context, payload.conversation_summary
        )
        if intent in _DIRECT_PUBLIC_INTENTS:
            return None
        request = AgentRequest.for_authenticated_user(
            user_id=user_id,
            message=payload.message,
            intent=intent,
            conversation_context=payload.conversation_context,
            conversation_summary=payload.conversation_summary,
        )
        return self._rejected(request, intent)

    def _query(
        self,
        *,
        user_id: int,
        payload: CoachQueryRequest,
        intent: AgentIntent,
        progress_callback: Callable[[str, list[Any] | None], None] | None = None,
    ) -> CoachQueryResponse:
        request = AgentRequest.for_authenticated_user(
            user_id=user_id,
            message=payload.message,
            intent=intent,
            conversation_context=payload.conversation_context,
            conversation_summary=payload.conversation_summary,
            stored_history=isinstance(payload, StoredCoachQueryRequest),
            historical_recall=getattr(payload, "historical_recall", None),
            decision_context=payload.decision_context if isinstance(payload,StoredCoachQueryRequest) else None,
        )
        if intent not in _PUBLIC_INTENTS:
            return self._rejected(request, intent)

        self.rate_limiter.check_and_consume(user_id)
        if not is_non_owner_training_subject(payload.message) and serious_symptom_report(payload.message) and (
                intent in {AgentIntent.TODAY_RECOMMENDATION,AgentIntent.PERSONAL_TRAINING_ANALYSIS,
                           AgentIntent.PLAN_ADJUSTMENT_ANALYSIS,AgentIntent.PERSONAL_TRAINING_STATUS}
                or any(marker in payload.message.lower() for marker in ("我","今天","跑步时","训练时","i have","my "))):
            answer="先暂停跑步和强度训练，尽快寻求医疗评估。如果症状严重、持续或再次出现，请联系当地急救服务。"
            warning=AgentNotice(code="USER_REPORTED_SERIOUS_SYMPTOM",message="用户报告需专业评估的症状，常规训练处方暂缓。")
            return CoachQueryResponse(request_id=request.request_id,trace_id=AgentTrace(request_id=request.request_id).trace_id,
                status="SUCCEEDED",intent=intent,answer=answer,risk_level=AgentRiskLevel.HIGH,
                warnings=[warning],limitations=[AgentNotice(code="MEDICAL_ASSESSMENT_REQUIRED",message="当前不能确认适合训练。")],
                coaching_decision=CoachingDecision(decision_type="TODAY_TRAINING" if intent==AgentIntent.TODAY_RECOMMENDATION else "PLAN_DISCUSSION",
                    assessment={"risk_level":"HIGH","basis":"USER_REPORTED_SYMPTOM"},recommendations=[answer],
                    warnings=[warning.message],uncertainties=["症状原因与训练适宜性未知。"],reevaluation_condition="完成专业评估后再讨论训练。"),
                presentation=build_presentation(None,payload.message,answer,[warning],[]),provider_status="NOT_CALLED",generated_at=self.clock())
        if is_shadow_request(payload.message):
            return shadow_response(self.db, self.settings, request, self.clock())
        limits = self._limits()
        if isinstance(payload, StoredCoachQueryRequest):
            # Public direct queries retain their compatibility envelope. Only
            # server-loaded, owner-checked history gets a larger local budget.
            limits = limits.model_copy(update={
                "max_context_chars": max(limits.max_context_chars, min(384000, 50000 + sum(
                    len(message.content) + 100 for message in payload.conversation_context
                ))),
            })
        dependencies = CoachAgentToolDependencies.from_session(self.db)
        gateway, initial_provider_status = self._gateway()
        if intent in {AgentIntent.CASUAL_CONVERSATION, AgentIntent.COACH_CAPABILITY_QUERY} or glossary_answer(intent, payload.message):
            registry = AgentToolRegistry()
        else:
            registry = build_coach_agent_tool_registry(
                dependencies,
                limits=limits,
                knowledge_tool=build_configured_knowledge_tool(self.settings),
                weekly_review_runner=build_weekly_review_skill_runner(
                    db=self.db, gateway=gateway, settings=self.settings, tracer=self.tracer
                ),
            )
        def report_progress(stage: str, results: list[Any] | None = None) -> None:
            if progress_callback is None:
                return
            try:
                progress_callback(stage, results)
            except Exception:
                # Progress persistence may use a separate transaction. It must
                # never become a dependency of a Coach response.
                return

        def read_memory(user, day, kinds):
            # A fresh transaction avoids reusing the original request's MySQL
            # repeatable-read snapshot when rechecking after model generation.
            from sqlalchemy.orm import Session
            with Session(bind=self.db.get_bind()) as memory_db:
                return context_memory(memory_db, user, day, kinds)

        parallel_reader = None
        if self.settings.agent_parallel_tool_workers > 1:
            from sqlalchemy.engine import Engine
            bind = self.db.get_bind()
            # A Connection-bound transaction cannot safely be shared or cloned.
            # SQLite test fixtures also intentionally keep their serial path.
            if isinstance(bind, Engine) and bind.dialect.name == "mysql":
                def parallel_reader(name, arguments, context):
                    with Session(bind=bind) as tool_db:
                        worker_registry = build_coach_agent_tool_registry(
                            CoachAgentToolDependencies.from_session(tool_db), limits=limits)
                        return worker_registry.invoke(name, arguments, context)

        context_builder = AgentTrainingContextBuilder(
            registry=registry,
            limits=limits,
            clock=self.clock,
            progress_callback=report_progress,
            pace_reference_reader=getattr(dependencies, "configured_pace_reference", None),
            ability_reader=lambda owner, day: assess_runner_ability(self.db, owner, day,
                configured=dependencies.configured_pace_reference(owner)),
            parallel_preload_reader=parallel_reader,
            parallel_workers=self.settings.agent_parallel_tool_workers,
            runner_memory_reader=(
                read_memory
            ) if self.settings.runner_memory_enabled else None,
        )
        agent = GaitLogicCoachAgent(
            gateway=gateway,
            registry=registry,
            context_builder=context_builder,
            limits=limits,
            tracer=self.tracer,
            progress_callback=lambda stage: report_progress(stage),
        )
        started = perf_counter()
        try:
            agent_response = agent.run(request)
        finally:
            if self.gateway_override is None and isinstance(
                gateway, OpenAICompatibleAgentGateway
            ):
                try:
                    gateway.close()
                except Exception:
                    logger.warning("coach_provider_client_close_failed")
        context = agent.last_context
        usage = (gateway.aggregate_usage() if isinstance(gateway, OpenAICompatibleAgentGateway)
                 else getattr(gateway, "last_usage", AgentProviderUsage()))
        response_metadata = getattr(gateway, "last_response_metadata", {})
        effective_model = response_metadata.get("model")
        if not isinstance(effective_model, str) or not effective_model:
            effective_model = self.settings.coach_agent_model
        provider_status = initial_provider_status
        if context is not None and context.analysis_task in {
            "TERM_EXPLANATION", "FACT_QUERY", "PLAN_FACT", "CLARIFY_ACTIVITY", "CLARIFY_PERIOD", "CLARIFY_PLAN",
        }:
            provider_status = "NOT_CALLED"
        elif (usage.status == "NOT_CALLED"
              and usage.safe_error_code in {AgentErrorCode.AGENT_CONTEXT_BUDGET_EXCEEDED.value,
                                            AgentErrorCode.AGENT_CALL_LIMIT_EXCEEDED.value}):
            provider_status = "NOT_CALLED"
        elif initial_provider_status == "SUCCEEDED":
            # Provider delivery and Agent validation are independent.  A HTTP
            # 200 structured response that fails the validator must remain a
            # provider success in operational usage, while the Agent response
            # still reports VALIDATION_FAILED/DEGRADED to the caller.
            provider_status = (
                usage.status
                if usage.status in {"SUCCEEDED", "FAILED"}
                else "SUCCEEDED"
                if agent_response.status == AgentRunStatus.SUCCEEDED
                else "FAILED"
            )
        try:
            self.usage_recorder.record(
                provider=self.settings.coach_agent_provider,
                model=effective_model,
                usage=usage,
                status=provider_status,
            )
        except Exception:
            logger.warning("coach_agent_usage_record_failed status=%s", provider_status)

        tool_results = context.tool_results if context is not None else []
        model_profile = response_metadata.get("model_profile")
        thinking_enabled = response_metadata.get("thinking_enabled")
        logger.info(
            "coach_agent_task_result intent=%s path=%s task=%s analysis_count=%s memory_count=%s profile=%s thinking_enabled=%s tool_calls=%s valid_facts=%s validator_status=%s duration_ms=%.2f provider_attempts=%s",
            intent.value,
            execution_path(intent, context.analysis_task if context else None, payload.message).value,
            (context.analysis_task or "legacy") if context is not None else "unavailable",
            len(context.training_analysis) if context is not None else 0,
            len(context.runner_memory) if context is not None else 0,
            model_profile if isinstance(model_profile, str) else "unknown",
            thinking_enabled if isinstance(thinking_enabled, bool) else False,
            len(tool_results),
            sum(
                item.status == AgentToolStatus.SUCCEEDED
                and isinstance(item.data, dict)
                and item.data.get("data_status") not in {"NOT_FOUND", "UNKNOWN"}
                for item in tool_results
            ),
            "VALID" if agent_response.status != AgentRunStatus.VALIDATION_FAILED else "INVALID",
            (perf_counter() - started) * 1000,
            getattr(gateway, "provider_attempt_count", None),
        )

        tool_calls = [
            CoachToolCallRead(
                tool_name=item.tool_name,
                status=item.status,
                safe_error_code=item.safe_error_code,
            )
            for item in agent_response.tool_calls
        ]
        knowledge_references = [
            CoachKnowledgeReferenceRead.model_validate(item.model_dump(mode="python"))
            for item in agent_response.knowledge_references
        ]
        context_has_tool_failure = context is not None and any(
            item.status != AgentToolStatus.SUCCEEDED for item in context.tool_results
        )
        if agent_response.status == AgentRunStatus.SUCCEEDED and (
            not context_has_tool_failure or (context is not None and context.analysis_task is not None)
        ):
            warnings, limitations = _deduplicate_notices(
                agent_response.warnings, [
                    *agent_response.limitations,
                    *([AgentNotice(code="FOCUSED_FACTS_PARTIAL", message="部分数据未能读取；回答仅依据这次成功取得的记录。")]
                      if context_has_tool_failure else []),
                ][:20]
            )
            answer = agent_response.answer
            if context and agent_response.intent == AgentIntent.TODAY_RECOMMENDATION and answer:
                answer = render_today_answer(context, payload.message, answer)
            return CoachQueryResponse(
                request_id=agent_response.request_id,
                trace_id=agent_response.trace_id,
                status="SUCCEEDED",
                intent=agent_response.intent,
                answer=answer,
                presentation=build_presentation(context, payload.message, answer, warnings, knowledge_references),
                decision_context=verified_decision(request.decision_context,context,"SUCCEEDED"),
                coaching_decision=build_coaching_decision(context,answer=answer,summary=agent_response.summary,
                    risk=agent_response.risk_level,warnings=warnings,limitations=limitations,
                    references=knowledge_references,today=agent_response.today_recommendation),
                summary=agent_response.summary,
                risk_level=agent_response.risk_level,
                today_recommendation=agent_response.today_recommendation,
                tool_calls=tool_calls,
                warnings=warnings,
                limitations=limitations,
                knowledge_references=knowledge_references,
                training_fact_context=_training_fact_context(context),
                provider_status=provider_status,
                generated_at=self.clock(),
            )

        if context is None:
            return CoachQueryResponse(
                request_id=agent_response.request_id,
                trace_id=agent_response.trace_id,
                status="UNAVAILABLE",
                intent=intent,
                risk_level=AgentRiskLevel.UNKNOWN,
                tool_calls=tool_calls,
                limitations=[
                    AgentNotice(
                        code=AgentErrorCode.AGENT_INTERNAL_ERROR.value,
                        message="教练上下文未能安全构建。",
                    )
                ],
                provider_status=provider_status,
                generated_at=self.clock(),
            )

        handle = active_trace_handle()
        if handle is None:
            fallback = DeterministicCoachFallback().build(
                intent=intent,
                message=payload.message,
                context=context,
                trace=agent.last_trace,
            )
        else:
            with self.tracer.span(
                handle,
                component="fallback",
                operation="deterministic_coach_response",
                metadata={"fallback_reason": "AGENT_RESPONSE_UNAVAILABLE"},
            ) as span:
                span.mark_fallback("AGENT_RESPONSE_UNAVAILABLE")
                fallback = DeterministicCoachFallback().build(
                    intent=intent,
                    message=payload.message,
                    context=context,
                    trace=agent.last_trace,
                )
        failure_notices = [
            notice
            for notice in agent_response.limitations
            if notice.code != "MODEL_EXPLANATION_UNAVAILABLE"
        ]
        limitations = list(
            {
                notice.code: notice
                for notice in [*fallback.limitations, *failure_notices]
            }.values()
        )
        warnings, limitations = _deduplicate_notices(fallback.warnings, limitations)
        fallback_answer=(render_today_answer(context,payload.message,fallback.answer,degraded=True)
            if context and intent == AgentIntent.TODAY_RECOMMENDATION and fallback.answer else fallback.answer)
        return CoachQueryResponse(
            request_id=agent_response.request_id,
            trace_id=agent_response.trace_id,
            status="DEGRADED",
            intent=intent,
            answer=fallback_answer,
            coaching_decision=build_coaching_decision(context,answer=fallback_answer,summary=fallback.summary,
                risk=fallback.risk_level,warnings=warnings,limitations=limitations,references=[],
                today=fallback.today_recommendation),
            summary=fallback.summary,
            decision_context=request.decision_context,
            risk_level=fallback.risk_level,
            today_recommendation=fallback.today_recommendation,
            tool_calls=tool_calls,
            warnings=warnings,
            limitations=limitations,
            training_fact_context=_training_fact_context(context),
            provider_status=provider_status,
            generated_at=self.clock(),
        )
