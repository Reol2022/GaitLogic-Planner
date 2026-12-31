from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
import secrets
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from math import isfinite
from threading import Event, Thread
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo
from planner_core.config import get_settings

from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from planner_core.database.models import (
    AIPlanDraft,
    AIPlanDraftWorkout,
    AIPlanJob,
    AIPlanQuota,
    PlannedWorkout,
    TrainingBlock,
    TrainingCycle,
    WorkoutLog,
    UserAccount,
)
from planner_core.enums import AIPlanDraftStatus, AIPlanJobStatus, BlockType, WorkoutStatusNormalized, TrainingCycleStatus
from planner_core.utils.excel_parse import normalize_workout_main_type
from server.common.exceptions import BadRequestError, ConflictError, NotFoundError, ServiceUnavailableError, TooManyRequestsError
from server.schemas.ai_plan import (
    AIPlanApplyPreview, AIPlanApplyResponse, AIPlanDraftRead, AIPlanDraftVersion, AIPlanDraftWorkoutRead, AIPlanGenerateRequest, AIPlanJobRead,
    AIPlanQuotaRead, AIPlanRevisionScope, PlanContextRead,
)
from server.schemas.runner_state import RiskFlagCode
from server.domain.structured_workout import (
    PaceTarget,
    WorkoutSpecification,
    prescription_totals,
    render_run_paces,
    render_workout_steps,
    validate_prescription_totals,
)
from pydantic import ValidationError
from server.services.admin_ai_settings_service import EffectiveAISettings, get_effective_ai_settings
from server.services.ai_coach_preference_service import (
    get_or_create_preference,
    preference_to_prompt_dict,
)
from server.services.ai_plan_knowledge_service import retrieve_ai_plan_knowledge
from server.services.ai_plan_prompt import (
    build_ai_plan_batch_prompt,
    build_ai_plan_outline_prompt,
    build_ai_plan_system_prompt,
    build_ai_plan_user_prompt,
)
from server.model_tasks import generation_profile
from server.provider_reliability import RetryPolicy, classify_provider_exception
from server.services.ai_plan_context_service import build_plan_context
from server.services.ai_plan_constraints import (
    is_disabled_workout_type,
    split_disabled_workout_types,
    validate_plan_constraints,
)
from server.services.ai_plan_calendar import plan_calendar
from server.services.ai_plan_quality import PaceBasis, plan_pace_basis, plan_volume_warnings
from server.services import ai_plan_revision
from server.services.workout_compiler import WorkoutCompileError, compile_plan_weeks

MAX_INPUT_JSON_CHARS = 20000
AI_PLAN_OUTPUT_CONTRACT = "2.4.0"
SUPPORTED_AI_PLAN_CONTRACTS = ("2.1.0", "2.2.0", "2.3.0", AI_PLAN_OUTPUT_CONTRACT)
NUMERIC_PACE = re.compile(
    r"(?:\d{1,2}\s*[:：]\s*\d{2}|\d{1,2}\s*[分'′’]\s*\d{0,2}\s*[秒″”]?)"
    r"\s*(?:[/／]\s*(?:km|公里|千米)|每公里)"
    r"|(?:每公里|配速)\s*[:：]?\s*(?:约|控制在|为)?\s*\d{1,2}\s*[:：分'′’]"
    r"|\d+(?:\.\d+)?\s*km\s*[/／]\s*h",
    re.IGNORECASE,
)
NUMERIC_PACE_FIELD = re.compile(r"\d\s*[:：'′’分]|^\s*\d+(?:\.\d+)?\s*$")
ALLOWED_MAIN_TYPES = {"REC", "E", "LSD", "M", "T1", "T2", "I", "R", "Rest", "Mixed"}
HIGH_INTENSITY_TYPES = {"T1", "T2", "I", "R", "Mixed"}
RUNNER_STATE_RISK_CODES = frozenset(code.value for code in RiskFlagCode)
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DeepSeekResult:
    content: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    finish_reason: str | None = None
    reasoning_length: int = 0


class AIPlanOutputError(BadRequestError):
    def __init__(
        self,
        category: str,
        reason: str,
        *,
        safe_detail: str | None = None,
        retry_hint: str | None = None,
    ):
        self.category = category
        self.safe_detail = safe_detail
        self.retry_hint = retry_hint
        super().__init__(
            f'模型已返回课表，但{reason}。本次未保存为可应用草稿，未扣除成功生成额度。',
            error_code='AI_PLAN_' + category,
        )


class AIPlanExecutionStopped(RuntimeError):
    """The async worker lost its right to make further provider calls."""


def canonical_input(payload: AIPlanGenerateRequest) -> dict[str, Any]:
    return payload.model_dump(mode="json")


