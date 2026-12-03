"""User-scoped summaries over stored external activities; never contacts a provider."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from planner_core.database.models import ExternalActivity
from server.common.exceptions import BadRequestError
from server.services.auth_service import signing_key
from server.services.training_fact_policy import recorded_distance
from server.services.weekly_review_stats_service import local_today


class ActivityQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_date: date = Field(description="Inclusive stored activity-date boundary")
    end_date: date = Field(description="Inclusive boundary, no later than product-local today")
    provider: str | None = Field(default=None, pattern=r"^[a-z0-9_-]{1,32}$", description="Stored provider key")
    activity_type: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]{1,64}$", description="Exact stored sport type, not inferred training classification")
    min_distance_m: int | None = Field(default=None, strict=True, ge=0, le=1_000_000)
    max_distance_m: int | None = Field(default=None, strict=True, ge=0, le=1_000_000)
    min_duration_seconds: int | None = Field(default=None, strict=True, ge=0, le=604_800)
    max_duration_seconds: int | None = Field(default=None, strict=True, ge=0, le=604_800)
    min_pace_seconds_per_km: int | None = Field(default=None, strict=True, gt=0, le=10_000)
    max_pace_seconds_per_km: int | None = Field(default=None, strict=True, gt=0, le=10_000)
    limit: int = Field(default=20, strict=True, ge=1, le=30)

    @model_validator(mode="after")
    def validate_ranges(self):
        if not 0 <= (self.end_date - self.start_date).days < 90:
            raise ValueError("Activity window must be 1–90 inclusive days")
        for field in ('distance_m', 'duration_seconds', 'pace_seconds_per_km'):
            lower, upper = getattr(self, f'min_{field}'), getattr(self, f'max_{field}')
            if lower is not None and upper is not None and lower > upper:
                raise ValueError(f"Invalid {field} range")
        return self


class StoredActivitySummary(BaseModel):
    activity_ref: str
    activity_date: date
    start_time_local: datetime
    timezone: str
    source: str
    activity_type: str
    distance_m: float | None
    duration_seconds: int | None
    average_pace_seconds_per_km: int | None
    fetched_at: datetime | None
    data_quality: str


class StoredActivityPage(BaseModel):
    start_date: date
    end_date: date
    items: list[StoredActivitySummary]
    next_cursor: str | None
    coverage: str = 'STORED_VISIBLE_MATCHES_ONLY'
    pagination: str = 'LIVE_KEYSET_ACTIVITY_DATE_AND_ID_DESC'


def _cursor_mac(value: str) -> str:
    return hmac.new(signing_key(), b'gaitlogic-activity-keyset:v1:' + value.encode(), hashlib.sha256).hexdigest()


def _decode(cursor: str, binding: str) -> tuple[date, int, int]:
    try:
        if len(cursor) > 1024:
            raise ValueError()
        body, signature = cursor.split('.')
        if not hmac.compare_digest(_cursor_mac(body), signature):
            raise ValueError()
        tag, day, ref, expiry = json.loads(base64.urlsafe_b64decode(body + '=' * (-len(body) % 4)))
        if tag != binding or type(ref) is not int or ref < 1 or type(expiry) is not int or expiry < time.time():
            raise ValueError()
        return date.fromisoformat(day), ref, expiry
    except (ValueError, TypeError):
        raise BadRequestError('Activity cursor is invalid for this identity or query.', error_code='INVALID_ARGUMENT') from None


def read_activity_page(db: Session, user_id: int, query: ActivityQuery, cursor: str | None = None) -> StoredActivityPage:
    if query.end_date > local_today():
        raise BadRequestError('Activity range cannot end in the future.', error_code='INVALID_ARGUMENT')
    activity = ExternalActivity
    binding = _cursor_mac(f'{user_id}:{query.model_dump_json()}')
    where = [activity.user_id == user_id, activity.activity_date.between(query.start_date, query.end_date),
             activity.source_deleted.is_(False), activity.processing_status != 'ignored']
    if query.provider is not None:
        where.append(activity.provider == query.provider)
    if query.activity_type is not None:
        where.append(activity.activity_type == query.activity_type)
    for field, column in (('distance_m', activity.distance_m), ('duration_seconds', activity.duration_seconds),
                          ('pace_seconds_per_km', activity.average_pace_seconds_per_km)):
        lo, hi = getattr(query, f'min_{field}'), getattr(query, f'max_{field}')
        if lo is not None:
            where.append(column >= lo)
        if hi is not None:
            where.append(column <= hi)
    expires = int(time.time()) + 900
    if cursor:
        day, ref, expires = _decode(cursor, binding)
        where.append(or_(activity.activity_date < day, and_(activity.activity_date == day, activity.id < ref)))
    rows = list(db.execute(select(activity.id, activity.activity_date, activity.start_time_local, activity.timezone,
                                 activity.provider, activity.activity_type, activity.distance_m, activity.duration_seconds,
                                 activity.average_pace_seconds_per_km, activity.fetched_at, activity.data_quality)
                           .where(*where).order_by(activity.activity_date.desc(), activity.id.desc()).limit(query.limit + 1)))
    following = None
    if len(rows) > query.limit:
        last = rows[query.limit - 1]
        body = base64.urlsafe_b64encode(json.dumps([binding, last.activity_date.isoformat(), last.id, expires]).encode()).decode().rstrip('=')
        following = f'{body}.{_cursor_mac(body)}'
    items = [StoredActivitySummary(activity_ref=f'external_activity:{row.id}', activity_date=row.activity_date,
                                  start_time_local=row.start_time_local, timezone=row.timezone, source=row.provider,
                                  activity_type=row.activity_type, distance_m=recorded_distance(row.distance_m),
                                  duration_seconds=row.duration_seconds, average_pace_seconds_per_km=row.average_pace_seconds_per_km,
                                  fetched_at=row.fetched_at, data_quality=row.data_quality) for row in rows[:query.limit]]
    return StoredActivityPage(start_date=query.start_date, end_date=query.end_date, items=items, next_cursor=following)
