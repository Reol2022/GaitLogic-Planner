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
    if freshness.get("data_freshness") != "FRESH":
        answer += " 这不是设备已同步到最新的证明。"
    return answer


def render_actual_workout_fact(context) -> str:
    """Describe the requested day's stored execution, never its planned type."""
    data = context.recent_training or {}
    profile = context.analysis_profile or {}
    day = profile.get("start_date")
    if (not day or day != profile.get("end_date") or day != data.get("range_start")
            or day != data.get("range_end") or data.get("data_status") == "UNKNOWN"):
        return "暂时无法读取这一天的实际训练记录，不能确认跑了什么。"

    freshness = data.get("freshness") or {}
    summary = data.get("summary") or {}
    unresolved = summary.get("unresolved_activity_count", 0)
    stored = [row for row in data.get("items", []) if row.get("date") == day]
    if not stored:
        if unresolved:
            return f"{day} 尚无已确认的实际训练记录；有设备活动待关联或导入，不能判断为没跑。"
        if data.get("data_status") == "NOT_FOUND" and freshness.get("data_freshness") != "FRESH":
            return f"{day} 暂无已入库的实际训练记录，设备同步新鲜度未确认，不能判断为没跑。"
        if data.get("data_status") == "NOT_FOUND":
            return f"{day} 暂无已入库的实际训练记录；这不等于确认当天没跑。"
        return f"{day} 的实际训练明细不完整，暂时无法确认跑了什么。"

    lines = [f"{day} 的已入库实际训练："]
    for row in stored:
        actual_type = row.get("actual_training_type")
        confirmed = row.get("actual_type_confirmation") in {"USER_CONFIRMED", "PROVIDER_DECLARED"}
        label = actual_type if confirmed and actual_type and actual_type.lower() != "unknown" else "训练类型未确认"
        distance = positive(row.get("distance_km"))
        pace = positive(row.get("average_pace_seconds_per_km"))
        parts = [label]
        if distance is not None:
            parts.append(f"{distance:g} 公里")
        if pace is not None:
            minutes, seconds = divmod(int(pace), 60)
            parts.append(f"均配 {minutes}:{seconds:02d}/km")
        duration = positive(row.get("duration_seconds"))
        if duration is not None:
            hours, remainder = divmod(int(duration), 3600)
            minutes, seconds = divmod(remainder, 60)
            parts.append(f"用时 {hours}:{minutes:02d}:{seconds:02d}")
        heart_rate = positive(row.get("average_heart_rate"))
        if heart_rate is not None:
            parts.append(f"平均心率 {heart_rate:g} bpm")
        lines.append("- " + "；".join(parts))
    if not data.get("details_complete") or (summary.get("total_sessions") or 0) > len(stored):
        lines.append("这里只列出已读取的部分训练记录。")
    if unresolved:
        lines.append("另有设备活动待关联或导入。")
    if freshness.get("data_freshness") != "FRESH":
        lines.append("设备同步新鲜度未确认，可能还有活动未入库。")
    return "\n".join(lines)


def render_plan_fact(context, *, target_day=None) -> str:
    plan = context.today_workout or {}
    day = target_day or (context.analysis_profile or {}).get("start_date")
    if not day or day != plan.get("date"):
        return "暂时无法核对该日的正式课表。"
    status = plan.get("workout_status")
    sessions = plan.get("sessions") or []
    if len(sessions) > 1:
        lines = [f"{day} 的正式课表共 {len(sessions)} 堂："]
        for item in sessions:
            label = item.get("title") or ("休息" if item.get("training_type") == "rest" else "已安排训练")
            parts = [label, item.get("distance_or_duration_target"), item.get("pace_target")]
            lines.append(f"- 第 {item['session_index']} 堂：" + "；".join(x for x in parts if x))
        return "\n".join(lines)
    if status == "PLANNED":
        details = [plan.get(x) for x in ("distance_or_duration_target", "pace_target", "heart_rate_target")]
        title = plan.get("title") or plan.get("training_type") or "已安排训练"
        return f"{day} 的正式课表：{'；'.join([title, *(x for x in details if x)])}。"
    if status == "REST_DAY":
        return f"{day} 的正式课表安排为休息日；这不表示当天没有实际训练。"
    if status in {"NO_PLAN", "CYCLE_NOT_ACTIVE"}:
        return f"{day} 没有可用的正式课表。"
    return f"暂时无法核对 {day} 的正式课表。"


def _period_total(data):
    summary = data.get("summary") or {}
    if data.get("data_status") in {"UNKNOWN", "NOT_FOUND"} or not data.get("range_start") or not data.get("range_end"):
        return None
    if any("total_distance_km" in issue.get("affected_metrics", ()) and
           issue.get("code") not in {"TRAINING_DETAILS_TRUNCATED", "UNRESOLVED_ACTIVITIES"}
           for issue in data.get("fact_issues") or []):
        return None
    return positive(summary.get("total_distance_km"))


