from datetime import date as CalendarDate, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from planner_core.enums import WorkoutMainTypeNormalized
from server.domain.structured_workout import WorkoutSpecification


class LibraryInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True, hide_input_in_errors=True)


class TemplateContent(LibraryInput):
    training_type: WorkoutMainTypeNormalized
    scope: Literal['FULL_WORKOUT', 'MAIN_SET_ONLY']
    purpose: str | None = Field(default=None, max_length=1000)
    tags: list[Annotated[str, Field(min_length=1, max_length=32)]] = Field(default_factory=list, max_length=12)
    specification: WorkoutSpecification

    @model_validator(mode='after')
    def validate_workout(self):
        if self.training_type == WorkoutMainTypeNormalized.rest:
            raise ValueError('REST_IS_NOT_A_RUNNING_TEMPLATE')
        if self.scope == 'MAIN_SET_ONLY' and any(s.kind in {'WARMUP', 'COOLDOWN'} for s in self.specification.expanded_steps()):
            raise ValueError('MAIN_SET_CONTAINS_WARMUP_OR_COOLDOWN')
        return self


class TemplateSummary(BaseModel):
    template_id: int
    revision: int
    archived: bool
    name: str
    training_type: WorkoutMainTypeNormalized
    scope: Literal['FULL_WORKOUT', 'MAIN_SET_ONLY']
    tags: list[str]
    created_at: datetime
    updated_at: datetime


class TemplateRead(TemplateSummary):
    purpose: str | None
    specification: WorkoutSpecification


class TemplatePage(BaseModel):
    items: list[TemplateSummary]
    next_before_id: int | None


class TemplateChange(LibraryInput):
    operation: Literal['CREATE_TEMPLATE', 'UPDATE_TEMPLATE', 'ARCHIVE_TEMPLATE', 'SCHEDULE_TEMPLATE']
    client_request_id: str = Field(min_length=8, max_length=128)
    template_id: int | None = Field(default=None, strict=True, gt=0)
    expected_revision: int | None = Field(default=None, strict=True, ge=1)
    content: TemplateContent | None = None
    date: CalendarDate | None = None
    session_index: int | None = Field(default=None, strict=True, ge=1, le=20)

    @model_validator(mode='after')
    def verify_operation(self):
        has_ref = self.template_id is not None or self.expected_revision is not None
        if self.operation == 'CREATE_TEMPLATE':
            if has_ref or self.content is None:
                raise ValueError('CREATE_REQUIRES_CONTENT_ONLY')
        elif self.template_id is None or self.expected_revision is None:
            raise ValueError('TEMPLATE_ID_AND_REVISION_REQUIRED')
        if self.operation == 'UPDATE_TEMPLATE' and self.content is None:
            raise ValueError('UPDATE_REQUIRES_CONTENT')
        if self.operation in {'ARCHIVE_TEMPLATE', 'SCHEDULE_TEMPLATE'} and self.content is not None:
            raise ValueError('UNEXPECTED_CONTENT')
        if self.operation == 'SCHEDULE_TEMPLATE':
            if self.date is None or self.session_index is None:
                raise ValueError('DATE_AND_SESSION_REQUIRED')
        elif self.date is not None or self.session_index is not None:
            raise ValueError('UNEXPECTED_CALENDAR_SLOT')
        return self
