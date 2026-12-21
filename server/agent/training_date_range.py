from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta


@dataclass(frozen=True)
class TrainingDateRange:
    start_date: date
    end_date: date
    kind: str
    label: str

    @property
    def days(self) -> int:
        return (self.end_date - self.start_date).days + 1


@dataclass(frozen=True)
class RaceContext:
    race_date: date
    source: str


def _previous_month(today: date) -> tuple[date, date]:
    last_day = today.replace(day=1) - timedelta(days=1)
    return last_day.replace(day=1), last_day


def parse_training_date_range(message: str, current_time: datetime) -> TrainingDateRange:
    """Resolve explicit runner language into one bounded local-calendar range."""

    text = message.strip().lower()
    today = current_time.date()
    weeks = re.search(r"(?:最近|近|过去)\s*([1-4一二两三四])\s*周", text)
    if weeks:
        token = weeks.group(1)
        count = int(token) if token.isdigit() else {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4}[token]
        days = count * 7
        return TrainingDateRange(today - timedelta(days=days - 1), today, f"ROLLING_{days}_DAYS", f"最近 {days} 天")
    if any(marker in text for marker in ("上个月", "上月", "last month")):
        start, end = _previous_month(today)
        return TrainingDateRange(start, end, "PREVIOUS_CALENDAR_MONTH", "上一个完整自然月")
    if any(marker in text for marker in ("本月", "这个月", "this month")):
        return TrainingDateRange(today.replace(day=1), today, "CURRENT_CALENDAR_MONTH", "本月截至当前日期")
    if any(marker in text for marker in ("本周", "这周", "this week")):
        return TrainingDateRange(today - timedelta(days=today.weekday()), today, "CURRENT_CALENDAR_WEEK", "本周截至当前日期")
    if any(marker in text for marker in ("上周", "last week")):
        monday = today - timedelta(days=today.weekday())
        return TrainingDateRange(monday - timedelta(days=7), monday - timedelta(days=1), "PREVIOUS_CALENDAR_WEEK", "上一个完整自然周")
    if re.search(r"(?:最近|近|过去)\s*(?:一个月|1个月|30\s*天)|last 30 days", text):
        return TrainingDateRange(today - timedelta(days=29), today, "ROLLING_30_DAYS", "最近 30 天")
    if re.search(r"(?:最近|近|过去)\s*7\s*天|last 7 days", text):
        return TrainingDateRange(today - timedelta(days=6), today, "ROLLING_7_DAYS", "最近 7 天")
    if any(marker in text for marker in ("最近28天", "近28天", "最近四周", "近四周", "last 28 days")):
        return TrainingDateRange(today - timedelta(days=27), today, "ROLLING_28_DAYS", "最近 28 天")
    if any(marker in text for marker in ("今天", "今日", "today")):
        return TrainingDateRange(today, today, "LOCAL_DAY", "今天截至当前时间")
    if any(marker in text for marker in ("昨天", "昨日", "yesterday")):
        return TrainingDateRange(today-timedelta(days=1), today-timedelta(days=1), "LOCAL_DAY", "昨天")
    explicit = re.search(r"(20\d{2})-(\d{2})-(\d{2})", text)
    if explicit:
        try:
            target = date(*(int(v) for v in explicit.groups()))
            if target <= today:
                return TrainingDateRange(target,target,"EXPLICIT_DAY", "指定训练日期")
        except ValueError:
            pass
    return TrainingDateRange(today - timedelta(days=27), today, "ROLLING_28_DAYS", "最近 28 天")


def parse_race_context(message: str, current_time: datetime) -> RaceContext | None:
    text = message.strip().lower()
    if not any(marker in text for marker in ("比赛", "半马", "马拉松", "race")):
        return None
    today = current_time.date()
    explicit = next((match for match in re.finditer(
        r"(?:(20\d{2})[年/-])?(\d{1,2})[月/-](\d{1,2})[日号]?", text
    ) if (re.match(r"[^，。！？,]{0,12}(?:比赛|半马|全马|马拉松|race)", text[match.end():])
           or re.search(r"(?:比赛|半马|全马|马拉松|race)[^，。！？,]{0,12}$", text[:match.start()]))), None)
    if explicit:
        year = int(explicit.group(1)) if explicit.group(1) else today.year
        month, day = int(explicit.group(2)), int(explicit.group(3))
        try:
            target = date(year, month, day)
            if explicit.group(1) is None and target < today:
                target = target.replace(year=year + 1)
        except ValueError:
            return None
        if today <= target <= today + timedelta(days=366):
            return RaceContext(target, "USER_EXPLICIT_DATE")
    # A date written as '27号某半马' can disambiguate '下周日'.
    # Restrict it to a nearby race mention and a valid upcoming calendar day.
    day_only = re.search(r"(?<![\d月/-])(\d{1,2})[号日](?=[^，。！？,]{0,12}(?:比赛|半马|全马|马拉松))", text)
    if day_only:
        calendar_month = today.replace(day=1)
        if int(day_only[1]) < today.day:
            calendar_month = (calendar_month + timedelta(days=32)).replace(day=1)
        try:
            target = calendar_month.replace(day=int(day_only[1]))
        except ValueError:
            return None
        if today <= target <= today + timedelta(days=31):
            return RaceContext(target, "USER_EXPLICIT_DATE")
    weekday = re.search(
        r"(本|这|下)(?:周|星期)([一二三四五六日天])(?=[^，。！？,]{0,12}(?:比赛|半马|全马|马拉松))", text
    )
    if weekday:
        index = "一二三四五六日".index(weekday[2].replace("天", "日"))
        offset = 7 if weekday[1] == "下" else 0
        target = today + timedelta(days=offset + index - today.weekday())
        if target >= today:
            return RaceContext(target, "USER_RELATIVE_DATE")
        return None
    relative = re.search(r"(?:还有|剩余)?\s*(\d{1,2}|一|两|二|三|四|五|六|七|八)\s*周(?:后)?", text)
    if relative:
        raw = relative.group(1)
        weeks = {"一": 1, "两": 2, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8}.get(raw, int(raw) if raw.isdigit() else 0)
        if 1 <= weeks <= 8:
            return RaceContext(today + timedelta(weeks=weeks), "USER_RELATIVE_DATE")
    return None