def prompt_hash_for_input(input_json: dict[str, Any]) -> str:
    raw = json.dumps(input_json, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if len(raw) > MAX_INPUT_JSON_CHARS:
        raise BadRequestError("AI 课表输入过长，请减少备注内容。")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _lock_plan_account(db: Session, user_id: int) -> None:
    if db.scalar(select(UserAccount.id).where(UserAccount.id == user_id).with_for_update()) is None:
        raise NotFoundError("User not found.")


def get_or_create_today_quota(db: Session, user_id: int, runtime: EffectiveAISettings | None = None) -> AIPlanQuota:
    runtime = runtime or get_effective_ai_settings(db)
    _lock_plan_account(db, user_id)
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    quota = db.scalar(
        select(AIPlanQuota).where(AIPlanQuota.user_id == user_id, AIPlanQuota.quota_date == today)
        .with_for_update().execution_options(populate_existing=True)
    )
    if quota is None:
        quota = AIPlanQuota(
            user_id=user_id,
            quota_date=today,
            daily_limit=runtime.ai_plan_daily_limit,
            used_count=0,
        )
        db.add(quota)
        db.flush()
    return quota


def check_ai_plan_quota(db: Session, user_id: int, runtime: EffectiveAISettings | None = None) -> AIPlanQuota:
    runtime = runtime or get_effective_ai_settings(db)
    quota = get_or_create_today_quota(db, user_id, runtime)
    quota.daily_limit = runtime.ai_plan_daily_limit
    if quota.used_count >= quota.daily_limit:
        raise TooManyRequestsError("今日 AI 课表生成次数已用完。")
    if runtime.ai_plan_cooldown_seconds > 0 and quota.last_generated_at is not None:
        elapsed = (datetime.utcnow() - quota.last_generated_at).total_seconds()
        if elapsed < runtime.ai_plan_cooldown_seconds:
            raise TooManyRequestsError("AI 课表生成过于频繁，请稍后再试。")
    return quota


def get_quota_status(db: Session, user_id: int) -> AIPlanQuotaRead:
    runtime = get_effective_ai_settings(db)
    quota = get_or_create_today_quota(db, user_id, runtime)
    quota.daily_limit = runtime.ai_plan_daily_limit
    remaining = max(quota.daily_limit - quota.used_count, 0)
    can_generate = remaining > 0
    if runtime.ai_plan_cooldown_seconds > 0 and quota.last_generated_at is not None:
        elapsed = (datetime.utcnow() - quota.last_generated_at).total_seconds()
        if elapsed < runtime.ai_plan_cooldown_seconds:
            can_generate = False
    db.commit()
    return AIPlanQuotaRead(
        model_name=runtime.ai_model,
        daily_limit=quota.daily_limit,
        used_count=quota.used_count,
        remaining_count=remaining,
        last_generated_at=quota.last_generated_at,
        cooldown_seconds=runtime.ai_plan_cooldown_seconds,
        can_generate=can_generate,
    )


def return_cached_draft_if_same_prompt(db: Session, user_id: int, prompt_hash: str) -> AIPlanDraft | None:
    since = datetime.utcnow() - timedelta(hours=24)
    job = db.scalar(
        select(AIPlanJob)
        .options(selectinload(AIPlanJob.draft).selectinload(AIPlanDraft.workouts))
        .where(
            AIPlanJob.user_id == user_id,
            AIPlanJob.prompt_hash == prompt_hash,
            AIPlanJob.status == AIPlanJobStatus.success,
            AIPlanJob.created_at >= since,
            AIPlanJob.draft.has(user_id=user_id, status=AIPlanDraftStatus.draft),
        )
        .order_by(AIPlanJob.created_at.desc(), AIPlanJob.id.desc())
    )
    if job and job.draft:
        family = _draft_family(db, job.draft)
        current = family[0][0] if family else job.draft
        if current.status == AIPlanDraftStatus.draft:
            current.workouts.sort(key=lambda workout: workout.sort_order)
            return current
    return None


def save_job(db: Session, user_id: int, model_name: str, prompt_hash: str, input_json: dict[str, Any]) -> AIPlanJob:
    job = AIPlanJob(
        user_id=user_id,
        status=AIPlanJobStatus.running,
        model_name=model_name,
        prompt_hash=prompt_hash,
        input_json=input_json,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def calculate_max_tokens(plan_weeks: int, runtime: EffectiveAISettings) -> int:
    return generation_profile(get_settings(), plan_weeks, runtime.ai_timeout_seconds).max_output_tokens


def call_ai_model(
    system_prompt: str,
    user_prompt: str,
    plan_weeks: int,
    runtime: EffectiveAISettings,
    attempt: int = 0,
    *,
    max_tokens_override: int | None = None,
    timeout_override: float | None = None,
) -> DeepSeekResult:
    if not runtime.ai_api_key:
        raise BadRequestError("AI_API_KEY is not configured.")

    try:
        from openai import OpenAI
    except ImportError as exc:
        raise BadRequestError("OpenAI-compatible SDK is not installed.") from exc

    settings = get_settings()
    profile = generation_profile(settings, plan_weeks, runtime.ai_timeout_seconds)
    timeout = timeout_override if timeout_override is not None else profile.request_timeout_seconds
    if max_tokens_override is not None:
        max_tokens = max_tokens_override
    elif not profile.thinking_enabled:
        max_tokens = min(profile.tokens_for_attempt(attempt), 16384 if plan_weeks > 4 else 8192)
    else:
        max_tokens = profile.tokens_for_attempt(attempt)

    request_kwargs: dict[str, Any] = {
        "model": runtime.ai_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }
    if settings.coach_provider_dialect != "openai_generic":
        request_kwargs["extra_body"] = {
            "thinking": {"type": "enabled" if profile.thinking_enabled else "disabled"}
        }
        if profile.thinking_enabled:
            request_kwargs["reasoning_effort"] = profile.reasoning_effort
        else:
            request_kwargs["temperature"] = runtime.temperature
            request_kwargs["top_p"] = runtime.top_p
    elif not profile.thinking_enabled:
        request_kwargs["temperature"] = runtime.temperature
        request_kwargs["top_p"] = runtime.top_p

    with OpenAI(api_key=runtime.ai_api_key, base_url=runtime.ai_base_url,
                timeout=timeout, max_retries=0) as client:
        response = client.chat.completions.create(**request_kwargs)
    choice = response.choices[0] if response.choices else None
    content = choice.message.content if choice else ""
    reasoning = getattr(choice.message, "reasoning_content", None) if choice else ""
    usage = getattr(response, "usage", None)
    return DeepSeekResult(
        content=content or "",
        input_tokens=getattr(usage, "prompt_tokens", None),
        output_tokens=getattr(usage, "completion_tokens", None),
        total_tokens=getattr(usage, "total_tokens", None),
        finish_reason=getattr(choice, "finish_reason", None),
        reasoning_length=len(reasoning or ""),
    )


call_deepseek = call_ai_model


def _invoke_provider(
    system_prompt: str,
    user_prompt: str,
    plan_weeks: int,
    runtime: EffectiveAISettings,
    attempt: int = 0,
    *,
    max_tokens_override: int | None = None,
    timeout_override: float | None = None,
) -> DeepSeekResult:
    if call_deepseek is call_ai_model:
        return call_deepseek(
            system_prompt,
            user_prompt,
            plan_weeks,
            runtime,
            attempt,
            max_tokens_override=max_tokens_override,
            timeout_override=timeout_override,
        )
    return call_deepseek(system_prompt, user_prompt, plan_weeks, runtime, attempt)


def normalize_ai_generation_exception(exc: Exception) -> Exception:
    status_code = getattr(exc, "status_code", None)
    message = str(exc)
    lowered = message.lower()
    if status_code == 402 or "insufficient balance" in lowered:
        return BadRequestError("AI 服务账户余额不足，请充值或更换可用 API Key。")
    if status_code in {500, 501, 502, 503, 504}:
        return ServiceUnavailableError("AI 模型服务暂时不可用，请稍后在历史草稿中查看结果或重新生成。")
    if "timeout" in lowered or "timed out" in lowered or "read timed out" in lowered:
        return ServiceUnavailableError("AI 模型响应超时，请稍后在历史草稿中查看结果或重新生成。")
    return BadRequestError("AI 课表生成失败，请稍后重试或联系管理员检查安全错误类别。")


def parse_json_date(value: Any, field_name: str) -> date | None:
    if value in (None, ""):
        return None
    if not isinstance(value, str):
        raise BadRequestError(f"{field_name} must be a date string.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise BadRequestError(f"{field_name} format must be YYYY-MM-DD.") from exc


def load_ai_json(output: str | dict[str, Any]) -> dict[str, Any]:
    if isinstance(output, dict):
        return output
    stripped = output.strip()
    if stripped.startswith("```"):
        match = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", stripped, re.DOTALL | re.IGNORECASE)
        if not match:
            raise BadRequestError("AI output must be raw JSON, not Markdown.")
        stripped = match.group(1).strip()
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError as exc:
        raise BadRequestError("AI output is not valid JSON.") from exc
    if not isinstance(data, dict):
        raise BadRequestError("AI output must be a JSON object.")
    return data


def validate_ai_output(
    output: str | dict[str, Any],
    expected_plan_weeks: int | None = None,
    *,
    allow_unestimated_distance: bool = False,
) -> dict[str, Any]:
    data = load_ai_json(output)
    if "weeks" not in data:
        raise BadRequestError("AI output missing required field: weeks.")
    if not isinstance(data["weeks"], list) or not data["weeks"]:
        raise BadRequestError("AI output weeks must be a non-empty list.")
    if expected_plan_weeks is not None and len(data["weeks"]) != expected_plan_weeks:
        raise BadRequestError(
            f"AI output weeks count mismatch: expected {expected_plan_weeks}, got {len(data['weeks'])}."
        )

    parse_json_date(data.get("start_date"), "start_date")
    parse_json_date(data.get("end_date"), "end_date")
    parse_json_date(data.get("target_race_date"), "target_race_date")

    high_intensity_dates: set[date] = set()
    for week_index, week in enumerate(data["weeks"], start=1):
        if not isinstance(week, dict):
            raise BadRequestError(f"Week {week_index} must be an object.")
        if not isinstance(week.get("workouts"), list):
            raise BadRequestError(f"Week {week_index} workouts must be a list.")
        planned_week_km = week.get("planned_distance_km", 0)
        if not (allow_unestimated_distance and planned_week_km is None) and not isinstance(planned_week_km, (int, float)):
            raise BadRequestError("planned_distance_km must be numeric.")

        for workout_index, workout in enumerate(week["workouts"], start=1):
            if not isinstance(workout, dict):
                raise BadRequestError(f"Workout {workout_index} must be an object.")
            workout_date = parse_json_date(workout.get("date"), "workout.date")
            planned_km = workout.get("planned_distance_km", 0)
            if planned_km is not None and not isinstance(planned_km, (int, float)):
                raise BadRequestError("planned_distance_km must be numeric.")
            if not workout.get("planned_content"):
                raise BadRequestError("workout planned_content is required.")
            if "target_pace_text" not in workout:
                raise BadRequestError("workout target_pace_text is required.")

            main_type = workout.get("main_type")
            if main_type not in ALLOWED_MAIN_TYPES:
                raise BadRequestError(f"Invalid main_type: {main_type}.")
            if main_type != "Rest" and not workout.get("focus_note"):
                raise BadRequestError("workout focus_note is required for non-rest workouts.")

            if main_type in HIGH_INTENSITY_TYPES and workout_date is not None:
                high_intensity_dates.add(workout_date)

    if any(day + timedelta(days=1) in high_intensity_dates for day in high_intensity_dates):
        raise BadRequestError("AI output has consecutive high-intensity workouts.")

    return data


def _reject_unavailable_pace(basis: PaceBasis) -> None:
    if basis == "DISABLED":
        raise AIPlanOutputError("OUTPUT_SCHEMA_INVALID", "已关闭配速建议，课表中仍包含配速建议")
    raise AIPlanOutputError("CONSTRAINT_VIOLATION", "缺少可比较的近期跑力依据，不能下达数值配速处方")


def validate_generated_plan(
    content: str, payload: AIPlanGenerateRequest, disabled_types=(), *, plan_context: dict | None = None,
) -> dict:
    """Derive display totals from daily distances; never rewrite workouts."""
    try:
        data = dict(load_ai_json(content))
    except BadRequestError:
        raise AIPlanOutputError('OUTPUT_PARSE_FAILED', '返回内容不是完整有效的 JSON') from None
    calendar = plan_calendar(payload.plan_start_date, payload.plan_weeks, payload.target_race_date)
    if payload.require_structured_prescription and data.get('prescription_version')!='1.0':
        raise AIPlanOutputError('OUTPUT_SCHEMA_INVALID','当前请求必须返回结构化训练处方版本 1.0')
    # These are authoritative user inputs, not invented model training facts.
    for key, value in {
        'start_date': payload.plan_start_date.isoformat(), 'end_date': calendar.end.isoformat(),
        'target_race_date': payload.target_race_date.isoformat() if payload.target_race_date else None,
        'target_result': payload.target_result,
        'target_distance': payload.target_distance.value if payload.target_distance is not None else None,
    }.items():
        data.setdefault(key, value)
    data["target_race_name"] = payload.target_race_name or None
    try:
        validate_ai_output(data, expected_plan_weeks=payload.plan_weeks,
                           allow_unestimated_distance=data.get("prescription_version") == "1.0")
    except BadRequestError as exc:
        if exc.message == 'AI output has consecutive high-intensity workouts.':
            raise AIPlanOutputError('SAFETY_BOUNDARY', '安排了连续两天高强度训练，已按训练安全规则拦截') from None
        # Do not expose model-supplied field values or raw parser exceptions.
        reasons = {
            'planned_distance_km must be numeric.': '训练距离字段不是数字',
            'workout planned_content is required.': '缺少具体训练内容',
            'workout target_pace_text is required.': '缺少配速字段（无配速建议时也需提供空字段）',
            'workout focus_note is required for non-rest workouts.': '缺少训练目的、执行注意与降级说明',
        }
        if exc.message.startswith('AI output weeks count mismatch:'):
            reason = f'返回周数不等于请求的 {payload.plan_weeks} 周'
        else:
            reason = reasons.get(exc.message, '课表字段、日期或训练类型不符合输出格式')
        raise AIPlanOutputError('OUTPUT_SCHEMA_INVALID', reason) from None
    if not isinstance(data.get('title'), str) or not data['title'].strip() or len(data['title']) > 128:
        raise AIPlanOutputError('OUTPUT_SCHEMA_INVALID', '计划标题缺失或过长')
    risks = data.get('risk_notes')
    if not isinstance(risks, list) or not risks or len(risks) > 30 or any(not isinstance(item,str) or not item.strip() for item in risks):
        raise AIPlanOutputError('OUTPUT_SCHEMA_INVALID', '缺少有效的风险提示列表')
    # The daily prescriptions are authoritative, not the model's arithmetic.
    # Invalid distances must reach the existing validator unchanged. Only the
    # redundant weekly display total is derived; no workout/constraint is repaired.
    corrected_totals = 0
    for week in data['weeks']:
        distances = [workout.get('planned_distance_km') for workout in week['workouts']]
        if distances and all(
            not isinstance(value, bool) and isinstance(value, (int, float))
            and isfinite(value) and 0 <= value <= 100 for value in distances
        ):
            total = float(sum((Decimal(str(value)) for value in distances), Decimal(0)))
            raw_week_total = week.get('planned_distance_km')
            mismatch = (
                isinstance(raw_week_total, bool)
                or not isinstance(raw_week_total, (int, float))
                or not isfinite(raw_week_total)
                or abs(Decimal(str(raw_week_total)) - Decimal(str(total))) > Decimal('0.1')
            )
            if mismatch:
                if data.get("prescription_version") == "1.0":
                    raise AIPlanOutputError("CONSTRAINT_VIOLATION","结构化处方周跑量与每日距离合计不一致")
                corrected_totals += 1
            week['planned_distance_km'] = total
    if corrected_totals:
        logger.info('ai_plan_weekly_totals_derived corrected_weeks=%s', corrected_totals)
    try:
        validate_plan_constraints(data, payload, disabled_types)
    except BadRequestError as exc:
        # Constraint messages are fixed server-authored explanations, not raw output.
        reason = exc.message.removeprefix('计划未通过约束检查：').rstrip('。')
        raise AIPlanOutputError('CONSTRAINT_VIOLATION', reason) from None
    if all(workout["main_type"] == "Rest" for week in data["weeks"] for workout in week["workouts"]):
        raise AIPlanOutputError("CONSTRAINT_VIOLATION", "整份草稿全部是休息，没有可执行的跑步训练")

    pace_basis = plan_pace_basis(payload, plan_context)
    numeric_pace_allowed = pace_basis in {"VERIFIED", "OBSERVED"}
    # Server-render executable structure after validation, so the text shown in
    # a saved draft cannot disagree with its repeat/recovery arithmetic.
    for week in data["weeks"]:
        for workout in week["workouts"]:
            if workout.get("structured_workout") is not None:
                spec = WorkoutSpecification.model_validate(workout["structured_workout"])
                if not numeric_pace_allowed and any(
                    isinstance(step.target, PaceTarget) for step in spec.expanded_steps()
                ):
                    _reject_unavailable_pace(pace_basis)
                workout["structured_workout"] = spec.model_dump(mode="json")
                workout["planned_content"] = "\n".join([spec.name,*render_workout_steps(spec)])
                workout["target_pace_text"] = render_run_paces(spec)
            if not numeric_pace_allowed:
                pace_text = str(workout.get("target_pace_text") or "")
                if ((pace_basis == "DISABLED" and pace_text) or NUMERIC_PACE_FIELD.search(pace_text) or any(
                    NUMERIC_PACE.search(str(workout.get(field) or ""))
                    for field in ("planned_content", "focus_note", "target_pace_text")
                )):
                    _reject_unavailable_pace(pace_basis)
        if not numeric_pace_allowed and NUMERIC_PACE.search(str(week.get("focus") or "")):
            _reject_unavailable_pace(pace_basis)
    if not numeric_pace_allowed and any(
        NUMERIC_PACE.search(str(note or "")) for note in [data.get("summary"), *risks]
    ):
        _reject_unavailable_pace(pace_basis)
    warnings = plan_volume_warnings(payload, calendar, data["weeks"], plan_context)
    if pace_basis == "INSUFFICIENT":
        warnings.append("近期跑力依据不足，草稿使用时长、距离或主观强度安排训练，暂不提供数值配速。")
    elif pace_basis == "OBSERVED":
        warnings.append("配速如有提供仅作估算参考，依据是近期设备比赛观测，仍需结合当日状态复核。")
    context_warnings = [issue["message"] for issue in (plan_context or {}).get("feasibility", [])]
    data["risk_notes"] = list(dict.fromkeys([*warnings, *context_warnings, *risks]))[:30]
    data["prescription_validation"] = prescription_validation(data)
    return data


def prescription_validation(data: dict) -> dict:
    weeks = []
    all_structured = True
    for week in data.get("weeks", []):
        rows = week.get("workouts",[])
        sessions = [row for row in rows if row.get("main_type")!="Rest"]
        complete = all(row.get("structured_workout") is not None for row in sessions)
        all_structured &= complete
        zones = {}
        quality = None
        distance_kind = 'UNKNOWN'
        distance_bounds = None
        if complete:
            totals = [prescription_totals(WorkoutSpecification.model_validate(row["structured_workout"])) for row in sessions]
            if all(item.distance_m.kind!="UNKNOWN" for item in totals):
                distance_kind = "EXACT" if all(item.distance_m.kind=="EXACT" for item in totals) else "ESTIMATED"
                distance_bounds=[round(sum(item.distance_m.lower for item in totals)/1000,3),
                                 round(sum(item.distance_m.upper for item in totals)/1000,3)]
            if all(item.quality_distance_m.kind=="EXACT" for item in totals):
                quality = round(sum(item.quality_distance_m.lower for item in totals)/1000,3)
            for zone in {part.zone for item in totals for part in item.zones}:
                parts = [part for item in totals for part in item.zones if part.zone==zone]
                distance = None if any(part.distance_m.kind=="UNKNOWN" for part in parts) else {
                    "lower":round(sum(part.distance_m.lower for part in parts)/1000,3),
                    "upper":round(sum(part.distance_m.upper for part in parts)/1000,3),
                    "kind":"EXACT" if all(part.distance_m.kind=="EXACT" for part in parts) else "ESTIMATED",
                }
                duration = None if any(part.duration_s.kind=="UNKNOWN" for part in parts) else {
                    "lower":round(sum(part.duration_s.lower for part in parts),3),
                    "upper":round(sum(part.duration_s.upper for part in parts),3),
                    "kind":"EXACT" if all(part.duration_s.kind=="EXACT" for part in parts) else "ESTIMATED",
                }
                zones[zone]={"distance_km":distance,"duration_s":duration,
                             "planned_step_count":sum(part.step_count for part in parts)}
        weeks.append({"block_name":week.get("block_name"),"planned_distance_km":week.get("planned_distance_km"),
            "distance_kind":distance_kind,"distance_bounds_km":distance_bounds,
            "training_days":len({row["date"] for row in sessions}),"training_sessions":len(sessions),
            "structured_coverage":sum(row.get("structured_workout") is not None for row in sessions),
            "planned_quality_distance_km":quality,"zone_totals":zones})
    return {"status":"STRUCTURED_CHECKED" if all_structured else "PARTIAL_UNSTRUCTURED",
            "basis":"DECLARED_PRESCRIPTION_NOT_PHYSIOLOGICAL_INTENSITY","weeks":weeks}


def _matches_saved_distance(original, saved, tolerance: float) -> bool:
    if original is None:
        return saved is None
    return abs(float(original) - float(saved or 0)) <= tolerance


def _draft_structures(draft: AIPlanDraft, *, strict=False):
    job = draft.job
    output = job.output_json if job and job.user_id==draft.user_id else None
    originals = [item for week in output.get("weeks",[]) for item in week.get("workouts",[])] if isinstance(output,dict) else []
    if not any(item.get("structured_workout") is not None for item in originals):
        return {}
    try:
        matching = len(originals)==len(draft.workouts) and all(
            item.get("date")==saved.workout_date.isoformat() and item.get("main_type")==saved.main_type_raw
            and item.get("planned_content")==saved.planned_content
            and _matches_saved_distance(item.get("planned_distance_km"), saved.planned_distance_km, .005)
            and item.get("target_pace_text")==saved.target_pace_text
            for item,saved in zip(originals,draft.workouts))
    except (ValueError,TypeError,AttributeError):
        matching = False
    if not matching:
        if strict:
            raise BadRequestError("结构化草稿明细已变化，请重新生成。")
        return {}
    try:
        structures = {}
        for item,saved in zip(originals,draft.workouts):
            if item.get("structured_workout") is None:
                continue
            spec=WorkoutSpecification.model_validate(item["structured_workout"])
            if ("\n".join([spec.name,*render_workout_steps(spec)])!=saved.planned_content
                    or render_run_paces(spec)!=(saved.target_pace_text or "")):
                raise ValueError("structure no longer matches the saved preview")
            structures[saved.sort_order]=spec
        return structures
    except (ValidationError,ValueError):
        if strict:
            raise BadRequestError("结构化草稿已失效，请重新生成。") from None
        return {}


def draft_prescriptions(draft: AIPlanDraft):
    structures = _draft_structures(draft)
    rows = []
    for item in draft.workouts:
        row = AIPlanDraftWorkoutRead.model_validate(item)
        if (spec := structures.get(item.sort_order)) is not None:
            row.structured_workout = spec
            row.prescription_totals = prescription_totals(spec)
        rows.append(row)
    output = draft.job.output_json if draft.job and draft.job.user_id == draft.user_id else None
    if isinstance(output,dict) and output.get("prescription_validation") and structures:
        # Recalculate from the checked matching persisted source.
        validation = prescription_validation(output)
    else:
        validation = {"status":"PARTIAL_UNSTRUCTURED","basis":"NO_VALIDATED_STRUCTURE","weeks":[]}
    return rows,validation


def _sum_usage(results: list[DeepSeekResult], content: str, finish_reason: str | None) -> DeepSeekResult:
    def total(field: str):
        values = [getattr(item, field) for item in results]
        return sum(values) if values and all(value is not None for value in values) else None

    return DeepSeekResult(
        content=content,
        input_tokens=total("input_tokens"),
        output_tokens=total("output_tokens"),
        total_tokens=total("total_tokens"),
        finish_reason=finish_reason,
    )


def _is_full_plan_json(data: dict[str, Any], expected_weeks: int) -> bool:
    weeks = data.get("weeks")
    return (
        isinstance(weeks, list)
        and len(weeks) == expected_weeks
        and all(
            isinstance(week, dict)
            and isinstance(week.get("workouts"), list)
            and len(week["workouts"]) > 0
            for week in weeks
        )
    )


def _is_valid_outline_json(data: dict[str, Any], expected_weeks: int) -> bool:
    weeks = data.get("weeks")
    return isinstance(weeks, list) and len(weeks) == expected_weeks and all(isinstance(w, dict) for w in weeks)


_STRUCTURED_WORKOUT_ALLOWED_KEYS = frozenset(
    {"name", "description", "sport_type", "workout_version", "steps"}
)
_STRUCTURED_STEP_KINDS = frozenset({"WARMUP", "RUN", "RECOVERY", "REST", "COOLDOWN"})
_STRUCTURED_ZONES = frozenset({"REC", "E", "M", "T1", "T2", "I", "R"})
_RECOVERY_SAFE_ZONES = frozenset({"REC", "E"})
_WEEK_REDUNDANT_AGGREGATE_KEYS = (
    "intensity_distance_km",
    "intensity_time_seconds",
    "training_days",
    "training_sessions",
)
_WORKOUT_REDUNDANT_AGGREGATE_KEYS = (
    "quality_distance_km",
    "high_intensity_distance_km",
)


def _coerce_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(round(value)) if isfinite(value) else None
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        try:
            parsed = float(stripped)
            return int(round(parsed)) if isfinite(parsed) else None
        except ValueError:
            return None
    return None


def _sanitize_end(raw_end: Any) -> Any:
    if not isinstance(raw_end, dict):
        return raw_end
    kind = str(raw_end.get("kind") or "").strip().upper()
    if kind == "DISTANCE":
        meters = _coerce_int(raw_end.get("meters"))
        if meters is not None and meters > 0:
            return {"kind": "DISTANCE", "meters": meters}
        return {"kind": "DISTANCE", "meters": raw_end.get("meters")}
    if kind == "TIME":
        seconds = _coerce_int(raw_end.get("seconds"))
        if seconds is not None and seconds > 0:
            return {"kind": "TIME", "seconds": seconds}
        return {"kind": "TIME", "seconds": raw_end.get("seconds")}
    if kind == "LAP_BUTTON":
        return {"kind": "LAP_BUTTON"}
    return raw_end


def _sanitize_target(raw_target: Any) -> dict[str, Any]:
    if not isinstance(raw_target, dict):
        return {"kind": "OPEN"}
    kind = str(raw_target.get("kind") or "OPEN").strip().upper()
    if kind == "OPEN":
        return {"kind": "OPEN"}
    if kind == "PACE_RANGE":
        fastest = _coerce_int(raw_target.get("fastest_seconds_per_km"))
        slowest = _coerce_int(raw_target.get("slowest_seconds_per_km"))
        if fastest is not None and slowest is not None:
            if fastest > slowest:
                fastest, slowest = slowest, fastest
            return {
                "kind": "PACE_RANGE",
                "fastest_seconds_per_km": fastest,
                "slowest_seconds_per_km": slowest,
            }
        return {
            "kind": "PACE_RANGE",
            "fastest_seconds_per_km": raw_target.get("fastest_seconds_per_km"),
            "slowest_seconds_per_km": raw_target.get("slowest_seconds_per_km"),
        }
    if kind == "HEART_RATE_RANGE":
        min_bpm = _coerce_int(raw_target.get("min_bpm"))
        max_bpm = _coerce_int(raw_target.get("max_bpm"))
        if min_bpm is not None and max_bpm is not None:
            if min_bpm > max_bpm:
                min_bpm, max_bpm = max_bpm, min_bpm
            return {"kind": "HEART_RATE_RANGE", "min_bpm": min_bpm, "max_bpm": max_bpm}
        return {
            "kind": "HEART_RATE_RANGE",
            "min_bpm": raw_target.get("min_bpm"),
            "max_bpm": raw_target.get("max_bpm"),
        }
    return {"kind": "OPEN"}


def _has_distance_run_step(raw_steps: Any) -> bool:
    if not isinstance(raw_steps, list):
        return False
    for item in raw_steps:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind") or "").strip().upper()
        if kind == "REPEAT":
            if _has_distance_run_step(item.get("steps")):
                return True
        elif kind == "RUN":
            end = item.get("end")
            if isinstance(end, dict) and str(end.get("kind") or "").strip().upper() == "DISTANCE":
                return True
    return False


def _sanitize_leaf_step(
    raw_step: Any, *, convert_timed_recovery_to_rest: bool
) -> dict[str, Any] | Any:
    if not isinstance(raw_step, dict):
        return raw_step
    kind = str(raw_step.get("kind") or "").strip().upper()
    if kind not in _STRUCTURED_STEP_KINDS:
        return raw_step
    end = _sanitize_end(raw_step.get("end"))
    target = _sanitize_target(raw_step.get("target"))
    zone_raw = raw_step.get("intensity_zone")
    zone = str(zone_raw).strip().upper() if isinstance(zone_raw, str) and zone_raw.strip() else None
    if zone is not None and zone not in _STRUCTURED_ZONES:
        zone = None

    if (
        convert_timed_recovery_to_rest
        and kind == "RECOVERY"
        and isinstance(end, dict)
        and end.get("kind") == "TIME"
        and target.get("kind") == "OPEN"
        and isinstance(end.get("seconds"), int)
        and end["seconds"] <= 300
    ):
        kind = "REST"
        zone = None

    if kind == "REST":
        zone = None
    elif kind in {"WARMUP", "COOLDOWN"}:
        if zone not in {None, *_RECOVERY_SAFE_ZONES}:
            zone = "E"
    elif kind == "RECOVERY":
        if zone not in {None, *_RECOVERY_SAFE_ZONES}:
            zone = "REC"

    cleaned: dict[str, Any] = {"kind": kind, "end": end, "target": target}
    if zone is not None:
        cleaned["intensity_zone"] = zone
    return cleaned


def _sanitize_steps(
    raw_steps: Any, *, convert_timed_recovery_to_rest: bool
) -> Any:
    if not isinstance(raw_steps, list):
        return raw_steps
    result: list[Any] = []
    for item in raw_steps:
        if not isinstance(item, dict):
            result.append(item)
            continue
        kind = str(item.get("kind") or "").strip().upper()
        if kind == "REPEAT":
            raw_children = item.get("steps")
            children = (
                [
                    _sanitize_leaf_step(child, convert_timed_recovery_to_rest=convert_timed_recovery_to_rest)
                    for child in raw_children
                ]
                if isinstance(raw_children, list)
                else raw_children
            )
            iterations = _coerce_int(item.get("iterations"))
            if iterations == 1 and isinstance(children, list) and children:
                result.extend(children)
            else:
                result.append(
                    {
                        "kind": "REPEAT",
                        "iterations": iterations if iterations is not None else item.get("iterations"),
                        "steps": children,
                    }
                )
        else:
            result.append(
                _sanitize_leaf_step(item, convert_timed_recovery_to_rest=convert_timed_recovery_to_rest)
            )
    return result


def _sanitize_structured_workout(raw_struct: dict[str, Any]) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for key in _STRUCTURED_WORKOUT_ALLOWED_KEYS:
        if key in raw_struct:
            cleaned[key] = raw_struct[key]
    if "sport_type" in cleaned:
        sport = str(cleaned.get("sport_type") or "RUNNING").strip().upper()
        cleaned["sport_type"] = "RUNNING" if not sport else sport
    if "workout_version" in cleaned:
        version = _coerce_int(cleaned.get("workout_version"))
        cleaned["workout_version"] = version if version is not None and version >= 1 else 1
    if isinstance(cleaned.get("name"), str):
        cleaned["name"] = cleaned["name"].strip()[:100]
    if isinstance(cleaned.get("description"), str):
        cleaned["description"] = cleaned["description"].strip()[:1000]
    elif "description" in cleaned and cleaned["description"] is None:
        pass
    elif "description" in cleaned:
        cleaned.pop("description", None)
    raw_steps = cleaned.get("steps")
    has_distance_run = _has_distance_run_step(raw_steps)
    cleaned["steps"] = _sanitize_steps(raw_steps, convert_timed_recovery_to_rest=has_distance_run)
    return cleaned


def _reconcile_workout_totals(
    workout: dict[str, Any],
    spec: WorkoutSpecification,
    *,
    has_daily_time_budget: bool,
) -> None:
    totals = prescription_totals(spec)
    dist = totals.distance_m
    if dist.kind == "EXACT" and dist.lower is not None:
        workout["planned_distance_km"] = round(dist.lower / 1000.0, 2)
    elif dist.kind == "ESTIMATED" and dist.lower is not None and dist.upper is not None:
        current = workout.get("planned_distance_km")
        valid_current = (
            not isinstance(current, bool)
            and isinstance(current, (int, float))
            and isfinite(current)
            and (dist.lower - 5) <= current * 1000.0 <= (dist.upper + 5)
        )
        if not valid_current:
            workout["planned_distance_km"] = round(((dist.lower + dist.upper) / 2.0) / 1000.0, 2)
    elif dist.kind == "UNKNOWN":
        if all(getattr(step.end, "kind", None) == "TIME" for step in spec.expanded_steps()):
            workout["planned_distance_km"] = None

    dur = totals.duration_s
    if dur.kind == "EXACT" and dur.lower is not None:
        workout["planned_duration_minutes"] = round(dur.lower / 60.0, 4)
    elif dur.kind == "ESTIMATED" and dur.lower is not None and dur.upper is not None:
        current_dur = workout.get("planned_duration_minutes")
        if current_dur is not None:
            valid_dur = (
                not isinstance(current_dur, bool)
                and isinstance(current_dur, (int, float))
                and isfinite(current_dur)
                and (dur.lower - 60) <= current_dur * 60.0 <= (dur.upper + 60)
            )
            if not valid_dur:
                workout["planned_duration_minutes"] = round(((dur.lower + dur.upper) / 2.0) / 60.0, 1)
    elif dur.kind == "UNKNOWN" and not has_daily_time_budget:
        workout.pop("planned_duration_minutes", None)

    for key in _WORKOUT_REDUNDANT_AGGREGATE_KEYS:
        workout.pop(key, None)


def _normalize_raw_llm_weeks(weeks: list[Any], payload: AIPlanGenerateRequest) -> None:
    if not getattr(payload, "require_structured_prescription", False):
        return
    daily_budgets = getattr(payload, "daily_available_minutes", None) or {}
    for week in weeks:
        if not isinstance(week, dict):
            continue
        workouts = week.get("workouts")
        if not isinstance(workouts, list):
            continue
        total_km: float | None = 0.0
        for workout in workouts:
            if not isinstance(workout, dict):
                total_km = None
                continue
            main_type = workout.get("main_type")
            if main_type == "Rest":
                workout.pop("structured_workout", None)
                workout["planned_distance_km"] = 0
                workout.pop("planned_duration_minutes", None)
                continue
            raw_struct = workout.get("structured_workout")
            if isinstance(raw_struct, dict):
                sanitized = _sanitize_structured_workout(raw_struct)
                workout["structured_workout"] = sanitized
                weekday_label = workout.get("weekday")
                raw_date = workout.get("date")
                if isinstance(raw_date, str):
                    try:
                        parsed_day = date.fromisoformat(raw_date)
                        weekday_label = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][parsed_day.weekday()]
                    except ValueError:
                        pass
                has_budget = weekday_label in daily_budgets if isinstance(weekday_label, str) else False
                try:
                    spec = WorkoutSpecification.model_validate(sanitized)
                except (ValidationError, ValueError, TypeError):
                    spec = None
                if spec is not None:
                    _reconcile_workout_totals(workout, spec, has_daily_time_budget=has_budget)
            km = workout.get("planned_distance_km")
            if km is None:
                total_km = None
            elif not isinstance(km, bool) and isinstance(km, (int, float)) and isfinite(km) and total_km is not None:
                total_km += float(km)
            else:
                total_km = None
        if total_km is not None:
            week["planned_distance_km"] = round(total_km, 2)
        elif workouts and all(
            isinstance(w, dict) and (w.get("main_type") == "Rest" or w.get("planned_distance_km") is None)
            for w in workouts
        ):
            week["planned_distance_km"] = None
        elif any(isinstance(w, dict) and w.get("main_type") != "Rest" and w.get("planned_distance_km") is None for w in workouts):
            week["planned_distance_km"] = None
        for key in _WEEK_REDUNDANT_AGGREGATE_KEYS:
            week.pop(key, None)


def _normalize_raw_llm_plan_json(
    raw_content: str,
    payload: AIPlanGenerateRequest,
    *,
    pace_basis: PaceBasis = "INSUFFICIENT",
) -> str:
    if not getattr(payload, "require_structured_prescription", False):
        return raw_content
    try:
        parsed = load_ai_json(raw_content)
    except BadRequestError:
        return raw_content
    weeks = parsed.get("weeks")
    if not isinstance(weeks, list):
        return raw_content
    try:
        compile_plan_weeks(weeks, payload=payload, pace_basis=pace_basis)
    except WorkoutCompileError as exc:
        err = AIPlanOutputError("OUTPUT_SCHEMA_INVALID", exc.message)
        err.safe_detail = exc.code
        raise err from None
    _normalize_raw_llm_weeks(weeks, payload)
    return json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))


