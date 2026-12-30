"""Deterministic output contract. Never repairs a conflicting training decision."""
from collections import defaultdict
from datetime import date, timedelta
from math import isfinite
import re

from planner_core.enums import WorkoutMainTypeNormalized
from planner_core.utils.excel_parse import normalize_workout_main_type
from server.common.exceptions import BadRequestError
from server.schemas.ai_plan import AIPlanGenerateRequest, PLAN_TYPES, WEEKDAYS
from server.domain.structured_workout import TimeEnd, WorkoutSpecification, validate_prescription_totals
from pydantic import ValidationError
from server.services.ai_plan_context_service import _seconds
from server.services.ai_plan_calendar import plan_calendar


_EXACT_RAW_PLAN_TYPES = {item.upper() for item in PLAN_TYPES}


def split_disabled_workout_types(raw_values) -> tuple[set[str], set[WorkoutMainTypeNormalized]]:
    """Split disabled entries into exact raw PLAN_TYPES vs legacy normalized buckets.

    Prevents e.g. excluding `M` from blocking `Mixed`, `R` from blocking `I`,
    or `T2` from blocking `T1`, while preserving compatibility with legacy
    normalized bucket names in saved coach preferences.
    """
    raw_exact: set[str] = set()
    legacy_normalized: set[WorkoutMainTypeNormalized] = set()
    for value in raw_values or ():
        if not isinstance(value, str):
            continue
        cleaned = value.strip()
        if not cleaned:
            continue
        upper = cleaned.upper()
        if upper in _EXACT_RAW_PLAN_TYPES:
            raw_exact.add(upper)
        else:
            norm = normalize_workout_main_type(cleaned)
            if norm != WorkoutMainTypeNormalized.unknown:
                legacy_normalized.add(norm)
            else:
                try:
                    legacy_normalized.add(WorkoutMainTypeNormalized(cleaned.lower()))
                except ValueError:
                    pass
    return raw_exact, legacy_normalized


def is_disabled_workout_type(
    kind: str,
    disabled_raw: set[str],
    disabled_legacy: set[WorkoutMainTypeNormalized],
) -> bool:
    if not kind:
        return False
    if kind.strip().upper() in disabled_raw:
        return True
    if disabled_legacy and normalize_workout_main_type(kind) in disabled_legacy:
        return True
    return False


