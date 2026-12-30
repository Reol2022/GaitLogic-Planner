from __future__ import annotations

import logging
import secrets
import time
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from server.integrations.activity_provider.self_evaluation import normalize_rpe

from server.integrations.activity_provider.base import (
    ActivityProvider,
    ProviderActivity,
    ProviderAuthResult,
    ProviderError,
    ProviderLap,
    ProviderRecoverySnapshot,
)

MFA_STATE_CACHE: dict[str, dict[str, Any]] = {}
GARTH_TOKEN_FORMAT = "garth_oauth_v1"
GARTH_TIMEOUT_SECONDS = 120
GARMIN_API_TIMEOUT_SECONDS = 120
GARMIN_DETAIL_TIMEOUT_SECONDS = 15
ACTIVITY_PAGE_SIZE = 100
MAX_ACTIVITY_PAGES = 20

logger = logging.getLogger(__name__)


def _garth_token_payload(client: Any, region: str | None) -> dict[str, Any]:
    garth_client = getattr(client, "garth", None)
    if garth_client is None or not callable(getattr(garth_client, "dumps", None)):
        raise ProviderError("PROVIDER_UNAVAILABLE", "Garmin 连接器版本不兼容。")
    tokenstore = garth_client.dumps()
    if not isinstance(tokenstore, str) or not tokenstore:
        raise ProviderError("AUTHENTICATION_REQUIRED", "Garmin 认证未返回可保存的会话。")
    return {
        "token_format": GARTH_TOKEN_FORMAT,
        "tokenstore": tokenstore,
        "region": region or "global",
    }


