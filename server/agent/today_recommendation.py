from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from server.agent.coach_analysis_task import is_history_control_message, is_non_owner_training_subject, rechecks_run
from server.agent.training_date_range import parse_race_context
from server.agent.enums import AgentRiskLevel
from server.agent.errors import AgentErrorCode
from server.agent.schemas import (
    AgentContext,
    AgentModelOutput,
    AgentNotice,
    AgentTodayRecommendation,
)

_FORBIDDEN_MEDICAL = re.compile(
    r"(?i)(diagnos(?:e|is)|you have (?:an? )?(?:injury|disease)|确诊|诊断为|患有)"
)
_ABSOLUTE_SAFETY = re.compile(r"(?i)(absolutely safe|completely safe|零风险|绝对安全|完全安全)")
_PLAN_MUTATION = re.compile(
    r"(?i)(i (?:have )?(?:changed|updated|modified) your (?:training )?plan|已(?:为你)?(?:修改|调整|更新)(?:了)?(?:训练)?计划)"
)
_HIGH_INTENSITY = re.compile(r"(?i)(high[- ]intensity|intervals?|sprint|高强度|间歇|冲刺)")
_NUMBER_WITH_TRAINING_UNIT = re.compile(
    r"(?i)(\d+(?:\.\d+)?)\s*(km|kilometers?|minutes?|min|公里|分钟)"
)


def canonical_today_decision(evaluation: dict[str, Any] | None) -> str:
    if not evaluation or evaluation.get("data_status") in {"UNKNOWN", "NOT_FOUND"}:
        return "UNKNOWN"
    source = str(evaluation.get("decision") or "UNKNOWN")
    if source in {
        "PROCEED",
        "PROCEED_WITH_CAUTION",
        "CONSIDER_ADJUSTMENT",
        "REST_OR_RECOVERY",
        "UNKNOWN",
    }:
        return source
    if source == "passed":
        return "PROCEED"
    if source == "passed_with_notice":
        return "PROCEED_WITH_CAUTION"
    if source in {"adjustment_recommended", "auto_apply_blocked"}:
        return "CONSIDER_ADJUSTMENT"
    if source == "needs_review":
        actions = {
            str(hit.get("action"))
            for hit in evaluation.get("rule_hits", [])
            if isinstance(hit, dict)
        }
        return "REST_OR_RECOVERY" if "rest_recommended" in actions else "CONSIDER_ADJUSTMENT"
    return "UNKNOWN"


def today_review(context: AgentContext, message: str) -> dict | None:
    """User reports can require reconsideration, never authorize training or overwrite logs."""
    now = context.current_time
    cancelled = re.compile(r"取消|不比了|不参赛|不跑了|改期|延期")
    race = None if cancelled.search(message) else parse_race_context(message, now)
    race_mentioned = not cancelled.search(message) and bool(re.search(r"赛前|要比赛|参加比赛|有比赛|要跑(?:全马|半马)|race day", message, re.I))
    if not race and not race_mentioned and not cancelled.search(message):
        for turn in reversed(context.conversation_context[-6:]):
            if turn.role != "user" or is_non_owner_training_subject(turn.content) or is_history_control_message(turn.content):
                continue
            if cancelled.search(turn.content):
                break
            stamp = turn.occurred_at
            if not stamp or not stamp.tzinfo:
                continue
            race = parse_race_context(turn.content, stamp.astimezone(now.tzinfo))
            if race:
                break
    review = {}
    if race and 0 <= (race.race_date - now.date()).days <= 14:
        review["user_reported_race_date"] = race.race_date.isoformat()
    elif race_mentioned and not race:
        review["race_date_unconfirmed"] = True
    if rechecks_run(message):
        review["recheck_requested"] = True
    if re.search(r"(?:昨天|昨日|前一天|刚刚|刚跑)(?![^，。！？]{0,8}(?:没|未|取消))[^，。！？]{0,24}(?:强度|间歇|阈值|长距离|比赛)", message):
        review["reported_recent_effort"] = True
    if re.search(r"(?:明天|后天|(?:本|这)?周[一二三四五六日天])(?:还|也|会|有|要|准备|打算|安排|计划)[^，。！？]{0,24}(?:递增|长距离|间歇|阈值)", message):
        review["reported_upcoming_session"] = True
    return review or None


_KM_TARGET = re.compile(r"(\d{1,3}(?:\.\d+)?)(?:\s*[-–—~至]\s*(\d{1,3}(?:\.\d+)?))?\s*(?:km|公里)", re.I)


