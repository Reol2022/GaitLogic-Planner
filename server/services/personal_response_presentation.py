"""Deterministic Shadow Mode display. No model, clinical or plan authority."""
import re

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from server.agent.enums import AgentIntent, AgentRiskLevel
from server.agent.schemas import AgentNotice
from server.agent.trace import AgentTrace
from server.schemas.coach_agent import CoachQueryResponse
from server.schemas.coach_presentation import CoachPresentation, DisplayMetric, DisplayRow, ResponseBlock
from server.schemas.personal_training_response import PersonalResponseReport
from server.services.personal_training_response import assess_personal_response

STATUS = {"CANDIDATE": "候选观察", "SUPPORTED": "重复支持", "UNCERTAIN": "证据不一致",
          "INVALIDATED": "后续反例否定", "STALE": "已过期"}


def is_shadow_request(message: str) -> bool:
    # Use a narrowly-defined explicit analysis request. Mixed prescription,
    # medical, quotation and third-party questions retain their existing safety path.
    text = message.strip().rstrip("。？?！!").strip()
    return bool(re.fullmatch(
        r"(?:请|帮我)?(?:分析|查看|显示|重新评估|复盘)?(?:我的|我个人的|个人)?"
        r"(?:训练响应|个体训练响应|训练反应|训练响应特点|训练响应规律|个人训练特点|训练响应观察)"
        r"(?:分析|报告|怎么样|是什么|有哪些|如何)?", text))


def summary_text(hypothesis):
    values = hypothesis.summary_metrics
    metrics = (
        ("median_fatigue_change", "主观疲劳变化中位数", "（1–5 量表）", 1),
        ("median_completion_ratio", "阈值距离完成比中位数", "%", 100),
        ("median_completion_change", "完成率变化中位数", " 个百分点", 100),
        ("median_difference_s_per_km", "后半程配速差中位数", " s/km", 1),
    )
    for key, label, unit, factor in metrics:
        value = values.get(key)
        if isinstance(value, (int, float)):
            return f"{label} {value * factor:.2f}{unit}"
    groups = values.get("by_training_type") or {}
    return "；".join(f"{key} {value['sessions']}次 · RPE中位数{value['median_rpe']}"
                    for key, value in groups.items())


def shadow_presentation(report):
    blocks = []
    for hypothesis in report.hypotheses:
        support = sum(row.direction == "SUPPORT" for row in hypothesis.observations)
        oppose = sum(row.direction == "CONTRADICT" for row in hypothesis.observations)
        first = hypothesis.observations[0]
        evidence = first.evidence_refs[0]
        comparison = summary_text(hypothesis)
        detail = (f"{STATUS[hypothesis.status]}。{hypothesis.limitations[-1]} {comparison} "
                  f"来源示例：{', '.join(first.evidence_refs[:4])}。"
                  "可在洛教练记忆的训练响应观察中查看完整来源或停止使用。")
        blocks.append(ResponseBlock(type="evidence_card", id=f"shadow-{hypothesis.hypothesis_type}",
            title=hypothesis.statement, evidence_ref=evidence, source_kind="deterministic",
            source_label="个人训练日志与观察 · Shadow Mode",
            range_start=hypothesis.observation_window["start"], range_end=hypothesis.observation_window["end"],
            rows=[DisplayRow(label="可比较样本", metrics=[DisplayMetric(label="总数", value=hypothesis.sample_count, unit="count"),
                  DisplayMetric(label="支持", value=support, unit="count"), DisplayMetric(label="反对", value=oppose, unit="count")])],
            detail=detail[:600]))
    return CoachPresentation(blocks=blocks)


def render_answer(report):
    if report.status == "DISABLED":
        return "个人训练响应观察尚未启用。你可以在洛教练记忆中启用后重新请求分析。"
    if not report.hypotheses:
        return "当前训练阶段缺少足够明确的可比较记录，暂时无法形成个人训练响应观察。已记录的训练和正式目标保持原状。"
    lines = [f"截至 {report.as_of}，当前阶段的个体训练响应观察如下。"]
    for item in report.hypotheses:
        previous = f"（上次 {STATUS[item.previous_status]}）" if item.previous_status and item.previous_status != item.status else ""
        summary = summary_text(item)
        lines.append(f"- {item.statement}：{STATUS[item.status]}，{item.sample_count} 个可比较样本。{summary}{previous}")
    lines.append("这些是 Shadow Mode 的描述性观察，不能证明因果关系，也不能直接用于训练处方。你可在洛教练记忆中查看证据或纠正观察。")
    return "\n".join(lines)


def shadow_response(db, settings, request, now):
    report = PersonalResponseReport(as_of=now.date(), status="DISABLED")
    degraded = False
    if settings.runner_memory_enabled:
        try:
            # The isolated read does not commit or mutate the conversation transaction.
            with Session(bind=db.get_bind()) as read_db:
                report = assess_personal_response(read_db, request.user_id, now.date())
        except SQLAlchemyError:
            report = PersonalResponseReport(as_of=now.date(), status="INSUFFICIENT_DATA",
                                           limitations=["当前数据读取失败，未生成观察。"])
            degraded = True
    answer = "训练响应数据暂不可读取，请稍后重试。" if degraded else render_answer(report)
    return CoachQueryResponse(request_id=request.request_id, trace_id=AgentTrace(request_id=request.request_id).trace_id,
        status="DEGRADED" if degraded else "SUCCEEDED", intent=AgentIntent.PERSONAL_TRAINING_ANALYSIS,
        answer=answer, risk_level=AgentRiskLevel.UNKNOWN, provider_status="NOT_CALLED", generated_at=now,
        limitations=[AgentNotice(code="SHADOW_OBSERVATION_ONLY", message="仅供观察与人工审阅，不能用于处方决策。")],
        presentation=shadow_presentation(report), shadow_observation=True,
        personal_response_shadow=report)