def _describe_structured_error(exc: Exception) -> tuple[str, str]:
    if isinstance(exc, ValidationError):
        return "SCHEMA_VALIDATION_ERROR", "structured_workout 字段或类型不合法：仅允许 name/description/steps，meters/seconds/iterations(>=2) 必须为整数且禁止额外字段"
    code = str(exc)
    if code == "STRUCTURED_DURATION_MISMATCH":
        return code, "结构化分段时长与 planned_duration_minutes 冲突：DISTANCE+OPEN 课程请勿填 planned_duration_minutes，有每日时长上限时请使用纯 TIME 分段"
    if code == "STRUCTURED_DISTANCE_MISMATCH":
        return code, "结构化分段距离与 planned_distance_km 冲突：同一课程在 OPEN 配速下不要混用 DISTANCE 与 TIME 跑步分段"
    if code == "REST_STEP_INVALID":
        return code, "REST 分段不能包含 intensity_zone 或 DISTANCE 结束条件"
    if code == "RECOVERY_ZONE_INVALID":
        return code, "WARMUP/RECOVERY/COOLDOWN 的 intensity_zone 只能省略或为 REC/E"
    return "STRUCTURED_UNKNOWN", "structured_workout 结构或距离/时长算术不一致"


def _validate_batch_weeks(
    raw_content: str,
    payload: AIPlanGenerateRequest,
    week_indices: list[int],
    disabled_types=(),
    *,
    forbid_first_high: bool,
    forbid_last_high: bool,
    pace_basis: PaceBasis,
) -> list[dict[str, Any]]:
    try:
        parsed = load_ai_json(raw_content)
    except BadRequestError:
        raise AIPlanOutputError("OUTPUT_PARSE_FAILED", "批次返回内容不是完整有效的 JSON") from None
    if isinstance(parsed.get("weeks"), list):
        try:
            compile_plan_weeks(parsed["weeks"], payload=payload, pace_basis=pace_basis)
        except WorkoutCompileError as exc:
            err = AIPlanOutputError("OUTPUT_SCHEMA_INVALID", exc.message)
            err.safe_detail = exc.code
            raise err from None
        _normalize_raw_llm_weeks(parsed["weeks"], payload)
    try:
        validated = validate_ai_output(
            parsed,
            expected_plan_weeks=len(week_indices),
            allow_unestimated_distance=payload.require_structured_prescription,
        )
    except BadRequestError as exc:
        if exc.message == "AI output has consecutive high-intensity workouts.":
            raise AIPlanOutputError("SAFETY_BOUNDARY", "批次内安排了连续两天高强度训练") from None
        raise AIPlanOutputError("OUTPUT_SCHEMA_INVALID", exc.message) from None

    calendar = plan_calendar(payload.plan_start_date, payload.plan_weeks, payload.target_race_date)
    disabled_raw, disabled_legacy = split_disabled_workout_types([*payload.excluded_workout_types, *disabled_types])
    numeric_pace_allowed = pace_basis in {"VERIFIED", "OBSERVED"}
    first_batch_date = date.fromisoformat(calendar.week_ranges[week_indices[0]]["start_date"])
    last_batch_date = date.fromisoformat(calendar.week_ranges[week_indices[-1]]["end_date"])
    weeks = validated["weeks"]
    high_dates: set[date] = set()
    by_day: dict[date, list[dict[str, Any]]] = {}

    for local_idx, week in enumerate(weeks):
        global_idx = week_indices[local_idx]
        w_start = date.fromisoformat(calendar.week_ranges[global_idx]["start_date"])
        w_end = date.fromisoformat(calendar.week_ranges[global_idx]["end_date"])
        workouts = week.get("workouts") or []
        if not workouts:
            raise AIPlanOutputError("OUTPUT_SCHEMA_INVALID", f"第 {global_idx + 1} 周缺少训练课程")
        training_days: set[date] = set()
        total_km: float | None = 0.0
        for workout in workouts:
            try:
                day = date.fromisoformat(workout["date"])
            except (TypeError, ValueError, KeyError):
                raise AIPlanOutputError("OUTPUT_SCHEMA_INVALID", "训练日期缺失或格式无效") from None
            if not w_start <= day <= w_end:
                raise AIPlanOutputError("OUTPUT_SCHEMA_INVALID", f"第 {global_idx + 1} 周包含超界日期 {day.isoformat()}")
            kind = workout["main_type"]
            km = workout.get("planned_distance_km")
            unestimated = km is None and payload.require_structured_prescription and kind != "Rest"
            if unestimated:
                total_km = None
            elif isinstance(km, bool) or not isinstance(km, (int, float)) or not isfinite(km) or not 0 <= km <= 100:
                raise AIPlanOutputError("OUTPUT_SCHEMA_INVALID", "训练距离必须是合理非负数")
            elif total_km is not None:
                total_km += float(km)

            if payload.require_structured_prescription:
                raw_struct = workout.get("structured_workout")
                if kind == "Rest":
                    if raw_struct is not None:
                        raise AIPlanOutputError("OUTPUT_SCHEMA_INVALID", "休息日不能包含 structured_workout")
                else:
                    if not isinstance(raw_struct, dict):
                        raise AIPlanOutputError("OUTPUT_SCHEMA_INVALID", "非休息课程缺少 structured_workout 对象")
                    try:
                        spec = WorkoutSpecification.model_validate(raw_struct)
                        validate_prescription_totals(
                            spec,
                            claimed_distance_km=km,
                            claimed_duration_minutes=workout.get("planned_duration_minutes"),
                            require_bounded_estimate=True,
                        )
                    except (ValidationError, ValueError, TypeError) as exc:
                        safe_code, hint = _describe_structured_error(exc)
                        err = AIPlanOutputError("OUTPUT_SCHEMA_INVALID", hint)
                        err.safe_detail = safe_code
                        raise err from None
                    if not numeric_pace_allowed and any(
                        isinstance(step.target, PaceTarget) for step in spec.expanded_steps()
                    ):
                        raise AIPlanOutputError("OUTPUT_SCHEMA_INVALID", "当前禁止输出 PACE_RANGE 数值配速")
                    if kind in {"REC", "E", "LSD", "M"} and any(
                        step.kind == "RUN" and step.intensity_zone in {"T1", "T2", "I", "R"}
                        for step in spec.expanded_steps()
                    ):
                        raise AIPlanOutputError(
                            "OUTPUT_SCHEMA_INVALID",
                            f"{day.isoformat()}（{kind}）轻松课包含高强度分段标签；若含短加速跑请用 prescription.strides，若为比赛日或混合课请使用对应 main_type",
                        )
                    if kind in {"T1", "T2", "I", "R"} and not any(
                        step.kind == "RUN" and step.intensity_zone == kind
                        for step in spec.expanded_steps()
                    ):
                        raise AIPlanOutputError(
                            "OUTPUT_SCHEMA_INVALID",
                            f"{day.isoformat()}（{kind}）质量课缺少对应 intensity_zone 的主课分段",
                        )

            if kind == "Rest":
                if km != 0:
                    raise AIPlanOutputError("OUTPUT_SCHEMA_INVALID", "休息日跑量必须为 0")
            else:
                training_days.add(day)
                weekday_label = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][day.weekday()]
                if weekday_label in payload.fixed_rest_days:
                    raise AIPlanOutputError("OUTPUT_SCHEMA_INVALID", f"{day.isoformat()} 为固定休息日，不能安排训练")
                if is_disabled_workout_type(kind, disabled_raw, disabled_legacy):
                    raise AIPlanOutputError("OUTPUT_SCHEMA_INVALID", f"包含用户禁用课型 {kind}")
                if kind in HIGH_INTENSITY_TYPES:
                    if forbid_first_high and day == first_batch_date:
                        raise AIPlanOutputError("OUTPUT_SCHEMA_INVALID", f"本批首日 {day.isoformat()} 不能安排高强度训练")
                    if forbid_last_high and day == last_batch_date:
                        raise AIPlanOutputError("OUTPUT_SCHEMA_INVALID", f"本批末日 {day.isoformat()} 不能安排高强度训练")
                    high_dates.add(day)
                budget = payload.daily_available_minutes.get(weekday_label)
                duration = workout.get("planned_duration_minutes")
                if budget is not None and (
                    isinstance(duration, bool) or not isinstance(duration, (int, float)) or not isfinite(duration) or duration <= 0
                ):
                    raise AIPlanOutputError("OUTPUT_SCHEMA_INVALID", "存在每日时间上限时必须提供 planned_duration_minutes")

            if not numeric_pace_allowed:
                pace_text = str(workout.get("target_pace_text") or "")
                if ((pace_basis == "DISABLED" and pace_text) or NUMERIC_PACE_FIELD.search(pace_text) or any(
                    NUMERIC_PACE.search(str(workout.get(field) or ""))
                    for field in ("planned_content", "focus_note", "target_pace_text")
                )):
                    raise AIPlanOutputError("OUTPUT_SCHEMA_INVALID", "当前禁止输出数值配速文字")

            by_day.setdefault(day, []).append(workout)

        if len(training_days) > payload.available_training_days_per_week:
            excess = len(training_days) - payload.available_training_days_per_week
            scheduled_dates = "、".join(day.isoformat() for day in sorted(training_days))
            raise AIPlanOutputError(
                "OUTPUT_SCHEMA_INVALID",
                f"第 {global_idx + 1} 周训练天数超过上限（实际 {len(training_days)} 天，上限 {payload.available_training_days_per_week} 天）",
                safe_detail="TRAINING_DAYS_EXCEEDED",
                retry_hint=(
                    f"第 {global_idx + 1} 周实际安排了 {len(training_days)} 个训练日"
                    f"（{scheduled_dates}），超出上限 {payload.available_training_days_per_week} 天。"
                    f"请从上述非关键/轻松训练日中选 {excess} 天改为休息日"
                    '（main_type="Rest"，planned_distance_km=0，不写 prescription），'
                    f"确保本周非 Rest 训练日 <= {payload.available_training_days_per_week} 天，并同步更新该周 planned_distance_km。"
                ),
            )
        if total_km is None:
            week["planned_distance_km"] = None
        else:
            week["planned_distance_km"] = round(total_km, 2)

    for day, items in by_day.items():
        if len(items) > (2 if payload.can_double_run else 1):
            raise AIPlanOutputError("OUTPUT_SCHEMA_INVALID", "同日课程数量与双跑约束冲突")
        weekday_label = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][day.weekday()]
        budget = payload.daily_available_minutes.get(weekday_label)
        if budget is not None and sum(item.get("planned_duration_minutes", 0) or 0 for item in items if item["main_type"] != "Rest") > budget:
            raise AIPlanOutputError("OUTPUT_SCHEMA_INVALID", f"{day.isoformat()} 计划时长超过每日上限")
    if any(day + timedelta(days=1) in high_dates for day in high_dates):
        raise AIPlanOutputError("OUTPUT_SCHEMA_INVALID", "批内存在连续两天高强度训练")
    return weeks


