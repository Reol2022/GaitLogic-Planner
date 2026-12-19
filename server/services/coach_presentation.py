"""Build display data from the same owner-scoped, validated context as the answer.

This path is deterministic, never requests a model or performs a write.
"""
from __future__ import annotations

from datetime import date
from functools import lru_cache
import json
import logging
import math
from pathlib import Path
import re

from server.agent.enums import AgentIntent, AgentToolStatus
from server.agent.knowledge_references import build_knowledge_reference_catalog
from server.schemas.coach_presentation import (
    CoachPresentation, DisplayMetric, DisplayRow, PresentationAction, ResponseBlock, SuggestedQuestion, TermAnnotation,
)
from server.services.evidence_judge_service import materialize_agent_evidence

logger = logging.getLogger(__name__)
_PROTECTED = re.compile(r"```[\s\S]*?(?:```|$)|~~~[\s\S]*?(?:~~~|$)|`[^`\n]*(?:`|$)|!?\[[^\]\n]*\]\([^\n)]*\)|https?://[^\s]+")
_METRICS = {
    "distance_km": ("距离", "km"), "duration_seconds": ("用时", "s"),
    "average_pace_seconds_per_km": ("平均配速", "s/km"),
    "average_heart_rate_bpm": ("平均心率", "bpm"),
    "valid_segment_count": ("已校验分段", "count"),
    "timer_time_seconds": ("计时用时", "s"), "elapsed_time_seconds": ("经过用时", "s"), "timer_pace": ("计时配速", "s/km"),
}


@lru_cache(maxsize=1)
def glossary() -> tuple[TermAnnotation, ...]:
    rows = json.loads((Path(__file__).resolve().parents[1] / "coach_glossary.json").read_text(encoding="utf8"))
    return tuple(TermAnnotation.model_validate(row) for row in rows if row.get("status") == "active")


@lru_cache(maxsize=1)
def _source_registry():
    import yaml
    path = Path(__file__).resolve().parents[2] / "knowledge" / "sources" / "training-sources.yaml"
    try:
        records = yaml.safe_load(path.read_text(encoding="utf8"))["sources"]
        return {row["source_id"]: row for row in records}
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError):
        return {}


def annotate(answer: str) -> list[TermAnnotation]:
    text = _PROTECTED.sub(" ", answer)
    candidates = []
    for term in glossary():
        for alias in term.aliases:
            # ASCII abbreviations must not appear inside another identifier.
            if re.fullmatch(r"[A-Za-z0-9₂ ]+", alias) and len(alias) == 1:
                continue
            pattern = r"(?<![A-Za-z0-9_])" + re.escape(alias) + r"(?![A-Za-z0-9_])" if alias[0].isascii() else re.escape(alias)
            for match in re.finditer(pattern, text, re.IGNORECASE):
                candidates.append((match.start(), match.end(), term))
    used = set()
    result = []
    end = -1
    for start, stop, term in sorted(candidates, key=lambda item: (item[0], -(item[1] - item[0]))):
        if start < end:
            continue
        end = stop
        if term.term_id not in used:
            used.add(term.term_id)
            result.append(term)
    return result[:20]


def numeric(value):
    return value if type(value) in (int, float) and math.isfinite(value) and value >= 0 else None


def metric(label, value, unit):
    valid = numeric(value)
    return DisplayMetric(label=label, value=valid, unit=unit) if valid is not None else None


def date_value(value):
    try:
        return date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _request_evidence(context, tool_name, domain):
    calls = {f"tool:{tool_name}:{result.tool_call_id}" for result in context.tool_results
             if result.tool_name == tool_name and result.status == AgentToolStatus.SUCCEEDED}
    return [item for item in materialize_agent_evidence(context)
            if item.source_ref in calls and item.domain == domain and item.usability.value in {"USABLE", "LIMITED"}]


