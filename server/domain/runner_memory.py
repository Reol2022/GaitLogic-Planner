"""Closed vocabulary: neither prompts nor sensitive prose can be stored."""

import re
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

Kind = Literal["REST_DAY", "SESSION_FORMAT", "ANSWER_DETAIL", "TEMP_REST_DAY"]
VALUES = {
    "REST_DAY": ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"),
    "TEMP_REST_DAY": ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"),
    "SESSION_FORMAT": ("INTERVAL", "TEMPO", "HILLS", "EASY"),
    "ANSWER_DETAIL": ("BRIEF", "DETAILED"),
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
        if self.value not in VALUES[self.kind]:
            raise ValueError("unsupported memory value")
        if (self.kind == "TEMP_REST_DAY") != (self.valid_until is not None):
            raise ValueError("only temporary constraints accept and require an expiry date")
        return self


class MemorySetting(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool


def extract_candidate(message: str, today: date) -> MemoryInput | None:
    """Standalone explicit commands only; ignore quotes, hypotheticals and third parties."""
    text = message.strip()
    match = re.fullmatch(r"(?:请)?记住[，：:]?我以后每周([一二三四五六日])休息[。！!]?", text)
    if match:
        return MemoryInput(kind="REST_DAY", value=WEEKDAYS[match[1]])
    match = re.fullmatch(r"(?:请)?记住[，：:]?我喜欢(间歇跑|节奏跑|坡跑|轻松跑)[。！!]?", text)
    if match:
        return MemoryInput(kind="SESSION_FORMAT", value=FORMATS[match[1]])
    match = re.fullmatch(r"(?:请)?记住[，：:]?以后回答(简短|详细)一点[。！!]?", text)
    if match:
        return MemoryInput(kind="ANSWER_DETAIL", value="BRIEF" if match[1] == "简短" else "DETAILED")
    match = re.fullmatch(r"(?:请)?记住[，：:]?我这周([一二三四五六日])休息[。！!]?", text)
    if match:
        weekday = list(WEEKDAYS).index(match[1])
        when = today + timedelta(days=weekday - today.weekday())
        if when >= today:
            return MemoryInput(kind="TEMP_REST_DAY", value=WEEKDAYS[match[1]], valid_until=when)
    return None