def _generate_batch_weeks(
    system_prompt: str,
    base_prompt: str,
    payload: AIPlanGenerateRequest,
    runtime: EffectiveAISettings,
    week_indices: list[int],
    disabled_types=(),
    *,
    forbid_first_high: bool,
    forbid_last_high: bool,
    pace_basis: PaceBasis,
    batch_timeout: float,
    policy: RetryPolicy,
    checkpoint: Callable[[], None] | None = None,
) -> tuple[list[dict[str, Any]], list[DeepSeekResult]]:
    results: list[DeepSeekResult] = []
    prompt = base_prompt
    batch_max_attempts = max(policy.max_attempts, 3) if policy.max_attempts > 1 else policy.max_attempts
    for attempt in range(batch_max_attempts):
        if checkpoint is not None:
            checkpoint()
        try:
            result = _invoke_provider(
                system_prompt,
                prompt,
                len(week_indices),
                runtime,
                attempt,
                max_tokens_override=4096 if attempt == 0 else 6144,
                timeout_override=batch_timeout,
            )
        except Exception as exc:
            if not policy.can_retry(attempt=attempt, failure=classify_provider_exception(exc)):
                raise
            policy.wait(attempt=attempt)
            continue
        results.append(result)
        if (result.finish_reason == "length" or not result.content.strip()) and attempt + 1 < batch_max_attempts:
            prompt = base_prompt + "\n请输出紧凑完整的 JSON，缩短文字描述，保留本批全部课程与 prescription。"
            continue
        if result.finish_reason == "length":
            raise AIPlanOutputError("OUTPUT_TRUNCATED", "模型输出达到长度上限，课表正文不完整；可缩短本次计划周数后再试")
        if not result.content.strip():
            raise AIPlanOutputError("OUTPUT_EMPTY", "模型未返回可用的课表正文")
        try:
            weeks = _validate_batch_weeks(
                result.content,
                payload,
                week_indices,
                disabled_types,
                forbid_first_high=forbid_first_high,
                forbid_last_high=forbid_last_high,
                pace_basis=pace_basis,
            )
            return weeks, results
        except AIPlanOutputError as exc:
            if attempt + 1 >= batch_max_attempts:
                raise
            logger.warning(
                "ai_plan_batch_retry weeks=%s category=%s detail=%s attempt=%s",
                week_indices,
                exc.category,
                getattr(exc, "safe_detail", None) or exc.category,
                attempt + 1,
            )
            targeted_hint = getattr(exc, "retry_hint", None)
            if targeted_hint:
                prompt = (
                    base_prompt
                    + f"\n\n上次输出未通过校验：{targeted_hint}请重新输出本批完整 JSON。"
                )
            else:
                structured_hint = (
                    "请优先使用简洁的 prescription（continuous/intervals/segments），"
                    "轻松跑加加速跑请用 prescription.strides，比赛日请使用与强度匹配的 main_type（如 M/T1/Mixed）。"
                    if payload.require_structured_prescription
                    else ""
                )
                prompt = (
                    base_prompt
                    + f"\n\n上次输出未通过校验：{exc.message}。{structured_hint}请重新输出本批完整 JSON。"
                )
    raise AssertionError("unreachable")


def _retry_hint_for_output_error(exc: AIPlanOutputError, payload: AIPlanGenerateRequest) -> str:
    reason = exc.message.split("。本次")[0]
    structured_hint = (
        '当前请求必须包含顶层 "prescription_version":"1.0"，且每个非 Rest 课程必须包含合法的 "structured_workout"（仅允许 name、可选 description、steps，禁止额外字段）。'
        if payload.require_structured_prescription
        else ""
    )
    return (
        "\n\n上次输出未通过结构校验，原因："
        + reason
        + "。"
        + structured_hint
        + "请重新输出完整JSON，严格遵守输出契约与全部训练安全约束，不省略任何周或课程。本次最多进行一次格式重试。"
    )