class GarminActivityProvider(ActivityProvider):
    connector_version = "garminconnect-garth-provider-v2"

    def __init__(self) -> None:
        self._client: Any | None = None

    def authenticate(self, username: str, password: str, region: str | None = None) -> ProviderAuthResult:
        try:
            from garminconnect import Garmin  # type: ignore
        except Exception as exc:
            raise ProviderError(
                "PROVIDER_UNAVAILABLE",
                "当前部署未安装 Garmin 连接器，无法执行真实 Garmin 登录。",
            ) from exc
        client = Garmin(
            username,
            password,
            is_cn=_is_cn_region(region),
            return_on_mfa=True,
        )
        client.garth.timeout = GARTH_TIMEOUT_SECONDS
        try:
            token1, token2 = client.login()
        except Exception as exc:
            _raise_safe_provider_error(exc)
        if token1 == "needs_mfa" and isinstance(token2, dict):
            mfa_token = secrets.token_urlsafe(32)
            MFA_STATE_CACHE[mfa_token] = {
                "client_state": token2,
                "region": region,
                "account_identifier": username,
            }
            return ProviderAuthResult(
                status="mfa_required",
                account_identifier=username,
                masked_account_identifier=_mask_account(username),
                mfa_token=mfa_token,
                safe_message="Garmin 账号需要 MFA 验证。",
            )
        self._client = client
        return ProviderAuthResult(
            status="connected",
            token_payload=_garth_token_payload(client, region),
            account_identifier=username,
            masked_account_identifier=_mask_account(username),
            provider_user_id=None,
        )

    def submit_mfa(self, mfa_token: str, mfa_code: str) -> ProviderAuthResult:
        try:
            import garth.sso
            from garminconnect import Garmin
        except Exception as exc:
            raise ProviderError(
                "PROVIDER_UNAVAILABLE",
                "当前部署未安装 Garmin MFA 连接器。",
            ) from exc
        state = MFA_STATE_CACHE.pop(mfa_token, None)
        if state is None:
            raise ProviderError("AUTHENTICATION_REQUIRED", "Garmin MFA 会话已过期，请重新连接。")
        try:
            garth.sso.resume_login(state["client_state"], mfa_code)
            garth_client = state["client_state"]["client"]
            tokenstore = garth_client.dumps()
            client = Garmin(is_cn=_is_cn_region(state.get("region")))
            client.garth.timeout = GARTH_TIMEOUT_SECONDS
            client.login(tokenstore=tokenstore)
        except Exception as exc:
            _raise_safe_provider_error(exc)
        self._client = client
        return ProviderAuthResult(
            status="connected",
            token_payload=_garth_token_payload(client, state.get("region")),
            account_identifier=state.get("account_identifier"),
            masked_account_identifier=_mask_account(state.get("account_identifier") or ""),
            provider_user_id=None,
        )

    def restore_session(self, token_payload: dict[str, Any]) -> None:
        try:
            from garminconnect import Garmin
        except Exception as exc:
            raise ProviderError(
                "PROVIDER_UNAVAILABLE",
                "当前部署未安装 Garmin 连接器，无法恢复会话。",
            ) from exc
        tokenstore = token_payload.get("tokenstore")
        token_format = token_payload.get("token_format")
        if token_format not in {None, GARTH_TOKEN_FORMAT} or not isinstance(tokenstore, str) or not tokenstore:
            raise ProviderError("REAUTHENTICATION_REQUIRED", "Garmin 连接需要重新认证。")
        client = Garmin(is_cn=_is_cn_region(token_payload.get("region")))
        client.garth.timeout = GARTH_TIMEOUT_SECONDS
        try:
            client.login(tokenstore=tokenstore)
        except Exception as exc:
            _raise_safe_provider_error(exc, reauth=True)
        self._client = client

    def refresh_session(self) -> dict[str, Any] | None:
        if self._client is None:
            return None
        return _garth_token_payload(self._client, "cn" if self._client.is_cn else "global")

    def fetch_activities(self, start: datetime, end: datetime) -> list[ProviderActivity]:
        client = self._require_client()
        client.garth.timeout = GARMIN_API_TIMEOUT_SECONDS
        activities: list[ProviderActivity] = []
        # Sync jobs persist naive UTC, not the activity's local wall clock.
        range_start = _as_naive_utc(start)
        range_end = _as_naive_utc(end)
        try:
            for page in range(MAX_ACTIVITY_PAGES):
                # Keep this call identical to the proven China-region script.
                # The optional activitytype query changes the request Garmin CN
                # receives and has shown substantially slower/unreliable
                # behaviour for this account. Filter running activities locally.
                page_started = time.monotonic()
                offset = page * ACTIVITY_PAGE_SIZE
                rows = client.get_activities(offset, ACTIVITY_PAGE_SIZE)
                logger.info(
                    "Garmin activity page fetched offset=%s count=%s elapsed=%.2fs",
                    offset,
                    len(rows) if isinstance(rows, list) else -1,
                    time.monotonic() - page_started,
                )
                if not isinstance(rows, list) or not rows:
                    break
                reached_older_activity = False
                for row in rows:
                    try:
                        # The list payload already contains the summary needed
                        # for synchronization. Passing the client here used to
                        # trigger get_activity_splits() once per row before the
                        # date filter, turning one page into up to 101 provider
                        # requests and leaving jobs at fetched_count=0 for a
                        # long time. Split enrichment must not block ingestion.
                        activity = _activity_from_payload(row)
                        activity_time = _activity_start_utc(activity)
                    except ProviderError:
                        continue
                    if activity_time < range_start:
                        reached_older_activity = True
                        continue
                    if activity_time <= range_end and _is_running_activity_payload(row):
                        activities.append(activity)
                if reached_older_activity or len(rows) < ACTIVITY_PAGE_SIZE:
                    break
        except Exception as exc:
            detail = str(exc).strip()
            logger.warning("Garmin activity list fetch failed exception_type=%s", type(exc).__name__)
            lowered = detail.lower()
            if "401" in lowered or "unauthorized" in lowered or "authentication" in lowered:
                raise ProviderError("REAUTHENTICATION_REQUIRED", "Garmin 会话已失效，请重新连接。") from exc
            if "429" in lowered or "rate" in lowered:
                raise ProviderError("RATE_LIMITED", "Garmin 请求过于频繁，请稍后再试。") from exc
            if isinstance(exc, TimeoutError) or 'timeout' in type(exc).__name__.lower():
                raise ProviderError('NETWORK_TIMEOUT', 'Garmin 请求超时，请稍后重试。') from exc
            if 'connection' in type(exc).__name__.lower():
                raise ProviderError('NETWORK_ERROR', 'Garmin 网络连接失败，请稍后重试。') from exc
            raise ProviderError("ACTIVITY_FETCH_FAILED", "Garmin 活动列表拉取失败。") from exc
        return activities

    def fetch_activity_summary(self, external_activity_id: str) -> ProviderActivity:
        client = self._require_client()
        try:
            payload = _bounded_detail_call(client, client.get_activity, external_activity_id)
        except Exception as exc:
            raise ProviderError("ACTIVITY_FETCH_FAILED", "Garmin 活动详情拉取失败。") from exc
        # Detail summaries are nested, unlike get_activities() list records.
        if not isinstance(payload, dict):
            raise ProviderError("ACTIVITY_PARSE_FAILED", "Garmin 活动详情格式不正确。")
        summary = payload.get("summaryDTO")
        flattened = {**(summary if isinstance(summary, dict) else {}), **payload}
        activity = _activity_from_payload(flattened)
        activity.rpe_evidence = normalize_rpe(payload)
        activity.details_fetched = True
        try:
            splits = _bounded_detail_call(client, client.get_activity_splits, external_activity_id)
            activity.raw_payload['garmin_splits'] = splits
            activity.laps = _laps_from_payload(splits)
            activity.laps_fetched = True
        except Exception:
            # Summary/RPE success is independent of split availability.
            activity.laps_fetched = False
        # Only a bounded, existing SDK endpoint is tried; category summaries
        # never become invented repetitions. Preserve both payloads privately.
        has_details = any(lap.classification_source != 'garmin_summary_rollup'
            and not str(lap.lap_type or '').startswith('RWD_') for lap in activity.laps)
        typed_fetch = getattr(client, 'get_activity_typed_splits', None)
        if not has_details and callable(typed_fetch):
            try:
                typed_payload = _bounded_detail_call(client, typed_fetch, external_activity_id)
                if isinstance(typed_payload, (dict, list)):
                    activity.raw_payload['garmin_typed_splits'] = typed_payload
                    typed = _laps_from_payload(typed_payload)
                    if any(lap.classification_source != 'garmin_summary_rollup'
                        and not str(lap.lap_type or '').startswith('RWD_') for lap in typed):
                        activity.laps = typed
                    activity.laps_fetched = True
            except Exception:
                activity.raw_payload['typed_splits_status'] = 'UNAVAILABLE'
        return activity

    def fetch_activity_splits(self, external_activity_id: str) -> list[ProviderLap]:
        client = self._require_client()
        try:
            payload = client.get_activity_splits(external_activity_id)
        except Exception:
            return []
        return _laps_from_payload(payload)

    def fetch_activity_typed_splits(self, external_activity_id: str) -> list[ProviderLap]:
        client = self._require_client()
        try:
            payload = client.get_activity_typed_splits(external_activity_id)
        except Exception:
            return []
        return _laps_from_payload(payload)

    def fetch_activity_split_summaries(self, external_activity_id: str) -> list[ProviderLap]:
        client = self._require_client()
        try:
            payload = client.get_activity_split_summaries(external_activity_id)
        except Exception:
            return []
        return _laps_from_payload(payload)

    def fetch_activity_details(self, external_activity_id: str) -> ProviderActivity:
        return self.fetch_activity_summary(external_activity_id)

    def fetch_recovery(self, start: date, end: date) -> list[ProviderRecoverySnapshot]:
        """Read the SDK's documented health summaries without retaining raw JSON.

        Garmin Connect can return a different subset for each account, device
        and calendar day. Missing endpoint data remains ``None`` and becomes a
        canonical missing-field limitation later; it is never substituted with
        zero or inferred from another metric.
        """

        if end < start:
            raise ProviderError("INVALID_ARGUMENT", "Recovery date range is invalid.")
        if (end - start).days > 31:
            raise ProviderError("INVALID_ARGUMENT", "Recovery date range exceeds 31 days.")
        client = self._require_client()
        snapshots: list[ProviderRecoverySnapshot] = []
        current = start
        while current <= end:
            day = current.isoformat()
            unavailable: list[str] = []
            sleep = self._health_call(client, "get_sleep_data", (day,), "sleep", unavailable)
            heart = self._health_call(client, "get_heart_rates", (day,), "resting_heart_rate", unavailable)
            hrv = self._health_call(client, "get_hrv_data", (day,), "hrv", unavailable)
            stress = self._health_call(client, "get_all_day_stress", (day,), "stress", unavailable)
            battery = self._health_call(client, "get_body_battery", (day, day), "body_battery", unavailable)
            respiration = self._health_call(client, "get_respiration_data", (day,), "respiration", unavailable)
            snapshots.append(
                _recovery_from_garmin_payloads(
                    current,
                    sleep=sleep,
                    heart=heart,
                    hrv=hrv,
                    stress=stress,
                    body_battery=battery,
                    respiration=respiration,
                    endpoint_limitations=unavailable,
                )
            )
            current = date.fromordinal(current.toordinal() + 1)
        return snapshots

    def _health_call(
        self,
        client: Any,
        method_name: str,
        arguments: tuple[Any, ...],
        field_name: str,
        limitations: list[str],
    ) -> Any:
        if not hasattr(client, method_name):
            limitations.append(f"garmin_{field_name}_unsupported")
            return None
        try:
            return getattr(client, method_name)(*arguments)
        except Exception as exc:
            # Authentication and rate-limit errors are real provider failures;
            # a per-field missing response is only a partial recovery result.
            text = str(exc).lower()
            if any(token in text for token in ("401", "unauthorized", "authentication", "login failed", "429", "rate")):
                _raise_safe_provider_error(exc, reauth="401" in text or "unauthorized" in text)
            if any(token in text for token in ("timeout", "timed out", "connection", "network", "resolve host", "ssl")):
                raise ProviderError(
                    "RECOVERY_NETWORK_ERROR",
                    "Garmin 恢复数据请求超时或网络不可用，请稍后重试。",
                ) from exc
            if "403" in text or "forbidden" in text:
                limitations.append(f"garmin_{field_name}_access_denied")
            elif "404" in text or "not found" in text or "no data" in text:
                limitations.append(f"garmin_{field_name}_no_data")
            else:
                limitations.append(f"garmin_{field_name}_unavailable")
            return None

    def disconnect(self) -> None:
        self._client = None

    def health_check(self) -> bool:
        return self._client is not None

    def _require_client(self):
        if self._client is None:
            raise ProviderError("REAUTHENTICATION_REQUIRED", "Garmin 连接需要重新认证。")
        return self._client


