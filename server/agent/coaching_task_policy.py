from __future__ import annotations

import re

from server.agent.enums import AgentIntent
from server.agent.training_date_range import parse_race_context


_ANALYSES = {"ACTIVITY_ANALYSIS", "TODAY_WORKOUT_ANALYSIS", "RACE_REVIEW"}


def is_race_scheduling_request(message: str) -> bool:
    return bool(
        re.search(r"比赛|半马|全马|马拉松|race", message, re.I)
        and re.search(r"我|接下来|未来|本周|这周|下周|\d{1,2}[日号月]|\d{1,2}-", message)
        and re.search(r"接下来.{0,8}(?:训练|跑|练)|未来.{0,8}(?:训练|跑|练)|赛前.{0,10}(?:训练|安排|调整|减量)|安排未来|怎么训练|如何训练|怎么安排|怎么备赛|如何备赛", message, re.I)
    )


def coaching_task(intent: AgentIntent | None, message: str, analysis_task: str | None = None) -> str | None:
    if analysis_task in _ANALYSES:
        return "workout"
    if analysis_task == "PERIOD_ANALYSIS" or intent == AgentIntent.WEEKLY_REVIEW:
        return "period"
    if intent in {AgentIntent.PLAN_ADJUSTMENT_ANALYSIS, AgentIntent.PERSONAL_TRAINING_ANALYSIS}:
        if is_race_scheduling_request(message):
            return "schedule"
    if intent == AgentIntent.PLAN_ADJUSTMENT_ANALYSIS and re.search(
        r"安排|调整|怎么练|怎么跑|如何训练|训练计划|减量|备赛|draft|schedule|adjust", message, re.I
    ):
        return "schedule"
    return None


def imminent_race_schedule(intent, message, now):
    race = parse_race_context(message, now)
    return (
        race is not None
        and intent == AgentIntent.PLAN_ADJUSTMENT_ANALYSIS
        and 0 <= (race.race_date - now.date()).days <= 14
        and coaching_task(intent, message) == "schedule"
    )


_TASKS = {
    "workout": {
        "required": ["actual selected workout, comparable recorded segments when available"],
        "optional": ["planned targets, comparable historical workouts, recovery if advising another session"],
        "judgment": "Evaluate execution and only infer intensity or stability with appropriate evidence.",
        "action": "Give one useful next-session or execution recommendation, conditional if evidence is incomplete.",
    },
    "period": {
        "required": ["exact review dates, authoritative aggregate, actual execution records"],
        "optional": ["identified key sessions, comparable periods, relevant recovery or training phase"],
        "judgment": "Assess what the week accomplished and its main training implication; distinguish load from recovery.",
        "action": "Prioritize the next action; do not prescribe an extra hard session from mileage alone.",
    },
    "schedule": {
        "required": ["user's requested schedule and date, upcoming formal plan, recent load, available current recovery"],
        "optional": ["current cycle and ability, constraints/preferences, reliable scientific evidence"],
        "judgment": "Choose a coherent coaching objective that matches the race timing, recent stimulus and safety. For an existing quality workout decide to keep, shorten, replace, or rest, based on the available evidence.",
        "action": "Give dated or clearly anchored daily prescriptions with concrete effort, duration or distance ranges; mark them as recommendations and distinguish from existing plan.",
    },
}


