"""Task subtypes for the existing Coach intent; no authorization decisions here."""
from dataclasses import dataclass
from datetime import datetime, timedelta
import re

from server.agent.training_date_range import TrainingDateRange, parse_training_date_range

_REF = re.compile(r"(?<![\w:])(?:workout_log|external_activity):[1-9][0-9]{0,17}(?![\w:])")
_ANALYSIS = re.compile(r"分析|复盘|评价|评估|总结|怎么样|表现|掉速|分段|analyse|analyze|review|evaluate|summari[sz]e", re.I)
_EXECUTION = re.compile(r"训练|跑[步了得量]|轻松跑|节奏跑|间歇|阈值|长距离|活动|半马|全马|马拉松|比赛|workout|run|race", re.I)
_DISTANCE = re.compile(r"^(?:请|帮我|告诉我|查一下|我想知道|我| )*(?:今天|今日|昨天|昨日|本周|这周|上周|本月|这个月|上月|上个月|最近\s*(?:7|28)\s*天)(?:我|一共|总共|实际|的| )*(?:(?:跑|训练)了?多少(?:公里)?|跑量(?:是多少|多少)?|里程(?:是多少|多少)?)[啊呀呢吗]?[？?。！! ]*$")
_ACTUAL_WORKOUT = re.compile(
    r"^(?:(?:我是说|我问的是)[，,：:]?)?(?:请|帮我|告诉我|查一下|我想知道|我)*"
    r"(?:今天|今日|昨天|昨日)(?:我|实际|具体)*(?:(?:跑|练)(?:了|的是?)(?:什么|啥|哪些)(?:内容|训练)?|"
    r"(?:跑步|训练)(?:记录|活动)(?:是什么|有哪些)?)(?:呀|啊|呢)?[？?。！!]*$"
)
_PLAN_FACT = re.compile(
    r"(?:请|帮我|看看|告诉我|查一下|我|的)*(今天|今日|明天|明日)(?:我|的)*"
    r"(?:(?:原定?)?(?:训练)?(?:计划|课表)(?:是什么|有哪些|怎么安排|(?:跑|练|训练)(?:什么|啥))?|练(?:什么|啥)|训练什么)"
    r"[啊呀呢吗]?[？?。！!]*"
)
_PLAN_FOLLOWUP = re.compile(
    r"(?:那么?|所以|我是说)?[，,：:]?(?:我的|你说的)?(?:原定?|正式)?(?:训练)?(?:计划|课表)"
    r"(?:具体)?(?:是(?:什么|啥)|怎么安排的?|有哪些|呢)[啊呀呢吗]?[？?。！!]*"
)
_TODAY_RECOMMENDATION = re.compile(
    r"(?:今天|今日)(?:我)?(?:应该|该|适合|建议|要|还要|可以|能|是否|该不该|要不要)?(?:跑|练|训练)(?:什么|啥|哪种|哪类|多少)"
    r"|(?:今天|今日)(?:我)?(?:怎么|如何)(?:跑|练|训练|安排)"
    r"|(?:今天|今日)(?:我)?(?:要不要|该不该|还要不要|还能不能|能不能|是否)(?:跑|练|训练)"
)


def is_daily_recommendation_request(message: str) -> bool:
    compact = re.sub(r"\s+", "", message)
    # A recorded actual or explicitly named formal plan remains a factual query.
    if _ACTUAL_WORKOUT.fullmatch(compact) or _DISTANCE.fullmatch(compact):
        return False
    if re.fullmatch(r"(?:请|帮我|看看|告诉我|查一下|我|的)*(?:今天|今日)(?:我|的)*(?:正式|原定?|训练)?(?:计划|课表).*", compact):
        return False
    return bool(_TODAY_RECOMMENDATION.search(compact))


