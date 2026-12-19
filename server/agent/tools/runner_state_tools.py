from __future__ import annotations

from server.agent.enums import AgentIntent
from server.agent.schemas import AgentContext, AgentNotice
from server.agent.tool import AgentTool
from server.agent.tools.dependencies import CoachAgentToolDependencies
from server.agent.tools.schemas import (
    AgentDataQualityRead,
    AgentEvidenceRead,
    EmptyToolInput,
    RunnerStateHistoryInput,
    RunnerStateHistoryItem,
    RunnerStateHistoryOutput,
    RunnerStateToolOutput,
    TrainingDataStatus,
)

_INTENTS = (
    AgentIntent.TODAY_RECOMMENDATION,
    AgentIntent.WEEKLY_REVIEW,
    AgentIntent.EXPLAIN_RUNNER_STATE,
    AgentIntent.GENERAL_TRAINING_QUESTION,
    AgentIntent.PERSONAL_TRAINING_ANALYSIS,
    AgentIntent.PLAN_ADJUSTMENT_ANALYSIS,
    AgentIntent.PERSONAL_TRAINING_STATUS,
)

_LIMITATION_MESSAGES_ZH = {
    'load_risk_is_not_recovery_clearance': '训练规则风险不等于恢复充分，也不代表适合继续强度训练。',
    'actual_intensity_evidence_incomplete': '部分已完成训练缺少实际类型。关键课与高强度次数仅统计已识别的记录。',
    "intensity_distance_uses_main_workout_type": "强度距离按训练主类型统计。",
    "composite_workout_intensity_segments_not_split": "复合训练暂时无法可靠拆分强度分段。",
    "high_intensity_composite_segments_use_main_workout_type": "复合训练的高强度判断使用主训练类型。",
    "training_phase_unavailable_no_structured_cycle_phase": "训练周期缺少结构化阶段信息，暂时无法判断当前训练阶段。",
    "recovery_day_fatigue_rule_disabled_v1": "当前版本尚未启用基于无恢复日与疲劳组合的判断规则。",
    "near_zero_volume_baseline_cutoff_not_defined": "当前版本尚未定义接近零跑量基线的统一判定阈值。",
    "days_since_last_quality_session_unavailable": "最近一次关键训练课的日期暂无可用数据。",
    "rpe_incomplete_7d": "近 7 天部分训练缺少主观用力程度（RPE）记录。",
    "rpe_incomplete_28d": "近 28 天部分训练缺少主观用力程度（RPE）记录。",
}

_RECOVERY_LIMITATION_MESSAGES = {
    "recovery_data_unavailable": "当前没有可用的恢复数据。",
    "recovery_data_stale": "最近一次恢复数据已过期，请先同步设备或补充主观感受。",
}

_RECOVERY_FIELD_LABELS = {
    "sleep_duration_minutes": "睡眠时长",
    "hrv_value": "HRV",
    "resting_heart_rate_bpm": "静息心率",
    "sleep_score": "睡眠评分",
    "average_stress": "压力",
    "max_stress": "最高压力",
    "body_battery_end": "Body Battery",
    "respiration_rate": "呼吸率",
    "pulse_ox": "血氧",
}


def _value(value: object) -> str:
    return str(getattr(value, "value", value))


def _notice(code: str, message: str) -> AgentNotice:
    return AgentNotice(code=code, message=message[:300])


def _limitation_message(value: str) -> str:
    if value in _LIMITATION_MESSAGES_ZH:
        return _LIMITATION_MESSAGES_ZH[value]
    if value.startswith("rpe_incomplete_"):
        return "部分训练缺少主观用力程度（RPE）记录。"
    if value.startswith("heart_rate_incomplete_"):
        return "部分训练缺少心率记录。"
    if value.startswith("completion_rate_") and "no_planned_sessions" in value:
        return "当前统计窗口没有可用的计划训练数据。"
    return "当前存在一项尚未支持中文说明的分析限制。"


