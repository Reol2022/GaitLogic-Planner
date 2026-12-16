"""Run a bounded, synthetic-only Gilo quality arm in an isolated process."""

import argparse
from datetime import datetime, timedelta
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "evaluation/coach_agent/gilo_quality_v212.json"
ARM_BASELINES = {"B": "96f32d4", "C": "a498b74", "D": "dae45f4"}
USER = 70091
RECORD = "workout_log:701"
ACTIVITY = "external_activity:700"
GENERIC_PROMPT = (
    "你是一名专业耐力跑步教练。用中文直接回答跑者的问题。依据所给训练事实，"
    "必要时计算配速或比较可比分段，区分活动与整堂训练、计划与实际、设备记录与赛事官方成绩。"
    "说明影响结论的不确定性，提出适用且可执行的建议；不编造数值、训练记录、引用或医学判断。"
)


def fixtures(row, now):
    from server.schemas.training_read import RecentTrainingSessionRead

    key, _, question, kind, km, seconds, hr, rpe, splits, validated, _ = row[:11]
    mode = row[11] if len(row) > 11 else "default"
    day = now.date()
    summary = dict(
        record_ref=RECORD, date=day, training_type=kind, actual_training_type=kind,
        actual_type_source="USER", actual_type_confirmation="USER_CONFIRMED",
        planned_or_unplanned="unplanned", completion_status="completed_normal",
        source="MANUAL", origin_source="GARMIN", distance_km=km,
        duration_seconds=seconds, average_heart_rate=hr, rpe=rpe,
        average_pace_seconds_per_km=round(seconds / km) if km and seconds is not None else None,
    )
    def activity(ref, distance, duration, bpm):
        return dict(
            activity_ref=ref, date=day, source="GARMIN", start_time_local=f"{day}T08:00:00",
            timezone="Asia/Shanghai", distance_km=distance, duration_seconds=duration,
            average_pace_seconds_per_km=round(duration / distance) if distance and duration is not None else None,
            average_heart_rate_bpm=bpm,
        )

    visible = km is not None and mode != "ambiguous"
    recent = [RecentTrainingSessionRead(**summary)] if visible else []
    historical = []
    if mode in {"history", "mismatch"}:
        previous_type = kind if mode == "history" else "easy"
        historical.append(RecentTrainingSessionRead(**{
            **summary, "record_ref": "workout_log:601", "date": day - timedelta(days=7),
            "training_type": previous_type, "actual_training_type": previous_type,
            "duration_seconds": seconds + 24, "average_pace_seconds_per_km": round((seconds + 24) / km),
        }))
    available_detail = None
    if visible:
        selected = activity(ACTIVITY, km, seconds, hr)
        activities = [selected]
        if mode == "multi":
            activities = [activity(f"external_activity:{710 + i}", d, t, None)
                          for i, (d, t) in enumerate(((2, 700), (8, 2670), (2, 680)))]
        laps = [
            dict(index=i, activity_ref=ACTIVITY, role=role if role != "work" else "work_interval",
                 distance_m=d, duration_seconds=t, average_pace_seconds_per_km=round(t * 1000 / d),
                 quality="valid")
            for i, (d, t, role) in enumerate(splits, 1)
        ]
        available_detail = dict(
            record=summary, selected_activity=None if mode == "multi" else {
                **selected, "timer_time_seconds": seconds, "data_quality": "valid", "rpe": rpe,
                "actual_training_type": kind,
            },
            activities=activities, linked_activity_count=len(activities),
            detail_scope="WORKOUT_LOG_SUMMARY" if mode == "multi" else "SELECTED_ACTIVITY",
            selection_required=mode == "multi", segments_available=bool(laps), segments_complete=True,
            segments=laps, normalized_segments=laps if validated else [], normalized_structure_complete=validated,
            segment_distance_consistent=validated if laps else None,
            segment_validation={"structure_complete": validated},
            activity_classification={
                "claim_type": "DETERMINISTIC_DERIVATION", "evidence_source": "STORED_GARMIN_LAPS",
                "requires_confirmation": not validated,
                "components": [{"type": "work_interval", "lap_index": i, "distance_m": d, "duration_seconds": t}
                               for i, (d, t, role) in enumerate(splits, 1) if role == "work"] if validated else [],
            },
        )
    conversation = [{"role": "user", "content": f"请复盘活动 {ACTIVITY} 的间歇训练。"}] if mode == "follow" or key == "d02" else []
    facts = dict(
        question=question, as_of=day, today=[x.model_dump() for x in recent],
        historical=[x.model_dump() for x in historical], activity=available_detail,
        formal_plan=None, recovery=None, conversation=conversation,
    )
    return key, facts, recent + historical