def _mask_account(account: str) -> str:
    if "@" in account:
        name, domain = account.split("@", 1)
        prefix = name[:2]
        suffix = name[-2:] if len(name) > 4 else ""
        return f"{prefix}****{suffix}@{domain}"
    return f"{account[:2]}****{account[-2:]}" if len(account) > 4 else "****"


def _is_cn_region(region: str | None) -> bool:
    return (region or "").strip().lower() in {"cn", "china", "garmin.cn", "zh-cn"}


def _raise_safe_provider_error(exc: Exception, *, reauth: bool = False) -> None:
    text = str(exc).lower()
    if isinstance(exc, TimeoutError) or 'timeout' in type(exc).__name__.lower():
        raise ProviderError('NETWORK_TIMEOUT', 'Garmin 请求超时，请稍后重试。') from exc
    if 'connection' in type(exc).__name__.lower():
        raise ProviderError('NETWORK_ERROR', 'Garmin 网络连接失败，请稍后重试。') from exc
    if "429" in text or "rate" in text:
        raise ProviderError("RATE_LIMITED", "Garmin 请求过于频繁，请稍后再试。") from exc
    if reauth:
        raise ProviderError("REAUTHENTICATION_REQUIRED", "Garmin 连接需要重新认证。") from exc
    if "429" in text or "rate" in text:
        raise ProviderError("RATE_LIMITED", "Garmin 请求过于频繁，请稍后再试。") from exc
    if "mfa" in text or "two" in text:
        raise ProviderError("MFA_REQUIRED", "Garmin 账号需要 MFA 验证。") from exc
    if "401" in text or "unauthorized" in text or "authentication" in text or "login failed" in text:
        raise ProviderError("AUTHENTICATION_REQUIRED", "Garmin 认证失败，请检查账号、密码和账号区域。") from exc
    raise ProviderError("PROVIDER_UNAVAILABLE", "Garmin 服务暂时不可用，请稍后再试。") from exc


