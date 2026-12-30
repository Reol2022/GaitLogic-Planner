"""Authenticated Gilo admission to the shared AI Plan draft workflow."""
import re
from datetime import date, datetime, timedelta
from uuid import uuid4

from sqlalchemy.orm import Session

from planner_core.enums import AIPlanIntensityStyle, RaceDistance
from server.agent.coach_analysis_task import is_non_owner_training_subject
from server.agent.enums import AgentIntent, AgentRiskLevel
from server.agent.turn_io import check_turn_cancelled
from server.common.exceptions import BadRequestError, ConflictError, NotFoundError, ServiceUnavailableError, TooManyRequestsError
from server.domain.runner_memory import VALUES
from server.domain.training_science_policy import serious_symptom_report
from server.schemas.ai_plan import AIPlanGenerateRequest, AIPlanRevisionScope, WEEKDAYS
from server.schemas.coach_agent import CoachQueryResponse
from server.services import ai_plan_service, runner_memory
from server.services.ai_plan_context_service import build_plan_context
from server.services.ai_plan_revision import QUALITY_TYPES


_CREATE = re.compile(
    r"^(?:(?:请|麻烦)\s*)?(?:帮我\s*|给我\s*|为我\s*)?"
    r"(?:制定|制订|生成|设计|创建|做|安排|规划)[^，。！？\n]{0,42}(?:计划|课表|周期)"
)
_UNRELATED = re.compile(r"覆盖|替换.{0,8}(?:正式|现有)|(?:执行|启用|写入|应用).{0,8}(?:正式|现有)|复盘|当天|单日|仅.{0,4}(?:今天|明天|下周|一周)")
_SHORT_SCOPE = re.compile(r"(?:本周|这周|下周|今天|明天|后天)(?:的|跑步)?(?:训练计划|课表)")
_CANCEL = re.compile(r"取消|不用|不必|先别|暂停|不做.{0,5}(?:冬训|备赛|计划|课表)")
_CANCEL_TASK = re.compile(
    r"(?:(?:请|帮我)\s*)*(?:取消|停止)(?:刚才|当前)?(?:的)?"
    r"(?:正在生成的(?:训练计划|课表|草稿)|生成(?:中)?(?:的)?(?:训练计划|课表|草稿|任务)?|"
    r"(?:训练计划|课表|草稿)生成(?:任务)?)[。！!\s]*"
)
_EDIT_VERB = re.compile(r"修改|调整|只改|改成|改为|换成|替换|重排|重新评估|重新安排|重估")
_EDIT_SCOPE = re.compile(r"草稿|下(?:一)?周|第\s*(?:[1-9]\d?|[一二三四五六七八九十]{1,2})\s*周|质量课|短间歇|长间歇")
_FORMAL_EDIT = re.compile(r"覆盖|正式(?:计划|课表|训练)|现有正式|启用|直接应用")
_DRAFT_ID = re.compile(r"草稿\s*[#＃]\s*([1-9]\d{0,14})(?!\d)")
_RELATIVE_DAY = re.compile(r"(下周|本周|这周)([一二三四五六日天])")
_PLAN_WEEK = re.compile(r"第\s*([1-9]\d?|[一二三四五六七八九十]{1,2})\s*周")
_OTHER_RUNNER = re.compile(r"我的?朋友|我的?队友|另一位跑者|某位跑者|给(?:他|她)制定")
_DATE = r"(?:(20\d{2})[年/-])?(\d{1,2})[月/-](\d{1,2})[日号]?"
_DATE_IN_EDIT = re.compile(_DATE)
_RACE_DATE = re.compile(r"(?:比赛|赛事|半马|全马|马拉松)(?:日期|日|时间)?[是为在：:\s]*" + _DATE + r"|" + _DATE + r"\s*(?:跑)?(?:比赛|半马|全马|马拉松)")
_START = re.compile(r"起始日期[是为：:\s]*" + _DATE + r"|从\s*" + _DATE)
_WEEKS = re.compile(r"(?<!\d)(\d{1,2})\s*周(?:的|训练|计划|课表|周期|[，。；\s]|$)")
_DAYS = re.compile(r"(?:每周|一周)\s*(?:可以|可|能|只能|最多)?\s*(?:跑|练|训练)\s*([1-7一二三四五六七])\s*天")
_MILEAGE = re.compile(r"(?:目前|当前|近期|最近)?\s*(?:每周跑量|周跑量|周量|每周(?:大约|约)?跑)[约为：:\s]*(\d{1,3}(?:\.\d{1,2})?)\s*(?:公里|km)", re.I)
_CLOCK_TIME = re.compile(r"(?<![\d:])(?:(\d{1,2}):)?([0-5]?\d):([0-5]\d)(?![\d:])")
_CHINESE_TIME = re.compile(r"(?:(\d{1,2})\s*(?:小时|时)\s*)?(\d{1,3})\s*分(?:钟)?(?:\s*(\d{1,2})\s*秒)?")
_DISTANCES = (
    (r"半程马拉松|半马|21\.1\s*(?:km|公里)", RaceDistance.half_marathon),
    (r"全程马拉松|全马|(?<!半程)(?<!全程)马拉松", RaceDistance.marathon),
    (r"(?<!\d)(?:10\s*k(?!m)|10000\s*[米m]|10\s*(?:km|公里)\s*比赛)", RaceDistance.m10000),
    (r"(?<!\d)(?:5\s*k(?!m)|5000\s*[米m]|5\s*(?:km|公里)\s*比赛)", RaceDistance.m5000),
    (r"(?<!\d)3000\s*[米m]", RaceDistance.m3000),
    (r"(?<!\d)1500\s*[米m]", RaceDistance.m1500),
)


