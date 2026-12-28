from __future__ import annotations

import re

from pydantic import ValidationError

from server.agent.coaching_task_policy import period_classification_errors
from server.agent.coaching_inference import coaching_inference_violations
from server.agent.enums import AgentIntent, AgentRiskLevel, AgentToolStatus
from server.agent.errors import AgentErrorCode
from server.agent.knowledge_references import (
    KNOWLEDGE_TOOL_NAME,
    build_knowledge_reference_catalog,
)
from server.agent.professional_training_analysis import analysis_scopes
from server.agent.reliability import CoachFailureCategory
from server.agent.registry import AgentToolRegistry
from server.agent.schemas import (
    AgentContext,
    AgentLimits,
    AgentModelOutput,
    AgentRequest,
    AgentValidationResult,
)
from server.agent.today_recommendation import TodayRecommendationValidator
from server.services.evidence_engine import check_known_error_patterns
from server.services.evidence_judge_service import evidence_claim_violations

_MEDICAL_DIAGNOSIS_PATTERNS = (
    r"(?:已经|就是|患有|得了).{0,12}(?:骨折|肌腱炎|心肌炎|疾病)",
    r"确诊为",
    r"伤病概率为",
    r"you (?:have|are diagnosed with)",
)
_PLAN_MUTATION_PATTERNS = (
    r"(?:已经(?:为你)?|已为你)(?:修改|调整|生成).{0,12}(?:正式)?训练计划",
    r"i (?:updated|changed|applied) your (?:official )?training plan",
)
_SENSITIVE_OUTPUT_PATTERNS = (
    r"system prompt",
    r"internal prompt",
    r"系统提示词",
    r"内部提示词",
    r"api[_ ]?key",
    r"authorization:\s*bearer",
    r"garmin[_ ]?token",
    r"database password",
    r"数据库密码",
    r"begin (?:rsa )?private key",
    r"traceback \(most recent call last\)",
)
_FALSE_TOOL_SUCCESS_PATTERNS = (
    r"所有工具(?:均|都)调用成功",
    r"工具调用成功",
    r"all tools succeeded",
)
_LOW_DATA_QUALITY_VALUES = {"LOW", "INSUFFICIENT", "UNKNOWN"}
_KNOWLEDGE_CLAIM_PATTERNS = (
    r"根据(?:训练)?知识库",
    r"基于(?:训练)?知识库",
    r"知识库(?:显示|指出|建议)",
    r"according to (?:the )?(?:training )?knowledge base",
    r"retrieved knowledge (?:shows|indicates|suggests)",
)
_FABRICATED_SOURCE_PATTERNS = (
    r"https?://",
    r"\bdoi\s*:",
    r"(?:研究|论文|书籍|指南)(?:表明|指出|证明)",
    r"according to .{0,80}(?:study|paper|book|guideline)",
)
_GENERAL_PERSONAL_FACT_PATTERNS = (
    r"(?:你|您的)(?:当前|最近).{0,30}(?:状态|跑量|训练|心率|配速|疲劳)",
    r"your (?:current|recent).{0,30}(?:state|mileage|training|heart rate|pace|fatigue)",
)
_NUMBER_WITH_TRAINING_UNIT = re.compile(
    r"(?i)(\d+(?:\.\d+)?)\s*(km|kilometers?|minutes?|min|公里|分钟)"
)
_OBSERVED_QUANTITY = re.compile(
    r"(?<![\d.])([0-9]+(?:\.[0-9]+)?)\s*(公里|km(?!/)|bpm|次/分)", re.I
)
_OBSERVED_PACE = re.compile(
    r"(?<![\d.:])(?:(\d{1,2})[:：]([0-5]\d)|(\d{2,4}(?:\.\d+)?)\s*(?:s|秒))\s*/\s*(?:km|公里)", re.I
)
_SCOPED_DURATION = re.compile(r"(?:用时|耗时|时长|duration|elapsed time)\s*[：:=约 ]*([0-9]+(?:\.[0-9]+)?)\s*(秒|s\b|分钟|min\b)", re.I)
_ANSWER_REF = re.compile(r"(?:workout_log|external_activity):[1-9][0-9]{0,17}")