def _run_parallel_generation(
    system_prompt: str,
    payload: AIPlanGenerateRequest,
    runtime: EffectiveAISettings,
    disabled_types=(),
    *,
    plan_context: dict | None = None,
    preference_json: dict | None = None,
    knowledge_bundle: dict | None = None,
    progress_callback: Callable[[str, int, str], None] | None = None,
    policy: RetryPolicy,
    outline_timeout: float,
    batch_timeout: float,
    checkpoint: Callable[[], None] | None = None,
) -> tuple[dict[str, Any], DeepSeekResult] | None:
    """Two-phase parallel pipeline. Returns None if outline should fall back to single-call."""
    settings = get_settings()
    if progress_callback:
        progress_callback("designing_outline", 25, "正在规划周期结构与周跑量递进")
    outline_prompt = build_ai_plan_outline_prompt(
        payload, preference_json, plan_context, knowledge_bundle=knowledge_bundle
    )
    if checkpoint is not None:
        checkpoint()
    outline_result = _invoke_provider(
        system_prompt,
        outline_prompt,
        payload.plan_weeks,
        runtime,
        0,
        max_tokens_override=1536,
        timeout_override=outline_timeout,
    )
    if outline_result.finish_reason == "length" or not outline_result.content.strip():
        return None
    try:
        outline_data = load_ai_json(outline_result.content)
    except BadRequestError:
        return None

    # Compatibility: if a mocked provider or model returned the complete plan in one shot, validate directly.
    if _is_full_plan_json(outline_data, payload.plan_weeks):
        if progress_callback:
            progress_callback("validating", 90, "正在校验训练安全约束与结构化分段")
        pace_basis: PaceBasis = (
            plan_pace_basis(payload, plan_context)
            if getattr(payload, "require_structured_prescription", False)
            else "INSUFFICIENT"
        )
        normalized_content = _normalize_raw_llm_plan_json(
            outline_result.content, payload, pace_basis=pace_basis
        )
        output = validate_generated_plan(
            normalized_content, payload, disabled_types, plan_context=plan_context
        )
        return output, _sum_usage([outline_result], normalized_content, outline_result.finish_reason)

    if not _is_valid_outline_json(outline_data, payload.plan_weeks):
        return None

    batch_size = max(1, settings.ai_plan_parallel_weeks_per_batch)
    batches = [
        list(range(start, min(start + batch_size, payload.plan_weeks)))
        for start in range(0, payload.plan_weeks, batch_size)
    ]
    total_batches = len(batches)
    pace_basis = plan_pace_basis(payload, plan_context)
    if progress_callback:
        progress_callback(
            "generating_weeks",
            38,
            f"正在并发生成结构化课表（0 / {total_batches} 批）",
        )

    batch_results_map: dict[int, tuple[list[dict[str, Any]], list[DeepSeekResult]]] = {}
    max_workers = max(1, min(total_batches, settings.ai_plan_parallel_max_workers))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {}
        for batch_idx, week_indices in enumerate(batches):
            batch_prompt = build_ai_plan_batch_prompt(
                payload,
                preference_json,
                plan_context,
                knowledge_bundle=knowledge_bundle,
                outline=outline_data,
                week_indices=week_indices,
                forbid_first_day_high_intensity=False,
                forbid_last_day_high_intensity=batch_idx < total_batches - 1,
            )
            fut = executor.submit(
                _generate_batch_weeks,
                system_prompt,
                batch_prompt,
                payload,
                runtime,
                week_indices,
                disabled_types,
                forbid_first_high=False,
                forbid_last_high=batch_idx < total_batches - 1,
                pace_basis=pace_basis,
                batch_timeout=batch_timeout,
                policy=policy,
                checkpoint=checkpoint,
            )
            futures[fut] = batch_idx
        done_count = 0
        for fut in as_completed(futures):
            batch_idx = futures[fut]
            batch_results_map[batch_idx] = fut.result()
            done_count += 1
            if progress_callback:
                percent = 38 + int(47 * done_count / total_batches)
                progress_callback(
                    "generating_weeks",
                    percent,
                    f"正在并发生成结构化课表（已完成 {done_count} / {total_batches} 批）",
                )

    merged_weeks: list[dict[str, Any]] = []
    all_usage_results: list[DeepSeekResult] = [outline_result]
    for batch_idx in range(total_batches):
        weeks, b_results = batch_results_map[batch_idx]
        merged_weeks.extend(weeks)
        all_usage_results.extend(b_results)

    calendar = plan_calendar(payload.plan_start_date, payload.plan_weeks, payload.target_race_date)
    raw_risks = outline_data.get("risk_notes")
    risk_notes = (
        [str(item).strip() for item in raw_risks if isinstance(item, str) and item.strip()]
        if isinstance(raw_risks, list)
        else []
    ) or ["AI 生成内容仅供训练参考，请结合当日恢复与体感调整。"]
    title = str(outline_data.get("title") or "").strip()[:128] or f"{payload.plan_weeks}周跑步训练计划草稿"
    merged_plan: dict[str, Any] = {
        "title": title,
        "goal": outline_data.get("goal") or payload.goal_description or "",
        "start_date": payload.plan_start_date.isoformat(),
        "end_date": calendar.end.isoformat(),
        "target_race_name": payload.target_race_name or None,
        "target_race_date": payload.target_race_date.isoformat() if payload.target_race_date else None,
        "target_result": payload.target_result,
        "target_distance": payload.target_distance.value if payload.target_distance is not None else None,
        "summary": str(outline_data.get("summary") or "").strip()[:500],
        "risk_notes": risk_notes[:30],
        "weeks": merged_weeks,
    }
    if payload.require_structured_prescription:
        merged_plan["prescription_version"] = "1.0"
    merged_json = json.dumps(merged_plan, ensure_ascii=False, separators=(",", ":"))
    if progress_callback:
        progress_callback("validating", 90, "正在校验训练安全约束与结构化分段")
    output = validate_generated_plan(merged_json, payload, disabled_types, plan_context=plan_context)
    return output, _sum_usage(all_usage_results, merged_json, "stop")


def generate_validated_plan(
    system_prompt,
    user_prompt,
    payload,
    runtime,
    disabled_types=(),
    *,
    plan_context=None,
    preference_json: dict | None = None,
    knowledge_bundle: dict | None = None,
    progress_callback: Callable[[str, int, str], None] | None = None,
    checkpoint: Callable[[], None] | None = None,
):
    """At most one schema retry. Safety/constraint violations never retry here."""
    results = []
    prompt = user_prompt
    settings = get_settings()
    policy = RetryPolicy(min(1, settings.provider_task_max_retries),
                         settings.coach_agent_retry_initial_backoff_seconds,
                         settings.coach_agent_retry_max_backoff_seconds)
    runtime_timeout = getattr(runtime, "ai_timeout_seconds", settings.deepseek_timeout_seconds)
    profile = generation_profile(settings, payload.plan_weeks, runtime_timeout)
    start_attempt = 0

    if (
        settings.ai_plan_parallel_generation_enabled
        and payload.plan_weeks > settings.ai_plan_parallel_weeks_per_batch
        and not profile.thinking_enabled
    ):
        try:
            parallel_result = _run_parallel_generation(
                system_prompt,
                payload,
                runtime,
                disabled_types,
                plan_context=plan_context,
                preference_json=preference_json,
                knowledge_bundle=knowledge_bundle,
                progress_callback=progress_callback,
                policy=policy,
                outline_timeout=min(profile.request_timeout_seconds, 45),
                batch_timeout=min(profile.request_timeout_seconds, 60),
                checkpoint=checkpoint,
            )
            if parallel_result is not None:
                return parallel_result
            start_attempt = 1 if policy.max_attempts > 1 else 0
        except (AIPlanOutputError, AIPlanExecutionStopped):
            raise
        except Exception as exc:
            if not policy.can_retry(attempt=0, failure=classify_provider_exception(exc)):
                raise
            policy.wait(attempt=0)
            start_attempt = 1

    if progress_callback and start_attempt == 0:
        progress_callback("generating_weeks", 35, "正在生成完整结构化课表")
    for attempt in range(start_attempt, policy.max_attempts):
        if checkpoint is not None:
            checkpoint()
        try:
            result = _invoke_provider(system_prompt, prompt, payload.plan_weeks, runtime, attempt)
        except Exception as exc:
            if not policy.can_retry(attempt=attempt, failure=classify_provider_exception(exc)):
                raise
            policy.wait(attempt=attempt)
            continue
        results.append(result)
        if (result.finish_reason == 'length' or not result.content.strip()) and attempt + 1 < policy.max_attempts:
            prompt = user_prompt + '\n请重新返回完整紧凑的 JSON，缩短文字说明，保留每周全部课程、风险提示和约束。'
            continue
        if result.finish_reason == 'length':
            raise AIPlanOutputError('OUTPUT_TRUNCATED', '模型输出达到长度上限，课表正文不完整；可缩短本次计划周数后再试')
        if not result.content.strip():
            raise AIPlanOutputError('OUTPUT_EMPTY', '模型未返回可用的课表正文')
        if progress_callback:
            progress_callback("validating", 88, "正在校验训练安全约束与结构化分段")
        pace_basis: PaceBasis = (
            plan_pace_basis(payload, plan_context)
            if getattr(payload, "require_structured_prescription", False)
            else "INSUFFICIENT"
        )
        try:
            normalized_content = _normalize_raw_llm_plan_json(
                result.content, payload, pace_basis=pace_basis
            )
            output = validate_generated_plan(normalized_content, payload, disabled_types, plan_context=plan_context)
        except AIPlanOutputError as exc:
            retry = attempt + 1 < policy.max_attempts and exc.category in {'OUTPUT_PARSE_FAILED', 'OUTPUT_SCHEMA_INVALID'}
            logger.warning('ai_plan_output_validation category=%s attempt=%s retry=%s', exc.category, attempt + 1, retry)
            if not retry:
                raise
            prompt = user_prompt + _retry_hint_for_output_error(exc, payload)
            continue
        return output, _sum_usage(results, normalized_content, result.finish_reason)
    raise AssertionError('unreachable')


def save_draft(db: Session, job: AIPlanJob, output: dict[str, Any]) -> AIPlanDraft:
    draft = AIPlanDraft(
        user_id=job.user_id,
        job_id=job.id,
        title=output.get("title") or "AI 训练计划草稿",
        goal=output.get("goal"),
        start_date=parse_json_date(output.get("start_date"), "start_date"),
        end_date=parse_json_date(output.get("end_date"), "end_date"),
        target_race_name=output.get("target_race_name"),
        target_race_date=parse_json_date(output.get("target_race_date"), "target_race_date"),
        target_result=output.get("target_result"),
        summary=output.get("summary"),
        risk_notes=output.get("risk_notes") or [],
        status=AIPlanDraftStatus.draft,
    )
    sort_order = 1
    for week in output["weeks"]:
        for workout in week.get("workouts", []):
            main_type_raw = workout.get("main_type") or "UNKNOWN"
            distance = workout.get("planned_distance_km")
            draft.workouts.append(
                AIPlanDraftWorkout(
                    workout_date=parse_json_date(workout.get("date"), "workout.date"),
                    weekday=workout.get("weekday"),
                    block_name=week.get("block_name"),
                    phase_name=week.get("phase_name"),
                    planned_content=workout.get("planned_content"),
                    focus_note=((workout.get("focus_note") or week.get("focus") or '') + (f"\n计划时长：{workout['planned_duration_minutes']} 分钟" if workout.get('planned_duration_minutes') else '')),
                    planned_distance_km=Decimal(str(distance)) if distance is not None else None,
                    main_type_raw=main_type_raw,
                    main_type_normalized=normalize_workout_main_type(main_type_raw),
                    target_pace_text=workout.get("target_pace_text"),
                    sort_order=sort_order,
                )
            )
            sort_order += 1

    db.add(draft)
    db.commit()
    return get_draft(db, draft.id, job.user_id)


def _retrieve_plan_knowledge(
    payload: AIPlanGenerateRequest, preference_json: dict, context_json: dict
) -> dict:
    runner_state = (context_json.get("runner_facts") or {}).get("runner_state") or {}
    risk_codes = []
    for flag in runner_state.get("risk_flags") or ():
        code = flag.get("code") if isinstance(flag, dict) else flag
        if isinstance(code, str) and code in RUNNER_STATE_RISK_CODES:
            risk_codes.append(code)
    return retrieve_ai_plan_knowledge(
        training_goal_type=payload.training_goal_type,
        target_distance=payload.target_distance.value if payload.target_distance else None,
        preferred_training_systems=preference_json.get("preferred_training_systems") or [],
        runner_level=payload.runner_level,
        recovery_risk_flags=risk_codes,
    )


def _generation_settings_snapshot(runtime: EffectiveAISettings, plan_weeks: int) -> dict:
    settings = get_settings()
    profile = generation_profile(settings, plan_weeks, runtime.ai_timeout_seconds)
    return {
        "model": runtime.ai_model,
        "base_url": runtime.ai_base_url,
        "thinking_enabled": profile.thinking_enabled,
        "reasoning_effort": profile.reasoning_effort,
        "temperature": runtime.temperature,
        "top_p": runtime.top_p,
        "request_timeout_seconds": profile.request_timeout_seconds,
        "max_output_tokens": profile.max_output_tokens,
        "retry_output_tokens": profile.tokens_for_attempt(1),
        "max_retries": profile.max_retries,
        "retry_initial_backoff_seconds": settings.coach_agent_retry_initial_backoff_seconds,
        "retry_max_backoff_seconds": settings.coach_agent_retry_max_backoff_seconds,
    }


def _build_generation_input(
    db: Session, user_id: int, payload: AIPlanGenerateRequest, runtime: EffectiveAISettings, *, async_admission: bool = False
) -> dict:
    preference = (
        get_or_create_preference(db, user_id, commit=False)
        if async_admission
        else get_or_create_preference(db, user_id)
    )
    preference_json = preference_to_prompt_dict(preference)
    context = build_plan_context(db, user_id, payload)
    blockers = [issue.message for issue in context.feasibility if issue.severity == 'error']
    if blockers:
        raise BadRequestError('；'.join(blockers), error_code='AI_PLAN_CONSTRAINT_CONFLICT')
    return {
        **canonical_input(payload),
        "ai_plan_output_contract": AI_PLAN_OUTPUT_CONTRACT,
        "plan_context": context.model_dump(mode="json"),
        "ai_coach_preference": preference_json,
        "ai_runtime_settings": _generation_settings_snapshot(runtime, payload.plan_weeks),
    }


def generate_ai_plan(db: Session, user_id: int, payload: AIPlanGenerateRequest) -> AIPlanDraft:
    runtime = get_effective_ai_settings(db)
    input_json = _build_generation_input(db, user_id, payload, runtime)
    prompt_hash = prompt_hash_for_input(input_json)
    cached = return_cached_draft_if_same_prompt(db, user_id, prompt_hash)
    if cached is not None:
        return cached

    check_ai_plan_quota(db, user_id, runtime)
    try:
        job = save_job(db, user_id, runtime.ai_model, prompt_hash, input_json)
    except SQLAlchemyError:
        db.rollback()
        # Do not let a SQL exception expose the private context JSON in generic SQL logs.
        raise ServiceUnavailableError('计划任务暂时无法保存，请稍后重试。') from None
    system_prompt = build_ai_plan_system_prompt()
    preference_json = input_json["ai_coach_preference"]
    context_json = input_json["plan_context"]
    knowledge_bundle = _retrieve_plan_knowledge(payload, preference_json, context_json)
    user_prompt = build_ai_plan_user_prompt(payload, preference_json, context_json, knowledge_bundle=knowledge_bundle)
    job_id = job.id
    try:
        output, result = generate_validated_plan(
            system_prompt, user_prompt, payload, runtime,
            preference_json.get("disabled_workout_types", []), plan_context=context_json,
            preference_json=preference_json, knowledge_bundle=knowledge_bundle,
        )
        output['knowledge_references'] = knowledge_bundle.get('references', [])
        output["knowledge_retrieval_status"] = knowledge_bundle.get("status")
        quota = check_ai_plan_quota(db, user_id, runtime)
        job.output_json = output
        job.input_tokens = result.input_tokens
        job.output_tokens = result.output_tokens
        job.total_tokens = result.total_tokens
        job.status = AIPlanJobStatus.success
        job.finished_at = datetime.utcnow()
        quota.used_count += 1
        quota.last_generated_at = datetime.utcnow()
        return save_draft(db, job, output)
    except Exception as exc:
        db.rollback()
        if isinstance(exc, AIPlanOutputError):
            logger.warning('ai_plan_generation_rejected category=%s plan_weeks=%s', exc.category, payload.plan_weeks)
        job = db.get(AIPlanJob, job_id)
        job.status = AIPlanJobStatus.failed
        job.error_message = getattr(exc, 'message', 'AI provider or persistence failure')[:1000]
        job.finished_at = datetime.utcnow()
        db.commit()
        if isinstance(exc, (BadRequestError, TooManyRequestsError, ServiceUnavailableError)):
            raise
        raise normalize_ai_generation_exception(exc) from exc


def list_drafts(db: Session, user_id: int) -> list[AIPlanDraft]:
    return list(
        db.scalars(
            select(AIPlanDraft)
            .where(AIPlanDraft.user_id == user_id)
            .order_by(AIPlanDraft.created_at.desc(), AIPlanDraft.id.desc())
        )
    )


ACTIVE_JOB_TIMEOUT_BUFFER_SECONDS = 90
ACTIVE_JOB_MAX_STALE_SECONDS = 600
ASYNC_JOB_MAX_ATTEMPTS = 2
ASYNC_JOB_RECOVERY_INTERVAL_SECONDS = 10
ASYNC_JOB_RECOVERY_BATCH_SIZE = 16