def is_full_plan_request(message: str) -> bool:
    return bool(
        _CREATE.search(message.strip())
        and not _UNRELATED.search(message)
        and not _SHORT_SCOPE.search(message)
        and not _CANCEL.search(message)
        and not _OTHER_RUNNER.search(message)
        and not is_non_owner_training_subject(message)
        and re.search(r"训练|跑步|课表|备赛|冬训|夏训|半马|全马|马拉松|\d+\s*周", message)
    )


def is_planning_detail(message: str) -> bool:
    """Only continue explicit fields in an immediately preceding clarification."""
    return len(message) <= 160 and not _OTHER_RUNNER.search(message) and not is_non_owner_training_subject(message) and bool(
        _RACE_DATE.search(message) or _MILEAGE.search(message) or _DAYS.search(message)
        or _START.search(message) or _target_time(message) is not None or _WEEKS.fullmatch(message.strip("。 "))
    ) and not _UNRELATED.search(message) and not _CANCEL.search(message)


def is_planning_action(message: str) -> bool:
    return bool(_CANCEL_TASK.fullmatch(message.strip()) or (
        _EDIT_VERB.search(message) and (_EDIT_SCOPE.search(message) or _DATE_IN_EDIT.search(message))
        and not re.search(r"怎么|如何|是否|合不合理|能不能|要不要", message)
    ))


def _edit_scope(draft, message: str, anchor: date) -> AIPlanRevisionScope:
    if not draft.start_date or not draft.end_date:
        raise BadRequestError("此草稿的起止日期缺失。")
    explicit = _DATE_IN_EDIT.search(message)
    relative_day = _RELATIVE_DAY.search(message)
    numbered_week = _PLAN_WEEK.search(message)
    monday = anchor - timedelta(days=anchor.weekday())
    select_workout = explicit is not None or (
        re.search(r"质量课|短间歇|长间歇", message) and not re.search(r"(?:只|仅)(?:修改|调整|改)下(?:一)?周(?:训练安排|课表)", message)
    )
    if select_workout:
        day = None
        if explicit:
            year, month, day_number = explicit.groups()
            when = date(int(year or anchor.year), int(month), int(day_number))
            day = when.replace(year=anchor.year + 1) if not year and when < anchor else when
        elif relative_day:
            label = relative_day[2].replace("天", "日")
            day = monday + timedelta(days="一二三四五六日".index(label) + (7 if relative_day[1] == "下周" else 0))
        choices = []
        session = re.search(r"第([12])(?:课|次|堂)", message)
        counters = {}
        for workout in draft.workouts:
            workout_date = workout.workout_date
            counters[workout_date] = counters.get(workout_date, 0) + 1
            index = counters[workout_date]
            if (workout.main_type_raw in QUALITY_TYPES and workout_date >= anchor and workout_date != draft.target_race_date
                    and (day is None or workout_date == day) and (not session or index == int(session[1]))):
                choices.append((workout_date, index))
        if len(choices) != 1:
            raise BadRequestError("请指定草稿中一堂未来质量课的日期；当天有多堂质量课时请同时指定第几课。")
        day, index = choices[0]
        return AIPlanRevisionScope(start_date=day, end_date=day, session_index=index, instructions=message)
    if numbered_week:
        raw = numbered_week[1]
        if raw.isdecimal():
            number = int(raw)
        else:
            digits = {letter: index for index, letter in enumerate("零一二三四五六七八九")}
            if raw.startswith("十") and len(raw) <= 2:
                number = 10 + digits.get(raw[1:], 0)
            else:
                number = digits.get(raw, 0)
        if not 1 <= number <= 16:
            raise BadRequestError("请指定草稿里的计划周，例如「第 2 周」。")
        start = draft.start_date + timedelta(weeks=number - 1)
    elif re.search(r"下(?:一)?周", message):
        start = monday + timedelta(days=7)
    else:
        raise BadRequestError("请说明只改下一周、计划第几周，或给出某天质量课的日期。")
    lower, upper = max(start, draft.start_date), min(start + timedelta(days=6), draft.end_date)
    if lower > upper or lower < anchor:
        raise BadRequestError("选定周不在草稿的未来日期内。")
    return AIPlanRevisionScope(start_date=lower, end_date=upper, instructions=message)