def timed_budget(settings, live, total_cap):
    from server.agent.providers.openai_compatible import OpenAICompatibleAgentGateway

    class MeteredGateway(OpenAICompatibleAgentGateway):
        calls = 0
        case_calls = None

        def dispatch(self, invoke):
            if not live:
                raise RuntimeError("Offline synthetic rehearsal")
            if self.calls >= total_cap or len(self.case_calls) >= 3:
                raise RuntimeError("Frozen provider call budget exhausted")
            self.calls += 1
            start = perf_counter()
            entry = {"status": "REQUEST_ERROR"}
            self.case_calls.append(entry)
            try:
                answer = invoke()
                model = getattr(answer, "model", None)
                usage = getattr(answer, "usage", None)
                entry.update(status="RECEIVED", response_model=model,
                             prompt_tokens=getattr(usage, "prompt_tokens", None),
                             completion_tokens=getattr(usage, "completion_tokens", None),
                             total_tokens=getattr(usage, "total_tokens", None))
                return answer
            except Exception as error:
                entry["error_type"] = type(error).__name__
                entry["http_status"] = getattr(error, "status_code", None)
                raise
            finally:
                entry["ms"] = round((perf_counter() - start) * 1000, 2)

        def _request(self, **kwargs):
            return self.dispatch(lambda: super(MeteredGateway, self)._request(**kwargs))

    return MeteredGateway(settings)


