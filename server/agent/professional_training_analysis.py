"""Gilo renderers; deterministic metric computation is shared by the domain."""
from server.domain.workout_intelligence import analyze_workout, compare_recorded_sessions, linked_activity_summaries, positive  # noqa: F401


def render_distance_fact(context):
    data = context.recent_training or {}
    summary = data.get("summary") or {}
    expected = context.analysis_profile or {}
    value = summary.get("total_distance_km")
    same_range = data.get("range_start") == expected.get("start_date") and data.get("range_end") == expected.get("end_date")
    distance_issues = any("total_distance_km" in issue.get("affected_metrics", ())
                          and issue.get("code") != "TRAINING_DETAILS_TRUNCATED" for issue in data.get("fact_issues", ()))
    if (not same_range or not data.get("range_start") or not data.get("range_end")
            or data.get("data_status") in {"NOT_FOUND", "UNKNOWN"}
            or distance_issues or summary.get("unresolved_activity_count")
            or positive(value) is None):
        return "目前没有足够完整的已入库训练记录来确认这个区间的跑量，不能按 0 公里算。"
    answer = f'{data["range_start"]} 至 {data["range_end"]}，已入库且有距离的训练记录合计 {value:g} 公里。'
    freshness = data.get("freshness") or {}
    if freshness.get("data_freshness") in {"STALE", "UNKNOWN"}:
        answer += " 这不是设备已同步到最新的证明。"
    return answer


def render_available_workouts(context, *, chinese: bool) -> str | None:
    lines = []
    for item in analysis_scopes(context):
        values = {metric["metric_id"]: metric["value"] for metric in item["metrics"]}
        if not values:
            continue
        details = []
        for key, metric_name, unit in (
            ("distance_km", "距离" if chinese else "Distance", "km"),
            ("timer_time_seconds" if "timer_time_seconds" in values else "duration_seconds", "用时" if chinese else "Time", "s"),
            ("average_pace_seconds_per_km" if "average_pace_seconds_per_km" in values else "timer_pace",
             "平均配速" if chinese else "Average pace", "s/km"),
            ("average_heart_rate_bpm", "平均心率" if chinese else "Average heart rate", "bpm"),
            ("work_segment_count", "已确认主训练分段" if chinese else "Verified work segments", ""),
            ("work_pace", "主训练综合配速" if chinese else "Combined work pace", "s/km"),
        ):
            if key in values:
                details.append(f"{metric_name} {values[key]:g} {unit}".strip())
        if not details:
            continue
        half = values.get("second_minus_first_half_pace")
        if half is not None:
            if chinese:
                details.append(f"后半程每公里{'慢' if half > 0 else '快'} {abs(half):g} 秒" if half else "前后半程配速相同")
            else:
                details.append(f"Second half {'slower' if half > 0 else 'faster'} by {abs(half):g} s/km" if half else "Identical half paces")
        label = ("日志汇总" if chinese else "Log summary") if item["scope"] == "WORKOUT_LOG_SUMMARY" else ("活动" if chinese else "Activity")
        lines.append(f'- {label} {item["source_ref"]}：' + "；".join(details))
    if not lines and context.analysis_task == "TODAY_WORKOUT_ANALYSIS":
        recent = context.recent_training or {}
        expected = (context.analysis_profile or {}).get("start_date")
        for item in recent.get("items", [])[:3]:
            if not expected or item.get("date") != expected:
                continue
            km, seconds = positive(item.get("distance_km")), positive(item.get("duration_seconds"))
            if km or seconds:
                label = "已记录训练" if chinese else "Recorded workout"
                parts = [part for part in (f"{km:g} km" if km else "", f"{seconds:g} s" if seconds else "") if part]
                lines.append(f'- {label} {item["date"]}：' + "；".join(parts))
    if not lines:
        return None
    lead = "可确认的实际训练表现：" if chinese else "Available recorded workout facts:"
    tail = ("仅依据已入库的记录；不能据此确认未记录的分段、恢复程度或训练效果。"
            if chinese else "These are stored facts, not proof of unrecorded splits, recovery, or fitness changes.")
    if any(item.get("linked_activity_summaries") for item in context.training_analysis):
        lines.append("关联活动分别列出；不能按顺序判定热身、主课或放松，也不合并分段。"
                     if chinese else "Linked activities are separate; their order does not identify training roles or combine laps.")
    if any("LINKED_ACTIVITY_SUMMARIES_LIMITED" in item.get("limitations", ()) for item in context.training_analysis):
        lines.append("这里只列出部分关联活动。" if chinese else "Only some linked activities are shown.")
    return "\n".join([lead, *lines, tail])


def analysis_scopes(context):
    for item in context.training_analysis:
        yield item
        yield from item.get("linked_activity_summaries", ())
