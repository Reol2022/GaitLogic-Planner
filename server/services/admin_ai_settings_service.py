from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from planner_core.config import get_settings
from planner_core.database.models import AdminAISettings, AdminAuditEvent
from server.schemas.admin_ai_settings import AdminAISettingsRead, AdminAISettingsUpdate

SETTINGS_ROW_ID = 1


@dataclass(frozen=True)
class EffectiveAISettings:
    ai_api_key: str | None
    ai_base_url: str
    ai_model: str
    ai_timeout_seconds: int
    ai_plan_daily_limit: int
    ai_plan_cooldown_seconds: int
    temperature: float
    top_p: float
    max_tokens_per_week: int
    max_tokens_cap: int


def get_or_create_admin_ai_settings(db: Session) -> AdminAISettings:
    settings = get_settings()
    row = db.scalar(select(AdminAISettings).where(AdminAISettings.id == SETTINGS_ROW_ID))
    if row is not None:
        return row

    row = AdminAISettings(
        id=SETTINGS_ROW_ID,
        deepseek_base_url=settings.deepseek_base_url,
        deepseek_model=settings.deepseek_model,
        deepseek_api_key=settings.ai_api_key,
        deepseek_timeout_seconds=settings.deepseek_timeout_seconds,
        ai_plan_daily_limit=settings.ai_plan_daily_limit,
        ai_plan_cooldown_seconds=settings.ai_plan_cooldown_seconds,
        temperature=Decimal("0.40"),
        top_p=Decimal("0.90"),
        max_tokens_per_week=1600,
        max_tokens_cap=24000,
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.get(AdminAISettings, SETTINGS_ROW_ID)
        if existing is None:
            raise
        return existing
    db.refresh(row)
    return row


def mask_api_key(value: str | None) -> str | None:
    if not value:
        return None
    if len(value) <= 8:
        return "****"
    return f"{value[:4]}****{value[-4:]}"


def to_read_schema(row: AdminAISettings) -> AdminAISettingsRead:
    return AdminAISettingsRead(
        id=row.id,
        provider=provider_for_base_url(row.deepseek_base_url),
        base_url=row.deepseek_base_url,
        model_name=row.deepseek_model,
        timeout_seconds=row.deepseek_timeout_seconds,
        ai_plan_daily_limit=row.ai_plan_daily_limit,
        ai_plan_cooldown_seconds=row.ai_plan_cooldown_seconds,
        temperature=float(row.temperature),
        top_p=float(row.top_p),
        max_tokens_per_week=row.max_tokens_per_week,
        max_tokens_cap=row.max_tokens_cap,
        has_api_key=bool(row.deepseek_api_key),
        api_key_preview=mask_api_key(row.deepseek_api_key),
        updated_at=row.updated_at,
    )


def provider_for_base_url(base_url: str) -> str:
    if "deepseek.com" in base_url:
        return "deepseek"
    if "openai.com" in base_url:
        return "openai"
    return "custom"


def get_admin_ai_settings(db: Session) -> AdminAISettingsRead:
    return to_read_schema(get_or_create_admin_ai_settings(db))


def update_admin_ai_settings(
    db: Session,
    payload: AdminAISettingsUpdate,
    admin_user_id: int,
) -> AdminAISettingsRead:
    row = get_or_create_admin_ai_settings(db)
    row.deepseek_base_url = payload.base_url
    row.deepseek_model = payload.model_name
    if payload.api_key is not None:
        row.deepseek_api_key = payload.api_key.strip() or None
    row.deepseek_timeout_seconds = payload.timeout_seconds
    row.ai_plan_daily_limit = payload.ai_plan_daily_limit
    row.ai_plan_cooldown_seconds = payload.ai_plan_cooldown_seconds
    row.temperature = Decimal(str(payload.temperature))
    row.top_p = Decimal(str(payload.top_p))
    row.max_tokens_per_week = payload.max_tokens_per_week
    row.max_tokens_cap = payload.max_tokens_cap
    row.updated_by_id = admin_user_id
    row.config_version += 1
    db.add(AdminAuditEvent(actor_user_id=admin_user_id,action='LEGACY_AI_SETTINGS_UPDATED',target_type='ai_settings',target_id=row.id,changed_fields=sorted(payload.model_fields_set)))
    db.commit()
    db.refresh(row)
    return to_read_schema(row)


def get_effective_ai_settings(db: Session | None = None) -> EffectiveAISettings:
    env_settings = get_settings()
    if db is None:
        return EffectiveAISettings(
            ai_api_key=env_settings.ai_api_key,
            ai_base_url=env_settings.deepseek_base_url,
            ai_model=env_settings.deepseek_model,
            ai_timeout_seconds=env_settings.deepseek_timeout_seconds,
            ai_plan_daily_limit=env_settings.ai_plan_daily_limit,
            ai_plan_cooldown_seconds=env_settings.ai_plan_cooldown_seconds,
            temperature=0.4,
            top_p=0.9,
            max_tokens_per_week=1600,
            max_tokens_cap=24000,
        )

    row = get_or_create_admin_ai_settings(db)
    return EffectiveAISettings(
        ai_api_key=row.deepseek_api_key or env_settings.ai_api_key,
        ai_base_url=row.deepseek_base_url or env_settings.deepseek_base_url,
        ai_model=row.deepseek_model or env_settings.deepseek_model,
        ai_timeout_seconds=row.deepseek_timeout_seconds or env_settings.deepseek_timeout_seconds,
        ai_plan_daily_limit=row.ai_plan_daily_limit,
        ai_plan_cooldown_seconds=row.ai_plan_cooldown_seconds,
        temperature=float(row.temperature),
        top_p=float(row.top_p),
        max_tokens_per_week=row.max_tokens_per_week,
        max_tokens_cap=row.max_tokens_cap,
    )