def _job_error_code(message: str | None) -> str | None:
    if not message:
        return None
    lowered = message.lower()
    if "超时" in message or "timeout" in lowered or "timed out" in lowered:
        return "AI_PLAN_TIMEOUT"
    if "余额不足" in message:
        return "AI_PLAN_QUOTA_BILLING"
    if "暂不可用" in message or "暂时不可用" in message:
        return "AI_PLAN_PROVIDER_UNAVAILABLE"
    return "AI_PLAN_FAILED"


def _job_progress_fields(job: AIPlanJob) -> tuple[int, str, str]:
    if job.status == AIPlanJobStatus.pending:
        return 5, "queued", "任务已受理，正在排队启动"
    if job.status == AIPlanJobStatus.success:
        return 100, "completed", "课表草稿已生成并完成校验"
    if job.status == AIPlanJobStatus.failed:
        if (job.output_json or {}).get("_cancelled") is True:
            return 0, "cancelled", "已取消，未保存新草稿"
        return 0, "failed", job.error_message or "生成未完成"
    output = job.output_json if isinstance(job.output_json, dict) else None
    progress = output.get("_progress") if output and isinstance(output.get("_progress"), dict) else None
    if progress:
        percent = progress.get("percent")
        stage = progress.get("stage")
        message = progress.get("message")
        if isinstance(percent, (int, float)) and isinstance(stage, str) and isinstance(message, str):
            return max(0, min(99, int(percent))), stage[:64], message[:255]
    return 15, "preparing", "正在准备训练基础与约束条件"


def _update_job_progress(
    bind,
    job_id: int,
    user_id: int,
    token: str,
    *,
    stage: str,
    percent: int,
    message: str,
) -> None:
    if bind is None:
        return
    try:
        with Session(bind=bind) as progress_db:
            progress_db.execute(
                update(AIPlanJob)
                .where(
                    AIPlanJob.id == job_id,
                    AIPlanJob.user_id == user_id,
                    AIPlanJob.status == AIPlanJobStatus.running,
                    AIPlanJob.lease_token == token,
                )
                .values(
                    output_json={
                        "_progress": {
                            "stage": stage,
                            "percent": max(0, min(99, int(percent))),
                            "message": message[:255],
                        }
                    }
                )
                .execution_options(synchronize_session=False)
            )
            progress_db.commit()
    except Exception as exc:
        logger.debug("ai_plan_progress_update_skipped job_id=%s error=%s", job_id, type(exc).__name__)


def _to_job_read(db: Session, job: AIPlanJob, *, cached: bool = False) -> AIPlanJobRead:
    draft_id = db.scalar(
        select(AIPlanDraft.id)
        .where(AIPlanDraft.job_id == job.id, AIPlanDraft.user_id == job.user_id)
        .limit(1)
    )
    progress_percent, progress_stage, progress_message = _job_progress_fields(job)
    return AIPlanJobRead(
        job_id=job.id,
        status="cancelled" if progress_stage == "cancelled" else job.status,
        draft_id=draft_id,
        error_code=_job_error_code(job.error_message) if progress_stage == "failed" else None,
        error_message=job.error_message if job.status == AIPlanJobStatus.failed else None,
        created_at=job.created_at,
        finished_at=job.finished_at,
        cached=cached,
        model_name=job.model_name,
        progress_percent=progress_percent,
        progress_stage=progress_stage,
        progress_message=progress_message,
    )


def _db_now(db: Session) -> datetime:
    try:
        value = db.scalar(select(func.now()))
        if isinstance(value, datetime):
            return value
    except Exception:
        pass
    return datetime.utcnow()


def _stale_cutoff_for_job(runtime: EffectiveAISettings, *, now: datetime | None = None) -> datetime:
    settings = get_settings()
    base_timeout = settings.ai_plan_generation_timeout_seconds or min(runtime.ai_timeout_seconds, 270)
    min_stale = ACTIVE_JOB_MAX_STALE_SECONDS if settings.ai_plan_generation_thinking_mode == "enabled" else 240
    stale_seconds = max(min_stale, base_timeout + ACTIVE_JOB_TIMEOUT_BUFFER_SECONDS)
    return (now or datetime.utcnow()) - timedelta(seconds=stale_seconds)


def _is_lease_expired(db: Session, job: AIPlanJob) -> bool:
    if job.lease_until is None:
        return False
    expired = db.scalar(select(AIPlanJob.lease_until <= func.utc_timestamp()).where(AIPlanJob.id == job.id))
    return bool(expired)


def _reconcile_stale_job(db: Session, job: AIPlanJob, runtime: EffectiveAISettings) -> AIPlanJob:
    now = _db_now(db)
    if _is_stale_unleased_job(job, runtime, now=now):
        locked = db.scalar(
            select(AIPlanJob).where(AIPlanJob.id == job.id, AIPlanJob.user_id == job.user_id)
            .with_for_update().execution_options(populate_existing=True)
        )
        if locked is not None and _is_stale_unleased_job(locked, runtime, now=now):
            _fail_plan_job(locked, "AI 计划生成超时或连接中断，请检查草稿列表后重试。")
        db.commit()
        return job
    if (
        job.status == AIPlanJobStatus.running
        and job.async_attempts is not None
        and _is_lease_expired(db, job)
    ):
        if job.async_attempts >= ASYNC_JOB_MAX_ATTEMPTS:
            locked = db.scalar(
                select(AIPlanJob).where(AIPlanJob.id == job.id, AIPlanJob.user_id == job.user_id)
                .with_for_update().execution_options(populate_existing=True)
            )
            if (
                locked is not None
                and locked.status == AIPlanJobStatus.running
                and (locked.async_attempts or 0) >= ASYNC_JOB_MAX_ATTEMPTS
                and _is_lease_expired(db, locked)
            ):
                _fail_plan_job(locked, "AI 计划后台生成多次中断，请重新提交。")
            db.commit()
        else:
            _dispatch_async_job(job.id, job.user_id)
    return job


def _is_stale_unleased_job(job: AIPlanJob, runtime: EffectiveAISettings, *, now: datetime | None = None) -> bool:
    return (
        job.status == AIPlanJobStatus.running
        and job.async_attempts is None
        and not job.input_json.get("usage_type")
        and job.created_at < _stale_cutoff_for_job(runtime, now=now)
    )


def _fail_plan_job(job: AIPlanJob, message: str) -> None:
    job.status = AIPlanJobStatus.failed
    job.error_message = message
    job.finished_at = datetime.utcnow()
    job.lease_token = job.lease_until = None


def _claimable_async_jobs():
    return or_(
        and_(
            AIPlanJob.status == AIPlanJobStatus.pending,
            or_(
                AIPlanJob.async_attempts == 0,
                and_(
                    AIPlanJob.async_attempts.is_(None),
                    AIPlanJob.input_json["ai_plan_output_contract"].as_string().in_(SUPPORTED_AI_PLAN_CONTRACTS),
                ),
            ),
        ),
        and_(
            AIPlanJob.status == AIPlanJobStatus.running,
            AIPlanJob.async_attempts < ASYNC_JOB_MAX_ATTEMPTS,
            AIPlanJob.lease_until <= func.utc_timestamp(),
        ),
    )


