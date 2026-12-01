"""Task subtypes for the existing Coach intent; no authorization decisions here."""
from dataclasses import dataclass
from datetime import datetime
import re

from server.agent.training_date_range import TrainingDateRange, parse_training_date_range

_REF = re.compile(r"(?<![\w:])(?:workout_log|external_activity):[1-9][0-9]{0,17}(?![\w:])")
_ANALYSIS = re.compile(r"分析|复盘|怎么样|表现|掉速|分段|analyse|analyze|review", re.I)
_EXECUTION = re.compile(r"训练|跑[步了得量]|轻松跑|节奏跑|间歇|阈值|长距离|活动|半马|全马|马拉松|比赛|workout|run|race", re.I)
_DISTANCE = re.compile(r"^(?:请|帮我|告诉我|查一下|我想知道|我| )*(?:今天|今日|昨天|昨日|本周|这周|本月|这个月|上月|上个月|最近\s*(?:7|28)\s*天)(?:我|一共|总共|实际|的| )*(?:跑了多少(?:公里)?|跑量(?:是多少|多少)?|里程(?:是多少|多少)?)[？?。！! ]*$")
_ADVICE = re.compile(r"(?:明天|下次|下一次|tomorrow).{0,12}(?:怎么|如何|该|建议|安排|how|should)", re.I)
_PERSONAL_SCOPE = re.compile(r"我|今天|今日|昨天|昨日|本周|这周|上周|本月|上月|这个月|上个月|最近|过去|\bmy\b|today|yesterday|this week|last week|20\d{2}-", re.I)
_LINKED_ACTIVITY_LIST = re.compile(r"列出|列一下|逐条|分别|list|enumerate", re.I)
_THIRD_PERSON_SUBJECT = re.compile(
    r"^(?:(?:请|帮我|分析|看看|假如|假设|如果|一下)[：:，,\s]*)*(?:我朋友|我的朋友|我队友|我的队友|另一位跑者|某位跑者|朋友的训练|my friend|my teammate)",
    re.I,
)


def is_non_owner_training_subject(message: str) -> bool:
    return bool(_THIRD_PERSON_SUBJECT.search(message.strip()))


def is_history_control_message(message: str) -> bool:
    """User-visible control requests are not regular reusable conversation."""
    return message.lstrip().lower().startswith((
        "回查对话", "搜索历史对话", "请回查对话", "请搜索历史对话",
        "记住", "请记住", "忘掉", "请忘掉", "remember ", "forget ",
    ))
FOCUSED_ANALYSIS_KINDS = frozenset({
    "TODAY_WORKOUT_ANALYSIS", "ACTIVITY_ANALYSIS", "PERIOD_ANALYSIS", "RACE_REVIEW",
    "CLARIFY_ACTIVITY", "PLAN_REVIEW", "PLAN_COMPLIANCE", "TRAINING_ADVICE",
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


def resolve_analysis_task(message: str, now: datetime, history=()) -> AnalysisTask | None:
    text = message.strip()
    if _DISTANCE.fullmatch(text.replace(" ", "")):
        return AnalysisTask("FACT_QUERY", parse_training_date_range(text.replace(" ", ""), now), distance_only=True)
    refs = tuple(dict.fromkeys(_REF.findall(text)))
    window = parse_training_date_range(text, now)
    if not refs and re.search(r"20\d{2}-\d{2}-\d{2}", text) and window.kind == "ROLLING_28_DAYS" and _ANALYSIS.search(text):
        return AnalysisTask("CLARIFY_ACTIVITY", window)
    linked_inventory = bool(
        (refs or window.kind in {"LOCAL_DAY", "EXPLICIT_DAY"})
        and re.search(r"关联|linked", text, re.I)
        and re.search(r"活动|activit", text, re.I)
        and _LINKED_ACTIVITY_LIST.search(text)
    )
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
