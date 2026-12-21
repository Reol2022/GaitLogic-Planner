"""Deterministic Coach fact and knowledge retrieval policy.

The policy is deliberately evaluated before the model runs.  It selects only
bounded read-only facts and keeps knowledge retrieval separate from personal
data access, so a routing miss can never use RAG as a substitute for runner
facts.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import re
from typing import Literal

from server.agent.coach_analysis_task import AnalysisTask
from server.agent.coaching_task_policy import imminent_race_schedule
from server.agent.enums import AgentIntent
from server.agent.training_date_range import parse_race_context, parse_training_date_range


ToolPreload = tuple[str, dict[str, int | str]]
KnowledgeRetrievalMode = Literal["never", "required"]


@dataclass(frozen=True)
class RequiredFactsPolicy:
    """Bounded, request-local context requirements for one Coach intent."""

    intent: AgentIntent
    required_fact_set: tuple[str, ...]
    tool_preloads: tuple[ToolPreload, ...]
    knowledge_retrieval: KnowledgeRetrievalMode
    optional_fact_set: tuple[str, ...] = ()

    @property
    def requires_knowledge_retrieval(self) -> bool:
        return self.knowledge_retrieval == "required"


_POLICIES: dict[AgentIntent, RequiredFactsPolicy] = {
    AgentIntent.CASUAL_CONVERSATION: RequiredFactsPolicy(
        intent=AgentIntent.CASUAL_CONVERSATION,
        required_fact_set=(),
        tool_preloads=(),
        knowledge_retrieval="never",
    ),
    AgentIntent.COACH_CAPABILITY_QUERY: RequiredFactsPolicy(
        intent=AgentIntent.COACH_CAPABILITY_QUERY,
        required_fact_set=(),
        tool_preloads=(),
        knowledge_retrieval="never",
    ),
    AgentIntent.TODAY_RECOMMENDATION: RequiredFactsPolicy(
        intent=AgentIntent.TODAY_RECOMMENDATION,
        required_fact_set=("runner_state", "today_workout", "recent_training", "data_quality", "today_evaluation"),
        tool_preloads=(
            ("get_runner_state", {}),
            ("get_today_workout", {}),
            ("get_recent_training", {"days": 7, "limit": 20}),
            ("get_training_data_quality", {"window_days": 14}),
            ("evaluate_today_workout", {}),
        ),
        knowledge_retrieval="required",
    ),
    AgentIntent.WEEKLY_REVIEW: RequiredFactsPolicy(
        intent=AgentIntent.WEEKLY_REVIEW,
        required_fact_set=("runner_state", "runner_state_history", "recent_training", "current_cycle", "data_quality"),
        tool_preloads=(
            ("get_runner_state", {}),
            ("get_runner_state_history", {"limit": 7}),
            ("get_recent_training", {"days": 7, "limit": 20}),
            ("get_current_training_cycle", {}),
            ("get_training_data_quality", {"window_days": 14}),
        ),
        knowledge_retrieval="never",
    ),
    AgentIntent.EXPLAIN_RUNNER_STATE: RequiredFactsPolicy(
        intent=AgentIntent.EXPLAIN_RUNNER_STATE,
        required_fact_set=("runner_state", "runner_state_history", "data_quality"),
        tool_preloads=(
            ("get_runner_state", {}),
            ("get_runner_state_history", {"limit": 7}),
            ("get_training_data_quality", {"window_days": 14}),
        ),
        knowledge_retrieval="required",
    ),
    AgentIntent.GENERAL_TRAINING_QUESTION: RequiredFactsPolicy(
        intent=AgentIntent.GENERAL_TRAINING_QUESTION,
        required_fact_set=("general_training_rules",),
        tool_preloads=(("get_training_rules", {"scope": "GENERAL"}),),
        knowledge_retrieval="required",
    ),
    AgentIntent.PERSONAL_TRAINING_ANALYSIS: RequiredFactsPolicy(
        intent=AgentIntent.PERSONAL_TRAINING_ANALYSIS,
        required_fact_set=("runner_state", "runner_state_history", "recent_training", "current_cycle", "today_workout", "data_quality"),
        tool_preloads=(
            ("get_runner_state", {}),
            ("get_runner_state_history", {"limit": 7}),
            ("get_recent_training", {"days": 28, "limit": 20}),
            ("get_current_training_cycle", {}),
            ("get_today_workout", {}),
            ("get_training_data_quality", {"window_days": 28}),
        ),
        knowledge_retrieval="never",
    ),
    AgentIntent.PLAN_ADJUSTMENT_ANALYSIS: RequiredFactsPolicy(
        intent=AgentIntent.PLAN_ADJUSTMENT_ANALYSIS,
        required_fact_set=("runner_state", "runner_state_history", "recent_training", "current_cycle", "today_workout", "data_quality"),
        tool_preloads=(
            ("get_runner_state", {}),
            ("get_runner_state_history", {"limit": 7}),
            ("get_recent_training", {"days": 28, "limit": 20}),
            ("get_current_training_cycle", {}),
            ("get_today_workout", {}),
            ("get_training_data_quality", {"window_days": 28}),
        ),
        knowledge_retrieval="never",
    ),
    AgentIntent.PERSONAL_TRAINING_STATUS: RequiredFactsPolicy(
        intent=AgentIntent.PERSONAL_TRAINING_STATUS,
        required_fact_set=("runner_state", "recent_training", "data_quality"),
        tool_preloads=(
            ("get_runner_state", {}),
            ("get_recent_training", {"days": 14, "limit": 14}),
            ("get_training_data_quality", {"window_days": 14}),
        ),
        knowledge_retrieval="never",
    ),
    AgentIntent.UNKNOWN: RequiredFactsPolicy(
        intent=AgentIntent.UNKNOWN,
        required_fact_set=(),
        tool_preloads=(),
        knowledge_retrieval="never",
    ),
}


def resolve_required_facts_policy(
    *, intent: AgentIntent, message: str, current_time: datetime, task: AnalysisTask | None = None
) -> RequiredFactsPolicy:
    """Return the bounded policy for this request without executing any tool."""
    if intent == AgentIntent.TODAY_RECOMMENDATION:
        policy = _POLICIES[intent]
        window = parse_training_date_range(message, current_time)
        if window.kind == "CURRENT_CALENDAR_WEEK":
            preloads = tuple(
                (name, {"start_date": window.start_date.isoformat(), "end_date": window.end_date.isoformat(),
                        "range_kind": window.kind, "range_label": window.label, "limit": 20})
                if name == "get_recent_training" else (name, args)
                for name, args in policy.tool_preloads
            )
            return RequiredFactsPolicy(intent, policy.required_fact_set, preloads, policy.knowledge_retrieval,
                                       policy.optional_fact_set)
        return policy
    if task is not None:
        window = task.window
        recent = ("get_recent_training", {
            "start_date": window.start_date.isoformat(), "end_date": window.end_date.isoformat(),
            "range_kind": window.kind, "range_label": window.label, "limit": 6 if window.days == 1 else 20,
        })
        if task.kind == "FACT_QUERY" and intent == AgentIntent.PERSONAL_TRAINING_FACT_QUERY:
            return RequiredFactsPolicy(intent, ("recent_training",), (recent,), "never")
        if task.kind == "PLAN_FACT" and intent == AgentIntent.PERSONAL_TRAINING_FACT_QUERY:
            return RequiredFactsPolicy(intent, ("today_workout",), (
                ("get_today_workout", {"target_date": window.start_date.isoformat()}),), "never")
        if task.kind in {"CLARIFY_PERIOD", "CLARIFY_PLAN"} and intent == AgentIntent.PERSONAL_TRAINING_FACT_QUERY:
            return RequiredFactsPolicy(intent, (), (), "never")
        if intent == AgentIntent.PERSONAL_TRAINING_ANALYSIS and task.kind == "CLARIFY_ACTIVITY":
            return RequiredFactsPolicy(intent, (), (), "never")
        if intent == AgentIntent.PERSONAL_TRAINING_ANALYSIS and task.kind in {"TODAY_WORKOUT_ANALYSIS", "ACTIVITY_ANALYSIS", "RACE_REVIEW"}:
            preloads = () if task.refs else (recent,)
            if task.next_advice:
                preloads += (("get_runner_state", {}),)
            return RequiredFactsPolicy(intent, ("workout_detail",) if task.refs else ("recent_training",),
                                       preloads, "never", ("workout_detail", "runner_state", "training_knowledge"))
        if intent == AgentIntent.PERSONAL_TRAINING_ANALYSIS and task.kind == "PERIOD_ANALYSIS":
            return RequiredFactsPolicy(intent, ("recent_training",), (recent, ("get_runner_state", {})), "never", ("runner_state",))
        if intent == AgentIntent.PLAN_ADJUSTMENT_ANALYSIS and task.kind == "NEXT_WEEK_DRAFT":
            today = current_time.date()
            next_monday = today + timedelta(days=7 - today.weekday())
            next_sunday = next_monday + timedelta(days=6)
            return RequiredFactsPolicy(
                intent, ("recent_training", "runner_state", "current_cycle", "plan_window"),
                (
                    recent,
                    ("get_runner_state", {}),
                    ("get_current_training_cycle", {}),
                    ("get_training_plan_window", {
                        "start_date": next_monday.isoformat(),
                        "end_date": next_sunday.isoformat(),
                    }),
                ),
                "never",
            )
        if intent == AgentIntent.PLAN_ADJUSTMENT_ANALYSIS and task.kind in {"PLAN_REVIEW", "PLAN_COMPLIANCE", "TRAINING_ADVICE"}:
            if task.kind == "TRAINING_ADVICE":
                target = current_time.date() + timedelta(days=1)
                return RequiredFactsPolicy(intent, ("runner_state",), (("get_runner_state", {}), recent,
                    ("get_today_workout", {"target_date": target.isoformat()})), "never", ("recent_training", "today_workout"))
            return RequiredFactsPolicy(intent, ("plan_window", "recent_training"), (
                ("get_training_plan_window", {"start_date": window.start_date.isoformat(), "end_date": window.end_date.isoformat()}),
                recent,
            ), "never")
    if intent in {AgentIntent.PERSONAL_TRAINING_ANALYSIS, AgentIntent.PLAN_ADJUSTMENT_ANALYSIS}:
        requested = parse_training_date_range(message, current_time)
        recent_args = {
            "start_date": requested.start_date.isoformat(),
            "end_date": requested.end_date.isoformat(),
            "range_kind": requested.kind,
            "range_label": requested.label,
            "limit": 50,
        }
        quality_args = {
            "window_days": requested.days,
            "start_date": requested.start_date.isoformat(),
            "end_date": requested.end_date.isoformat(),
        }
        race = parse_race_context(message, current_time)
        actual_detail_request = intent == AgentIntent.PERSONAL_TRAINING_ANALYSIS and (
            requested.kind in {"LOCAL_DAY", "EXPLICIT_DAY"}
            or "workout_log:" in message or "external_activity:" in message
        )
        if actual_detail_request and race is None:
            # Reserve budget for the dependent single-activity query. The old
            # six generic preloads exhausted the six-call budget before laps/RPE.
            return RequiredFactsPolicy(
                intent=intent, required_fact_set=("recent_training", "runner_state", "data_quality"),
                tool_preloads=(("get_recent_training", recent_args), ("get_runner_state", {}),
                    ("get_current_training_cycle", {}), ("get_training_data_quality", quality_args)),
                knowledge_retrieval="never",
            )
        if race:
            # Imminent race scheduling uses the last seven days of individual
            # sessions and current Runner State for broader load context.
            # Explicit requested review windows retain their original scope.
            if (requested.kind == "ROLLING_28_DAYS" and not re.search(r"最近|近[\d一二三四]|过去|last 28", message, re.I)
                    and imminent_race_schedule(intent, message, current_time)):
                start = current_time.date() - timedelta(days=6)
                recent_args.update(start_date=start.isoformat(), range_kind="ROLLING_7_DAYS",
                                   range_label="最近 7 天", limit=20)
                quality_args.update(window_days=7, start_date=start.isoformat())
            return RequiredFactsPolicy(
                intent=intent,
                required_fact_set=("runner_state", "recent_training", "current_cycle", "future_plan", "data_quality"),
                tool_preloads=(
                    ("get_runner_state", {}),
                    ("get_recent_training", recent_args),
                    ("get_current_training_cycle", {}),
                    ("get_training_plan_window", {
                        "start_date": current_time.date().isoformat(),
                        "end_date": race.race_date.isoformat(),
                        "prefer_confirmed_race_date": True,
                    }),
                    ("get_training_data_quality", quality_args),
                ),
                knowledge_retrieval="never",
            )
        return RequiredFactsPolicy(
            intent=intent,
            required_fact_set=_POLICIES[intent].required_fact_set,
            tool_preloads=(
                ("get_runner_state", {}),
                ("get_runner_state_history", {"limit": 7}),
                ("get_recent_training", recent_args),
                ("get_current_training_cycle", {}),
                ("get_today_workout", {}),
                ("get_training_data_quality", quality_args),
            ),
            knowledge_retrieval="never",
        )
    if intent != AgentIntent.PERSONAL_TRAINING_FACT_QUERY:
        return _POLICIES[intent]

    normalized = message.lower()
    target_date = current_time.date() + timedelta(days=1) if any(
        marker in normalized for marker in ("\u660e\u5929", "\u660e\u65e5", "tomorrow")
    ) else current_time.date()
    return RequiredFactsPolicy(
        intent=intent,
        required_fact_set=("today_workout",),
        tool_preloads=(("get_today_workout", {"target_date": target_date.isoformat()}),),
        knowledge_retrieval="never",
    )
