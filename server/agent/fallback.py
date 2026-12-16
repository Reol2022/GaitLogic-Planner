from __future__ import annotations

from dataclasses import dataclass

from server.agent.enums import (
    AgentIntent,
    AgentRiskLevel,
    AgentToolStatus,
    AgentTraceEventType,
    AgentTraceStatus,
)
from server.agent.knowledge_references import KNOWLEDGE_TOOL_NAME
from server.agent.professional_training_analysis import render_available_workouts, render_period_review, render_plan_fact
from server.agent.schemas import AgentContext, AgentNotice, AgentTodayRecommendation
from server.agent.today_recommendation import build_authoritative_today_facts
from server.agent.trace import AgentTrace


@dataclass(frozen=True)
class DeterministicFallbackResult:
    answer: str
    summary: str
    risk_level: AgentRiskLevel
    today_recommendation: AgentTodayRecommendation | None
    warnings: list[AgentNotice]
    limitations: list[AgentNotice]


class DeterministicCoachFallback:
    """Finite templates that only restate already-computed product facts."""

    @staticmethod
    def _is_chinese(message: str) -> bool:
        return any("\u4e00" <= character <= "\u9fff" for character in message)

    def build(
        self,
        *,
        intent: AgentIntent,
        message: str,
        context: AgentContext,
        trace: AgentTrace | None = None,
    ) -> DeterministicFallbackResult:
        if trace is not None:
            trace.add_event(AgentTraceEventType.FALLBACK_STARTED, AgentTraceStatus.STARTED)
        chinese = self._is_chinese(message)
        limitation = AgentNotice(
            code="MODEL_EXPLANATION_UNAVAILABLE",
            message=(
                "模型解释服务暂不可用；以下内容只复述系统规则和已有数据。"
                if chinese
                else "Model explanation is unavailable; this response only restates system rules and available data."
            ),
        )
        recommendation = None
        warnings: list[AgentNotice] = []
        authoritative_limitations: list[AgentNotice] = []
        risk = AgentRiskLevel.UNKNOWN

        if intent == AgentIntent.TODAY_RECOMMENDATION:
            facts = build_authoritative_today_facts(
                context,
                user_message=message,
            )
            recommendation = facts.recommendation
            if recommendation.decision == "PROCEED":
                # A rules-only fallback can report the check, but cannot clear a session.
                recommendation = recommendation.model_copy(update={
                    "headline": ("规则检查未触发调整提醒。模型未能评估你补充的情况，无法确认今天是否适合完成全部计划。"
                                 if chinese else "No rule triggered an adjustment. Your current readiness remains unconfirmed.")
                })
            risk = facts.risk_level
            warnings = facts.warnings
            authoritative_limitations = facts.limitations
            if chinese:
                day = context.current_time.date().isoformat()
                answer = (context.today_review or {}).get("reported_plan_conflict") or render_plan_fact(context, target_day=day)
                if (recommendation.decision not in {"PROCEED", "PROCEED_WITH_CAUTION"}
                        or (recommendation.planned_workout_status == "PLANNED"
                            and (context.today_workout or {}).get("date") == day)):
                    answer += f"\n\n今日建议：{recommendation.headline}"
            else:
                answer = f"Today's recommendation: {recommendation.headline} Deterministic rule result: {recommendation.decision}."
            summary = recommendation.headline
        elif intent == AgentIntent.EXPLAIN_RUNNER_STATE:
            state = context.runner_state or {}
            overall = str(state.get("overall_state") or "UNKNOWN")
            answer = (
                f"当前系统状态为 {overall}。模型解释暂不可用，请以状态 Evidence 和数据质量为准。"
                if chinese
                else f"The current system state is {overall}. Model explanation is unavailable; rely on the recorded evidence and data quality."
            )
            summary = f"Runner State: {overall}"
        elif intent == AgentIntent.CASUAL_CONVERSATION:
            answer = (
                "你好，我在这里。你可以问我训练知识、近期训练执行或恢复情况；涉及个人分析时，我只会使用当前已验证的训练事实。"
                if chinese
                else "Hello, I am here. You can ask about training knowledge, recent execution, or recovery; personal analysis uses only verified training facts."
            )
            summary = "Coach is available"
        elif intent in {AgentIntent.PERSONAL_TRAINING_ANALYSIS, AgentIntent.PLAN_ADJUSTMENT_ANALYSIS}:
            has_facts = any(
                result.status == AgentToolStatus.SUCCEEDED
                and isinstance(result.data, dict)
                and result.data.get("data_status") not in {"NOT_FOUND", "UNKNOWN"}
                for result in context.tool_results
            )
            answer = (
                "模型解释暂不可用。本次已读取到部分训练事实，但不会据此自动修改正式课表；请以训练状态、近期执行和数据完整性为准。"
                if chinese and has_facts
                else "模型解释暂不可用。本次个人训练数据不完整，暂不生成个性化结论或修改正式课表。"
                if chinese
                else "Model explanation is unavailable. Personal training facts are incomplete, so no personalised conclusion or formal plan change is generated."
            )
            summary = "Personal analysis unavailable"
            if chinese and context.analysis_task == "PERIOD_ANALYSIS":
                answer = render_period_review(context)
                details = render_available_workouts(context, chinese=True)
                if details:
                    answer += "\n\n" + details
                summary = "Available training period facts"
            elif context.analysis_task:
                reported = render_available_workouts(context, chinese=chinese)
                if reported:
                    answer = reported
                    summary = "Available recorded workout facts"
        else:
            answer = (
                "模型解释暂不可用。当前只能提供已注册的公开训练规则摘要，不能生成新的训练结论。"
                if chinese
                else "Model explanation is unavailable. Only registered public rule summaries are available; no new training conclusion was generated."
            )
            summary = "Model explanation unavailable"

        if trace is not None:
            trace.add_event(AgentTraceEventType.FALLBACK_COMPLETED, AgentTraceStatus.SUCCEEDED)
        knowledge_failed = any(
            result.tool_name == KNOWLEDGE_TOOL_NAME
            and result.status != AgentToolStatus.SUCCEEDED
            for result in context.tool_results
        )
        fallback_limitations = [*authoritative_limitations[:19], limitation]
        if knowledge_failed:
            fallback_limitations = [
                *fallback_limitations[:19],
                AgentNotice(
                    code="KNOWLEDGE_RETRIEVAL_UNAVAILABLE",
                    message=(
                        "训练知识检索暂不可用；当前回答未使用知识库引用。"
                        if chinese
                        else "Training knowledge retrieval is unavailable; no knowledge reference was used."
                    ),
                ),
            ]
        return DeterministicFallbackResult(
            answer=answer,
            summary=summary,
            risk_level=risk,
            today_recommendation=recommendation,
            warnings=warnings,
            limitations=fallback_limitations,
        )