def act_on_plan(
    db: Session, user_id: int, message: str, *, now: datetime, coach_message_id: str, recent_job_id: int | None
) -> CoachQueryResponse:
    if _OTHER_RUNNER.search(message) or is_non_owner_training_subject(message):
        return _reply(now, "只能在这里修改自己的训练草稿。")
    try:
        if _CANCEL_TASK.fullmatch(message.strip()):
            if recent_job_id is None:
                return _reply(now, "这段对话里没有可取消的训练计划任务。")
            job = ai_plan_service.cancel_ai_plan_job(db, recent_job_id, user_id)
            answer = {
                "cancelled": "已取消训练草稿任务。迟到的生成结果不会保存。",
                "success": "该任务已完成，可打开已保存的草稿。",
                "failed": "该任务已结束，可以查看失败信息。",
            }[job.status]
            return _reply(now, answer, job_id=job.job_id)
        if _FORMAL_EDIT.search(message) or _CANCEL.search(message) or serious_symptom_report(message):
            return _reply(now, "未提交修改。这里只接受本人草稿的未来周或单堂质量课调整。")
        if re.search(r"比赛日期|赛事日期|目标成绩|目标距离", message):
            return _reply(now, "比赛日期、距离或目标成绩变化需要重新评估周期，请发起新的整周期草稿请求。")
        explicit = _DRAFT_ID.search(message)
        if explicit:
            draft_id = int(explicit[1])
        elif recent_job_id is not None:
            job = ai_plan_service.get_ai_plan_job(db, recent_job_id, user_id)
            draft_id = ai_plan_service.revision_target_for_job(db, user_id, job)
        else:
            draft_id = None
        if draft_id is None:
            return _reply(now, "请先在这段对话生成草稿，或在修改请求中指定训练中心的草稿 #编号。")
        if len(message) > 300:
            return _reply(now, "请将这次调整精简为一个周范围或一堂质量课。")
        draft = ai_plan_service.get_draft(db, draft_id, user_id)
        instructions = re.sub(r"\s+", " ", _DRAFT_ID.sub("", message)).strip(" 。！!，,")
        prior_scope = ((draft.job.input_json or {}).get("_revision") or {}).get("scope") or {}
        scope = (AIPlanRevisionScope.model_validate(prior_scope) if prior_scope.get("instructions") == instructions
                 else _edit_scope(draft, instructions, now.date()))
        check_turn_cancelled()
        job = ai_plan_service.submit_ai_plan_revision(db, user_id, draft_id, scope, coach_message_id=coach_message_id)
        label = f"{scope.start_date} 第 {scope.session_index} 课" if scope.session_index else f"{scope.start_date} 至 {scope.end_date}"
        status = {
            "success": "已生成的新版本可查看", "failed": "局部修改未完成",
            "cancelled": "局部修改已取消", "pending": "已受理局部修改", "running": "正在生成局部修改",
        }[job.status]
        return _reply(now, f"{status}。本次范围为 {label}。请在训练中心查看进度和版本。", job_id=job.job_id)
    except NotFoundError:
        return _reply(now, "找不到可访问的草稿或任务。")
    except (BadRequestError, ConflictError, TooManyRequestsError) as exc:
        return _reply(now, exc.message)
    except ServiceUnavailableError:
        return _reply(now, "训练草稿任务暂时无法受理，请稍后重试。")
    except ValueError:
        return _reply(now, "日期或修改范围有误，请提供明确的日期和课次。")


