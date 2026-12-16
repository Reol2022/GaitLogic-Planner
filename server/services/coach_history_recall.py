"""Bounded same-conversation recall; never a source of verified runner facts."""
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass
import re
from zoneinfo import ZoneInfo

from server.agent.coach_analysis_task import is_non_owner_training_subject
from server.agent.model_contract import context_budget
from server.services.conversation_context_builder import ApproximateTokenEstimator

_HISTORICAL = re.compile(r"还记得|我(?:此前|之前|上次)(?:告诉过?你|跟你说过?).{0,32}(?:什么|哪)|上个月(?:讨论|聊)|我们(?:以前|之前)(?:聊|讨论|定)|(?:此前|之前|上次|上一次)(?:讨论|聊|给|为什么|定)|上周(?:你|我们)|prior discussion|what did we discuss", re.I)
_TOPICS = re.compile(r"半马|全马|马拉松|阈值|间歇|长跑|长距离|轻松跑|休息|目标|建议|课表|计划|调整|训练|配速")
_CURRENT = re.compile(r"当前|现在|最新|正式|数据库|今天|实际|比较|相比|compare|current", re.I)


@dataclass(frozen=True)
class RecallQuery:
    terms: tuple[str, ...]
    since: datetime
    until: datetime
    compare_current: bool


def recall_query(message: str, now: datetime) -> RecallQuery | None:
    if not _HISTORICAL.search(message) or is_non_owner_training_subject(message):
        return None
    local = (now if now.tzinfo else now.replace(tzinfo=timezone.utc)).astimezone(ZoneInfo("Asia/Shanghai"))
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    if "上个月" in message:
        end = midnight.replace(day=1)
        start = (end - timedelta(days=1)).replace(day=1)
    elif "上周" in message:
        end = midnight - timedelta(days=midnight.weekday())
        start = end - timedelta(days=7)
    else:
        end = local
        start = local - timedelta(days=90)
    def utc(value):
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    quoted = re.findall(r"[「“]([^」”\n]{2,24})[」”]", message)
    terms = tuple(dict.fromkeys([*quoted, *_TOPICS.findall(message)]))[:4]
    return RecallQuery(terms, utc(start), utc(end), bool(_CURRENT.search(message)))


def history_budget(settings, caps, output: int, question: str) -> int:
    budget = context_budget(settings, caps, output, tools=True)
    normal = settings.coach_conversation_history_token_budget
    tiers = sorted({item for item in settings.coach_history_tiers if 256 <= item <= 262144})
    tier = None
    for level, marker in enumerate(("结合此前", "长期回顾", "逐阶段回顾", "超长历史实验")):
        if marker in question and tiers and caps.model_version:
            tier = tiers[min(level, len(tiers) - 1)]
    ceiling = budget.soft_limit if tier is None else budget.input_limit
    wanted = normal if tier is None else max(normal, tier)
    return min(wanted, max(0, ceiling - 14000))


def compaction_target(rows, *, budget: int, fraction: float, covered: int) -> int | None:
    """Cover an oldest batch ahead of eviction, without moving today's raw window."""
    if budget <= 0:
        return None
    pending = [(row.sequence_no, ApproximateTokenEstimator.estimate(row.content))
               for row in rows if row.sequence_no > covered and row.content]
    total = sum(tokens for _, tokens in pending)
    if total < budget * fraction:
        return None
    # Keep roughly 60% of the budget as raw growth room after each check.
    target = None
    retain = budget * min(0.6, fraction - 0.15)
    for sequence, tokens in pending:
        if total - tokens < retain:
            break
        total -= tokens
        target = sequence
    return target