class GetRunnerStateTool(AgentTool):
    independent_read = True
    name = "get_runner_state"
    description = (
        "Read the authenticated runner's current deterministic state summary. "
        "Garmin per-activity scores, if present, are supplemental: never combine them with sRPE, "
        "treat them as Garmin acute load, or use them as clearance or injury probabilities."
    )
    input_model = EmptyToolInput
    output_model = RunnerStateToolOutput
    allowed_intents = _INTENTS
    provided_fact_domains = (
        "training_load",
        "recent_intensity",
        "recovery",
        "subjective_fatigue",
    )

    def __init__(self, dependencies: CoachAgentToolDependencies, *, evidence_limit: int = 5) -> None:
        self.dependencies = dependencies
        self.evidence_limit = evidence_limit

    def execute(self, arguments: EmptyToolInput, context: AgentContext) -> RunnerStateToolOutput:
        del arguments
        from datetime import datetime
        from sqlalchemy.orm import Session
        from server.schemas.smart_sync import SyncFreshness
        read_started_at = datetime.utcnow()
        snapshot = self.dependencies.current_runner_state(context.user_id)
        quality = snapshot.data_quality
        level = _value(quality.data_quality_level)
        data_status = (
            TrainingDataStatus.UNKNOWN
            if level == "NONE"
            else TrainingDataStatus.PARTIAL
            if level in {"LOW", "MEDIUM"} or quality.missing_fields
            else TrainingDataStatus.AVAILABLE
        )
        evidence = []
        for section in (snapshot.volume_trend, snapshot.training_consistency, snapshot.fatigue):
            for item in (section.evidence if section is not None else [])[: self.evidence_limit]:
                evidence.append(AgentEvidenceRead.model_validate(item.model_dump()))
        risk_rank = {"INFO": 1, "WARNING": 2, "ATTENTION": 3}
        highest = max(
            (_value(flag.severity) for flag in snapshot.risk_flags),
            key=lambda item: risk_rank.get(item, 0),
            default=None,
        )
        risk_level = {
            "INFO": "LOW",
            "WARNING": "MODERATE",
            "ATTENTION": "HIGH",
        }.get(highest, "UNKNOWN" if level == "NONE" else "LOW")
        overall_state = _value(snapshot.fatigue.state) if snapshot.fatigue else "UNKNOWN"
        metrics = {
            **snapshot.recent_training.model_dump(mode="json"),
            "recovery_as_of_date": (
                snapshot.recovery.as_of_date.isoformat() if snapshot.recovery.as_of_date else None
            ),
            "recovery_freshness": snapshot.recovery.freshness,
            "recovery_source": snapshot.recovery.source,
            "recovery_available_fields": ",".join(
                sorted(
                    field
                    for field in _RECOVERY_FIELD_LABELS
                    if getattr(snapshot.recovery, field, None) is not None
                )
            ),
            "recovery_missing_fields": ",".join(snapshot.recovery.missing_fields),
            "sleep_duration_minutes": snapshot.recovery.sleep_duration_minutes,
            "sleep_score": snapshot.recovery.sleep_score,
            "resting_heart_rate_bpm": snapshot.recovery.resting_heart_rate_bpm,
            "hrv_value": snapshot.recovery.hrv_value,
            "hrv_metric": snapshot.recovery.hrv_metric,
            "average_stress": snapshot.recovery.average_stress,
            "body_battery_end": snapshot.recovery.body_battery_end,
            "subjective_fatigue": snapshot.recovery.subjective_fatigue,
            "leg_feeling": snapshot.recovery.leg_feeling,
            "hard_distance_ratio_7d": snapshot.intensity.hard_distance_ratio_7d,
            "hard_distance_ratio_28d": snapshot.intensity.hard_distance_ratio_28d,
            "quality_sessions_7d": snapshot.intensity.quality_sessions_7d,
            "days_since_last_quality_session": snapshot.intensity.days_since_last_quality_session,
            "volume_trend": _value(snapshot.volume_trend.state) if snapshot.volume_trend else "UNKNOWN",
            "training_consistency": (
                _value(snapshot.training_consistency.state)
                if snapshot.training_consistency
                else "UNKNOWN"
            ),
            "training_phase": _value(snapshot.inferred_state.training_phase),
        }
        limitations = [
            _notice("RUNNER_STATE_LIMITATION", _limitation_message(item))
            for item in dict.fromkeys([
                *quality.limitations,
                *(snapshot.inference_metadata.limitations if snapshot.inference_metadata else []),
            ])
        ]
        limitations.extend(
            _notice(
                "RECOVERY_DATA_LIMITATION",
                _RECOVERY_LIMITATION_MESSAGES.get(item, "恢复数据存在暂不可用的设备指标。"),
            )
            for item in snapshot.recovery.limitations[:10]
        )
        limitations = list({(item.code, item.message): item for item in limitations}.values())[:20]
        if snapshot.recovery.missing_fields:
            limitations.append(
                _notice(
                    "RECOVERY_DATA_INCOMPLETE",
                    "恢复数据部分缺失："
                    + "、".join(
                        _RECOVERY_FIELD_LABELS.get(item, "设备指标")
                        for item in snapshot.recovery.missing_fields[:10]
                    ),
                )
            )
        provenance = None
        if isinstance(getattr(self.dependencies, 'db', None), Session):
            from server.services.garmin_smart_sync_service import status
            try:
                with Session(bind=self.dependencies.db.get_bind()) as fresh_db:
                    provenance = status(fresh_db, context.user_id, 'all', include_stored_when_disabled=True)
                provenance.facts_read_at = read_started_at
                if any(stamp and stamp > read_started_at for stamp in provenance.last_success_by_scope.values()):
                    provenance.data_freshness = 'UNKNOWN'
                    provenance.note = 'Sync completed after this state read started; repeat to read updated facts.'
            except Exception:
                provenance = SyncFreshness(status='CHECK_UNAVAILABLE', scope='all', facts_read_at=read_started_at)
            if provenance.data_freshness != 'FRESH':
                if data_status == TrainingDataStatus.AVAILABLE:
                    data_status = TrainingDataStatus.PARTIAL
                limitations.insert(0, _notice('SYNC_FACTS_INCOMPLETE',
                    '训练或恢复同步尚未确认足够新；当前规则风险只适用于已读取的事实，不代表恢复充分。'))
        return RunnerStateToolOutput(
            native_training_load=snapshot.native_training_load,
            sync_provenance=provenance,
            data_status=data_status,
            as_of_date=snapshot.identity.calculation_window_end,
            overall_state=overall_state,
            risk_level=risk_level,
            data_quality=AgentDataQualityRead(
                level=level,
                completeness=quality.confidence,
                missing_fields=quality.missing_fields[:30],
            ),
            metrics=metrics,
            evidence=evidence[: self.evidence_limit * 3],
            warnings=[
                _notice(f"RISK_{_value(flag.code)}", flag.message)
                for flag in snapshot.risk_flags[:20]
            ],
            limitations=limitations[:20],
            overall_readiness=(snapshot.inference_metadata.overall_readiness if snapshot.inference_metadata else None),
            domain_readiness=(snapshot.inference_metadata.domain_readiness if snapshot.inference_metadata else []),
            hard_blockers=(snapshot.inference_metadata.hard_blockers if snapshot.inference_metadata else []),
            data_limitations=(snapshot.inference_metadata.data_limitations if snapshot.inference_metadata else []),
            capability_limitations=(snapshot.inference_metadata.capability_limitations if snapshot.inference_metadata else []),
        )