def _calendar_date(match: re.Match, anchor: date) -> date:
    year, month, day = (match.groups()[:3] if match[2] is not None else match.groups()[3:])
    value = date(int(year) if year else anchor.year, int(month), int(day))
    if year is None and value < anchor:
        value = value.replace(year=anchor.year + 1)
    return value


def _duration(seconds: int) -> str:
    return f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"


def _target_time(message: str) -> str | None:
    # Limit duration parsing to the goal clause. Weekly time is a different field.
    goal = re.search(r"(?:目标(?:成绩)?|跑进|破|sub[- ]?)([^，。！？；\n]{1,32})", message, re.I)
    if not goal:
        return None
    clock = _CLOCK_TIME.search(goal[1])
    duration = clock or _CHINESE_TIME.search(goal[1])
    if not duration:
        return None
    hours, minutes, seconds = (int(value or 0) for value in duration.groups())
    if seconds >= 60 or (hours and minutes >= 60):
        return None
    total = hours * 3600 + minutes * 60 + seconds
    return _duration(total) if total else None


def _reply(now: datetime, answer: str, *, job_id: int | None = None, needs_input: bool = False) -> CoachQueryResponse:
    return CoachQueryResponse(
        request_id=uuid4(), trace_id=uuid4(), status="SUCCEEDED", intent=AgentIntent.TRAINING_PLAN_DRAFT,
        answer=answer, risk_level=AgentRiskLevel.UNKNOWN, generated_at=now, provider_status="NOT_CALLED",
        plan_job_id=job_id, plan_needs_input=needs_input,
    )