def validate_plan_constraints(output: dict, request: AIPlanGenerateRequest, disabled_types=()) -> None:
    def reject(message):
        raise BadRequestError('计划未通过约束检查：' + message, error_code='AI_PLAN_CONSTRAINT_VIOLATION')
    start = request.plan_start_date
    calendar = plan_calendar(start, request.plan_weeks, request.target_race_date)
    if calendar.error:
        reject(calendar.error)
    end = calendar.end
    if not isinstance(output.get('title'), str) or not output['title'].strip() or len(output['title']) > 128:
        reject('计划标题缺失或过长。')
    risks = output.get('risk_notes')
    if not isinstance(risks,list) or not risks or len(risks)>30 or any(not isinstance(item,str) or not item.strip() for item in risks):
        reject('风险提示必须为非空字符串列表。')
    if output.get('start_date') != start.isoformat() or output.get('end_date') != end.isoformat():
        reject('模型改变了计划起止日期。')
    if (output.get('target_race_date') or None) != (request.target_race_date.isoformat() if request.target_race_date else None):
        reject('模型改变了比赛日期。')
    target = output.get('target_result')
    if (target or None) != (request.target_result or None) and not (_seconds(target) and _seconds(target) == _seconds(request.target_result)):
        reject('模型改变了目标成绩。')
    expected_distance = request.target_distance.value if request.target_distance is not None else None
    if expected_distance is not None and output.get('target_distance') != expected_distance:
        reject('模型改变了目标距离。')
    if expected_distance is None and output.get('target_distance') not in (None, '', 'regular_training'):
        reject('无比赛目标的规律训练计划不应擅自设定比赛距离。')
    disabled_raw, disabled_legacy = split_disabled_workout_types([*request.excluded_workout_types, *disabled_types])
    by_day = defaultdict(list)
    high_dates = set()
    threshold_sessions = defaultdict(int)
    double_threshold_claims = set()
    versioned = output.get('prescription_version') == '1.0'
    if request.require_structured_prescription and not versioned:
        reject('当前请求要求结构化训练处方版本 1.0。')
    if output.get('prescription_version') not in (None, '1.0'):
        reject('训练处方版本未知。')
    for week_index, week in enumerate(output['weeks']):
        if not week['workouts']:
            reject('不能返回空训练周。')
        training_days = set()
        total_km = 0.0
        totals_for_week = []
        for workout in week['workouts']:
            try:
                day = date.fromisoformat(workout['date'])
            except (TypeError, ValueError, KeyError):
                reject('训练日期缺失或无效。')
            if not start <= day <= end or (day-start).days // 7 != week_index:
                reject('训练日期不属于请求的计划周。')
            kind = workout['main_type']
            km = workout.get('planned_distance_km')
            unestimated_distance = km is None and versioned and kind != 'Rest'
            if unestimated_distance:
                total_km = None
            elif isinstance(km, bool) or not isinstance(km, (int, float)) or not isfinite(km) or not 0 <= km <= 100:
                reject('训练距离必须是合理的有限非负数。')
            elif total_km is not None:
                total_km += km
            raw_structure = workout.get('structured_workout')
            if kind == 'Rest' and raw_structure is not None:
                reject('休息日不能包含跑步处方。')
            if versioned and kind != 'Rest' and raw_structure is None:
                reject('新版本非休息训练必须有结构化处方。')
            if kind != 'Rest' and raw_structure is None:
                totals_for_week.append(None)
            if raw_structure is not None:
                claimed_duration = workout.get('planned_duration_minutes')
                try:
                    spec = WorkoutSpecification.model_validate(raw_structure)
                    totals = validate_prescription_totals(spec,claimed_distance_km=km,
                        claimed_duration_minutes=claimed_duration,require_bounded_estimate=versioned)
                except (ValidationError,ValueError,TypeError):
                    reject('结构化热身、主课、恢复、放松、距离或时长不一致。')
                if unestimated_distance and (totals.distance_m.kind != 'UNKNOWN'
                        or not all(isinstance(step.end, TimeEnd) for step in spec.expanded_steps())):
                    reject('仅距离确实无法估算且所有分段都有明确时长的课程允许留空。')
                if unestimated_distance and claimed_duration is not None and abs(
                    float(claimed_duration) * 60 - totals.duration_s.lower
                ) > .01:
                    reject('纯定时课程的声明时长必须等于结构化分段时长。')
                if versioned and kind in {'REC','E','LSD','M'} and any(
                    step.kind == 'RUN' and step.intensity_zone in {'T1','T2','I','R'}
                    for step in spec.expanded_steps()
                ):
                    reject('轻松或稳态课的主课标签与质量分段冲突。')
                if versioned and kind in {'T1','T2','I','R'} and not any(
                    step.kind == 'RUN' and step.intensity_zone == kind for step in spec.expanded_steps()
                ):
                    reject('质量课缺少对应的明确主课强度区间。')
                for claim in (workout.get('quality_distance_km'),workout.get('high_intensity_distance_km')):
                    if claim is not None and (isinstance(claim,bool) or not isinstance(claim,(int,float)) or not isfinite(claim)
                            or totals.quality_distance_m.kind != 'EXACT'
                            or abs(claim*1000-totals.quality_distance_m.lower)>5):
                        reject('质量课距离与主课分段不一致或不可确定。')
                totals_for_week.append(totals)
            elif 'quality_distance_km' in workout or 'high_intensity_distance_km' in workout:
                reject('未提供完整分段时不能声明精确质量课距离。')
            if kind in {'T1','T2'}:
                threshold_sessions[day] += 1
            if re.search(r'(?<!不)(?<!非)双阈值', str(workout.get('planned_content',''))) and not re.search(r'不(?:做|采用|安排|建议|进行)双阈值',str(workout.get('planned_content',''))):
                double_threshold_claims.add(day)
            if kind == 'Rest':
                if km != 0:
                    reject('休息日不能安排跑量。')
            else:
                training_days.add(day)
                if WEEKDAYS[day.weekday()] in request.fixed_rest_days:
                    reject('训练与固定休息日冲突。')
                if is_disabled_workout_type(kind, disabled_raw, disabled_legacy):
                    reject('包含用户禁用的训练类型。')
                if not request.can_double_run and re.search(r'双跑|早晚各|上午.*下午|两次跑', workout['planned_content']):
                    reject('用户不允许双跑。')
                if kind in {'T1','T2','I','R','Mixed'}:
                    high_dates.add(day)
                budget = request.daily_available_minutes.get(WEEKDAYS[day.weekday()])
                duration = workout.get('planned_duration_minutes')
                if budget is not None and (isinstance(duration, bool) or not isinstance(duration, (int,float)) or not isfinite(duration) or duration <= 0):
                    reject('设置每日时间上限时，模型必须提供真实的计划时长字段。')
                if duration is not None and (isinstance(duration,bool) or not isinstance(duration,(int,float)) or not isfinite(duration) or not 0 < duration <= 600):
                    reject('计划时长不合理。')
            by_day[day].append(workout)
        if week.get('double_threshold_days') is not None:
            try:
                declared_days = {date.fromisoformat(value) for value in week['double_threshold_days']}
            except (TypeError,ValueError):
                reject('双阈值日期无效。')
            if any(not start<=day<=end or (day-start).days//7!=week_index for day in declared_days):
                reject('双阈值日期不属于本周。')
            double_threshold_claims.update(declared_days)
        claim_by_zone = week.get('intensity_distance_km')
        if claim_by_zone is not None:
            if (not isinstance(claim_by_zone,dict) or any(item is None for item in totals_for_week)
                    or any(zone not in {'REC','E','M','T1','T2','I','R','REST','UNKNOWN'} for zone in claim_by_zone)):
                reject('分段覆盖不完整或强度区间非法。')
            for zone,value in claim_by_zone.items():
                parts = [part.distance_m for item in totals_for_week for part in item.zones if part.zone==zone]
                if (isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(value)
                        or any(part.kind!='EXACT' for part in parts)
                        or abs(value*1000-sum(part.lower for part in parts))>5):
                    reject('距离口径的强度分布与结构化分段不一致。')
        time_claims = week.get('intensity_time_seconds')
        if time_claims is not None:
            if (not isinstance(time_claims,dict) or any(item is None for item in totals_for_week)
                    or any(zone not in {'REC','E','M','T1','T2','I','R','REST','UNKNOWN'} for zone in time_claims)):
                reject('分段覆盖不完整或时间口径区间非法。')
            for zone,value in time_claims.items():
                parts = [part.duration_s for item in totals_for_week for part in item.zones if part.zone==zone]
                if (isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(value)
                        or any(part.kind!='EXACT' for part in parts)
                        or abs(value-sum(part.lower for part in parts))>1):
                    reject('时间口径的强度分布与结构化分段不一致。')
        session_count = sum(item['main_type']!='Rest' for item in week['workouts'])
        for field,actual in (('training_days',len(training_days)),('training_sessions',session_count)):
            if field in week and (type(week[field]) is not int or week[field] != actual):
                reject('训练天数或训练次数与明细不一致。')
        if len(training_days) > request.available_training_days_per_week:
            reject('超过每周可训练天数。')
        summary = week.get('planned_distance_km')
        if total_km is None:
            if summary is not None:
                reject('课程距离未估算时，周总距离也必须留空。')
        elif isinstance(summary,bool) or not isinstance(summary,(int,float)) or not isfinite(summary) or abs(total_km-summary) > .1:
            reject('周跑量与每日明细不一致。')
    for day, items in by_day.items():
        if len(items) > (2 if request.can_double_run else 1) or (len(items)>1 and any(item['main_type']=='Rest' for item in items)):
            reject('同日课程数量与双跑约束冲突。')
        budget = request.daily_available_minutes.get(WEEKDAYS[day.weekday()])
        if budget is not None and sum(item.get('planned_duration_minutes',0) or 0 for item in items if item['main_type']!='Rest') > budget:
            reject('超过每日可用训练时间。')
    if any(threshold_sessions[day] != 2 for day in double_threshold_claims):
        reject('双阈值安排必须是同一日两次明确阈值课。')
    if any(day + timedelta(days=1) in high_dates for day in high_dates):
        reject('跨周也不得连续两天安排高强度。')