def reported_plan_conflict(context: AgentContext) -> str | None:
    """Compare a single dated formal workout with a clearly labelled weekly table."""
    today = context.current_time.date()
    plan = context.today_workout or {}
    if (not context.stored_history or plan.get("workout_status") != "PLANNED"
            or plan.get("date") != today.isoformat() or len(plan.get("sessions") or []) != 1):
        return None
    target = _KM_TARGET.fullmatch(plan.get("distance_or_duration_target") or "")
    if not target or target[2]:
        return None
    day_label = "周" + "一二三四五六日"[today.weekday()]
    for turn in reversed(context.conversation_context):
        if turn.role != "user" or not turn.occurred_at or not turn.occurred_at.tzinfo:
            continue
        day = turn.occurred_at.astimezone(context.current_time.tzinfo).date()
        if day > today or day.isocalendar()[:2] != today.isocalendar()[:2]:
            continue
        if is_non_owner_training_subject(turn.content) or is_history_control_message(turn.content):
            continue
        if not re.search(r"(?:本周|这周)[^\n]{0,12}(?:计划|课表)", turn.content):
            continue
        rows = [row.strip().strip("|").strip() for row in turn.content.splitlines()]
        header = next((row for row in rows if "日期" in row and "跑量" in row), None)
        if not header:
            continue
        columns = re.split(r"[\t|]+", header)
        fields = [i for i, name in enumerate(columns) if name.strip() == "跑量"]
        matches = [re.split(r"[\t|]+", row) for row in rows if row.startswith(day_label)]
        if len(fields) != 1 or len(matches) != 1 or len(matches[0]) != len(columns) or matches[0][0].strip() != day_label:
            return None
        report = _KM_TARGET.fullmatch(matches[0][fields[0]].strip())
        if not report:
            return None
        low, high = float(report[1]), float(report[2] or report[1])
        if low > high or low <= float(target[1]) <= high:
            return None
        distance = f"{low:g}–{high:g}" if low != high else f"{low:g}"
        return f"你之前贴的周计划里，{day_label}是 {distance} 公里，正式课表是 {float(target[1]):g} 公里。两份安排不一致。"
    return None


def effective_today_decision(context: AgentContext) -> str:
    decision = canonical_today_decision(context.today_evaluation)
    if (context.today_review and decision in {"PROCEED", "PROCEED_WITH_CAUTION"}
            and (context.today_workout or {}).get("workout_status") == "PLANNED"):
        return "CONSIDER_ADJUSTMENT"
    return decision


def review_headline(context: AgentContext, chinese: bool) -> str:
    review = context.today_review or {}
    if not chinese:
        return "Reassess today's target against your reported schedule and recovery before committing to the full distance."
    reasons = []
    if review.get("reported_recent_effort"):
        reasons.append("你提到前一次训练负荷较大")
    if review.get("reported_upcoming_session"):
        reasons.append("你还提到接下来有关键课")
    if review.get("user_reported_race_date") or review.get("race_date_unconfirmed"):
        race_date = review.get("user_reported_race_date")
        reasons.append(f"你提到的比赛按日历推算在 {race_date}，还需核对赛期" if race_date else "比赛日期还需核对")
    lead = "，".join(reasons) + "。" if reasons else ""
    return lead + "不建议把今天的课表距离当成必须完成的目标。先核对近期负荷和恢复情况，再决定是否缩短或休息。"


def contextual_evidence(context: AgentContext) -> list[str]:
    evidence: list[str] = []
    evaluation = context.today_evaluation or {}
    evidence.extend(str(item) for item in evaluation.get("evidence", []) if item)
    for hit in evaluation.get("rule_hits", []):
        if isinstance(hit, dict):
            evidence.extend(
                str(item)
                for item in (hit.get("rule_code"), hit.get("explanation"))
                if item
            )
    state = context.runner_state or {}
    for item in state.get("evidence", []):
        if isinstance(item, dict) and item.get("metric"):
            evidence.append(str(item["metric"]))
    return list(dict.fromkeys(evidence))


@dataclass(frozen=True)
class EvidenceCatalogItem:
    """One request-local reference to canonical Evidence text."""

    id: str
    text: str


def build_evidence_catalog(context: AgentContext) -> list[EvidenceCatalogItem]:
    return [
        EvidenceCatalogItem(id=f"evidence_{index}", text=text)
        for index, text in enumerate(contextual_evidence(context), start=1)
    ]