_PAIR_COMPARISON = re.compile(r"(?:比较|对比).{0,16}(?:两|2)(?:堂|次|节)(?:质量课|训练|活动)")
_WINDOW_COMPARE = re.compile(r"(?:最近|近)([1-4一二两三四])周(?:和|与|对比|相比)(?:前|此前)([1-4一二两三四])周")
_ADVICE = re.compile(r"(?:明天|下次|下一次|tomorrow).{0,12}(?:怎么|如何|该|建议|安排|how|should)", re.I)
_PERSONAL_SCOPE = re.compile(r"我|今天|今日|昨天|昨日|本周|这周|上周|本月|上月|这个月|上个月|最近|过去|\bmy\b|today|yesterday|this week|last week|20\d{2}-", re.I)
_LINKED_ACTIVITY_LIST = re.compile(r"列出|列一下|逐条|分别|list|enumerate", re.I)
_THIRD_PERSON_SUBJECT = re.compile(
    r"^(?:(?:请|帮我|分析|复盘|评价|评估|总结|看看|假如|假设|如果|一下)[：:，,\s]*|\b(?:please|analyse|analyze|review|evaluate|summari[sz]e)\b\s*)*(?:我朋友|我的朋友|我队友|我的队友|另一位跑者|某位跑者|朋友的训练|my friend|my teammate)",
    re.I,
)


_RECHECK_RUN = re.compile(
    r"(?:真的|确定|还要|还该|还能|有必要|一定|必须|到底|要不要|该不该|是否)[^，。！？]{0,10}(?:跑|练|照做|执行)"
    r"|(?:跑|练).{0,12}(?:太多|太长|合适吗|合理吗|有必要吗)"
)


def rechecks_run(message: str) -> bool:
    return bool(_RECHECK_RUN.search(message))


def is_non_owner_training_subject(message: str) -> bool:
    return bool(_THIRD_PERSON_SUBJECT.search(message.strip()) or re.search(r"(?:虚构|假想|假设的)(?:跑者|运动员|训练者)",message))


def is_history_control_message(message: str) -> bool:
    """User-visible control requests are not regular reusable conversation."""
    return message.lstrip().lower().startswith((
        "回查对话", "搜索历史对话", "请回查对话", "请搜索历史对话",
        "记住", "请记住", "忘掉", "请忘掉", "remember ", "forget ",
    ))
FOCUSED_ANALYSIS_KINDS = frozenset({
    "TODAY_WORKOUT_ANALYSIS", "ACTIVITY_ANALYSIS", "PERIOD_ANALYSIS", "RACE_REVIEW",
    "CLARIFY_ACTIVITY", "PLAN_REVIEW", "PLAN_COMPLIANCE", "TRAINING_ADVICE", "NEXT_WEEK_DRAFT",
})


@dataclass(frozen=True)
class AnalysisTask:
    kind: str
    window: TrainingDateRange
    refs: tuple[str, ...] = ()
    next_advice: bool = False
    knowledge_topic: str | None = None
    distance_only: bool = False
    compare_history: bool = False
    linked_inventory: bool = False
    comparison_window: TrainingDateRange | None = None


