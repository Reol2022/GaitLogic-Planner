"""Closed vocabulary: neither prompts nor sensitive prose can be stored."""

import re
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

Kind = Literal["REST_DAY", "SESSION_FORMAT", "ANSWER_DETAIL", "TEMP_REST_DAY",
               "GOAL_DISCUSSION", "GOAL_RESULT", "GOAL_CANCEL", "QUALITY_DAY", "TEMP_QUALITY_DAY", "RUN_TIME", "HOT_DAY_FORMAT"]
VALUES = {
    "REST_DAY": ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"),
    "TEMP_REST_DAY": ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"),
    "SESSION_FORMAT": ("INTERVAL", "TEMPO", "HILLS", "EASY"),
    "ANSWER_DETAIL": ("BRIEF", "DETAILED"),
    "QUALITY_DAY": ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"),
    "TEMP_QUALITY_DAY": ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"),
    "RUN_TIME": ("MORNING","EVENING"),
    "HOT_DAY_FORMAT": ("EASY","REST"),
}
WEEKDAYS = dict(zip("一二三四五六日", VALUES["REST_DAY"]))
FORMATS = {"间歇跑": "INTERVAL", "节奏跑": "TEMPO", "坡跑": "HILLS", "轻松跑": "EASY"}


class MemoryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Kind
    value: str = Field(max_length=32)
    valid_until: date | None = None

    @model_validator(mode="after")
    def check_vocabulary(self):
        if self.kind == "GOAL_DISCUSSION":
            allowed = re.fullmatch(r"[\u4e00-\u9fff0-9]{1,20}(?:半马|马拉松|公里赛)", self.value)
        elif self.kind == "GOAL_RESULT":
            allowed = re.fullmatch(r"HM:[0-9]{2,3}", self.value) and 40 <= int(self.value[3:]) <= 300
        elif self.kind == "GOAL_CANCEL":
            allowed = self.value == "CURRENT"
        else:
            allowed = self.value in VALUES[self.kind]
        if not allowed:
            raise ValueError("unsupported memory value")
        if (self.kind in {"TEMP_REST_DAY","TEMP_QUALITY_DAY"}) != (self.valid_until is not None):
            raise ValueError("only temporary constraints accept and require an expiry date")
        return self


class MemorySetting(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool


def extract_candidate(message: str, today: date) -> MemoryInput | None:
    """Standalone explicit commands only; ignore quotes, hypotheticals and third parties."""
    text = message.strip()
    match = re.fullmatch(r"(?:请)?(?:记住[，：:]?)?(?:我)?(?:以后|长期)(?:每周|周)([一二三四五六日])(?:安排|跑|做)?(?:质量课|强度课)[。！!]?",text)
    if not match:
        match = re.fullmatch(r"(?:请)?(?:记住[，：:]?)?(?:我)?(?:以后|长期)(?:每周|周)[一二三四五六日](?:的)?(?:质量课|强度课)(?:改成|改到|改为|调整到)周([一二三四五六日])[。！!]?",text)
    if match:
        return MemoryInput(kind="QUALITY_DAY",value=WEEKDAYS[match[1]])
    match = re.fullmatch(r"(?:请)?(?:记住[，：:]?)?(?:我)?(?:这周|本周)(?:的)?(?:质量课|强度课)(?:临时)?(?:改为|改到|改成|安排在)周([一二三四五六日])[。！!]?",text)
    if match:
        day = today + timedelta(days=list(WEEKDAYS).index(match[1])-today.weekday())
        if day>=today:
            return MemoryInput(kind="TEMP_QUALITY_DAY",value=WEEKDAYS[match[1]],valid_until=day)
        return None
    match=re.fullmatch(r"(?:请)?(?:记住[，：:]?)?我(?:通常|更)?(?:喜欢|偏好)(早晨|早上|晚上|晚间)跑步[。！!]?",text)
    if match:
        return MemoryInput(kind="RUN_TIME",value="MORNING" if match[1] in {"早晨","早上"} else "EVENING")
    match=re.fullmatch(r"(?:请)?(?:记住[，：:]?)?我(?:在)?天热时(?:更)?(?:喜欢|偏好)(轻松跑|休息)[。！!]?",text)
    if match:
        return MemoryInput(kind="HOT_DAY_FORMAT",value="EASY" if match[1]=="轻松跑" else "REST")
    match = re.fullmatch(r"(?:请)?记住[，：:]?我以后每周([一二三四五六日])休息[。！!]?", text)
    if match:
        return MemoryInput(kind="REST_DAY", value=WEEKDAYS[match[1]])
    match = re.fullmatch(r"(?:请)?记住[，：:]?以后(?:每周|周)([一二三四五六日])休息[。！!]?", text)
    if not match:
        match = re.fullmatch(r"以后(?:每周|周)([一二三四五六日])休息(?:[，,]周[一二三四五六日]正常跑)?[。！!]?", text)
    if match:
        return MemoryInput(kind="REST_DAY", value=WEEKDAYS[match[1]])
    match = re.fullmatch(r"(?:请)?记住[，：:]?我喜欢(间歇跑|节奏跑|坡跑|轻松跑)[。！!]?", text)
    if match:
        return MemoryInput(kind="SESSION_FORMAT", value=FORMATS[match[1]])
    match = re.fullmatch(r"(?:请)?记住[，：:]?以后回答(简短|详细)一点[。！!]?", text)
    if match:
        return MemoryInput(kind="ANSWER_DETAIL", value="BRIEF" if match[1] == "简短" else "DETAILED")
    match = re.fullmatch(r"(?:请)?记住[，：:]?我这周([一二三四五六日])休息[。！!]?", text)
    if not match:
        match = re.fullmatch(r"(?:我)?这周([一二三四五六日])有事[，,]不能训练[。！!]?", text)
    if match:
        weekday = list(WEEKDAYS).index(match[1])
        when = today + timedelta(days=weekday - today.weekday())
        if when >= today:
            return MemoryInput(kind="TEMP_REST_DAY", value=WEEKDAYS[match[1]], valid_until=when)
    match = re.fullmatch(r"我考虑跑([\u4e00-\u9fff0-9]{1,20}(?:半马|马拉松|公里赛))[。！!]?", text)
    if match:
        return MemoryInput(kind="GOAL_DISCUSSION", value=match[1])
    match = re.fullmatch(r"以后目标改成半马([0-9]{2,3})分钟[。！!]?", text)
    if match and 40 <= int(match[1]) <= 300:
        return MemoryInput(kind="GOAL_RESULT", value=f"HM:{int(match[1])}")
    if re.fullmatch(r"我不准备跑之前那场比赛了[。！!]?", text):
        return MemoryInput(kind="GOAL_CANCEL", value="CURRENT")
    return None
