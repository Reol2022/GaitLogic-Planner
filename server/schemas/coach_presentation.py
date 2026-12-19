"""Versioned, additive display contract. Never a model write or UI instruction."""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator


class PresentationModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class DisplayMetric(PresentationModel):
    label: str = Field(min_length=1, max_length=80)
    value: float
    unit: Literal["km", "m", "s", "s/km", "bpm", "count", "%", "spm"]


class DisplayRow(PresentationModel):
    label: str = Field(min_length=1, max_length=80)
    metrics: list[DisplayMetric] = Field(min_length=1, max_length=8)


class ResponseBlock(PresentationModel):
    type: Literal["metric_card", "metric_comparison", "training_volume_chart", "training_splits",
                  "evidence_card", "knowledge_citation", "training_proposal", "warning_card"]
    id: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=100)
    evidence_ref: str = Field(min_length=1, max_length=100)
    source_kind: Literal["training_record", "deterministic", "knowledge", "coach_judgment", "proposal"]
    source_label: str = Field(min_length=1, max_length=160)
    range_start: date | None = None
    range_end: date | None = None
    rows: list[DisplayRow] = Field(default_factory=list, max_length=50)
    detail: str | None = Field(default=None, max_length=600)


class TermAnnotation(PresentationModel):
    term_id: str
    name_zh: str
    name_en: str
    aliases: list[str]
    category: str
    definition: str
    applicability: str
    common_misconceptions: str
    source_ids: list[str]
    version: str
    status: Literal["active"] = "active"


class SuggestedQuestion(PresentationModel):
    id: str = Field(min_length=1, max_length=80)
    question: str = Field(min_length=1, max_length=300)


class FollowUpRef(PresentationModel):
    message_id: str = Field(min_length=1, max_length=64)
    question_id: str = Field(min_length=1, max_length=80)


class PresentationAction(PresentationModel):
    type: Literal["open_adaptive_proposal"]
    proposal_id: int = Field(gt=0)


class CoachPresentation(PresentationModel):
    schema_version: Literal["1.0"] = "1.0"
    blocks: list[ResponseBlock] = Field(default_factory=list, max_length=12)
    term_annotations: list[TermAnnotation] = Field(default_factory=list, max_length=20)
    suggested_questions: list[SuggestedQuestion] = Field(default_factory=list, max_length=3)
    # A navigation-only action is deliberately not a mutation. Actual proposal
    # preview/approval/apply remain in the existing owner-checked business API.
    actions: list[PresentationAction] = Field(default_factory=list, max_length=1)

    @model_validator(mode="before")
    @classmethod
    def ignore_unknown_blocks(cls, data):
        if isinstance(data, dict) and isinstance(data.get("blocks"), list):
            valid = []
            for item in data["blocks"]:
                try:
                    valid.append(ResponseBlock.model_validate(item))
                except ValidationError:
                    continue
            data = {**data, "blocks": valid}
        return data


def read_presentation(value) -> CoachPresentation | None:
    """Unknown versions or damaged historical extensions leave the text intact."""
    try:
        return CoachPresentation.model_validate(value) if value is not None else None
    except ValidationError:
        return None