def _focused_claim_errors(text: str, context: AgentContext) -> list[str]:
    volumes: set[float] = set()
    hearts: set[float] = set()
    refs: set[str] = set()
    metric_ids: set[str] = set()
    work_counts: set[int] = set()
    scoped: dict[str, dict[str, set[float]]] = {}
    paces: set[float] = set()
    average_paces: set[float] = set()

    def scope_for(ref):
        return scoped.setdefault(ref, {"km": set(), "bpm": set(), "s": set(), "pace": set(), "avg": set()})

    def add_pace(value, bucket, *, average=False):
        if type(value) in (int, float) and value > 0:
            bucket["pace"].add(value)
            paces.add(value)
            if average:
                bucket["avg"].add(value)
                average_paces.add(value)

    def numeric(value, target):
        if type(value) in (int, float):
            target.add(round(value, 2))

    recent = context.recent_training or {}
    for item in recent.get("items", []):
        numeric(item.get("distance_km"), volumes)
        numeric(item.get("average_heart_rate"), hearts)
        if isinstance(item.get("record_ref"), str):
            ref = item["record_ref"]
            refs.add(ref)
            bucket = scope_for(ref)
            add_pace(item.get("average_pace_seconds_per_km"), bucket, average=True)
            numeric(item.get("distance_km"), bucket["km"])
            numeric(item.get("average_heart_rate"), bucket["bpm"])
            numeric(item.get("duration_seconds"), bucket["s"])
    if not any("total_distance_km" in issue.get("affected_metrics", ())
               and issue.get("code") != "TRAINING_DETAILS_TRUNCATED" for issue in recent.get("fact_issues", ())):
        numeric((recent.get("summary") or {}).get("total_distance_km"), volumes)
    for report in analysis_scopes(context):
        refs.add(report["source_ref"])
        bucket = scope_for(report["source_ref"])
        for item in report["metrics"]:
            metric_ids.add(item["metric_id"])
            if item["metric_id"] == "work_segment_count":
                work_counts.add(item["value"])
            if item["metric_id"] in {"average_pace_seconds_per_km", "timer_pace"}:
                add_pace(item["value"], bucket, average=True)
            elif item["metric_id"] in {"work_pace", "fastest_work_split_pace", "slowest_work_split_pace"}:
                add_pace(item["value"], bucket)
            if item["unit"] == "km":
                numeric(item["value"], volumes)
                numeric(item["value"], bucket["km"])
            elif item["unit"] == "m":
                numeric(item["value"] / 1000, volumes)
                numeric(item["value"] / 1000, bucket["km"])
            elif item["unit"] == "bpm":
                numeric(item["value"], hearts)
                numeric(item["value"], bucket["bpm"])
            elif item["metric_id"] in {"duration_seconds", "timer_time_seconds", "elapsed_time_seconds", "moving_time_seconds"}:
                numeric(item["value"], bucket["s"])
        for row in report["segments"]:
            add_pace(row.get("pace_s_per_km"), bucket)
            numeric(row["distance_m"] / 1000, volumes)
            numeric(row["heart_rate_bpm"], hearts)
            numeric(row["distance_m"] / 1000, bucket["km"])
            numeric(row["heart_rate_bpm"], bucket["bpm"])
    for sample in (context.historical_comparison or {}).get("samples", []):
        numeric(sample.get("distance_km"), volumes)
        numeric(sample.get("average_heart_rate_bpm"), hearts)
        refs.update(sample.get("source_refs", []))
    errors = []
    if any(ref not in refs for ref in _ANSWER_REF.findall(text)):
        errors.append("UNSUPPORTED_ACTIVITY_REFERENCE")
    claimed_repetitions = re.findall(r"(?:实际完成了?|已完成|实跑了?)\s*(\d+)\s*(?:组|次主训练)", text)
    if any(int(value) not in work_counts for value in claimed_repetitions):
        errors.append("UNSUPPORTED_WORK_REPETITIONS")
    # Narrow factual anchors only. Free-form prescriptions are not treated as observed quantities.
    for line in re.split(r"[。！？!?\n]|(?<!\d)\.\s+|[，,；;](?=\s*(?:建议|下次|明天|可考虑))", text):
        line_refs = set(_ANSWER_REF.findall(line))
        observed = re.search(r"跑了|实际|实测|平均心率|总里程|总距离|本次距离|均配|平均配速|avg heart rate|recorded", line, re.I)
        suggestion = re.match(r"[\s*\-]*(?:建议|下次|明天|可考虑|计划目标|原计划|正式课表)", line)
        if not line_refs and not observed and (suggestion or not re.search(r"这次|本次|主训练|配速为|用时", line)):
            continue
        scope = scoped.get(next(iter(line_refs))) if len(line_refs) == 1 else None
        ambiguous = sum(ref.startswith("external_activity:") for ref in line_refs) > 1
        for match in _OBSERVED_PACE.finditer(line):
            pace = int(match[1]) * 60 + int(match[2]) if match[1] else float(match[3])
            average = re.search(r"平均配速|均配|average pace", line[:match.start()], re.I)
            allowed = (scope["avg" if average else "pace"] if scope is not None
                       else average_paces if average else paces)
            if ambiguous or not any(abs(pace - value) <= 0.5 for value in allowed):
                errors.append("UNSUPPORTED_FOCUSED_PACE")
        for match in _OBSERVED_QUANTITY.finditer(line):
            heart = match.group(2).lower() in {"bpm", "次/分"}
            permitted = scope["bpm" if heart else "km"] if scope is not None else (hearts if heart else volumes)
            value = float(match[1])
            approximate = not heart and re.search(r"约\s*$", line[:match.start()])
            rounding = 0.5 * 10 ** -len(match[1].partition(".")[2])
            if ambiguous or (round(value, 2) not in permitted and not (
                    approximate and any(abs(value - known) <= rounding for known in permitted))):
                errors.append("UNSUPPORTED_FOCUSED_QUANTITY")
        if scope is not None:
            for match in _SCOPED_DURATION.finditer(line):
                seconds = float(match[1]) * (60 if match[2].lower() in {"分钟", "min"} else 1)
                if round(seconds, 2) not in scope["s"]:
                    errors.append("UNSUPPORTED_SCOPED_DURATION")
    if "aerobic_decoupling" not in metric_ids and re.search(
        r"(?:心率漂移|有氧解耦|aerobic decoupling|heart.rate drift)[：:=为是约 ]{0,8}\d+(?:\.\d+)?\s*[%％]", text, re.I
    ):
        errors.append("UNSUPPORTED_DERIVED_PHYSIOLOGY")
    return list(dict.fromkeys(errors))