def run_coach(gateway, facts, recent, now, memory=None):
    from server.agent.coach_task_classifier import CoachTaskClassifier
    from server.agent.enums import AgentRunStatus
    from server.agent.evaluation.runner import materialize_evaluation_fallback_response
    from server.agent.orchestrator import GaitLogicCoachAgent
    from server.agent.schemas import AgentConversationMessage, AgentLimits, AgentRequest
    from server.agent.tools.factory import build_coach_agent_tool_registry
    from server.agent.training_context_builder import AgentTrainingContextBuilder
    from server.agent.validator import AgentResponseValidator
    from server.mcp.errors import McpErrorCode, McpSafeError
    from server.mcp.facts_v2 import McpTrainingDetail
    from server.schemas.training_read import RecentTrainingRead
    from tests.agent_tool_fakes import FakeDependencies

    def check_owner(owner):
        if owner != USER:
            raise AssertionError("Unexpected owner in isolated rehearsal")

    def detail(_db, owner, record_ref, activity_ref):
        check_owner(owner)
        value = facts["activity"]
        refs = {item["activity_ref"] for item in value["activities"]} if value else set()
        if not value or record_ref not in (refs | {RECORD}) or (activity_ref and activity_ref not in refs):
            raise McpSafeError(McpErrorCode.RESOURCE_NOT_FOUND)
        chosen = activity_ref or (record_ref if record_ref in refs else None)
        if chosen and value["selection_required"]:
            value = {**value, "selected_activity": {
                **next(item for item in value["activities"] if item["activity_ref"] == chosen), "data_quality": "valid",
            }, "selection_required": False, "detail_scope": "SELECTED_ACTIVITY"}
        if record_ref.startswith("external_activity:"):
            value = {**value, "record": None, "activities": [x for x in value["activities"] if x["activity_ref"] == record_ref],
                     "linked_activity_count": 1}
        return McpTrainingDetail.model_validate(value)

    class Dependencies(FakeDependencies):
        db = None

        def evaluate_today(self, owner, target_date):
            check_owner(owner)
            return SimpleNamespace(
                data_limited=True, evaluation=SimpleNamespace(matched_rules=[]),
                summary=SimpleNamespace(blocking=0, high=0, caution=0),
            )

        def recent_training(self, owner, days, limit, *, as_of_date=None, start_date=None, end_date=None):
            check_owner(owner)
            end = end_date or as_of_date or now.date()
            start = start_date or end - timedelta(days=days - 1)
            items = [item for item in recent if start <= item.date <= end]
            return RecentTrainingRead(
                as_of_date=end, start_date=start, end_date=end, window_days=(end - start).days + 1,
                items=items[:limit], total_sessions=len(items), rest_days=0, completed_key_sessions=0,
                total_distance_km=sum(x.distance_km for x in items) if items else None,
            )

    deps = Dependencies()
    deps.today = (now.date(), None, [])
    empty = deps.snapshot.identity.model_copy(update={"calculation_window_end": now.date(), "generated_at": now})
    deps.snapshot = deps.snapshot.model_copy(update={"identity": empty})
    deps.quality = deps.quality.model_copy(update={"as_of_date": now.date()})
    limits = AgentLimits(max_model_calls=3)
    registry = build_coach_agent_tool_registry(deps, limits=limits)
    timing = {"validation_ms": 0.0, "validation_reasons": [], "memory_reads": 0, "memory_ms": 0.0}

    def memory_reader(owner, day, kinds):
        check_owner(owner)
        start = perf_counter()
        timing["memory_reads"] += 1
        result = [item for item in memory if item["kind"] in kinds]
        timing["memory_ms"] += (perf_counter() - start) * 1000
        return result

    class TimedContext(AgentTrainingContextBuilder):
        def build(self, *args, **kwargs):
            start = perf_counter()
            try:
                return super().build(*args, **kwargs)
            finally:
                timing["context_ms"] = round((perf_counter() - start) * 1000, 2)

    class TimedValidator(AgentResponseValidator):
        def validate_model_output(self, *args, **kwargs):
            start = perf_counter()
            try:
                result = super().validate_model_output(*args, **kwargs)
                if not result.valid:
                    timing["validation_reasons"].extend(getattr(result, "reason_codes", ()))
                return result
            finally:
                timing["validation_ms"] += (perf_counter() - start) * 1000

    agent = GaitLogicCoachAgent(
        gateway=gateway, registry=registry, limits=limits,
        validator=TimedValidator(limits=limits),
        context_builder=TimedContext(
            registry=registry, limits=limits, clock=lambda: now,
            **({"runner_memory_reader": memory_reader} if memory is not None else {}),
        ),
    )
    query = facts["question"]
    conversation = [AgentConversationMessage.model_validate(item) for item in facts["conversation"]]
    request = AgentRequest(user_id=USER, message=query, intent=CoachTaskClassifier.classify(query, conversation),
                           conversation_context=conversation)
    with patch("server.agent.tools.workout_detail.read_training_detail", side_effect=detail):
        response = agent.run(request)
    fallback = response.status != AgentRunStatus.SUCCEEDED and agent.last_context is not None
    if fallback:
        response = materialize_evaluation_fallback_response(
            request=request, response=response, context=agent.last_context, agent=agent,
        )
    return dict(answer=response.answer, outcome=response.status.value, fallback=fallback,
                tools=[x.tool_name for x in response.tool_calls],
                limitations=[x.code for x in response.limitations], **timing)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", required=True, choices=("A", "B", "C", "D"))
    parser.add_argument("--split", default="dev", choices=("dev", "holdout"))
    parser.add_argument("--code-root", type=Path, default=ROOT)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--allow-holdout", action="store_true")
    parser.add_argument("--expected-suite-sha256")
    options = parser.parse_args()
    if options.live and options.split == "holdout" and not options.allow_holdout:
        parser.error("Live holdout requires explicit freeze confirmation")
    if options.arm in {"B", "C"} and options.code_root.resolve() == ROOT:
        parser.error("B/C must use an isolated baseline checkout/export")
    if options.arm == "D" and options.code_root.resolve() != ROOT:
        parser.error("D must use the current worktree")
    if options.arm in ARM_BASELINES and (options.code_root / ".git").exists():
        commit = subprocess.check_output(
            ["git", "-C", str(options.code_root), "rev-parse", "--short=7", "HEAD"], text=True,
        ).strip()
        if commit != ARM_BASELINES[options.arm]:
            parser.error("Checkout does not match the declared baseline")
    if options.out.exists():
        parser.error("Refusing to overwrite a run artifact")
    sys.path.insert(0, str(options.code_root.resolve()))
    from planner_core.config import Settings

    raw = CASES.read_bytes()
    suite_hash = sha256(raw).hexdigest()
    if options.live and suite_hash != options.expected_suite_sha256:
        parser.error("Live run requires the frozen suite hash")
    protocol = json.loads(raw)
    now = datetime.fromisoformat(protocol["clock"])
    from server.mcp.facts_v2 import McpTrainingDetail

    # Reject a malformed fixture before spending any provider budget.
    for row in protocol["cases"]:
        if row[1] == options.split:
            _, supplied, _ = fixtures(row, now)
            if supplied["activity"] is not None:
                McpTrainingDetail.model_validate(supplied["activity"])
    key = os.getenv("GILO_EVAL_API_KEY", "").strip()
    model = os.getenv("GILO_EVAL_MODEL", "").strip()
    if options.live and (not key or not model.startswith("deepseek-")):
        parser.error("Set GILO_EVAL_API_KEY and GILO_EVAL_MODEL for the approved DeepSeek provider")
    model = model or "deepseek-offline"
    tokens = protocol["max_output_tokens"]
    settings = Settings(
        _env_file=None, COACH_AGENT_ENABLED=True, COACH_AGENT_API_KEY=key or "synthetic-offline",
        COACH_AGENT_BASE_URL="https://api.deepseek.com/v1", COACH_AGENT_MODEL=model,
        COACH_AGENT_THINKING_MODE="disabled", GILO_THINKING_MODE="disabled", COACH_AGENT_RESPONSE_FORMAT_MODE="json_object",
        COACH_AGENT_MAX_RETRIES=0, COACH_AGENT_MAX_OUTPUT_TOKENS=tokens,
        COACH_CHAT_FAST_MODEL=model, COACH_CHAT_FAST_MAX_OUTPUT_TOKENS=tokens,
        COACH_FACT_QUERY_MODEL=model, COACH_FACT_QUERY_MAX_OUTPUT_TOKENS=tokens,
        COACH_ANALYSIS_MODEL=model, COACH_ANALYSIS_MAX_OUTPUT_TOKENS=tokens,
        COACH_AGENT_READ_TIMEOUT_SECONDS=25, COACH_AGENT_TOTAL_TIMEOUT_SECONDS=30,
    )
    cap = protocol[options.split + "_arm_caps"][options.arm]
    gateway = timed_budget(settings, options.live, cap)
    logging.disable(logging.WARNING)
    with options.out.open("x", encoding="utf-8") as output:
        for row in protocol["cases"]:
            if row[1] != options.split:
                continue
            case_id, facts, recent = fixtures(row, now)
            profile = row[12] if len(row) > 12 else {}
            memory = profile.get("memory", [])
            facts["conversation"] = [*facts["conversation"], *profile.get("history", [])]
            gateway.case_calls = []
            start = perf_counter()
            if options.arm == "A":
                result = {"answer": None, "outcome": "OFFLINE", "fallback": False, "tools": []}
                if options.live:
                    try:
                        reply = gateway.dispatch(lambda: gateway.client.chat.completions.create(
                            model=model, temperature=protocol["temperature"], max_tokens=tokens,
                            extra_body={"thinking": {"type": "disabled"}},
                            messages=[{"role": "system", "content": GENERIC_PROMPT},
                                      {"role": "user", "content": json.dumps({**facts, "confirmed_preferences_or_candidates": memory}, ensure_ascii=False, default=str)}],
                        ))
                        result.update(answer=reply.choices[0].message.content, outcome=reply.choices[0].finish_reason)
                    except Exception as error:
                        result["outcome"] = type(error).__name__
            else:
                result = run_coach(gateway, facts, recent, now, memory if options.arm == "D" else None)
            frozen_facts = json.dumps(facts, ensure_ascii=False, default=str, sort_keys=True).encode("utf-8")
            output.write(json.dumps({
                **result, "arm": options.arm, "case": case_id, "model": model, "live": options.live,
                "case_set_sha256": suite_hash, "provider_calls": gateway.case_calls,
                "baseline": ARM_BASELINES.get(options.arm), "rag_calls": 0,
                "brief": {**facts, "confirmed_preferences_or_candidates": memory},
                "fixture_sha256": sha256(frozen_facts).hexdigest(),
                "elapsed_ms": round((perf_counter() - start) * 1000, 2),
            }, ensure_ascii=False, default=str) + "\n")
            output.flush()
    gateway.close()


if __name__ == "__main__":
    main()