def resolve_analysis_task(message: str, now: datetime, history=()) -> AnalysisTask | None:
    text = message.strip()
    if is_non_owner_training_subject(text):
        return None
    compact = re.sub(r"\s+", "", text)
    if history and re.fullmatch(r"(?:再|请|帮我)?(?:分析|复盘|评价)(?:一下|下)?[？?。！!]*", compact):
        prior = next((turn for turn in reversed(history[-6:]) if turn.role == "user"), None)
        if prior and not is_history_control_message(prior.content):
            stamp = getattr(prior, "occurred_at", None)
            anchor = stamp.astimezone(now.tzinfo) if stamp and stamp.tzinfo and now.tzinfo else now
            task = resolve_analysis_task(prior.content, anchor)
            if task and task.kind in {"ACTIVITY_ANALYSIS", "TODAY_WORKOUT_ANALYSIS", "RACE_REVIEW"}:
                return task
    if _DISTANCE.fullmatch(compact):
        return AnalysisTask("FACT_QUERY", parse_training_date_range(compact, now), distance_only=True)
    if _ACTUAL_WORKOUT.fullmatch(compact):
        return AnalysisTask("FACT_QUERY", parse_training_date_range(compact, now))
    if is_daily_recommendation_request(text):
        return None  # the daily coaching intent owns this question
    if re.fullmatch(r"(?:请|帮我|看看|告诉我|查一下|我|的)*(?:今天|今日)(?:我|的)*正式(?:训练)?(?:计划|课表)(?:是什么|有哪些|怎么安排|(?:跑|练|训练)(?:什么|啥))?[？?。！!]*", compact):
        day = now.date()
        return AnalysisTask("PLAN_FACT", TrainingDateRange(day, day, "LOCAL_DAY", "计划日期"))
    plan_match = _PLAN_FACT.fullmatch(compact)
    if plan_match:
        day = now.date() + timedelta(days=int(plan_match[1].startswith("明")))
        return AnalysisTask("PLAN_FACT", TrainingDateRange(day, day, "LOCAL_DAY", "计划日期"))
    if _PLAN_FOLLOWUP.fullmatch(compact):
        # Carry only the user's date, never an assistant's description of a plan.
        for turn in reversed(history[-6:]):
            if turn.role != "user":
                continue
            previous = re.sub(r"\s+", "", turn.content)
            if _PLAN_FOLLOWUP.fullmatch(previous):
                continue
            days = {"今天": 0, "今日": 0, "明天": 1, "明日": 1, "昨天": -1, "昨日": -1}
            offsets = {offset for marker, offset in days.items() if marker in previous}
            if (len(offsets) != 1 or is_non_owner_training_subject(previous)
                    or is_history_control_message(previous) or not re.search(r"跑|练|计划|课表", previous)
                    or re.search(r"周|月|20\d\d-|后天|前天", previous)):
                break
            stamp = getattr(turn, "occurred_at", None)
            anchor = stamp.astimezone(now.tzinfo).date() if stamp and stamp.tzinfo and now.tzinfo else now.date()
            day = anchor + timedelta(days=offsets.pop())
            return AnalysisTask("PLAN_FACT", TrainingDateRange(day, day, "LOCAL_DAY", "追问的计划日期"))
        return AnalysisTask("CLARIFY_PLAN", TrainingDateRange(now.date(), now.date(), "LOCAL_DAY", "待确认日期"))
    if re.fullmatch(r"(?:那|那么)?(?:上周|本周|这周|上月|本月|最近7天|最近28天)(?:呢|怎么样)?[？?。]?", compact):
        turns = [x.content for x in history[-6:] if x.role == "user"]
        prior = None
        for previous in reversed(turns):
            if is_non_owner_training_subject(previous):
                break
            prior = resolve_analysis_task(previous, now) if previous else None
            if not prior or prior.kind != "CLARIFY_PERIOD":
                break
        window = parse_training_date_range(compact, now)
        if prior and prior.kind == "FACT_QUERY" and prior.distance_only:
            return AnalysisTask("FACT_QUERY", window, distance_only=True)
        if prior and prior.kind == "PERIOD_ANALYSIS":
            return AnalysisTask("PERIOD_ANALYSIS", window)
        return AnalysisTask("CLARIFY_PERIOD", window)
    comparison = _WINDOW_COMPARE.search(compact)
    if comparison:
        numbers = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4}
        left, right = (numbers.get(x, int(x) if x.isdigit() else 0) for x in comparison.groups())
        if left == right:
            # Use two adjacent complete calendar windows, not a partial current week.
            monday = now.date() - timedelta(days=now.date().weekday())
            start = monday - timedelta(weeks=left)
            return AnalysisTask("PERIOD_ANALYSIS",
                TrainingDateRange(start, monday - timedelta(days=1), "COMPLETE_WEEKS", "最近完整周"),
                comparison_window=TrainingDateRange(start - timedelta(weeks=right), start - timedelta(days=1),
                                                     "COMPARISON_WEEKS", "此前等长区间"))
        return AnalysisTask("CLARIFY_PERIOD", parse_training_date_range(compact, now))
    refs = tuple(dict.fromkeys(_REF.findall(text)))
    window = parse_training_date_range(text, now)
    if (
        not refs
        and re.search(r"根据|基于|结合", text)
        and re.search(r"最近|过去|近[一1四4]|上个?月|本月", text)
        and re.search(r"(?:制定|拟定|草拟|安排|生成)下周(?:的)?(?:训练|计划|课表)", compact)
    ):
        return AnalysisTask("NEXT_WEEK_DRAFT", window)
    if not refs and re.search(r"20\d{2}-\d{2}-\d{2}", text) and window.kind == "ROLLING_28_DAYS" and _ANALYSIS.search(text):
        return AnalysisTask("CLARIFY_ACTIVITY", window)
    linked_inventory = bool(
        (refs or window.kind in {"LOCAL_DAY", "EXPLICIT_DAY"})
        and re.search(r"关联|linked", text, re.I)
        and re.search(r"活动|activit", text, re.I)
        and _LINKED_ACTIVITY_LIST.search(text)
    )
    if _PAIR_COMPARISON.search(text):
        if len(refs) != 2:
            return AnalysisTask("CLARIFY_ACTIVITY", window)
        return AnalysisTask("ACTIVITY_ANALYSIS", window, refs, bool(_ADVICE.search(text)))
    if len(refs) == 2 and re.search(r"比较|对比|compare", text, re.I):
        return AnalysisTask("ACTIVITY_ANALYSIS", window, refs, bool(_ADVICE.search(text)))
    if len(refs) == 2 and re.fullmatch(r"[\s、，,。；;和与]+", _REF.sub("", text)):
        previous = next((turn.content for turn in reversed(history[-6:]) if turn.role == "user"), "")
        if _PAIR_COMPARISON.search(previous) and not is_non_owner_training_subject(previous):
            return AnalysisTask("ACTIVITY_ANALYSIS", window, refs)
    actual = linked_inventory or bool(_ANALYSIS.search(text) and (refs or (
        _PERSONAL_SCOPE.search(text) and (_EXECUTION.search(text) or window.kind == "CURRENT_CALENDAR_WEEK")
    )))
    if _PERSONAL_SCOPE.search(text) and re.search(r"计划完成|完成率|是否完成.*计划|按计划完成|compliance", text, re.I):
        return AnalysisTask("PLAN_COMPLIANCE", window)
    if _PERSONAL_SCOPE.search(text) and _ANALYSIS.search(text) and re.search(r"课表|训练计划|training plan", text, re.I) and not re.search(r"实际|跑得|跑了|已完成", text):
        return AnalysisTask("PLAN_REVIEW", window)
    if not refs and re.search(r"^(?:那|这次|上一组|这一组|和上周|then)", text, re.I) and _ANALYSIS.search(text):
        for entry in reversed(history[-6:]):
            if entry.role != "user":
                continue
            prior = resolve_analysis_task(entry.content, now)
            # Only stable references carry across turns; relative dates are not replayed as current facts.
            if prior and len(prior.refs) == 1:
                refs = prior.refs
            break
        if not refs and re.search(r"^(?:这次|上一组|这一组)", text):
            return AnalysisTask("CLARIFY_ACTIVITY", window)
    if not (actual or (refs and _ANALYSIS.search(text))):
        if _ADVICE.search(text):
            return AnalysisTask("TRAINING_ADVICE", window, next_advice=True)
        return None
    topic = None
    if re.search(r"为什么|生理|训练目的|原理|why|purpose", text, re.I):
        for pattern, query in (
            (r"阈值", "阈值跑 强度控制 持续时间 组间恢复 训练目的"),
            (r"间歇", "跑步间歇训练 主训练段 配速分布 组间恢复"),
            (r"长距离|有氧", "耐力跑 长距离 有氧训练 配速稳定性 心率"),
            (r"比赛|半马|马拉松", "耐力跑 比赛配速 前后程 分段 表现"),
        ):
            if re.search(pattern, text):
                topic = query
                break
    kind = "RACE_REVIEW" if re.search(r"比赛复盘|复盘.*(?:比赛|半马|马拉松)|race review", text, re.I) else (
        "ACTIVITY_ANALYSIS" if refs else "TODAY_WORKOUT_ANALYSIS" if window.kind in {"LOCAL_DAY", "EXPLICIT_DAY"} else "PERIOD_ANALYSIS")
    return AnalysisTask(kind, window, refs[:3], bool(_ADVICE.search(text)), topic,
                        compare_history=bool(re.search(r"对比|相比|和上周|上次同类|上一次同类|compare", text, re.I)),
                        linked_inventory=linked_inventory and not _ANALYSIS.search(text) and not _ADVICE.search(text)
                        and not re.search(r"建议|强度|恢复|为什么|调整|效果|recommend|why", text, re.I))