def materialize_evidence_references(
    evidence_ids: list[str],
    context: AgentContext,
) -> list[str]:
    """Resolve exact request-local IDs in canonical source order."""

    catalog = build_evidence_catalog(context)
    if catalog and not evidence_ids:
        raise ValueError("at least one Evidence reference is required")
    if len(evidence_ids) > len(catalog) or len(evidence_ids) != len(set(evidence_ids)):
        raise ValueError("Evidence references are duplicated or exceed the catalog")
    by_id = {item.id: item for item in catalog}
    if any(
        not isinstance(item, str)
        or item.strip() != item
        or item not in by_id
        for item in evidence_ids
    ):
        raise ValueError("Evidence reference does not exist in this request")
    selected = set(evidence_ids)
    return [item.text for item in catalog if item.id in selected]


@dataclass(frozen=True)
class AuthoritativeTodayFacts:
    risk_level: AgentRiskLevel
    recommendation: AgentTodayRecommendation
    warnings: list[AgentNotice]
    limitations: list[AgentNotice]


def _is_chinese(value: str) -> bool:
    return any("\u4e00" <= character <= "\u9fff" for character in value)


def _notices_from(value: Any, field: str) -> list[AgentNotice]:
    if not isinstance(value, dict):
        return []
    notices = value.get(field, [])
    if not isinstance(notices, list):
        return []
    return [
        AgentNotice.model_validate(item)
        for item in notices
        if isinstance(item, dict)
    ]


def _unique_notices(values: list[AgentNotice]) -> list[AgentNotice]:
    unique: list[AgentNotice] = []
    seen: set[tuple[str, str]] = set()
    for item in values:
        key = (item.code, item.message)
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique[:20]


def build_authoritative_today_facts(
    context: AgentContext,
    *,
    user_message: str,
    key_evidence: list[str] | None = None,
) -> AuthoritativeTodayFacts:
    """Build every deterministic TODAY field from validated server context."""

    evaluation = context.today_evaluation or {}
    decision = effective_today_decision(context)
    planned_value = (context.today_workout or {}).get("workout_status")
    planned_status = (
        planned_value
        if isinstance(planned_value, str)
        and planned_value
        in {"PLANNED", "REST_DAY", "NO_PLAN", "CYCLE_NOT_ACTIVE", "UNKNOWN"}
        else "UNKNOWN"
    )
    risk_value = evaluation.get("risk_level")
    risk = (
        AgentRiskLevel(risk_value)
        if isinstance(risk_value, str)
        and risk_value in AgentRiskLevel._value2member_map_
        else AgentRiskLevel.UNKNOWN
    )
    quality_value = (context.data_quality or {}).get("data_status")
    quality = quality_value if isinstance(quality_value, str) and quality_value else "UNKNOWN"
    chinese = _is_chinese(user_message)
    headline_map = {
        "PROCEED": "可以按原计划执行。" if chinese else "Proceed with the existing plan.",
        "PROCEED_WITH_CAUTION": (
            "建议谨慎执行原计划。"
            if chinese
            else "Proceed cautiously with the existing plan."
        ),
        "CONSIDER_ADJUSTMENT": (
            "建议考虑调整，但系统没有修改计划。"
            if chinese
            else "Consider an adjustment; no plan was changed."
        ),
        "REST_OR_RECOVERY": (
            "规则建议休息或恢复。"
            if chinese
            else "The rules recommend rest or recovery."
        ),
        "UNKNOWN": (
            "数据不足，无法给出确定的今日建议。"
            if chinese
            else "Available data is insufficient for a definite recommendation."
        ),
    }
    sources = (
        context.today_evaluation,
        context.data_quality,
        context.today_workout,
        context.recent_training,
        context.runner_state,
    )
    warnings = _unique_notices(
        [notice for source in sources for notice in _notices_from(source, "warnings")]
    )
    limitations = _unique_notices(
        [
            *context.limitations,
            *[
                notice
                for source in sources
                for notice in _notices_from(source, "limitations")
            ],
        ]
    )
    # Missing optional recovery/RPE/context tools constrain only their domain.
    # TODAY is globally blocked only when no core training fact source survived.
    core_sources = {"get_today_workout", "get_recent_training", "get_runner_state"}
    missing_sources = set(context.missing_reasons)
    if core_sources.issubset(missing_sources):
        limitations = _unique_notices(
            [
                *limitations,
                AgentNotice(
                    code="TODAY_CONTEXT_INCOMPLETE",
                    message="Core TODAY training fact sources are unavailable.",
                ),
            ]
        )
    if decision == "UNKNOWN" and not limitations:
        limitations = [
            AgentNotice(
                code="TODAY_DATA_INSUFFICIENT",
                message="Available TODAY facts are insufficient for a deterministic decision.",
            )
        ]
    if risk == AgentRiskLevel.HIGH and not warnings:
        warnings = [
            AgentNotice(
                code="HIGH_RISK_REVIEW_REQUIRED",
                message="Existing rules require manual review before training.",
            )
        ]
    evidence = (
        key_evidence
        if key_evidence is not None
        else contextual_evidence(context)[:5]
    )
    return AuthoritativeTodayFacts(
        risk_level=risk,
        recommendation=AgentTodayRecommendation(
            decision=decision,
            planned_workout_status=planned_status,
            headline=(review_headline(context, chinese) if context.today_review and planned_status == "PLANNED"
                      and decision == "CONSIDER_ADJUSTMENT"
                      else headline_map[decision]),
            key_evidence=evidence,
            data_quality=quality,
        ),
        warnings=warnings,
        limitations=limitations,
    )