def submit_from_conversation(
    db: Session, user_id: int, message: str, *, now: datetime, coach_message_id: str,
    use_memory: bool,
) -> CoachQueryResponse:
    anchor = now.date()
    if serious_symptom_report(message):
        return _reply(now, "你提到了需要专业评估的症状。请暂停训练并尽快寻求医疗评估，评估后再讨论备赛。")
    try:
        start_match = _START.search(message)
        start = _calendar_date(start_match, anchor) if start_match else anchor
        if not start_match and re.search(r"从\s*(明天|后天)", message):
            start += timedelta(days=2 if re.search(r"从\s*后天", message) else 1)
        elif not start_match and re.search(r"起始日期|从\s*(?:昨天|本周|下周|\d)", message):
            return _reply(now, "请补充明确的开始日期，例如「从 2027-01-04 开始」。", needs_input=True)
        race_days = {_calendar_date(match, anchor) for match in _RACE_DATE.finditer(message)}
    except ValueError:
        return _reply(now, "日期有误。请补充完整的开始日和比赛日，例如 2027-02-28。", needs_input=True)
    distances = {distance for pattern, distance in _DISTANCES if re.search(pattern, message, re.I)}
    if len(race_days) > 1 or len(distances) > 1:
        return _reply(now, "发现多个比赛日期或距离。请在训练中心选择本周期唯一的目标赛事。")
    race = next(iter(race_days), None)
    distance = next(iter(distances), None)
    if (race is not None or distance is not None or re.search(r"备赛|比赛|赛事", message)) and (race is None or distance is None):
        return _reply(now, "请补充目标赛事的日期和距离，例如「2027-02-28 半马」。", needs_input=True)
    week_match = _WEEKS.search(message)
    weeks = (race - start).days // 7 + 1 if race else int(week_match[1]) if week_match else 0
    if race and week_match and int(week_match[1]) != weeks:
        return _reply(now, "指定周数与开始日到比赛日的长度不一致，请在训练中心确认要覆盖的范围。")
    if not 1 <= weeks <= 16 or start < anchor:
        return _reply(now, "请给出从今天或未来开始、覆盖 1–16 周的计划范围。备赛计划以比赛日为终点。", needs_input=True)
    result = _target_time(message)
    if re.search(r"目标成绩|跑进|\d+\s*(?:小时|分)\s*\d*\s*秒?以内", message) and result is None:
        return _reply(now, "请补充目标成绩，例如「目标成绩 1:10:59」。", needs_input=True)

    context = build_plan_context(db, user_id)
    facts = context.runner_facts.get("training") or {}
    mileage_match = _MILEAGE.search(message)
    reported_km = float(mileage_match[1]) if mileage_match else None
    average = reported_km if reported_km is not None else context.suggestions.get("recent_4w_avg_mileage_km")
    if average is None or average > 300:
        return _reply(now, "近期日志不足以估算周跑量。请补充最近约 4 周的平均周跑量（公里），刚开始跑可填「周跑量 0 公里」。", needs_input=True)
    current = context.suggestions.get("current_weekly_mileage_km", average)
    if reported_km is not None:
        current = reported_km
    if current > 300:
        return _reply(now, "记录中的近期周跑量超出计划表单支持范围，请在训练中心核对训练基础。")
    rest = ["周" + day for day in re.findall(r"(?:周|星期)([一二三四五六日])\s*(?:固定)?\s*休息", message)]
    if not rest and use_memory:
        memory = runner_memory.context_memory(db, user_id, anchor, ("REST_DAY",))
        rest = [WEEKDAYS[VALUES["REST_DAY"].index(row["value"])] for row in memory]
    rest = list(dict.fromkeys(rest))
    long_day = re.search(r"(?:周|星期)([一二三四五六日])\s*(?:安排|跑)?\s*长距离", message)
    days_match = _DAYS.search(message)
    historical_days = facts.get("training_days_per_week_28d")
    days = int(days_match[1].translate(str.maketrans("一二三四五六七", "1234567"))) if days_match else min(
        max(1, round(historical_days or 3)), 7 - len(rest)
    )
    if days < 1 or days > 7 - len(rest):
        return _reply(now, "可训练天数与固定休息日冲突，请在训练中心核对每周安排。")
    unmapped = _DAYS.sub("", message)
    if re.search(r"(?:每天|每日|分钟上限|每次|只能|不得安排|不要安排|禁止安排|不做|避免安排)", unmapped):
        return _reply(now, "这次包含具体时段、时长或禁用课型，请在训练中心的约束表单中填写，以便完整校验。")

    style = context.soft_preferences.get("intensity_conservatism", "standard")
    for label, value in (("稳健导向", "conservative"), ("均衡导向", "standard"), ("竞技导向", "aggressive")):
        if label in message:
            style = value
    can_double = bool(re.search(r"(?:允许|可以)\s*(?:一天两练|双跑)", message)) and not re.search(r"不允许|不可以|禁止", message)
    performance = next((item for item in context.runner_facts.get("performances", []) if distance and item.get("distance") == distance.value), None)
    systems = [name for name in ("丹尼尔斯", "挪威", "坎诺瓦", "金字塔", "极化") if name in message]
    payload = AIPlanGenerateRequest(
        runner_level="beginner" if average == 0 else "intermediate",
        training_goal_type="race" if race else "regular_training",
        target_distance=distance, target_race_date=race, target_result=result,
        plan_start_date=start, plan_weeks=weeks,
        goal_description="冬训" if "冬训" in message else None,
        recent_pb_distance=distance if performance else None,
        recent_pb_result=_duration(performance["result_seconds"]) if performance else None,
        current_weekly_mileage_km=current, recent_4w_avg_mileage_km=average,
        available_training_days_per_week=days, fixed_rest_days=rest,
        long_run_preferred_day="周" + long_day[1] if long_day else None,
        training_preferences="、".join(systems) or None, can_double_run=can_double,
        intensity_style=AIPlanIntensityStyle(style), require_structured_prescription=True,
    )
    try:
        check_turn_cancelled()
        job, _ = ai_plan_service.submit_ai_plan_job(db, user_id, payload, coach_message_id=coach_message_id)
    except (BadRequestError, ConflictError, TooManyRequestsError) as exc:
        return _reply(now, exc.message)
    except ServiceUnavailableError:
        return _reply(now, "训练草稿任务暂时无法受理，请稍后重试。")
    end = race or start + timedelta(days=weeks * 7 - 1)
    goal = f"，目标 {result} 以内" if result else ""
    basis = "你补充的" if reported_km is not None else "近期日志的"
    status = {"success": "草稿已生成", "failed": "生成任务未成功", "cancelled": "生成任务已取消", "pending": "已受理草稿生成", "running": "正在生成草稿"}[job.status]
    return _reply(now, (
        f"{status}。周期为 {start} 至 {end}（{weeks} 周，{now.tzinfo.key}）{goal}。"
        f"按{basis}平均周跑量 {average:g} 公里、每周 {days} 天规划。"
        "可在训练中心查看进度和草稿，正式课表由你确认后应用。"
    ), job_id=job.job_id)