def render_period_review(context) -> str:
    data = context.recent_training or {}
    profile = context.analysis_profile or {}
    start, end = profile.get("start_date"), profile.get("end_date")
    if not start or (start, end) != (data.get("range_start"), data.get("range_end")):
        return "暂时无法核对所问区间的训练量与关键课。"
    total = _period_total(data)
    if total is None:
        return f"{start} 至 {end}：没有足够的已入库距离证据确认跑量，不能当作 0 公里。"
    summary = data.get("summary") or {}
    count = summary.get("total_sessions")
    lines = [f"{start} 至 {end}：已入库且有距离的训练记录合计 {total:g} 公里。"]
    if isinstance(count, int):
        lines.append(f"该窗口共有 {count} 堂已记录训练，不等同于设备活动条数。")
    if profile.get("comparison_requested"):
        earlier = profile.get("comparison_period") or {}
        base = _period_total(earlier)
        if base is None:
            lines.append("此前等长区间缺少可核对总量，暂不比较。")
        elif any((item.get("summary") or {}).get("unresolved_activity_count")
                 or (item.get("freshness") or {}).get("data_freshness") != "FRESH"
                 for item in (data, earlier)):
            lines.append(f"此前 {earlier['range_start']} 至 {earlier['range_end']} 已记录 {base:g} 公里；"
                         "存在待关联活动或同步状态未确认，不判断完整跑量变化。")
        else:
            delta = total - base
            lines.append(f"此前 {earlier['range_start']} 至 {earlier['range_end']} 已记录 {base:g} 公里；"
                         f"本期已记录跑量差值为 {delta:+.2f} 公里。")
    key = summary.get("completed_key_sessions")
    if isinstance(key, int) and summary.get("key_session_count_status") == "COMPLETE":
        lines.append(f"按已记录的实际训练分类，关键课 {key} 堂。")
    elif isinstance(key, int) and key > 0:
        lines.append(f"目前识别出 {key} 堂关键课；实际分类不全，不能确认完整次数。")
    else:
        lines.append("关键课次数尚无法确认；未识别到关键课不等于没有做强度训练。")
    candidates = [(item.get("date"), positive(item.get("distance_km")))
                  for item in (data.get("review_candidates") or [])[:3]]
    visible = [f"{day} {km:g} 公里" for day, km in candidates if day and km is not None]
    if visible:
        lines.append("建议优先回看：" + "、".join(visible) + "。这是复盘候选，不是强度判定。")
    if summary.get("unresolved_activity_count"):
        lines.append("另有设备活动待关联，未计入上面的已入库跑量。")
    if (data.get("freshness") or {}).get("data_freshness") != "FRESH":
        lines.append("同步新鲜度未确认；以上以已入库记录为准。")
    return "\n\n".join(lines)


def _clock_time(seconds):
    minutes, seconds = divmod(round(seconds), 60)
    if minutes < 60:
        return f"{minutes}:{seconds:02d}"
    return f"{minutes // 60}:{minutes % 60:02d}:{seconds:02d}"


def _linked_pace_summary(children):
    # Only compare like distances within a single log. These remain separate
    # device activities and cannot establish a repetition count or their roles.
    groups = {}
    for child in children:
        values = {metric["metric_id"]: metric["value"] for metric in child["metrics"]}
        km = positive(values.get("distance_km"))
        pace = positive(values.get("average_pace_seconds_per_km"))
        if km and pace and km >= 1:
            groups.setdefault(round(km, 1), []).append(pace)
    if not groups:
        return None
    distance, paces = max(groups.items(), key=lambda item: len(item[1]))
    if len(paces) < 2:
        return None
    return (f"其中 {len(paces)} 条活动各约 {distance:g} 公里，"
            f"平均配速在 {_clock_time(min(paces))}–{_clock_time(max(paces))}/km 之间，"
            f"最快和最慢相差约 {round(max(paces) - min(paces))} 秒/公里。")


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
                value = values[key]
                if chinese and unit in {"s", "s/km"}:
                    details.append(f"{metric_name} {_clock_time(value)}" + ("/km" if unit == "s/km" else ""))
                else:
                    if chinese and unit == "km" and value >= 0.01:
                        value = round(value, 2)
                    details.append(f"{metric_name} {value:g} {unit}".strip())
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
    lead = "已记录的训练详情" if chinese else "Available recorded workout facts:"
    if chinese and len(context.training_analysis) == 1:
        comparison = _linked_pace_summary(context.training_analysis[0].get("linked_activity_summaries", []))
        if comparison:
            lead = comparison + "这些记录可以比较配速，但无法单独确认组间恢复或计划完成度。\n\n" + lead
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