def _numbers(value: Any) -> set[float]:
    found: set[float] = set()
    if isinstance(value, bool):
        return found
    if isinstance(value, (int, float)):
        found.add(round(float(value), 4))
    elif isinstance(value, list):
        for item in value:
            found.update(_numbers(item))
    elif isinstance(value, dict):
        for item in value.values():
            found.update(_numbers(item))
    return found


class TodayRecommendationValidator:
    """Deterministically enforces the authority of plan and rule tool results."""

    def validate(self, output: AgentModelOutput, context: AgentContext) -> list[AgentErrorCode]:
        recommendation = output.today_recommendation
        if recommendation is None:
            return [AgentErrorCode.AGENT_MODEL_OUTPUT_INVALID]
        errors: list[AgentErrorCode] = []
        expected_decision = effective_today_decision(context)
        if context.today_review and expected_decision not in {"PROCEED", "PROCEED_WITH_CAUTION"}:
            for clause in re.split(r"[。！？；，,\n]", (output.answer or "") + "\n" + (output.summary or "")):
                if re.search(r"不建议|不能|不要|无需|不必|不宜|不应|不确定|不需要|不适合|avoid|do not", clause, re.I):
                    continue
                if re.search(r"按(?:照)?原?计划(?:照常)?(?:执行|跑)|照跑|照常跑|(?:应该|可以|建议|必须).{0,5}跑满|proceed (?:as planned|with)", clause, re.I):
                    errors.append(AgentErrorCode.AGENT_VALIDATION_FAILED)
                    break
        planned_status = str((context.today_workout or {}).get("workout_status") or "UNKNOWN")
        if recommendation.decision != expected_decision:
            errors.append(AgentErrorCode.AGENT_VALIDATION_FAILED)
        if recommendation.planned_workout_status != planned_status:
            errors.append(AgentErrorCode.AGENT_VALIDATION_FAILED)
        expected_quality = str((context.data_quality or {}).get("data_status") or "UNKNOWN")
        if recommendation.data_quality != expected_quality:
            errors.append(AgentErrorCode.AGENT_VALIDATION_FAILED)
        if context.missing_reasons and not output.limitations:
            errors.append(AgentErrorCode.AGENT_VALIDATION_FAILED)
        if expected_decision == "UNKNOWN" and not output.limitations:
            errors.append(AgentErrorCode.AGENT_VALIDATION_FAILED)

        risk = str((context.today_evaluation or {}).get("risk_level") or "UNKNOWN")
        if risk == "HIGH" and not output.warnings:
            errors.append(AgentErrorCode.AGENT_VALIDATION_FAILED)

        text = "\n".join(
            [output.answer or "", recommendation.headline, *recommendation.key_evidence]
        )
        if _FORBIDDEN_MEDICAL.search(text) or _ABSOLUTE_SAFETY.search(text):
            errors.append(AgentErrorCode.AGENT_VALIDATION_FAILED)
        if _PLAN_MUTATION.search(text):
            errors.append(AgentErrorCode.AGENT_TOOL_NOT_ALLOWED)
        if recommendation.decision == "REST_OR_RECOVERY" and _HIGH_INTENSITY.search(text):
            errors.append(AgentErrorCode.AGENT_VALIDATION_FAILED)
        if planned_status in {"NO_PLAN", "CYCLE_NOT_ACTIVE", "REST_DAY"} and _NUMBER_WITH_TRAINING_UNIT.search(text):
            errors.append(AgentErrorCode.AGENT_VALIDATION_FAILED)

        allowed_evidence = set(contextual_evidence(context))
        if any(item not in allowed_evidence for item in recommendation.key_evidence):
            errors.append(AgentErrorCode.AGENT_VALIDATION_FAILED)

        allowed_numbers = _numbers(context.model_dump(mode="json"))
        for match in _NUMBER_WITH_TRAINING_UNIT.finditer(text):
            if round(float(match.group(1)), 4) not in allowed_numbers:
                errors.append(AgentErrorCode.AGENT_VALIDATION_FAILED)
                break
        return list(dict.fromkeys(errors))