def _recovery_from_garmin_payloads(
    recovery_date: date,
    *,
    sleep: Any,
    heart: Any,
    hrv: Any,
    stress: Any,
    body_battery: Any,
    respiration: Any,
    endpoint_limitations: list[str],
) -> ProviderRecoverySnapshot:
    """Convert Garmin's heterogeneous health responses into canonical facts.

    Garmin Connect's private endpoints vary by device and region.  Missing data
    remains absent rather than being converted into a misleading zero.
    """
    sleep_data = _mapping(_first_mapping(sleep, "dailySleepDTO", "sleepDTO", "sleep"))
    heart_data = _mapping(_first_mapping(heart, "heartRateValues", "summary", "heartRate"))
    hrv_data = _mapping(_first_mapping(hrv, "hrvSummary", "summary", "hrv"))
    stress_data = _mapping(_first_mapping(stress, "summary", "allDayStress", "stress"))
    respiration_data = _mapping(_first_mapping(respiration, "summary", "respiration"))

    sleep_seconds = _number(_first(sleep_data, "sleepTimeSeconds", "sleepSeconds", "durationSeconds"))
    sleep_minutes = round(sleep_seconds / 60) if sleep_seconds is not None else None
    body_battery_values = _body_battery_values(body_battery)

    values = {
        "sleep_duration_minutes": sleep_minutes,
        "sleep_score": _integer(_first(sleep_data, "overallSleepScore", "sleepScore")),
        "resting_heart_rate_bpm": _integer(_first(heart_data, "restingHeartRate", "restingHeartRateBpm")),
        "hrv_value": _number(_first(hrv_data, "lastNightAvg", "weeklyAvg", "hrvValue", "value")),
        "average_stress": _integer(_first(stress_data, "avgStressLevel", "averageStressLevel", "avgStress")),
        "max_stress": _integer(_first(stress_data, "maxStressLevel", "maximumStressLevel", "maxStress")),
        "body_battery_end": body_battery_values[-1] if body_battery_values else None,
        "respiration_rate": _number(_first(respiration_data, "avgWakingRespirationValue", "avgRespirationValue", "averageRespiration")),
        "pulse_ox": _number(_first(sleep_data, "averageSpO2Value", "avgSpO2", "pulseOx")),
    }
    missing = [name for name, value in values.items() if value is None]
    limitations = sorted(set(endpoint_limitations))

    return ProviderRecoverySnapshot(
        recovery_date=normalize_garmin_daily_health_date(sleep_data, fallback=recovery_date),
        provider="garmin",
        sleep_duration_minutes=values["sleep_duration_minutes"],
        sleep_start=_parse_datetime(_first(sleep_data, "sleepStartTimestampGMT", "sleepStartTimestampLocal")),
        sleep_end=_parse_datetime(_first(sleep_data, "sleepEndTimestampGMT", "sleepEndTimestampLocal")),
        sleep_score=values["sleep_score"],
        resting_heart_rate_bpm=values["resting_heart_rate_bpm"],
        hrv_value=values["hrv_value"],
        hrv_metric="MS" if values["hrv_value"] is not None else None,
        hrv_status=_string(_first(hrv_data, "status", "hrvStatus")),
        average_stress=values["average_stress"],
        max_stress=values["max_stress"],
        body_battery_start=body_battery_values[0] if body_battery_values else None,
        body_battery_end=values["body_battery_end"],
        body_battery_high=max(body_battery_values) if body_battery_values else None,
        body_battery_low=min(body_battery_values) if body_battery_values else None,
        respiration_rate=values["respiration_rate"],
        pulse_ox=values["pulse_ox"],
        provider_updated_at=_parse_datetime(
            _first(sleep_data, "lastUpdatedDate", "updatedAt", "calendarDate")
        ),
        missing_fields=missing,
        limitations=limitations,
    )