def task_response_instructions(intent, message, analysis_task=None):
    task = coaching_task(intent, message, analysis_task)
    if task is None:
        return ""
    scope = {
        "workout": "Only report the segments necessary to answer the question, unless the runner explicitly asks for all splits. ",
        "period": "Default to the weekly aggregate, two or three consequential observations, and one priority for the next week. "
                  "Do not print a day-by-day inventory unless explicitly requested. Aim for 250–400 Chinese characters, excluding mandatory safety warnings. "
                  "If actual types are unconfirmed, never label the week a pure aerobic or low-intensity week. ",
        "schedule": "Give the recommended schedule once, with one default action per day and the conditions for downgrading. "
                    "Mention the existing plan only where a change is proposed. Avoid summing speculative ranges or rest alternatives. "
                    "Do not restate the previous review or all recovery metrics. A rolling seven-day range is 最近7天, never 上周. "
                    "Aim for 350–550 Chinese characters, excluding mandatory warnings. A downgrade for fatigue or poor sleep means rest or easy running without added fast segments. "
                    "Do not derive race pace from average easy-run pace; use a verified ability reference or state that race pace is uncertain. ",
    }[task]
    return (
        "\nCoaching response quality: lead with the actual answer and your coaching judgment. "
        "Use the minimum decisive evidence, then the next action. Technical field names, raw enum labels, "
        "database IDs, coverage counters, trace metadata and tool protocol belong outside the answer. "
        "Translate meaningful evidence into the runner's language. Explain a material uncertainty once, "
        "at the point where it changes the decision; do not list every unavailable optional metric. "
        "Required safety warnings and structured limitations still apply. "
        "Treat previous assistant text as previous assessment only: use it for continuity, never as new fact. "
        "On a follow-up, build on it without repeating its inventory; refresh mutable evidence and state any changed conclusion. "
        "Separate observed facts, coaching interpretation and proposed future workouts. "
        + scope + _TASKS[task]["judgment"] + " " + _TASKS[task]["action"] + "\n"
    )


def response_decision_contract(context, message):
    """A model-facing decision checklist; canonical evidence remains in its original fields."""
    task = coaching_task(context.intent, message, context.analysis_task)
    if task is None:
        return None
    contract = {"task": task, **_TASKS[task], "business_authority": "discussion only; no plan edits"}
    if task == "schedule":
        race = parse_race_context(message, context.current_time)
        confirmed = (context.current_cycle or {}).get("target_race_date")
        if race:
            contract["requested_race_date"] = race.race_date.isoformat()
        if confirmed:
            contract["formal_race_date"] = confirmed
        if race and confirmed and confirmed != race.race_date.isoformat():
            contract["date_conflict"] = "Explain the conflict and anchor advice to the user's requested race as a discussion."
    return contract


def selected_response_decision_contract(context, message):
    # The four-arm comparison and the runner's preference support the
    # additional decision checklist for schedule discussions only.
    if coaching_task(context.intent, message, context.analysis_task) != "schedule":
        return None
    return response_decision_contract(context, message)


def project_coaching_context(context, payload):
    """Avoid mixing rolling state metrics with a completed calendar review.

    The full canonical context remains available to the validator; all warnings,
    readiness and recovery fields remain in the provider projection.
    """
    if (context.analysis_task != "PERIOD_ANALYSIS"
            or (context.recent_training or {}).get("range_kind") not in {"PREVIOUS_CALENDAR_WEEK", "PREVIOUS_CALENDAR_MONTH"}
            or (context.analysis_profile or {}).get("comparison_requested")
            or (context.analysis_profile or {}).get("next_advice")):
        return payload
    state = payload.get("runner_state")
    metrics = state.get("metrics") if isinstance(state, dict) else None
    if not isinstance(metrics, dict):
        return payload
    # Keep safety signals, recovery and all evidence assessments. Only the
    # independent rolling-window totals are redundant to the reviewed period.
    state["metrics"] = {key: value for key, value in metrics.items()
        if not re.search(r"_(?:7d|28d)(?:_|$)", key) and key not in {"volume_trend", "training_consistency"}}
    return payload


def period_classification_errors(text, context):
    """Reject the observed false whole-week intensity claim when data cannot support it."""
    if context.analysis_task != "PERIOD_ANALYSIS":
        return []
    summary = (context.recent_training or {}).get("summary") or {}
    if summary.get("key_session_count_status") not in {"UNKNOWN", "PARTIAL"}:
        return []
    unsupported = re.compile(r"纯有氧周|纯低强度周|全是轻松跑|全部为低强度|没有做强度课|没有强度训练")
    for clause in re.split(r"[，。；！？\n]", text):
        match = unsupported.search(clause)
        if not match:
            continue
        if re.match(r"的?(?:证据|记录|分类)", clause[match.end():]):
            continue
        preceding = clause[:match.start()]
        if re.search(r"不能|无法|不代表|不足以|未确认|不能确定|不等于|是否|并非", preceding):
            continue
        return ["UNSUPPORTED_PERIOD_INTENSITY_CLASSIFICATION"]
    return []