def _contains_distance(answer, value):
    return any(math.isclose(float(raw), value, abs_tol=0.005)
               for raw in re.findall(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(?:公里|km)", answer, re.I))


def _volume(context, answer):
    data = context.recent_training or {}
    start, end = date_value(data.get("range_start")), date_value(data.get("range_end"))
    profile = context.analysis_profile or {}
    if not start or not end or end < start or (end - start).days > 31:
        return []
    if profile.get("start_date") and (profile["start_date"], profile.get("end_date")) != (str(start), str(end)):
        return []
    if data.get("data_status") not in {"AVAILABLE", "PARTIAL"} or any(
        "total_distance_km" in issue.get("affected_metrics", []) for issue in data.get("fact_issues", [])
    ):
        return []
    matching = [item for item in _request_evidence(context, "get_recent_training", "training_volume")
                if item.period_start == start and item.period_end == end]
    total = numeric((data.get("summary") or {}).get("total_distance_km"))
    if not matching or total is None:
        return []
    # Only show the exact total if the validated narrative includes it. Avoid
    # presenting unrelated or potentially conflicting numbers as its conclusion.
    if not _contains_distance(answer, total):
        return []
    evidence = matching[0].evidence_id
    root = dict(evidence_ref=evidence, source_kind="deterministic", source_label="实际训练统计（完训记录）",
                range_start=start, range_end=end)
    blocks = [ResponseBlock(type="metric_card", id="volume-total", title="区间实际跑量", **root,
                            rows=[DisplayRow(label="总计", metrics=[metric("距离", total, "km")])])]
    previous = profile.get("comparison_period")
    if isinstance(previous, dict) and previous.get("data_status") in {"AVAILABLE", "PARTIAL"}:
        prior_start, prior_end = date_value(previous.get("range_start")), date_value(previous.get("range_end"))
        prior_total = numeric((previous.get("summary") or {}).get("total_distance_km"))
        prior_refs = [item for item in _request_evidence(context, "get_recent_training", "training_volume")
                      if item.period_start == prior_start and item.period_end == prior_end]
        if (prior_start and prior_end and prior_end < start and (end-start)==(prior_end-prior_start)
                and prior_total is not None and prior_refs and _contains_distance(answer, prior_total)
                and not any("total_distance_km" in issue.get("affected_metrics", []) for issue in previous.get("fact_issues", []))):
            blocks.append(ResponseBlock(type="metric_comparison", id="volume-comparison", title="等长区间跑量对比",
                evidence_ref=prior_refs[0].evidence_id, source_kind="deterministic",
                source_label="两个等长区间的实际训练记录", range_start=prior_start, range_end=end,
                rows=[DisplayRow(label=f"{prior_start} 至 {prior_end}", metrics=[metric("距离",prior_total,"km")]),
                      DisplayRow(label=f"{start} 至 {end}", metrics=[metric("距离",total,"km")])]))
    if not data.get("details_complete") or start == end:
        return blocks
    totals = {}
    seen = set()
    for item in data.get("items", []):
        if item.get("completion_status") not in {"completed", "COMPLETED"}:
            continue
        day, value, ref = date_value(item.get("date")), numeric(item.get("distance_km")), item.get("record_ref")
        if day is None or not start <= day <= end or value is None or not ref or ref in seen:
            return blocks
        seen.add(ref)
        totals[day] = totals.get(day, 0) + value
    if not totals or not math.isclose(sum(totals.values()), total, abs_tol=0.02):
        return blocks
    if len(totals) < 2:
        return blocks
    blocks.append(ResponseBlock(type="training_volume_chart", id="volume-days", title="实际跑量趋势", **root,
                                rows=[DisplayRow(label=str(day), metrics=[metric("距离", round(value, 2), "km")])
                                      for day, value in sorted(totals.items())]))
    return blocks


def _activity_blocks(context, answer):
    blocks = []
    for index, analysis in enumerate(context.training_analysis[:3]):
        ref = analysis.get("source_ref")
        evidence = []
        for result in context.tool_results:
            if result.tool_name != "get_workout_detail" or result.status != AgentToolStatus.SUCCEEDED or not isinstance(result.data, dict):
                continue
            source = result.data.get("selected_activity") or result.data.get("record") or {}
            if ref and ref == (source.get("activity_ref") or source.get("record_ref")):
                evidence.append(result.tool_call_id)
        # Compacted context can lose the result; never substitute another activity.
        if not evidence:
            continue
        day = next((date_value(row.get("observed_date")) for row in analysis.get("metrics", [])
                    if date_value(row.get("observed_date"))), None)
        root = dict(evidence_ref=f"tool:{evidence[0]}", source_kind="training_record",
                    source_label="已校验活动记录", range_start=day, range_end=day)
        values = []
        for row in analysis.get("metrics", []):
            spec = _METRICS.get(row.get("metric_id"))
            if spec and row.get("unit") == spec[1] and row.get("source_refs") == [ref]:
                value = metric(spec[0], row.get("value"), spec[1])
                if value is not None:
                    values.append(value)
        if values:
            blocks.append(ResponseBlock(type="metric_card", id=f"activity-{index}", title="本次训练指标", **root,
                                        rows=[DisplayRow(label=ref, metrics=values[:8])]))
        rows = []
        if analysis.get("scope") == "SELECTED_ACTIVITY":
            for row in analysis.get("segments", []):
                if type(row.get("index")) is not int or row["index"] <= 0:
                    rows = []
                    break
                values = [metric("距离", row.get("distance_m"), "m"),
                          metric("用时", row.get("duration_s"), "s"),
                          metric("配速", row.get("pace_s_per_km"), "s/km")]
                if any(value is None for value in values):
                    rows = []
                    break
                pulse = metric("心率", row.get("heart_rate_bpm"), "bpm")
                rows.append(DisplayRow(label=f"第 {row['index']} 段", metrics=values + ([pulse] if pulse else [])))
        if rows and len(rows) == len(analysis.get("segments", [])):
            blocks.append(ResponseBlock(type="training_splits", id=f"splits-{index}", title="已校验分段",
                                        rows=rows[:24], **root))
    return blocks


def _questions(context, message, answer, blocks):
    # Stable explicit dates and record references make historical clicks safe.
    questions = []
    if context.intent == AgentIntent.TODAY_RECOMMENDATION and context.today_workout:
        day = date_value(context.today_workout.get("date"))
        if day and not re.search("腿部|酸胀|疲劳|主观|睡眠", message + answer):
            questions.append(("recovery-review", f"结合 {day} 的训练安排，我应该观察哪些恢复信号？"))
    if context.analysis_task in {"PERIOD_ANALYSIS", "WEEKLY_REVIEW"}:
        data = context.recent_training or {}
        start, end = date_value(data.get("range_start")), date_value(data.get("range_end"))
        if start and end and blocks and not re.search("关键课|强度分布", message + answer):
            questions.append(("period-intensity", f"分析 {start} 至 {end} 的关键课和强度分布"))
    if context.analysis_task in {"ACTIVITY_ANALYSIS", "TODAY_WORKOUT_ANALYSIS", "RACE_REVIEW"} and len(context.training_analysis) == 1:
        ref = context.training_analysis[0].get("source_ref")
        if isinstance(ref, str) and re.fullmatch(r"(?:external_activity|workout_log):[1-9]\d{0,17}", ref) and not re.search("恢复建议|下一次|恢复跑", message + answer):
            questions.append(("record-recovery", f"基于 {ref} 的实际训练，接下来如何安排恢复？"))
    return [SuggestedQuestion(id=key, question=text) for key, text in questions[:3]]


def build_presentation(context, message, answer, warnings, references):
    if not answer:
        return None
    try:
        blocks = []
        if context:
            if context.analysis_task == "PERIOD_ANALYSIS" or context.intent == AgentIntent.WEEKLY_REVIEW:
                blocks.extend(_volume(context, answer))
            if context.analysis_task in {"ACTIVITY_ANALYSIS", "TODAY_WORKOUT_ANALYSIS", "RACE_REVIEW"}:
                blocks.extend(_activity_blocks(context, answer))
            if context.intent == AgentIntent.TODAY_RECOMMENDATION and context.today_workout:
                day = date_value(context.today_workout.get("date"))
                evidence = [item for item in _request_evidence(context,"get_today_workout","today_plan")
                            if day and item.period_start == day]
                if evidence and context.today_workout.get("workout_status") == "PLANNED":
                    blocks.append(ResponseBlock(type="evidence_card", id="today-formal-plan",
                        title="已读取的正式课表", evidence_ref=evidence[0].evidence_id,
                        source_kind="training_record", source_label="当日正式课表", range_start=day, range_end=day,
                        detail="该记录是计划证据；最终建议以正文及风险提示为准。"))
        if context and context.runner_ability:
            current = context.runner_ability.get("current_ability", {})
            candidates = current.get("recent_observed_candidates") or []
            training = context.runner_ability.get("training_ability",{}).get("configured_pace") or {}
            selected = candidates[0] if candidates else training
            if selected and selected.get("source_ref"):
                observed = date_value(selected.get("observed_date"))
                estimate = context.runner_ability.get("estimated_ability",{}).get("observed_candidate_range")
                detail = ("近期设备比赛标签候选，尚无正式成绩证明。"
                          + (f" 已记录活动计算区间约 {estimate[0]}–{estimate[1]}。" if estimate else "")
                          if candidates else "用户保存的配置配速档案。尚未验证当前有效跑力。")
                blocks.append(ResponseBlock(type="evidence_card",id="runner-ability-basis",
                    title="跑力评估依据",evidence_ref=selected["source_ref"],source_kind="deterministic",
                    source_label="已有跑力参考",range_start=observed,range_end=observed,detail=detail))
        try:
            catalog = build_knowledge_reference_catalog(context).items if context and references else {}
        except ValueError:
            catalog = {}
        for i, ref in enumerate(references[:6]):
            # The response references are already validated by the Agent. Match
            # back to the request-local canonical ID instead of renumbering.
            matches = [key for key, item in catalog.items()
                       if (item.document_id, item.section, item.source_id, item.knowledge_version, item.excerpt)
                       == (ref.document_id, ref.section, ref.source_id, ref.knowledge_version, ref.excerpt)]
            if len(matches) != 1:
                continue
            source = _source_registry().get(ref.source_id, {})
            authors = "、".join(source.get("authors") or []) or "作者信息未提供"
            conditions = "；".join(ref.limitations[:2]) or "适用条件见原知识条目"
            blocks.append(ResponseBlock(type="knowledge_citation", id=f"knowledge-{i}",
                title=ref.title[:100], evidence_ref=matches[0], source_kind="knowledge",
                source_label=ref.source_title[:160], detail=f"{authors} · {ref.section} · {ref.knowledge_version} · {ref.evidence_level} · {conditions}"[:600]))
        for i, notice in enumerate(warnings[:2]):
            blocks.append(ResponseBlock(type="warning_card", id=f"warning-{i}", title="训练提示",
                evidence_ref=f"warning:{notice.code}", source_kind="coach_judgment",
                source_label="本轮风险提示", detail=notice.message))
        return CoachPresentation(blocks=blocks[:12], term_annotations=annotate(answer),
            suggested_questions=_questions(context, message, answer, blocks) if context else [])
    except (ValueError, TypeError, KeyError, AttributeError):
        logger.warning("coach_presentation_omitted code=INVALID_CANONICAL_PROJECTION")
        return None


def attach_proposal(presentation, record, user_id):
    """Display an existing proposal snapshot; approval always re-reads it."""
    from planner_core.adaptive_plan.schemas import PlanAdjustmentProposal, proposal_expired
    from datetime import datetime, timezone
    from pydantic import ValidationError

    if record is None or record.user_id != user_id or record.status != "pending_approval" or record.applied_at:
        return presentation
    payload = record.adjustment_json
    if not isinstance(payload, dict) or payload.get("user_id", user_id) != user_id:
        return presentation
    try:
        proposal = PlanAdjustmentProposal.model_validate({**payload, "user_id": user_id})
    except ValidationError:
        return presentation
    if proposal_expired(proposal,datetime.now(timezone.utc)) or any(not proposal.week_start <= change.date <= proposal.week_end for change in proposal.changes):
        return presentation
    rows = []
    reasons = []
    for change in proposal.changes:
        values = [metric("原计划", change.before.distance_km, "km"),
                  metric("草案", change.after.distance_km, "km")]
        values = [value for value in values if value is not None]
        if change.before.distance_km is not None and change.after.distance_km is not None:
            delta=round(change.after.distance_km-change.before.distance_km,2)
            values.append(DisplayMetric(label="增加距离" if delta>=0 else "减少距离",value=abs(delta),unit="km"))
        if values:
            rows.append(DisplayRow(label=f"{change.date} · 计划 {change.plan_id}", metrics=values))
        reasons.append(f"{change.date} {change.before.main_type} → {change.after.main_type}：{change.reason}")
    current = presentation or CoachPresentation()
    block = ResponseBlock(type="training_proposal", id=f"proposal-{record.id}",
        title="待核对训练调整草案", evidence_ref=f"proposal:{record.id}", source_kind="proposal",
        source_label="当前账户已有调整草案（只读快照）", range_start=proposal.week_start,
        range_end=proposal.week_end, rows=rows,
        detail=(f"版本 {record.revision}。修改范围 {len(proposal.changes)} 堂课。"
                + " ".join(reasons[:4]) + "。打开正式复盘页面重新核对后再确认。")[:600])
    return current.model_copy(update={
        "blocks": [*current.blocks[:11], block],
        "actions": [PresentationAction(type="open_adaptive_proposal", proposal_id=record.id)],
    })
