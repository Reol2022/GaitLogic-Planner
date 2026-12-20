"""Deterministic candidate rules; thresholds are engineering review gates."""
from datetime import date, datetime, timezone
from hashlib import sha256
import json
from statistics import median

from server.schemas.personal_training_response import PersonalResponseHypothesis, ResponseObservation

LABELS = {
    "long_run_recovery": "长距离后主观疲劳上升",
    "threshold_completion": "阈值课的计划质量距离完成接近目标",
    "consecutive_load_fatigue": "连续较高记录负荷后主观疲劳上升",
    "weekly_volume_completion": "较上周跑量增加时计划完成率下降",
    "race_pacing": "同距离设备赛事后半程配速变慢",
    "workout_type_feedback": "不同已确认课型的主观反馈对比",
}
# Sample count, minimum span, maximum age of newest observation, support fraction.
# These are initial product parameters, not calibrated statistics.
RULES = {
    "long_run_recovery": (4, 14, 28, .75),
    "threshold_completion": (4, 14, 28, .75),
    "consecutive_load_fatigue": (4, 14, 28, .75),
    "weekly_volume_completion": (4, 21, 28, .75),
    "race_pacing": (4, 28, 60, .75),
    "workout_type_feedback": (6, 14, 28, .75),
}
COMMON_LIMITATIONS = [
    "时间关联不能证明因果关系。样本门槛为未经科学校准的工程候选参数。",
    "天气、路线、生活压力、睡眠和设备采集条件可能影响结果，未完成混杂因素控制。",
    "仅供观察与人工审阅，不能修改训练目标、强度、当前状态或安全决策。",
]


def _supported(rows, minimum, span, fraction):
    if len(rows) < minimum or (rows[-1].date - rows[0].date).days < span:
        return False
    positive = sum(row.direction == "SUPPORT" for row in rows)
    negative = sum(row.direction == "CONTRADICT" for row in rows)
    return positive / len(rows) >= fraction and negative <= 1


def _summaries(kind, rows):
    if kind == "workout_type_feedback":
        groups = {}
        for key in sorted({row.values["training_type"] for row in rows}):
            group = [row for row in rows if row.values["training_type"] == key]
            groups[key] = {"sessions": len(group),
                           "median_rpe": median(row.values["session_rpe"] for row in group),
                           "median_distance_km": round(median(row.values["actual_distance_km"] for row in group), 2)}
        return {"by_training_type": groups}
    key = {"long_run_recovery": "fatigue_change", "threshold_completion": "completion_ratio",
           "consecutive_load_fatigue": "fatigue_change", "race_pacing": "difference_s_per_km"}.get(kind)
    if key and all(key in row.values for row in rows):
        return {f"median_{key}": round(median(row.values[key] for row in rows), 4)}
    if kind == "weekly_volume_completion":
        return {"median_completion_change": round(median(
            row.values["current_completion_fraction"] - row.values["prior_completion_fraction"] for row in rows), 4)}
    return {}


def evaluate_hypothesis(kind: str, samples: list[ResponseObservation], *, today: date,
                        conditions: dict, limitations: list[str], evaluated_at: datetime | None = None):
    if not samples:
        return None
    rows = sorted(samples, key=lambda row: (row.date, row.evidence_refs))
    minimum, span, max_age, fraction = RULES[kind]
    status = "CANDIDATE"
    contradicting = [row for row in rows if row.direction == "CONTRADICT"]
    supporting = [row for row in rows if row.direction == "SUPPORT"]
    if (today - rows[-1].date).days > max_age:
        status = "STALE"
    elif kind == "workout_type_feedback":
        status = "CANDIDATE"
    elif _supported(rows, minimum, span, fraction):
        status = "SUPPORTED"
    elif len(rows) >= minimum or contradicting:
        status = "UNCERTAIN"
        # A previously supported chronological prefix can be contradicted by later data.
        if len(contradicting) >= 2 and any(
            _supported(rows[:i], minimum, span, fraction) for i in range(minimum, len(rows))
        ):
            status = "INVALIDATED" if len(contradicting) >= len(supporting) else "UNCERTAIN"
    evidence = lambda items: sorted({ref for item in items for ref in item.evidence_refs})
    signature = json.dumps([kind, conditions, [row.model_dump(mode="json") for row in rows]],
                           ensure_ascii=False, sort_keys=True)
    return PersonalResponseHypothesis(hypothesis_type=kind, statement=LABELS[kind], status=status,
        sample_count=len(rows), supporting_evidence_refs=evidence(supporting),
        contradicting_evidence_refs=evidence(contradicting),
        observation_window={"start": rows[0].date, "end": rows[-1].date},
        conditions={**conditions, "minimum_samples": minimum, "minimum_span_days": span,
                    "maximum_observation_age_days": max_age, "support_fraction_gate": fraction},
        limitations=[*COMMON_LIMITATIONS, *limitations], observations=rows, summary_metrics=_summaries(kind, rows),
        last_evaluated_at=evaluated_at or datetime.now(timezone.utc),
        evaluation_id=sha256(signature.encode()).hexdigest()[:24])