def _first_mapping(payload: Any, *keys: str) -> dict[str, Any]:
    source = _mapping(payload)
    for key in keys:
        value = source.get(key)
        if isinstance(value, dict):
            return value
    return source


def normalize_garmin_daily_health_date(payload: dict[str, Any], *, fallback: date) -> date:
    """Prefer Garmin's calendar/summary date over the time the sync ran."""
    raw = _first(payload, "calendarDate", "summaryDate", "date")
    if isinstance(raw, str):
        try:
            return date.fromisoformat(raw[:10])
        except ValueError:
            pass
    return fallback


def _mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _integer(value: Any) -> int | None:
    number = _number(value)
    return int(number) if number is not None else None


def _string(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _body_battery_values(payload: Any) -> list[int]:
    rows = payload if isinstance(payload, list) else _first(_mapping(payload), "bodyBatteryValuesArray", "values")
    if not isinstance(rows, list):
        return []
    values: list[int] = []
    for row in rows:
        candidate = row[-1] if isinstance(row, list) and row else _first(_mapping(row), "value", "bodyBattery")
        value = _integer(candidate)
        if value is not None:
            values.append(value)
    return values


def _activity_from_payload(payload: dict[str, Any], client: Any | None = None) -> ProviderActivity:
    external_id = str(_first(payload, "activityId", "activity_id", "id") or "")
    if not external_id:
        raise ProviderError("ACTIVITY_PARSE_FAILED", "Garmin 活动缺少外部 ID。")
    start_time = _parse_datetime(
        _first(
            payload,
            "startTimeLocal",
            "startTimeGMT",
            "beginTimestamp",
            "activityStartTimeLocal",
        )
    )
    if start_time is None:
        raise ProviderError("ACTIVITY_PARSE_FAILED", "Garmin 活动缺少开始时间。")
    raw_type = _activity_type(payload)
    laps = _laps_from_payload(payload)
    if not laps and client is not None:
        try:
            laps = _laps_from_payload(client.get_activity_splits(external_id))
        except Exception:
            laps = []
    return ProviderActivity(
        external_activity_id=external_id,
        activity_name=_text(_first(payload, "activityName", "activity_name", "name")),
        activity_type=raw_type,
        activity_subtype=_text(_first(payload, "activityTypeDTO", "activityType", "activitySubTypeDTO")),
        start_time_local=start_time,
        timezone=_activity_timezone(payload),
        start_time_utc=_parse_utc_datetime(_first(payload, "startTimeGMT", "startTimeUTC")),
        source_updated_at=_parse_datetime(_first(payload, "lastUpdatedDate", "updateDate")),
        distance_m=_decimal(_first(payload, "distance", "sumDistance")),
        duration_seconds=_seconds(_first(payload, "duration", "elapsedDuration")),
        timer_time_seconds=_seconds(_first(payload, "duration", "timerDuration", "movingDuration")),
        moving_time_seconds=_seconds(_first(payload, "movingDuration")),
        elapsed_time_seconds=_seconds(_first(payload, "elapsedDuration")),
        average_speed_mps=_decimal(_first(payload, "averageSpeed", "avgSpeed")),
        max_speed_mps=_decimal(_first(payload, "maxSpeed")),
        average_heart_rate_bpm=_int(_first(payload, "averageHR", "avgHR", "averageHeartRate")),
        max_heart_rate_bpm=_int(_first(payload, "maxHR", "maxHeartRate")),
        average_cadence_spm=_int(_first(payload, "averageRunningCadenceInStepsPerMinute", "averageRunCadence", "avgRunCadence")),
        max_cadence_spm=_int(_first(payload, "maxRunningCadenceInStepsPerMinute", "maxRunCadence")),
        elevation_gain_m=_int(_first(payload, "elevationGain", "sumElevationGain")),
        elevation_loss_m=_int(_first(payload, "elevationLoss", "sumElevationLoss")),
        calories_kcal=_int(_first(payload, "calories", "activeKilocalories")),
        garmin_aerobic_training_effect=_load_metric(payload, "aerobicTrainingEffect", maximum=Decimal("5")),
        garmin_anaerobic_training_effect=_load_metric(payload, "anaerobicTrainingEffect", maximum=Decimal("5")),
        garmin_training_load=_load_metric(payload, "activityTrainingLoad", "trainingLoad", maximum=Decimal("999999.99")),
        raw_payload=payload,
        laps=laps,
    )


def _laps_from_payload(payload: Any) -> list[ProviderLap]:
    rows = payload
    container = None
    if isinstance(payload, dict):
        # Category summaries and individual laps are not the same grain.
        container = next((key for key in ('lapDTOs','laps','activitySplits','splitSummaries','typedSplits') if isinstance(payload.get(key), list) and payload[key]), None)
        rows = payload.get(container, [])
    if not isinstance(rows, list):
        return []
    laps: list[ProviderLap] = []
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            continue
        speed = _decimal(_first(row, "averageSpeed", "avgSpeed"))
        summary_row = container == 'splitSummaries' or (container == 'typedSplits' and not (
            row.get('lapIndex') is not None and any(row.get(key) is not None for key in ('startOffsetSeconds','startTimeGMT','startTimeLocal'))))
        laps.append(
            ProviderLap(
                lap_index=_int(_first(row, "lapIndex", "splitNumber", "stepNumber")) or index,
                external_lap_id=_text(_first(row, "lapId", "splitId")),
                start_time=_parse_datetime(_first(row, "startTimeGMT", "startTimeLocal")),
                start_offset_seconds=_int(_first(row, 'startOffsetSeconds')),
                distance_m=_decimal(_first(row, "distance", "totalDistance")),
                duration_seconds=_seconds(_first(row, "duration", "elapsedDuration")),
                timer_time_seconds=_seconds(_first(row, "movingDuration", "duration")),
                moving_time_seconds=_seconds(_first(row, "movingDuration")),
                average_speed_mps=speed,
                average_heart_rate_bpm=_int(_first(row, "averageHR", "avgHR", "averageHeartRate")),
                max_heart_rate_bpm=_int(_first(row, "maxHR", "maxHeartRate")),
                average_cadence_spm=_int(_first(row, "averageRunningCadenceInStepsPerMinute", "averageRunCadence")),
                elevation_gain_m=_int(_first(row, "elevationGain", "sumElevationGain")),
                lap_type=_text(_first(row, "lapType", "splitType")),
                workout_step_type=_text(_first(row, "workoutStepType", "stepType")),
                segment_role="summary" if summary_row else "unknown",
                classification_source="garmin_summary_rollup" if summary_row else "garmin_lap_dto" if container == 'lapDTOs' else 'garmin_typed_detail' if container == 'typedSplits' else "garmin_manual_lap",
                classification_confidence="medium",
            )
        )
    return laps


def _activity_type(payload: dict[str, Any]) -> str:
    raw = _first(payload, "activityType", "activityTypeDTO", "activitySubTypeDTO")
    if isinstance(raw, dict):
        text = str(_first(raw, "typeKey", "typeId", "displayName") or "")
    else:
        text = str(raw or "")
    return text or "running_unknown"


def _is_running_activity_payload(payload: dict[str, Any]) -> bool:
    activity_type = _activity_type(payload).lower()
    return "running" in activity_type or activity_type in {"run", "trail_run", "treadmill_run"}


def _first(payload: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, dict):
            nested = _first(value, "typeKey", "displayName", "unitKey", "value")
            if nested is not None:
                return nested
        if value is not None:
            return value
    return None


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _load_metric(payload: dict[str, Any], *keys: str, maximum: Decimal) -> Decimal | None:
    summary = payload.get("summaryDTO")
    for fields in (summary, payload):
        if not isinstance(fields, dict):
            continue
        for key in keys:
            value = _decimal(_first(fields, key))
            if value is not None and value.is_finite() and 0 <= value <= maximum:
                return value
    return None


def _decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except Exception:
        return None


def _int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(float(value))
    except Exception:
        return None


def _seconds(value: Any) -> int | None:
    return _int(value)


def _bounded_detail_call(client, method, activity_id):
    garth = getattr(client, "garth", None)
    previous = getattr(garth, "timeout", None)
    if garth is not None:
        garth.timeout = GARMIN_DETAIL_TIMEOUT_SECONDS
    try:
        return method(activity_id)
    finally:
        if garth is not None:
            garth.timeout = previous


def _as_naive_utc(value: datetime) -> datetime:
    """Naive sync timestamps are UTC; aware timestamps retain their instant."""
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def _parse_utc_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return _as_naive_utc(value)
    if value is None:
        return None
    try:
        return _as_naive_utc(datetime.fromisoformat(str(value).strip().replace("Z", "+00:00")))
    except ValueError:
        return None


def _activity_timezone(payload: dict[str, Any]) -> str:
    value = _first(payload, "timeZoneUnitDTO", "timeZoneId")
    if isinstance(value, dict):
        value = _first(value, "timeZone", "timeZoneId", "unitKey")
    return _text(value) or "Asia/Shanghai"


def _activity_start_utc(activity: ProviderActivity) -> datetime:
    if activity.start_time_utc is not None:
        return _as_naive_utc(activity.start_time_utc)
    local = activity.start_time_local
    if local.tzinfo is not None:
        return _as_naive_utc(local)
    try:
        return _as_naive_utc(local.replace(tzinfo=ZoneInfo(activity.timezone)))
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ProviderError("ACTIVITY_PARSE_FAILED", "Garmin 活动时区无法识别。") from exc


def _parse_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    text = str(value).strip()
    for candidate in (text, text.replace("Z", "+00:00")):
        try:
            return datetime.fromisoformat(candidate).replace(tzinfo=None)
        except ValueError:
            pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            pass
    return None