def _claim_async_job(db: Session, job_id: int, user_id: int) -> str | None:
    settings = get_settings()
    thinking_on = settings.ai_plan_generation_thinking_mode == "enabled"
    timeout = settings.ai_plan_generation_timeout_seconds or (270 if thinking_on else 120)
    min_lease = ACTIVE_JOB_MAX_STALE_SECONDS if thinking_on else 240
    # The generator may make two provider attempts within a single worker lease.
    attempt_budget = 2 * timeout + settings.coach_agent_retry_max_backoff_seconds
    lease_seconds = max(min_lease, int(attempt_budget) + ACTIVE_JOB_TIMEOUT_BUFFER_SECONDS)
    token = uuid4().hex
    written = db.execute(
        update(AIPlanJob)
        .where(AIPlanJob.id == job_id, AIPlanJob.user_id == user_id, _claimable_async_jobs())
        .values(
            status=AIPlanJobStatus.running,
            async_attempts=func.coalesce(AIPlanJob.async_attempts, 0) + 1,
            lease_token=token,
            lease_until=func.timestampadd(text("SECOND"), lease_seconds, func.utc_timestamp()),
        )
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return token if written.rowcount == 1 else None


def _lock_claimed_job(db: Session, job_id: int, user_id: int, token: str) -> AIPlanJob | None:
    return db.scalar(
        select(AIPlanJob).where(
            AIPlanJob.id == job_id,
            AIPlanJob.user_id == user_id,
            AIPlanJob.status == AIPlanJobStatus.running,
            AIPlanJob.lease_token == token,
            AIPlanJob.lease_until > func.utc_timestamp(),
        ).with_for_update().execution_options(populate_existing=True)
    )


def _lock_claimed_job_for_failure(db: Session, job_id: int, user_id: int, token: str) -> AIPlanJob | None:
    return db.scalar(
        select(AIPlanJob).where(
            AIPlanJob.id == job_id,
            AIPlanJob.user_id == user_id,
            AIPlanJob.status == AIPlanJobStatus.running,
            AIPlanJob.lease_token == token,
        ).with_for_update().execution_options(populate_existing=True)
    )


def _default_background_runner(job_id: int, user_id: int) -> None:
    def _worker() -> None:
        from planner_core.database.session import SessionLocal

        with SessionLocal() as session:
            try:
                execute_ai_plan_job(session, job_id, user_id)
            except Exception as exc:
                logger.warning("ai_plan_worker_error job_id=%s error=%s", job_id, type(exc).__name__)

    Thread(target=_worker, name=f"ai-plan-job-{job_id}", daemon=True).start()


# Testable hook: unit/integration tests may replace this with a synchronous runner.
background_runner = _default_background_runner


def _dispatch_async_job(job_id: int, user_id: int) -> None:
    try:
        background_runner(job_id, user_id)
    except Exception as exc:
        # The committed row remains available to the recovery loop.
        logger.warning("ai_plan_dispatch_error job_id=%s error=%s", job_id, type(exc).__name__)


def _recoverable_async_jobs(db: Session) -> list[tuple[int, int]]:
    db.execute(
        update(AIPlanJob)
        .where(
            AIPlanJob.status == AIPlanJobStatus.running,
            AIPlanJob.async_attempts >= ASYNC_JOB_MAX_ATTEMPTS,
            AIPlanJob.lease_until <= func.utc_timestamp(),
        )
        .values(
            status=AIPlanJobStatus.failed,
            error_message="AI 计划后台生成多次中断，请重新提交。",
            finished_at=func.utc_timestamp(),
            lease_token=None,
            lease_until=None,
        )
        .execution_options(synchronize_session=False)
    )
    ready = db.execute(
        select(AIPlanJob.id, AIPlanJob.user_id).where(_claimable_async_jobs())
        .order_by(AIPlanJob.id).limit(ASYNC_JOB_RECOVERY_BATCH_SIZE)
    ).all()
    db.commit()
    return [(row.id, row.user_id) for row in ready]


@contextmanager
def ai_plan_job_recovery():
    from planner_core.database.session import SessionLocal

    stop = Event()

    def recover() -> None:
        while not stop.is_set():
            try:
                with SessionLocal() as db:
                    ready = _recoverable_async_jobs(db)
                for job_id, user_id in ready:
                    if stop.is_set():
                        return
                    _dispatch_async_job(job_id, user_id)
            except SQLAlchemyError as exc:
                logger.warning("ai_plan_recovery_database_error error=%s", type(exc).__name__)
            stop.wait(ASYNC_JOB_RECOVERY_INTERVAL_SECONDS)

    thread = Thread(target=recover, name="ai-plan-job-recovery", daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=1)


def _generate_revision(base, revision, payload, runtime, context_json, disabled_types):
    scope = AIPlanRevisionScope.model_validate(revision["scope"])
    pace_basis = plan_pace_basis(payload, context_json)
    prompt = ai_plan_revision.build_revision_prompt(base, scope, context_json, pace_basis)
    result = _invoke_provider(
        ai_plan_revision.SYSTEM_PROMPT, prompt, 1, runtime, 0, max_tokens_override=8192,
    )
    if result.finish_reason == "length":
        raise AIPlanOutputError("OUTPUT_TRUNCATED", "局部修改的输出不完整，请缩小范围后重试。")
    candidate = ai_plan_revision.read_revision_workouts(load_ai_json(result.content), scope)
    normalized = load_ai_json(_normalize_raw_llm_plan_json(
        json.dumps({"weeks": [{"workouts": candidate}]}), payload, pace_basis=pace_basis,
    ))["weeks"][0]["workouts"]
    calendar = plan_calendar(payload.plan_start_date, payload.plan_weeks, payload.target_race_date)
    merged = ai_plan_revision.merge_revision(base, normalized, scope, calendar.week_ranges)
    output = validate_generated_plan(merged, payload, disabled_types, plan_context=context_json)
    if ai_plan_revision.unchanged_workouts(base, scope) != ai_plan_revision.unchanged_workouts(output, scope):
        raise BadRequestError("校验发现修改范围以外的课次有变化，原草稿已保留。")
    count = ai_plan_revision.count_changes(base, output, scope)
    if count == 0:
        raise BadRequestError("未生成实际调整，原草稿已保留。")
    return output, result, count


def execute_ai_plan_job(db: Session, job_id: int, user_id: int) -> AIPlanDraft | None:
    token = _claim_async_job(db, job_id, user_id)
    if token is None:
        return None

    try:
        job = db.scalar(
            select(AIPlanJob).where(AIPlanJob.id == job_id, AIPlanJob.user_id == user_id)
            .execution_options(populate_existing=True)
        )
        if job is None:
            return None
        submitted = job.input_json
        try:
            payload = AIPlanGenerateRequest.model_validate(submitted)
            context_json = submitted["plan_context"]
            PlanContextRead.model_validate(context_json)
            preference_json = submitted["ai_coach_preference"]
            saved_settings = submitted["ai_runtime_settings"]
            contract = submitted["ai_plan_output_contract"]
            if (not isinstance(preference_json, dict) or not isinstance(saved_settings, dict)
                    or contract not in SUPPORTED_AI_PLAN_CONTRACTS):
                raise ValueError("Unsupported plan input snapshot")
        except (KeyError, ValueError):
            raise BadRequestError("计划生成快照缺失或无效，请重新提交计划。") from None

        runtime = get_effective_ai_settings(db)
        current_settings = _generation_settings_snapshot(runtime, payload.plan_weeks)
        if contract == "2.1.0":
            # Prior jobs recorded only these request settings. Quota is always checked live.
            previous_keys = ("model", "base_url", "thinking_enabled", "temperature", "top_p")
            saved_settings = {key: saved_settings.get(key) for key in previous_keys}
            current_settings = {key: current_settings[key] for key in previous_keys}
        if saved_settings != current_settings:
            raise BadRequestError("AI 生成配置已变化，请重新提交计划。")

        check_ai_plan_quota(db, user_id, runtime)
        if _lock_claimed_job(db, job_id, user_id, token) is None:
            db.rollback()
            return None
        db.commit()  # Release the quota lock and transaction before generation.
        bind = db.get_bind()

        def checkpoint() -> None:
            with Session(bind=bind) as probe:
                live = probe.scalar(select(AIPlanJob.id).where(
                    AIPlanJob.id == job_id, AIPlanJob.user_id == user_id,
                    AIPlanJob.status == AIPlanJobStatus.running, AIPlanJob.lease_token == token,
                    AIPlanJob.lease_until > func.utc_timestamp(),
                ))
            if live is None:
                raise AIPlanExecutionStopped()

        def _report_progress(stage: str, percent: int, message: str) -> None:
            checkpoint()
            _update_job_progress(bind, job_id, user_id, token, stage=stage, percent=percent, message=message)

        _report_progress("preparing", 10, "正在读取训练基础与约束条件")
        revision = submitted.get("_revision")
        disabled_types = preference_json.get("disabled_workout_types", [])
        if revision:
            base_draft = get_draft(db, revision["base_id"], user_id)
            base = base_draft.job.output_json
            db.commit()
            _report_progress("revising", 35, "正在生成局部课表并复验整份草稿")
            output, result, changed_count = _generate_revision(base, revision, payload, runtime, context_json, disabled_types)
        else:
            system_prompt = build_ai_plan_system_prompt()
            _report_progress("retrieving_knowledge", 18, "正在检索匹配训练科学依据")
            knowledge_bundle = _retrieve_plan_knowledge(payload, preference_json, context_json)
            user_prompt = build_ai_plan_user_prompt(payload, preference_json, context_json, knowledge_bundle=knowledge_bundle)
            output, result = generate_validated_plan(
                system_prompt, user_prompt, payload, runtime, disabled_types,
                plan_context=context_json, preference_json=preference_json, knowledge_bundle=knowledge_bundle,
                progress_callback=_report_progress, checkpoint=checkpoint,
            )
            output["knowledge_references"] = knowledge_bundle.get("references", [])
            output["knowledge_retrieval_status"] = knowledge_bundle.get("status")
        _report_progress("saving", 96, "正在保存草稿并生成预览")
        _lock_plan_account(db, user_id)
        job = _lock_claimed_job(db, job_id, user_id, token)
        if job is None:
            db.rollback()
            return None
        if revision:
            base_draft = get_draft(db, revision["base_id"], user_id)
            _assert_current_draft(db, base_draft)
            if base_draft.status != AIPlanDraftStatus.draft:
                raise BadRequestError("原草稿状态已变更，不能保存本次改版。")
            job.input_json = {**job.input_json, "_revision": {**revision, "changed_count": changed_count}}
        quota = check_ai_plan_quota(db, user_id, runtime)
        job.output_json = output
        job.input_tokens = result.input_tokens
        job.output_tokens = result.output_tokens
        job.total_tokens = result.total_tokens
        job.status = AIPlanJobStatus.success
        job.finished_at = datetime.utcnow()
        job.lease_token = job.lease_until = None
        quota.used_count += 1
        quota.last_generated_at = datetime.utcnow()
        return save_draft(db, job, output)
    except AIPlanExecutionStopped:
        db.rollback()
        return None
    except Exception as exc:
        db.rollback()
        if isinstance(exc, AIPlanOutputError):
            logger.warning("ai_plan_job_rejected job_id=%s category=%s plan_weeks=%s", job_id, exc.category, payload.plan_weeks)
        safe_exc = (
            exc
            if isinstance(exc, (BadRequestError, TooManyRequestsError, ServiceUnavailableError))
            else normalize_ai_generation_exception(exc)
        )
        failed_job = _lock_claimed_job_for_failure(db, job_id, user_id, token)
        if failed_job is not None:
            _fail_plan_job(failed_job, getattr(safe_exc, "message", "AI 课表生成失败，请稍后重试。")[:1000])
        db.commit()
        return None


def submit_ai_plan_job(
    db: Session, user_id: int, payload: AIPlanGenerateRequest, *, coach_message_id: str | None = None
) -> tuple[AIPlanJobRead, bool]:
    runtime = get_effective_ai_settings(db)
    # End the auth/settings read view before taking the per-account admission lock.
    db.commit()
    try:
        _lock_plan_account(db, user_id)
        if coach_message_id is not None:
            existing = db.scalar(select(AIPlanJob).where(
                AIPlanJob.user_id == user_id,
                AIPlanJob.input_json["coach_message_id"].as_string() == coach_message_id,
            ))
            if existing is not None:
                read = _to_job_read(db, existing)
                db.commit()
                return read, False
        input_json = _build_generation_input(db, user_id, payload, runtime, async_admission=True)
        prompt_hash = prompt_hash_for_input(input_json)
        cached = return_cached_draft_if_same_prompt(db, user_id, prompt_hash)
        if cached is not None:
            job = db.scalar(select(AIPlanJob).where(AIPlanJob.id == cached.job_id, AIPlanJob.user_id == user_id))
            if job is not None:
                read = _to_job_read(db, job, cached=True)
                db.commit()
                return read, True

        active_jobs = db.scalars(
            select(AIPlanJob)
            .where(
                AIPlanJob.user_id == user_id,
                AIPlanJob.status.in_([AIPlanJobStatus.pending, AIPlanJobStatus.running]),
                AIPlanJob.input_json["usage_type"].as_string().is_(None),
            )
            .order_by(AIPlanJob.created_at.desc(), AIPlanJob.id.desc())
            .with_for_update().execution_options(populate_existing=True)
        ).all()
        now = _db_now(db)
        for existing in active_jobs:
            if _is_stale_unleased_job(existing, runtime, now=now):
                _fail_plan_job(existing, "AI 计划生成超时或连接中断，请检查草稿列表后重试。")
                continue
            if (
                existing.status == AIPlanJobStatus.running
                and (existing.async_attempts or 0) >= ASYNC_JOB_MAX_ATTEMPTS
                and _is_lease_expired(db, existing)
            ):
                _fail_plan_job(existing, "AI 计划后台生成多次中断，请重新提交。")
                continue
            if existing.prompt_hash == prompt_hash:
                read = _to_job_read(db, existing, cached=False)
                db.commit()
                return read, False
            raise ConflictError("当前已有正在生成的计划任务，请等待完成后再提交。")

        check_ai_plan_quota(db, user_id, runtime)
        if coach_message_id is not None:
            input_json["coach_message_id"] = coach_message_id
        job = AIPlanJob(
            user_id=user_id,
            status=AIPlanJobStatus.pending,
            model_name=runtime.ai_model,
            prompt_hash=prompt_hash,
            input_json=input_json,
            async_attempts=0,
        )
        db.add(job)
        db.flush()
        db.refresh(job)
        job_read = _to_job_read(db, job)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise ServiceUnavailableError("计划任务暂时无法保存，请稍后重试。") from None
    except Exception:
        db.rollback()
        raise
    _dispatch_async_job(job_read.job_id, user_id)
    return job_read, False


def get_ai_plan_job(db: Session, job_id: int, user_id: int) -> AIPlanJobRead:
    job = db.scalar(
        select(AIPlanJob).where(AIPlanJob.id == job_id, AIPlanJob.user_id == user_id)
    )
    if job is None:
        raise NotFoundError("AI plan job not found.")
    runtime = get_effective_ai_settings(db)
    job = _reconcile_stale_job(db, job, runtime)
    return _to_job_read(db, job, cached=False)


def cancel_ai_plan_job(db: Session, job_id: int, user_id: int) -> AIPlanJobRead:
    """Fence the worker and record cancellation in the same transaction."""
    db.commit()
    try:
        _lock_plan_account(db, user_id)
        job = db.scalar(select(AIPlanJob).where(
            AIPlanJob.id == job_id, AIPlanJob.user_id == user_id,
            AIPlanJob.input_json["usage_type"].as_string().is_(None),
        ).with_for_update().execution_options(populate_existing=True))
        if job is None:
            raise NotFoundError("AI plan job not found.")
        if job.status in (AIPlanJobStatus.pending, AIPlanJobStatus.running):
            if job.status == AIPlanJobStatus.running and job.async_attempts is None:
                raise ConflictError("这项同步任务无法取消。")
            # Keep the existing storage enum and expose a distinct API terminal state.
            _fail_plan_job(job, "已取消训练草稿任务。")
            job.output_json = {"_cancelled": True}
            db.flush()
        result = _to_job_read(db, job)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def get_latest_ai_plan_job(db: Session, user_id: int) -> AIPlanJobRead | None:
    job = db.scalar(
        select(AIPlanJob)
        .where(
            AIPlanJob.user_id == user_id,
            AIPlanJob.input_json["usage_type"].as_string().is_(None),
        )
        .order_by(AIPlanJob.created_at.desc(), AIPlanJob.id.desc())
        .limit(1)
    )
    if job is None:
        return None
    runtime = get_effective_ai_settings(db)
    job = _reconcile_stale_job(db, job, runtime)
    return _to_job_read(db, job, cached=False)


def get_draft(db: Session, draft_id: int, user_id: int) -> AIPlanDraft:
    draft = db.scalar(
        select(AIPlanDraft)
        .options(selectinload(AIPlanDraft.workouts))
        .where(AIPlanDraft.id == draft_id, AIPlanDraft.user_id == user_id)
    )
    if draft is None:
        raise NotFoundError("AI plan draft not found.")
    draft.workouts.sort(key=lambda workout: workout.sort_order)
    return draft


def _revision_metadata(job: AIPlanJob) -> dict:
    return (job.input_json or {}).get("_revision") or {}


def _draft_family(db: Session, draft: AIPlanDraft) -> list[tuple[AIPlanDraft, AIPlanJob]]:
    root = _revision_metadata(draft.job).get("root_id", draft.id)
    return list(db.execute(
        select(AIPlanDraft, AIPlanJob).join(AIPlanJob, AIPlanJob.id == AIPlanDraft.job_id)
        .where(AIPlanDraft.user_id == draft.user_id, AIPlanJob.user_id == draft.user_id, or_(
            AIPlanDraft.id == root, AIPlanJob.input_json["_revision"]["root_id"].as_integer() == root,
        )).order_by(AIPlanDraft.id.desc())
    ).tuples())


def draft_versions(db: Session, draft: AIPlanDraft) -> list[AIPlanDraftVersion]:
    versions = []
    for member, job in _draft_family(db, draft):
        info = _revision_metadata(job)
        scope = info.get("scope", {})
        versions.append(AIPlanDraftVersion(
            draft_id=member.id, number=info.get("number", 1), parent_draft_id=info.get("base_id"),
            start_date=scope.get("start_date"), end_date=scope.get("end_date"),
            changed_workout_count=info.get("changed_count", 0),
        ))
    return versions


def _assert_current_draft(db: Session, draft: AIPlanDraft, *, block_running_revision: bool = False) -> None:
    family = _draft_family(db, draft)
    if not family or family[0][0].id != draft.id:
        raise ConflictError("已有更新的草稿版本，请先打开最新版本核对。")
    if block_running_revision and db.scalar(select(AIPlanJob.id).where(
        AIPlanJob.user_id == draft.user_id,
        AIPlanJob.status.in_([AIPlanJobStatus.pending, AIPlanJobStatus.running]),
        AIPlanJob.input_json["_revision"]["base_id"].as_integer() == draft.id,
    ).limit(1)) is not None:
        raise ConflictError("这个草稿正在生成新版本，请等待完成或先取消修改任务。")


def revision_target_for_job(db: Session, user_id: int, job: AIPlanJobRead) -> int | None:
    if job.draft_id is not None:
        return job.draft_id
    row = db.scalar(select(AIPlanJob).where(AIPlanJob.user_id == user_id, AIPlanJob.id == job.job_id))
    return _revision_metadata(row).get("base_id") if row else None


def submit_ai_plan_revision(
    db: Session, user_id: int, draft_id: int, scope: AIPlanRevisionScope, *, coach_message_id: str
) -> AIPlanJobRead:
    runtime = get_effective_ai_settings(db)
    db.commit()
    try:
        _lock_plan_account(db, user_id)
        draft = get_draft(db, draft_id, user_id)
        family = _draft_family(db, draft)
        if not family or draft.status != AIPlanDraftStatus.draft:
            raise ConflictError("只能修改本人待确认的草稿。")
        current, current_job = family[0]
        scope_data = scope.model_dump(mode="json")
        current_revision = _revision_metadata(current_job)
        if (current.status == AIPlanDraftStatus.draft and current_revision.get("scope") == scope_data
                and draft.id in (current.id, current_revision.get("base_id"))):
            result = _to_job_read(db, current_job, cached=True)
            db.commit()
            return result
        _assert_current_draft(db, draft)
        if (not draft.start_date or not draft.end_date or scope.start_date < draft.start_date or scope.end_date > draft.end_date
                or (draft.target_race_date and scope.start_date <= draft.target_race_date <= scope.end_date)):
            raise BadRequestError("局部修改须在草稿日期内，且不得包含比赛日。")
        source = dict(current_job.input_json or {})
        if not isinstance(current_job.output_json, dict) or not source.get("plan_context"):
            raise BadRequestError("该旧草稿缺少生成快照，请先生成一份新草稿。")
        try:
            payload = AIPlanGenerateRequest.model_validate(source)
        except ValidationError:
            raise BadRequestError("该旧草稿的生成约束无法读取，请先生成一份新草稿。") from None
        source.pop("coach_message_id", None)
        source.pop("_apply_preview", None)
        source.pop("_apply_receipt", None)
        source.update(
            _revision={
                "root_id": current_revision.get("root_id", draft.id), "base_id": draft.id,
                "number": current_revision.get("number", 1) + 1, "scope": scope_data,
            },
            ai_plan_output_contract=AI_PLAN_OUTPUT_CONTRACT,
            ai_runtime_settings=_generation_settings_snapshot(runtime, payload.plan_weeks),
        )
        prompt_hash = prompt_hash_for_input({
            "base": current_job.prompt_hash,
            "revision": source["_revision"],
            "runtime": source["ai_runtime_settings"],
        })
        jobs = db.scalars(select(AIPlanJob).where(
            AIPlanJob.user_id == user_id, AIPlanJob.input_json["usage_type"].as_string().is_(None),
            or_(AIPlanJob.input_json["coach_message_id"].as_string() == coach_message_id,
                AIPlanJob.status.in_([AIPlanJobStatus.pending, AIPlanJobStatus.running])),
        ).with_for_update().execution_options(populate_existing=True)).all()
        for job in jobs:
            if ((job.input_json or {}).get("coach_message_id") == coach_message_id or job.prompt_hash == prompt_hash):
                result = _to_job_read(db, job)
                db.commit()
                return result
        if jobs:
            raise ConflictError("已有训练草稿生成任务，请先等待完成或取消该任务。")
        check_ai_plan_quota(db, user_id, runtime)
        job = AIPlanJob(
            user_id=user_id, model_name=runtime.ai_model, status=AIPlanJobStatus.pending, async_attempts=0,
            input_json={**source, "coach_message_id": coach_message_id}, prompt_hash=prompt_hash,
        )
        db.add(job)
        db.flush()
        result = _to_job_read(db, job)
        db.commit()
    except Exception:
        db.rollback()
        raise
    _dispatch_async_job(result.job_id, user_id)
    return result


def reject_draft(db: Session, draft_id: int, user_id: int) -> AIPlanDraft:
    db.commit()
    _lock_plan_account(db, user_id)
    draft = get_draft(db, draft_id, user_id)
    _assert_current_draft(db, draft, block_running_revision=True)
    if draft.status == AIPlanDraftStatus.accepted:
        raise BadRequestError("已应用的草稿不能再拒绝。")
    draft.status = AIPlanDraftStatus.rejected
    db.commit()
    db.refresh(draft)
    return get_draft(db, draft.id, user_id)


def apply_draft_to_training_plan(db: Session, draft_id: int, user_id: int, *, activate: bool = False, confirm_high: bool = False) -> TrainingCycle:
    from server.services.training_rule_loop_service import validate_ai_plan_draft
    _assert_current_draft(db, get_draft(db, draft_id, user_id), block_running_revision=True)
    # Rule evaluation may commit its own audit record. Do it before any business mutation.
    validation = validate_ai_plan_draft(db, user_id, draft_id)
    if validation.evaluation.final_action == 'block_auto_apply':
        raise BadRequestError('规则校验阻止应用，请先修改草稿。')
    if validation.evaluation.final_action == 'require_user_review' and not confirm_high:
        raise BadRequestError('规则校验要求明确确认后再应用。')
    db.commit()  # End the rule read snapshot before locking and rechecking the draft head.
    try:
        return _apply_draft_transaction(db, draft_id, user_id, activate=activate)
    except Exception:
        db.rollback()
        raise


def _application_digest(draft: AIPlanDraft, validation) -> str:
    details, _ = draft_prescriptions(draft)
    snapshot = {
        "user_id": draft.user_id,
        "draft_id": draft.id,
        "version": _revision_metadata(draft.job).get("number", 1),
        "draft": AIPlanDraftRead.model_validate(draft).model_dump(mode="json", exclude={"updated_at"}),
        "workouts": [detail.model_dump(mode="json") for detail in details],
        "rules": validation.evaluation.model_dump(mode="json", exclude={"evaluation_id"}),
        "facts_hash": validation.facts_hash,
    }
    return hashlib.sha256(json.dumps(snapshot, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _application_validation(db: Session, draft: AIPlanDraft):
    from server.services.training_rule_loop_service import validate_ai_plan_draft

    return validate_ai_plan_draft(db, draft.user_id, draft.id, persist=False)


def _current_application_draft(db: Session, draft_id: int, user_id: int) -> AIPlanDraft:
    _lock_plan_account(db, user_id)
    db.scalar(select(AIPlanDraft.id).where(
        AIPlanDraft.id == draft_id, AIPlanDraft.user_id == user_id,
    ).with_for_update())
    draft = get_draft(db, draft_id, user_id)
    db.refresh(draft.job)
    return draft


def preview_draft_application(db: Session, draft_id: int, user_id: int, *, activate: bool) -> AIPlanApplyPreview:
    db.commit()
    try:
        draft = _current_application_draft(db, draft_id, user_id)
        _assert_current_draft(db, draft, block_running_revision=True)
        if draft.status != AIPlanDraftStatus.draft or not draft.start_date or not draft.end_date or not draft.workouts:
            raise BadRequestError("只有完整、待确认的草稿可以预览应用。")
        validation = _application_validation(db, draft)
        if validation.evaluation.final_action == "block_auto_apply":
            raise BadRequestError("规则校验阻止应用，请先修改草稿。")
        token = secrets.token_urlsafe(32)
        expires = datetime.now(timezone.utc) + timedelta(minutes=15)
        version = _revision_metadata(draft.job).get("number", 1)
        requires_risk = validation.evaluation.final_action == "require_user_review"
        draft.job.input_json = {
            **(draft.job.input_json or {}),
            "_apply_preview": {
                "user_id": user_id,
                "draft_id": draft.id,
                "version": version,
                "token_hash": hashlib.sha256(token.encode()).hexdigest(),
                "digest": _application_digest(draft, validation),
                "activate": activate,
                "expires_at": expires.isoformat(),
            },
        }
        result = AIPlanApplyPreview(
            approval_token=token, expires_at=expires, draft_id=draft.id, activate=activate,
            version=version, start_date=draft.start_date,
            end_date=draft.end_date, workout_count=len(draft.workouts),
            requires_risk_confirmation=requires_risk, risk_message=validation.message,
        )
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def confirm_draft_application(
    db: Session, draft_id: int, user_id: int, *, activate: bool, confirm_high: bool, token: str,
) -> AIPlanApplyResponse:
    db.commit()
    try:
        draft = _current_application_draft(db, draft_id, user_id)
        metadata = draft.job.input_json or {}
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        receipt = metadata.get("_apply_receipt")
        if receipt:
            if (not hmac.compare_digest(str(receipt.get("token_hash", "")), token_hash)
                    or receipt.get("activate") != activate
                    or receipt.get("user_id", user_id) != user_id
                    or receipt.get("draft_id", draft.id) != draft.id):
                raise ConflictError("草稿已应用，请查看既有应用结果。")
            result = AIPlanApplyResponse.model_validate(receipt["response"])
            db.commit()
            return result
        _assert_current_draft(db, draft, block_running_revision=True)
        preview = metadata.get("_apply_preview")
        current_version = _revision_metadata(draft.job).get("number", 1)
        if (not preview
                or preview.get("user_id") != user_id
                or preview.get("draft_id") != draft.id
                or preview.get("version") != current_version
                or not hmac.compare_digest(str(preview.get("token_hash", "")), token_hash)
                or preview.get("activate") != activate
                or datetime.fromisoformat(preview["expires_at"]) <= datetime.now(timezone.utc)):
            raise ConflictError("应用确认已失效，请重新预览草稿。")
        validation = _application_validation(db, draft)
        if preview["digest"] != _application_digest(draft, validation):
            raise ConflictError("草稿或规则检查结果已有变化，请重新预览。")
        if validation.evaluation.final_action == "block_auto_apply":
            raise BadRequestError("规则校验阻止应用，请先修改草稿。")
        if validation.evaluation.final_action == "require_user_review" and not confirm_high:
            raise BadRequestError("规则校验要求明确确认后再应用。")
        cycle = _apply_draft_transaction(db, draft_id, user_id, activate=activate, confirmed=True, commit=False)
        db.flush()
        rows = db.scalars(select(PlannedWorkout).where(
            PlannedWorkout.user_id == user_id, PlannedWorkout.cycle_id == cycle.id,
        ).order_by(PlannedWorkout.sort_order)).all()
        if len(rows) != len(draft.workouts) or any(
            row.workout_date != source.workout_date or row.planned_content != source.planned_content
            or row.sort_order != source.sort_order or row.planned_distance_km != source.planned_distance_km
            or row.main_type_raw != source.main_type_raw for row, source in zip(rows, draft.workouts)
        ):
            raise ConflictError("日历回读与草稿不一致，应用已回滚。")
        result = AIPlanApplyResponse(
            message="计划已保存并启用" if activate else "计划已保存，暂未启用",
            cycle_id=cycle.id, cycle_status=cycle.status.value, activated=cycle.status == TrainingCycleStatus.active,
            calendar_month=min(row.workout_date for row in rows).strftime("%Y-%m"), workout_count=len(rows),
        )
        draft.job.input_json = {
            **metadata, "_apply_preview": None,
            "_apply_receipt": {
                "user_id": user_id, "draft_id": draft.id, "token_hash": token_hash,
                "activate": activate, "response": result.model_dump(mode="json"),
            },
        }
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def _assert_no_completed_cycle_overlap(
    cycles: list[TrainingCycle],
    draft_start: date,
    draft_end: date,
) -> None:
    for item in cycles:
        if item.status == TrainingCycleStatus.completed:
            start = item.actual_start_date or item.start_date
            end = item.actual_end_date or item.end_date
            if start and end and start <= draft_end and end >= draft_start:
                next_day = (end + timedelta(days=1)).isoformat()
                raise BadRequestError(
                    f"新计划（{draft_start.isoformat()} 至 {draft_end.isoformat()}）"
                    f"与已完成周期「{item.name}」（{start.isoformat()} 至 {end.isoformat()}）日期重叠。"
                    f"可先在训练周期页将「{item.name}」归档（保留全部历史记录）后再启用，"
                    f"或将新计划开始日期调整至 {next_day} 及以后。"
                )


def _apply_draft_transaction(
    db: Session, draft_id: int, user_id: int, *, activate: bool, confirmed: bool = False, commit: bool = True,
) -> TrainingCycle:
    if db.scalar(select(UserAccount).where(UserAccount.id == user_id).with_for_update()) is None:
        raise NotFoundError('User not found.')
    db.scalar(select(AIPlanDraft).where(AIPlanDraft.id == draft_id, AIPlanDraft.user_id == user_id).with_for_update().execution_options(populate_existing=True))
    draft = get_draft(db, draft_id, user_id)
    _assert_current_draft(db, draft, block_running_revision=True)
    if draft.status != AIPlanDraftStatus.draft:
        raise BadRequestError("仅待确认草稿可以应用，不能应用已拒绝或已采用的草稿。")
    if not draft.start_date or not draft.end_date or draft.start_date > draft.end_date or not draft.workouts:
        raise BadRequestError('草稿起止日期或课程不完整。')
    if any(not item.workout_date or not draft.start_date <= item.workout_date <= draft.end_date for item in draft.workouts):
        raise BadRequestError('草稿课程超出周期日期范围。')
    job = db.scalar(select(AIPlanJob).where(AIPlanJob.id == draft.job_id, AIPlanJob.user_id == user_id))
    if not confirmed and job and any((job.input_json or {}).get(key) for key in ("coach_message_id", "_revision", "_apply_preview")):
        raise ConflictError("请先在训练中心预览并确认这版草稿。")
    if job and job.input_json and job.input_json.get('plan_context'):
        request = AIPlanGenerateRequest.model_validate(job.input_json)
        if draft.start_date != request.plan_start_date or draft.end_date != plan_calendar(request.plan_start_date, request.plan_weeks, request.target_race_date).end or draft.target_race_date != request.target_race_date or draft.target_result != job.output_json.get('target_result'):
            raise BadRequestError('草稿目标或日期与用户已确认的约束不同，请重新生成。')
        validate_ai_output(job.output_json, expected_plan_weeks=request.plan_weeks,
                           allow_unestimated_distance=job.output_json.get("prescription_version") == "1.0")
        validate_plan_constraints(job.output_json, request, (job.input_json.get('ai_coach_preference') or {}).get('disabled_workout_types', []))
        originals = [item for week in job.output_json['weeks'] for item in week['workouts']]
        if len(originals) != len(draft.workouts) or any(
            original['date'] != saved.workout_date.isoformat()
            or not _matches_saved_distance(original.get('planned_distance_km'), saved.planned_distance_km, .01)
            or original['main_type'] != saved.main_type_raw
            or original['planned_content'] != saved.planned_content
            for original, saved in zip(originals, draft.workouts)
        ):
            raise BadRequestError('草稿明细与已校验输出不同，请重新生成草稿。')
    structures = _draft_structures(draft,strict=True)
    if structures and not (job and job.input_json and job.input_json.get('plan_context')):
        raise BadRequestError('缺少已验证用户约束，无法应用结构化草稿。')
    if activate:
        cycles = list(db.scalars(select(TrainingCycle).where(TrainingCycle.user_id == user_id).with_for_update()))
        if any(item.status == TrainingCycleStatus.active for item in cycles):
            raise BadRequestError('已有启用周期，请先结束当前周期；或选择“仅保存，暂不启用”。')
        _assert_no_completed_cycle_overlap(cycles, draft.start_date, draft.end_date)
    existing = db.scalar(
        select(TrainingCycle).where(TrainingCycle.user_id == user_id, TrainingCycle.name == draft.title)
    )
    if existing is not None:
        raise BadRequestError("同名训练周期已存在，请先修改草稿标题或删除已有周期。")

    cycle = TrainingCycle(
        user_id=user_id,
        name=draft.title,
        goal=draft.goal,
        start_date=draft.start_date,
        end_date=draft.end_date,
        target_race_name=draft.target_race_name,
        target_race_date=draft.target_race_date,
        target_result=draft.target_result,
        description=draft.summary,
        status=TrainingCycleStatus.draft,
    )
    db.add(cycle)
    db.flush()

    blocks: dict[str, TrainingBlock] = {}
    session_indices: dict[date, int] = {}
    dates_by_block: dict[str, set[date]] = {}
    for workout in draft.workouts:
        dates_by_block.setdefault(workout.block_name or "AI 训练块", set()).add(workout.workout_date)
    for workout in draft.workouts:
        session_indices[workout.workout_date] = session_indices.get(workout.workout_date, 0) + 1
        block_key = workout.block_name or "AI 训练块"
        if block_key not in blocks:
            block_days = dates_by_block[block_key]
            first_day, last_day = min(block_days), max(block_days)
            contiguous_week = len(block_days) <= 7 and (last_day - first_day).days + 1 == len(block_days)
            block = TrainingBlock(
                user_id=user_id,
                cycle_id=cycle.id,
                block_name=block_key,
                block_type=BlockType.week,
                sort_order=len(blocks) + 1,
                start_date=first_day if contiguous_week else None,
                end_date=last_day if contiguous_week else None,
                phase_name=workout.phase_name,
                focus=workout.focus_note,
            )
            db.add(block)
            db.flush()
            blocks[block_key] = block
        block = blocks[block_key]
        focus_note = workout.focus_note
        if workout.target_pace_text:
            focus_note = f"{focus_note or ''}\n目标配速：{workout.target_pace_text}".strip()
        db.add(
            PlannedWorkout(
                user_id=user_id,
                cycle_id=cycle.id,
                block_id=block.id,
                workout_date=workout.workout_date,
                session_index=session_indices[workout.workout_date],
                date_text=workout.workout_date.isoformat(),
                weekday=workout.weekday,
                month_text=f"{workout.workout_date.month}月",
                phase_name=workout.phase_name,
                planned_content=workout.planned_content,
                focus_note=focus_note,
                target_pace_text=workout.target_pace_text,
                planned_distance_km=workout.planned_distance_km,
                main_type_raw=workout.main_type_raw,
                main_type_normalized=workout.main_type_normalized,
                structured_workout=structures[workout.sort_order].model_dump(mode="json") if workout.sort_order in structures else None,
                workout_schema_version=1 if workout.sort_order in structures else None,
                source_sheet="AI_PLAN_DRAFT",
                source_row=workout.sort_order,
                sort_order=workout.sort_order,
                workout_log=WorkoutLog(
                    user_id=user_id,
                    status_raw=None,
                    status_normalized=WorkoutStatusNormalized.not_started,
                ),
            )
        )

    draft.status = AIPlanDraftStatus.accepted
    if activate:
        # Reuse lifecycle status invariants; do not let it commit a partial application.
        from server.services.training_cycle_lifecycle_service import activate_cycle
        from server.schemas.training_cycle import TrainingCycleActivateRequest
        db.flush()
        activate_cycle(db, user_id, cycle.id, TrainingCycleActivateRequest(effective_start_date=cycle.start_date, complete_current_cycle=False), commit=False)
    if commit:
        db.commit()
        db.refresh(cycle)
    return cycle