class GetRunnerStateHistoryTool(AgentTool):
    independent_read = True
    name = "get_runner_state_history"
    description = "Read bounded saved runner-state summaries without loading snapshot payloads."
    input_model = RunnerStateHistoryInput
    output_model = RunnerStateHistoryOutput
    allowed_intents = (
        AgentIntent.WEEKLY_REVIEW,
        AgentIntent.EXPLAIN_RUNNER_STATE,
        AgentIntent.PERSONAL_TRAINING_ANALYSIS,
        AgentIntent.PLAN_ADJUSTMENT_ANALYSIS,
    )
    provided_fact_domains = ("training_load", "recovery")

    def __init__(self, dependencies: CoachAgentToolDependencies, *, history_limit: int = 7) -> None:
        self.dependencies = dependencies
        self.history_limit = history_limit

    def execute(
        self, arguments: RunnerStateHistoryInput, context: AgentContext
    ) -> RunnerStateHistoryOutput:
        limit = min(arguments.limit, self.history_limit)
        response = self.dependencies.runner_state_history(context.user_id, limit)
        items = [
            RunnerStateHistoryItem(
                snapshot_id=item.id,
                captured_at=item.created_at,
                trigger_type=_value(item.trigger_type),
                overall_state=item.fatigue_state or "UNKNOWN",
                risk_level="LOW" if item.risk_flag_count == 0 else "UNKNOWN",
                selected_metrics={
                    "distance_7d_km": item.distance_7d_km,
                    "distance_28d_km": item.distance_28d_km,
                    "volume_trend": item.volume_trend,
                    "training_consistency": item.training_consistency,
                    "training_phase": item.training_phase,
                    "risk_flag_count": item.risk_flag_count,
                },
                data_quality=item.data_completeness,
            )
            for item in response.items[:limit]
        ]
        limitations = []
        if any(item.risk_level == "UNKNOWN" for item in items):
            limitations.append(
                _notice(
                    "HISTORY_RISK_SEVERITY_UNAVAILABLE",
                    "历史摘要只保存风险标记数量，不包含风险严重程度，因此系统不会推测其等级。",
                )
            )
        return RunnerStateHistoryOutput(
            data_status=(TrainingDataStatus.AVAILABLE if items else TrainingDataStatus.NOT_FOUND),
            items=items,
            trend_summary=(
                f"已按保存时间倒序返回 {len(items)} 条历史快照。"
                if items
                else None
            ),
            limitations=limitations,
        )