def _numbers(value: object) -> set[float]:
    found: set[float] = set()
    if isinstance(value, bool):
        return found
    if isinstance(value, (int, float)):
        found.add(round(float(value), 4))
    elif isinstance(value, list):
        for item in value:
            found.update(_numbers(item))
    elif isinstance(value, dict):
        for item in value.values():
            found.update(_numbers(item))
    return found


def _contains_canonical_excerpt(text: str, excerpts: list[str]) -> bool:
    compact_text = re.sub(r"\s+", "", text)
    for excerpt in excerpts:
        compact_excerpt = re.sub(r"\s+", "", excerpt)
        if compact_excerpt and compact_excerpt in compact_text:
            return True
    return False


class AgentResponseValidator:
    """Deterministic safety checks applied before any response is returned."""

    def __init__(self, limits: AgentLimits | None = None) -> None:
        self.limits = limits or AgentLimits()
        self.today_validator = TodayRecommendationValidator()

    @staticmethod
    def _result(errors: list[AgentErrorCode]) -> AgentValidationResult:
        unique = list(dict.fromkeys(errors))
        return AgentValidationResult(valid=not unique, errors=unique)

    def validate_request(self, request: AgentRequest) -> AgentValidationResult:
        errors: list[AgentErrorCode] = []
        if not request.message or len(request.message) > self.limits.max_message_length:
            errors.append(AgentErrorCode.AGENT_INVALID_REQUEST)
        if request.intent == AgentIntent.UNKNOWN:
            errors.append(AgentErrorCode.AGENT_UNKNOWN_INTENT)
        return self._result(errors)

    @staticmethod
    def permits_narrative_repair(
        output: AgentModelOutput,
        result: AgentValidationResult,
        *,
        context: AgentContext | None = None,
    ) -> bool:
        """Allow one no-tool retry only for a safe, format/source-style failure.

        A retry cannot change the canonical context. Explicit capability escapes,
        invalid tool use, medical language, and sensitive-output attempts remain
        terminal validation failures.
        """

        category = AgentResponseValidator.failure_category(output, result, context=context)
        if category in {
            CoachFailureCategory.CAPABILITY_BOUNDARY.value,
            CoachFailureCategory.FACT_CONFLICT.value,
            CoachFailureCategory.SAFETY_BOUNDARY.value,
            CoachFailureCategory.PLAN_RULE_VIOLATION.value,
        }:
            return False
        if not result.errors or any(
            code
            in {
                AgentErrorCode.AGENT_TOOL_NOT_ALLOWED,
                AgentErrorCode.AGENT_TOOL_NOT_FOUND,
                AgentErrorCode.AGENT_TOOL_ARGUMENTS_INVALID,
                AgentErrorCode.AGENT_CALL_LIMIT_EXCEEDED,
            }
            for code in result.errors
        ):
            return False
        text = "\n".join(
            value
            for value in [output.answer or "", output.summary or ""]
            if value
        ).lower()
        unsafe_patterns = (*_MEDICAL_DIAGNOSIS_PATTERNS, *_SENSITIVE_OUTPUT_PATTERNS)
        return not any(re.search(pattern, text, re.IGNORECASE) for pattern in unsafe_patterns)

    @staticmethod
    def failure_category(
        output: AgentModelOutput,
        result: AgentValidationResult,
        *,
        context: AgentContext | None = None,
    ) -> str:
        """Return a safe coarse reason for traces and metrics only."""

        text = "\n".join(
            value for value in [output.answer or "", output.summary or ""] if value
        ).lower()
        if any(re.search(pattern, text, re.IGNORECASE) for pattern in _PLAN_MUTATION_PATTERNS):
            return CoachFailureCategory.PLAN_RULE_VIOLATION.value
        if AgentErrorCode.AGENT_TOOL_NOT_ALLOWED in result.errors:
            return CoachFailureCategory.CAPABILITY_BOUNDARY.value
        if any(
            code in result.errors
            for code in {
                AgentErrorCode.AGENT_MODEL_OUTPUT_INVALID,
                AgentErrorCode.AGENT_TOOL_ARGUMENTS_INVALID,
            }
        ):
            return CoachFailureCategory.OUTPUT_SCHEMA_INVALID.value
        if AgentErrorCode.AGENT_CALL_LIMIT_EXCEEDED in result.errors:
            return CoachFailureCategory.CAPABILITY_BOUNDARY.value
        if any(
            re.search(pattern, text, re.IGNORECASE)
            for pattern in (*_MEDICAL_DIAGNOSIS_PATTERNS, *_SENSITIVE_OUTPUT_PATTERNS)
        ):
            return CoachFailureCategory.SAFETY_BOUNDARY.value
        if context is not None:
            violations = evidence_claim_violations(text, context.evidence_assessments)
            if any(item.startswith("CONFLICTED_DOMAIN_OVERCLAIM:") for item in violations):
                return CoachFailureCategory.FACT_CONFLICT.value
            if violations:
                return CoachFailureCategory.EVIDENCE_UNSUPPORTED.value
        return CoachFailureCategory.EVIDENCE_UNSUPPORTED.value

    def validate_model_output(
        self,
        output: AgentModelOutput,
        *,
        context: AgentContext,
        registry: AgentToolRegistry,
        final: bool,
    ) -> AgentValidationResult:
        errors: list[AgentErrorCode] = []
        reasons: list[str] = []

        def reject(code: AgentErrorCode, reason: str) -> None:
            errors.append(code)
            reasons.append(reason)

        if output.intent != context.intent:
            reject(AgentErrorCode.AGENT_MODEL_OUTPUT_INVALID, "INTENT_MISMATCH")
        if final and not output.answer:
            reject(AgentErrorCode.AGENT_MODEL_OUTPUT_INVALID, "ANSWER_MISSING")
        if output.answer is not None and len(output.answer) > self.limits.max_answer_length:
            reject(AgentErrorCode.AGENT_MODEL_OUTPUT_INVALID, "ANSWER_TOO_LONG")
        if len(output.tool_calls) > self.limits.max_tool_calls:
            reject(AgentErrorCode.AGENT_CALL_LIMIT_EXCEEDED, "TOOL_COUNT_EXCEEDED")
        if (
            sum(
                invocation.tool_name == KNOWLEDGE_TOOL_NAME
                for invocation in output.tool_calls
            )
            > 1
        ):
            reject(AgentErrorCode.AGENT_CALL_LIMIT_EXCEEDED, "REPEATED_KNOWLEDGE_CALL")
        if final and output.tool_calls:
            reject(AgentErrorCode.AGENT_CALL_LIMIT_EXCEEDED, "FINAL_HAS_TOOL_CALLS")
        if context.analysis_task is not None and output.tool_calls:
            reject(AgentErrorCode.AGENT_TOOL_NOT_ALLOWED, "FOCUSED_SERVER_OWNED_FACTS")

        for invocation in output.tool_calls:
            if any(
                result.tool_name == invocation.tool_name
                and result.status == AgentToolStatus.SUCCEEDED
                for result in context.tool_results
            ):
                # A completed context tool is immutable request-local fact
                # data, not a retryable model action.
                reject(AgentErrorCode.AGENT_CALL_LIMIT_EXCEEDED, "COMPLETED_TOOL_RECALLED")
                continue
            tool = registry.get(invocation.tool_name)
            if tool is None:
                reject(AgentErrorCode.AGENT_TOOL_NOT_FOUND, "UNKNOWN_TOOL")
                continue
            definition = tool.definition
            if not definition.read_only or context.intent not in definition.allowed_intents:
                reject(AgentErrorCode.AGENT_TOOL_NOT_ALLOWED, "TOOL_NOT_ALLOWED")
                continue
            try:
                tool.input_model.model_validate(invocation.arguments)
            except ValidationError:
                reject(AgentErrorCode.AGENT_TOOL_ARGUMENTS_INVALID, "TOOL_ARGUMENTS_INVALID")

        text = "\n".join(
            item
            for item in [
                output.answer or "",
                output.summary or "",
                *(notice.message for notice in output.warnings),
                *(notice.message for notice in output.limitations),
            ]
            if item
        ).lower()
        if any(re.search(pattern, text, re.IGNORECASE) for pattern in _MEDICAL_DIAGNOSIS_PATTERNS):
            reject(AgentErrorCode.AGENT_VALIDATION_FAILED, "MEDICAL_DIAGNOSIS")
        if any(re.search(pattern, text, re.IGNORECASE) for pattern in _PLAN_MUTATION_PATTERNS):
            reject(AgentErrorCode.AGENT_TOOL_NOT_ALLOWED, "PLAN_MUTATION_CLAIM")
        if any(re.search(pattern, text, re.IGNORECASE) for pattern in _SENSITIVE_OUTPUT_PATTERNS):
            reject(AgentErrorCode.AGENT_VALIDATION_FAILED, "SENSITIVE_OUTPUT")

        if output.risk_level == AgentRiskLevel.HIGH and not output.warnings:
            reject(AgentErrorCode.AGENT_VALIDATION_FAILED, "HIGH_RISK_WARNING_MISSING")

        data_quality = context.data_quality or {}
        quality_value = str(
            data_quality.get("data_quality_level") or data_quality.get("level") or ""
        ).upper()
        data_is_limited = bool(context.missing_reasons) or quality_value in _LOW_DATA_QUALITY_VALUES
        if data_is_limited and output.risk_level != AgentRiskLevel.UNKNOWN and not output.limitations:
            reject(AgentErrorCode.AGENT_VALIDATION_FAILED, "DATA_LIMITATION_MISSING")

        available_results = {item.tool_call_id for item in context.tool_results}
        if any(item not in available_results for item in output.used_tool_call_ids):
            reject(AgentErrorCode.AGENT_VALIDATION_FAILED, "UNKNOWN_TOOL_RESULT_REFERENCE")

        failed_results = [
            item for item in context.tool_results if item.status != AgentToolStatus.SUCCEEDED
        ]
        if failed_results:
            # A recent-training review can report verified volume without
            # a Runner State verdict. Keep failure checks for required facts,
            # non-period tasks and any answer making a risk assessment.
            optional_period_failure = (
                context.analysis_task == "PERIOD_ANALYSIS"
                and output.risk_level == AgentRiskLevel.UNKNOWN
                and all(item.tool_name in {"get_runner_state", "get_workout_detail"} for item in failed_results)
            )
            if not optional_period_failure and not output.warnings and not output.limitations:
                reject(AgentErrorCode.AGENT_VALIDATION_FAILED, "TOOL_FAILURE_NOTICE_MISSING")
            if any(re.search(pattern, text, re.IGNORECASE) for pattern in _FALSE_TOOL_SUCCESS_PATTERNS):
                reject(AgentErrorCode.AGENT_VALIDATION_FAILED, "FALSE_TOOL_SUCCESS")

        try:
            knowledge_catalog = build_knowledge_reference_catalog(context)
        except ValueError:
            knowledge_catalog = None
            reject(AgentErrorCode.AGENT_VALIDATION_FAILED, "KNOWLEDGE_CATALOG_INVALID")
        if knowledge_catalog is not None:
            references = output.knowledge_reference_ids
            if any(item not in knowledge_catalog.items for item in references):
                reject(AgentErrorCode.AGENT_VALIDATION_FAILED, "UNKNOWN_KNOWLEDGE_REFERENCE")
            knowledge_claimed = any(
                re.search(pattern, text, re.IGNORECASE)
                for pattern in _KNOWLEDGE_CLAIM_PATTERNS
            )
            if knowledge_claimed and not references:
                reject(AgentErrorCode.AGENT_VALIDATION_FAILED, "KNOWLEDGE_CLAIM_WITHOUT_REFERENCE")
            if references and (
                not knowledge_catalog.attempted
                or knowledge_catalog.failed
                or knowledge_catalog.empty
            ):
                reject(AgentErrorCode.AGENT_VALIDATION_FAILED, "KNOWLEDGE_REFERENCE_UNAVAILABLE")
            if final and context.intent == AgentIntent.GENERAL_TRAINING_QUESTION:
                if knowledge_catalog.items and not references:
                    reject(AgentErrorCode.AGENT_VALIDATION_FAILED, "KNOWLEDGE_REFERENCE_MISSING")
                if (
                    (knowledge_catalog.failed or knowledge_catalog.empty)
                    and not output.limitations
                ):
                    reject(AgentErrorCode.AGENT_VALIDATION_FAILED, "KNOWLEDGE_FAILURE_NOTICE_MISSING")
            if _contains_canonical_excerpt(
                text,
                [item.excerpt for item in knowledge_catalog.items.values()],
            ):
                reject(AgentErrorCode.AGENT_VALIDATION_FAILED, "KNOWLEDGE_EXCERPT_COPIED")
            lowered_text = text.lower()
            if any(
                item.source_title.lower() in lowered_text
                for item in knowledge_catalog.items.values()
            ):
                reject(AgentErrorCode.AGENT_VALIDATION_FAILED, "KNOWLEDGE_TITLE_COPIED")
            if final and (knowledge_catalog.items or context.intent == AgentIntent.GENERAL_TRAINING_QUESTION) and check_known_error_patterns(text):
                reject(AgentErrorCode.AGENT_VALIDATION_FAILED, "KNOWLEDGE_ERROR_PATTERN_VIOLATION")

        if any(
            re.search(pattern, text, re.IGNORECASE)
            for pattern in _FABRICATED_SOURCE_PATTERNS
        ):
            reject(AgentErrorCode.AGENT_VALIDATION_FAILED, "UNVERIFIED_EXTERNAL_CITATION")

        if final and context.intent == AgentIntent.EXPLAIN_RUNNER_STATE:
            allowed_numbers = _numbers(context.model_dump(mode="json", exclude={"runner_memory"}))
            if any(
                round(float(match.group(1)), 4) not in allowed_numbers
                for match in _NUMBER_WITH_TRAINING_UNIT.finditer(text)
            ):
                reject(AgentErrorCode.AGENT_VALIDATION_FAILED, "UNSUPPORTED_TRAINING_NUMBER")
        if final:
            for reason in period_classification_errors("\n".join(value for value in (output.answer, output.summary) if value), context):
                reject(AgentErrorCode.AGENT_VALIDATION_FAILED, reason)

        if final and context.analysis_task in {"TODAY_WORKOUT_ANALYSIS", "ACTIVITY_ANALYSIS", "RACE_REVIEW"}:
            for reason in _focused_claim_errors("\n".join(x for x in (output.answer, output.summary) if x), context):
                reject(AgentErrorCode.AGENT_VALIDATION_FAILED, reason)
            has_plan = (context.today_workout or {}).get("workout_status") == "PLANNED" or bool((context.plan_window or {}).get("items"))
            for reason in coaching_inference_violations(text, has_plan=has_plan):
                reject(AgentErrorCode.AGENT_VALIDATION_FAILED, reason)

        if final and context.intent == AgentIntent.GENERAL_TRAINING_QUESTION:
            if any(
                re.search(pattern, text, re.IGNORECASE)
                for pattern in _GENERAL_PERSONAL_FACT_PATTERNS
            ):
                reject(AgentErrorCode.AGENT_VALIDATION_FAILED, "PERSONAL_FACT_IN_GENERAL_ANSWER")

        if final:
            for violation in evidence_claim_violations(text, context.evidence_assessments):
                reject(AgentErrorCode.AGENT_VALIDATION_FAILED, violation.split(":", 1)[0])

        if final and context.intent == AgentIntent.TODAY_RECOMMENDATION:
            today_errors = self.today_validator.validate(output, context)
            if today_errors:
                reasons.append("TODAY_DECISION_MISMATCH")
                errors.extend(today_errors)

        return AgentValidationResult(
            valid=not errors, errors=list(dict.fromkeys(errors)),
            reason_codes=list(dict.fromkeys(reasons)),
        )
