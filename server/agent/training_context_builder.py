from __future__ import annotations

import json
import re
from copy import deepcopy
from datetime import date, timedelta
from time import perf_counter
from typing import Any, Callable

from server.domain.runner_memory import extract_candidate

from server.agent.context import AgentContextBuilder
from server.agent.context_budget import CONTEXT_FIELD_BY_TOOL, duplicate_receipt_fields, logical_context_chars
from server.agent.execution_path import glossary_answer
from server.agent.preload_scheduler import independent_read, execute_independent_batch
from server.agent.coach_analysis_task import FOCUSED_ANALYSIS_KINDS, resolve_analysis_task
from server.agent.professional_training_analysis import analyze_workout, compare_recorded_sessions
from server.agent.turn_io import check_turn_cancelled
from server.agent.enums import (
    AgentToolStatus,
    AgentTraceEventType,
    AgentTraceStatus,
)
from server.agent.knowledge_references import KNOWLEDGE_TOOL_NAME
from server.agent.today_recommendation import reported_plan_conflict, today_review
from server.domain.decision_context import task_from_decision
from server.domain.training_science_policy import science_topic
from server.services.runner_memory_extraction import eligible as memory_statement
from server.agent.required_facts_policy import resolve_required_facts_policy
from server.agent.registry import AgentToolRegistry
from server.agent.schemas import AgentContext, AgentContextSeed, AgentLimits, AgentNotice, AgentRequest, MAX_CONTEXT_JSON_CHARS
from server.agent.trace import AgentTrace

def merge_agent_tool_results(context: AgentContext, new_results: list, *, limits: AgentLimits | None = None) -> AgentContext:
    """Merge validated Tool Results into canonical request-local context."""

    values = context.model_dump(mode="python")
    missing = dict(context.missing_reasons)
    for result in new_results:
        if result.status != AgentToolStatus.SUCCEEDED or not isinstance(result.data, dict):
            missing[result.tool_name] = (
                result.safe_error_code.value
                if result.safe_error_code is not None
                else "AGENT_TOOL_EXECUTION_FAILED"
            )
            continue
        if result.data.get("data_status") in {"NOT_FOUND", "UNKNOWN"}:
            missing[result.tool_name] = str(result.data.get("data_status"))
        else:
            missing.pop(result.tool_name, None)
        if result.tool_name == "get_training_rules":
            values["applicable_rules"] = list(result.data.get("rules", []))
        else:
            field = CONTEXT_FIELD_BY_TOOL.get(result.tool_name)
            if field:
                values[field] = result.data
    values["tool_results"] = [item.model_dump(mode="python") for item in [*context.tool_results, *new_results]]
    values["missing_reasons"] = missing
    return validate_bounded_context(values, limits)


def validate_bounded_context(values: dict, limits: AgentLimits | None = None, *, compact: bool = False) -> AgentContext:
    """Enforce the real cap before Pydantic can reject an intermediate merge."""
    limits = limits or AgentLimits()
    budget = min(limits.max_context_chars, MAX_CONTEXT_JSON_CHARS)
    if compact or logical_context_chars(values) > budget:
        values = bound_context_values(values, limits, budget)
    return AgentContext.model_validate(values)


def bound_context_values(values, limits, budget):
    values = deepcopy(values)
    aliases = duplicate_receipt_fields(values)
    was_oversized = logical_context_chars(values) > budget
    trimmed = False

    def sync_receipts():
        for index, field in aliases.items():
            values["tool_results"][index]["data"] = values[field]

    def size():
        sync_receipts()
        return logical_context_chars(values)

    def trim_list(data, key, count):
        nonlocal trimmed
        if isinstance(data, dict) and isinstance(data.get(key), list) and len(data[key]) > count:
            data[key] = data[key][:count]
            trimmed = True
            return True
        return False

    if trim_list(values, "applicable_rules", limits.max_rule_items):
        for receipt in values["tool_results"]:
            if receipt["tool_name"] == "get_training_rules":
                trim_list(receipt.get("data"), "rules", limits.max_rule_items)
    trim_list(values.get("runner_state_history"), "items", limits.max_history_items)
    recent = values.get("recent_training")
    if trim_list(recent, "items", limits.max_recent_training_items):
        recent["details_complete"] = False
    trim_list(values.get("runner_state"), "evidence", limits.max_evidence_items)
    trimmed = was_oversized
    if not trimmed and size() <= budget:
        return values

    if size() > budget:
        trim_list(values.get("runner_state_history"), "items", 0)
    if size() > budget and isinstance(recent, dict):
        if trim_list(recent, "items", 3 if values.get("analysis_task") else 0):
            recent["details_complete"] = False
    if size() > budget:
        trim_list(values, "applicable_rules", 0)
        for receipt in values["tool_results"]:
            if receipt["tool_name"] == "get_training_rules":
                trim_list(receipt.get("data"), "rules", 0)
    if size() > budget:
        # Preserve record identity, summary, risk and quality flags even for two
        # distinct detail reads. Drop only the bulky optional detail arrays.
        details = [values.get("workout_detail")]
        details.extend(receipt.get("data") for receipt in values["tool_results"]
                       if receipt["tool_name"] == "get_workout_detail" and receipt.get("data"))
        for detail in details:
            for key in ("segments", "normalized_segments", "activities"):
                trim_list(detail, key, 0)
        for analysis in values["training_analysis"]:
            trim_list(analysis, "segments", 0)
    if size() > budget:
        # Only remove a redundant receipt if another identical receipt remains.
        seen = set()
        for index in reversed(range(len(values["tool_results"]))):
            receipt = values["tool_results"][index]
            if receipt["status"] != "SUCCEEDED" or receipt.get("data") is None:
                continue
            fingerprint = (receipt["tool_name"], json.dumps(receipt["data"], sort_keys=True, ensure_ascii=False, default=str))
            if fingerprint in seen and index not in aliases:
                receipt["data"] = None
                trimmed = True
            seen.add(fingerprint)
    if trimmed and not any(item["code"] == "CONTEXT_TRIMMED" for item in values["limitations"]):
        if len(values["limitations"]) < 20:
            values["limitations"].append(AgentNotice(code="CONTEXT_TRIMMED",
                message="Low-priority context details were deterministically trimmed to the configured size limit.").model_dump())
    if size() > budget:
        raise ValueError("agent context exceeds configured size after deterministic trimming")
    return values


class AgentTrainingContextBuilder(AgentContextBuilder):
    """Build intent-aware context exclusively through the registered tool boundary."""

    def __init__(
        self,
        *,
        registry: AgentToolRegistry,
        progress_callback: Callable[[str, list[Any]], None] | None = None,
        pace_reference_reader: Callable[[int], dict | None] | None = None,
        ability_reader: Callable[[int, date], dict] | None = None,
        runner_memory_reader: Callable[[int, date, tuple[str, ...]], list[dict]] | None = None,
        parallel_preload_reader: Callable | None = None,
        parallel_workers: int = 1,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self.registry = registry
        self.progress_callback = progress_callback
        self.pace_reference_reader = pace_reference_reader
        self.ability_reader = ability_reader
        self.runner_memory_reader = runner_memory_reader
        self.parallel_preload_reader = parallel_preload_reader
        self.parallel_workers = parallel_workers

    def build(
        self,
        request: AgentRequest,
        seed: AgentContextSeed | None = None,
        *,
        trace: AgentTrace | None = None,
    ) -> AgentContext:
        context = super().build(request, seed)
        if glossary_answer(request.intent, request.message) is not None:
            return context.model_copy(update={"analysis_task": "TERM_EXPLANATION"})
        task = task_from_decision(context.decision_context,context.current_time) if context.decision_context and context.decision_context.revision>1 else None
        task = task or resolve_analysis_task(request.message, context.current_time, context.conversation_context)
        policy = resolve_required_facts_policy(
            intent=request.intent,
            message=request.message,
            current_time=context.current_time,
            task=task,
        )
        focused = task is not None and (
            (request.intent.value == "PERSONAL_TRAINING_FACT_QUERY" and task.kind in {"FACT_QUERY", "PLAN_FACT", "CLARIFY_PERIOD", "CLARIFY_PLAN"})
            or (request.intent.value in {"PERSONAL_TRAINING_ANALYSIS", "PLAN_ADJUSTMENT_ANALYSIS"}
                and task.kind in FOCUSED_ANALYSIS_KINDS)
        )
        if focused:
            context = context.model_copy(update={
                "analysis_task": task.kind,
                "analysis_profile": {"required": list(policy.required_fact_set), "optional": list(policy.optional_fact_set),
                    "next_advice": task.next_advice, "compare_history": task.compare_history, "distance_only": task.distance_only,
                    "linked_inventory": task.linked_inventory,
                    "comparison_requested": task.comparison_window is not None,
                    "start_date": task.window.start_date.isoformat() if not task.refs else None,
                    "end_date": task.window.end_date.isoformat() if not task.refs else None},
            })
        preloads = list(policy.tool_preloads)
        available_tools = {
            definition.name for definition in self.registry.list_tools(request.intent)
        }
        if request.intent.value == "TODAY_RECOMMENDATION":
            review = today_review(context, request.message)
            if review:
                context = context.model_copy(update={"today_review": review})
                # Use the remaining read budget on concrete plans before general knowledge.
                if review.get("reported_upcoming_session") and "get_training_plan_window" in available_tools:
                    today = context.current_time.date()
                    preloads.append(("get_training_plan_window", {
                        "start_date": today.isoformat(), "end_date": (today + timedelta(days=6)).isoformat(),
                    }))
                if ("user_reported_race_date" in review or "race_date_unconfirmed" in review) and "get_current_training_cycle" in available_tools:
                    preloads.insert(len(policy.tool_preloads), ("get_current_training_cycle", {}))
        if request.historical_recall and "get_current_training_cycle" in available_tools:
            if not any(name == "get_current_training_cycle" for name, _ in preloads):
                preloads.insert(0, ("get_current_training_cycle", {}))
        if (
            policy.requires_knowledge_retrieval
            and KNOWLEDGE_TOOL_NAME in available_tools
        ):
            preloads.append((KNOWLEDGE_TOOL_NAME, {"query": request.message}))
        preload_limit = min(self.limits.max_tool_calls, len(preloads))
        if preload_limit or (focused and task.refs and "get_workout_detail" in available_tools):
            self._report_progress("FACTS_LOADING", [])
        context = self._load_preloads(preloads[:preload_limit], context, trace)
        if request.intent.value == "TODAY_RECOMMENDATION":
            cycle = context.current_cycle or {}
            race_date = cycle.get("target_race_date") if cycle.get("is_active") else None
            review = dict(context.today_review or {})
            if race_date and review.get("race_date_unconfirmed"):
                weekend = review.get("reported_race_weekend")
                if weekend and race_date in weekend:
                    review.pop("race_date_unconfirmed")
                    review["confirmed_cycle_race_date"] = race_date
                    context = context.model_copy(update={"today_review": review})
            conflict = reported_plan_conflict(context)
            if conflict:
                context = context.model_copy(update={
                    "today_review": {**(context.today_review or {}), "reported_plan_conflict": conflict},
                })
        if focused and task.kind == "PERIOD_ANALYSIS":
            if (task.comparison_window and len(context.tool_results) < self.limits.max_tool_calls
                    and self.limits.max_same_tool_calls >= 2):
                window = task.comparison_window
                result = self._invoke("get_recent_training", {
                    "start_date": window.start_date.isoformat(), "end_date": window.end_date.isoformat(),
                    "range_kind": window.kind, "range_label": window.label, "limit": 1,
                }, context, trace)
                prior = result.data if result.status == AgentToolStatus.SUCCEEDED and isinstance(result.data, dict) else {}
                expected = (window.start_date.isoformat(), window.end_date.isoformat())
                if (prior.get("range_start"), prior.get("range_end")) != expected:
                    prior = {}
                context = context.model_copy(update={"tool_results": [
                    *context.tool_results, result.model_copy(update={"data": None}),
                ], "analysis_profile": {
                    **(context.analysis_profile or {}), "comparison_requested": True,
                    "comparison_period": {k: prior[k] for k in (
                        "range_start", "range_end", "summary", "data_status", "fact_issues", "freshness",
                    ) if k in prior},
                }})
            elif not task.comparison_window and "get_workout_detail" in available_tools:
                # Bound detail latency and never use an ID provided by model output.
                analyses = []
                detail_limit = min(2, self.limits.max_same_tool_calls)
                for row in ((context.recent_training or {}).get("review_candidates") or [])[:detail_limit]:
                    if len(context.tool_results) >= self.limits.max_tool_calls:
                        break
                    ref = row.get("record_ref")
                    if not ref or not ref.startswith("workout_log:"):
                        continue
                    result = self._invoke("get_workout_detail", {"record_ref": ref}, context, trace)
                    if result.status != AgentToolStatus.SUCCEEDED or not isinstance(result.data, dict):
                        # Optional detail cannot suppress usable window-level facts.
                        context = merge_agent_tool_results(context, [result.model_copy(update={"data": None})], limits=self.limits)
                        continue
                    analysis = analyze_workout(result.data)
                    if analysis:
                        analyses.append(analysis)
                    compact = {k: v for k, v in result.data.items() if k not in {"segments", "normalized_segments"}}
                    context = merge_agent_tool_results(context, [result.model_copy(update={"data": compact})], limits=self.limits)
                context = context.model_copy(update={"training_analysis": analyses})
        if focused and task.kind in {"TODAY_WORKOUT_ANALYSIS", "ACTIVITY_ANALYSIS", "RACE_REVIEW"}:
            recent = context.recent_training or {}
            # Read only the requested refs or a bounded set on a single local date.
            candidates = task.refs or tuple(dict.fromkeys(
                row["record_ref"] for row in recent.get("items", []) if isinstance(row, dict)
                and isinstance(row.get("record_ref"), str)
                and recent.get("range_start") == recent.get("range_end") == task.window.start_date.isoformat()
                and row.get("date") == recent.get("range_start")
            ))[:3]
            analyses = []
            historical_target = None
            if "get_workout_detail" in available_tools:
                for ref in candidates:
                    if len(context.tool_results) >= self.limits.max_tool_calls:
                        break
                    result = self._invoke("get_workout_detail", {"record_ref": ref}, context, trace)
                    if result.status == AgentToolStatus.SUCCEEDED and isinstance(result.data, dict):
                        analysis = analyze_workout(result.data)
                        if analysis:
                            analyses.append(analysis)
                        if len(candidates) == 1 and result.data.get("linked_activity_count", 0) <= 1:
                            historical_target = result.data.get("record")
                        # Do not inject both bounded analysis segments and duplicate large detail payloads.
                        compact = {key: value for key, value in result.data.items()
                                   if key not in {"segments", "normalized_segments"}}
                        result = result.model_copy(update={"data": compact})
                    context = merge_agent_tool_results(context, [result], limits=self.limits)
            context = context.model_copy(update={"training_analysis": analyses})
            if (analyses and self.pace_reference_reader is not None
                    and re.search(r"强度|配速区间|阈值|intensity|threshold", request.message, re.I)):
                try:
                    reference = self.pace_reference_reader(context.user_id)
                except Exception:
                    reference = None
                if reference is not None:
                    context = context.model_copy(update={"runner_pace_reference": reference})
            if task.compare_history and isinstance(historical_target, dict) and "get_recent_training" in available_tools and len(context.tool_results) < self.limits.max_tool_calls:
                try:
                    date_of_target = date.fromisoformat(historical_target.get("date"))
                except (TypeError, ValueError):
                    date_of_target = None
                if date_of_target is not None and date_of_target <= context.current_time.date():
                    history = self._invoke("get_recent_training", {
                        "start_date": (date_of_target - timedelta(days=28)).isoformat(),
                        "end_date": (date_of_target - timedelta(days=1)).isoformat(),
                        "range_kind": "HISTORY_BEFORE_ACTIVITY", "limit": 20,
                    }, context, trace)
                    if history.status == AgentToolStatus.SUCCEEDED and isinstance(history.data, dict):
                        comparison = compare_recorded_sessions(historical_target, history.data.get("items", []))
                        context = context.model_copy(update={"historical_comparison": comparison})
                    # Keep audit provenance, but do not replace the requested date's canonical facts.
                    context = context.model_copy(update={
                        "tool_results": [*context.tool_results, history.model_copy(update={"data": None})]
                    })
            if task.knowledge_topic and analyses and KNOWLEDGE_TOOL_NAME in available_tools and len(context.tool_results) < self.limits.max_tool_calls:
                result = self._invoke(KNOWLEDGE_TOOL_NAME, {"query": task.knowledge_topic}, context, trace)
                context = merge_agent_tool_results(context, [result], limits=self.limits)
        elif not focused and request.intent.value == "PERSONAL_TRAINING_ANALYSIS" and "get_workout_detail" in available_tools:
            explicit = re.search(r"(?:workout_log|external_activity):[1-9][0-9]{0,17}", request.message)
            recent = context.recent_training or {}
            items = recent.get("items", [])
            single_day = recent.get("range_start") == recent.get("range_end") and recent.get("range_start") is not None
            target_ref = explicit.group(0) if explicit else (
                items[0].get("record_ref") if single_day and len(items)==1 and recent.get("details_complete") else None)
            if target_ref and len(context.tool_results) < self.limits.max_tool_calls:
                result = self._invoke("get_workout_detail", {"record_ref":target_ref}, context, trace)
                context = merge_agent_tool_results(context,[result], limits=self.limits)
        if context.decision_context and context.decision_context.pending_constraints.get("segment_ordinal"):
            ordinal=int(context.decision_context.pending_constraints["segment_ordinal"])
            selected=None
            if len(context.training_analysis)==1:
                report=context.training_analysis[0]
                indexes=report.get("work_segment_indexes") or []
                if ordinal <= len(indexes):
                    selected=next((row for row in report.get("segments",[]) if row.get("index")==indexes[ordinal-1]),None)
            profile={**(context.analysis_profile or {}),"requested_work_ordinal":ordinal}
            if selected:
                profile["selected_work_segment"]=selected
                profile["segment_selection"]="VERIFIED_WORK_ROLE"
            else:
                profile["segment_selection"]="UNVERIFIED_WORK_ROLE"
                context=context.model_copy(update={"analysis_task":"CLARIFY_ACTIVITY"})
            context=context.model_copy(update={"analysis_profile":profile})
        topic = science_topic(request.message)
        if (topic and request.intent.value in {"PERSONAL_TRAINING_ANALYSIS","PLAN_ADJUSTMENT_ANALYSIS"}
                and KNOWLEDGE_TOOL_NAME in available_tools and len(context.tool_results)<self.limits.max_tool_calls
                and not any(item.tool_name==KNOWLEDGE_TOOL_NAME for item in context.tool_results)):
            # Personal facts and dependent details take priority. The knowledge
            # query contains a controlled generic topic, never the user message.
            result=self._invoke(KNOWLEDGE_TOOL_NAME,{"query":topic},context,trace)
            context=merge_agent_tool_results(context,[result], limits=self.limits)
        if context.tool_results:
            self._report_progress("FACTS_READY", list(context.tool_results))
        ability_needed = (request.intent.value in {"PERSONAL_TRAINING_ANALYSIS", "PLAN_ADJUSTMENT_ANALYSIS",
                          "PERSONAL_TRAINING_STATUS", "EXPLAIN_RUNNER_STATE"}
                          and re.search(r"VDOT|跑力|竞技能力|比赛能力|当前能力|历史最佳|PB|目标配速|成绩预测|能力评估|配速档案|配速区间", request.message, re.I))
        if self.ability_reader is not None and ability_needed:
            try:
                ability = self.ability_reader(context.user_id, context.current_time.date())
                context = context.model_copy(update={"runner_ability": ability})
            except Exception:
                context = context.model_copy(update={"missing_reasons": {**context.missing_reasons,
                    "runner_ability": "ABILITY_EVIDENCE_UNAVAILABLE"}})
        bounded = self._bounded_context(context)
        state=context.decision_context
        if state and state.task_type=="RACE" and state.revision>1 and state.pending_constraints.get("race_distance"):
            # The current correction is new user intent, not a formal cycle edit.
            lines=(bounded.conversation_summary or "").splitlines()
            bounded=bounded.model_copy(update={
                "conversation_summary":"\n".join(line for line in lines if not re.search(r"半马|全马|马拉松|goal|race",line,re.I)) or None,
                "conversation_context":[item for item in bounded.conversation_context if not re.search(r"半马|全马|马拉松",item.content)],
            })
        if self.runner_memory_reader is None:
            return bounded
        applicable = request.intent.value in {"PERSONAL_TRAINING_ANALYSIS","PLAN_ADJUSTMENT_ANALYSIS",
            "TODAY_RECOMMENDATION","EXPLAIN_RUNNER_STATE"}
        # Remove explicitly recognizable prior memory commands even where
        # long-term retrieval is inapplicable; historical search still works.
        if task and (task.kind in {"FACT_QUERY","CLARIFY_ACTIVITY"} or task.linked_inventory):
            applicable=False
        # Do not reconstruct long-term goals/preferences from older linguistic
        # summary sections when the structured memory path is enabled.
        if bounded.conversation_summary:
            kept = [line for line in bounded.conversation_summary.splitlines() if not line.startswith((
                "- User-stated current goal:", "- User-stated preference or constraint:",
                "- User-confirmed or rejected discussion point:",
            ))]
            bounded = bounded.model_copy(update={"conversation_summary": "\n".join(kept) or None})
        filtered=[]
        skip_reply=False
        for item in bounded.conversation_context:
            if item.role=="user":
                skip_reply=memory_statement(item.content) or extract_candidate(item.content,context.current_time.date()) is not None
                if skip_reply:
                    continue
            elif skip_reply:
                skip_reply=False
                continue
            filtered.append(item)
        bounded=bounded.model_copy(update={"conversation_context":filtered})
        if not applicable:
            return bounded
        kinds = ["ANSWER_DETAIL"]
        if (task and task.next_advice) or request.intent.value in {"PLAN_ADJUSTMENT_ANALYSIS","TODAY_RECOMMENDATION"}:
            kinds.extend(("REST_DAY","TEMP_REST_DAY","QUALITY_DAY","TEMP_QUALITY_DAY","SESSION_FORMAT","RUN_TIME"))
            if re.search(r"炎热|高温|天热|热天",request.message):
                kinds.append("HOT_DAY_FORMAT")
        elif re.search(r"间歇|坡跑|节奏|阈值|interval|tempo|threshold", request.message, re.I):
            kinds.append("SESSION_FORMAT")
        if request.intent.value == "PLAN_ADJUSTMENT_ANALYSIS" or (task and task.kind == "RACE_REVIEW"):
            kinds.extend(("GOAL_RESULT", "GOAL_CANCEL"))
        try:
            rows = self.runner_memory_reader(context.user_id, context.current_time.date(), tuple(kinds))
            correction = extract_candidate(request.message,context.current_time.date())
            if correction:
                rows=[row for row in rows if row.get("kind")!=correction.kind]
            if context.decision_context and context.decision_context.task_type=="RACE" and context.decision_context.revision>1:
                rows=[row for row in rows if row.get("kind") not in {"GOAL_RESULT","GOAL_CANCEL"}]
            if rows:
                values = bounded.model_dump(mode="python")
                values["runner_memory"] = rows[:4]
                if logical_context_chars(values) <= min(self.limits.max_context_chars, MAX_CONTEXT_JSON_CHARS):
                    return AgentContext.model_validate(values)
        except Exception:
            # Memory retrieval is optional; retain the already-built canonical context.
            pass
        return bounded

    def _load_preloads(self, preloads, context, trace):
        cursor = 0
        while cursor < len(preloads):
            start = cursor
            name, arguments = preloads[cursor]
            cursor += 1
            if not independent_read(self.registry, name, context):
                context = merge_agent_tool_results(context, [self._invoke(name, arguments, context, trace)], limits=self.limits)
                continue
            while (cursor < len(preloads) and independent_read(self.registry, preloads[cursor][0], context)
                   and preloads[cursor][0] not in {item[0] for item in preloads[start:cursor]}):
                cursor += 1
            group = preloads[start:cursor]

            def on_start(candidate):
                if trace is not None:
                    trace.add_event(AgentTraceEventType.CONTEXT_TOOL_STARTED, AgentTraceStatus.STARTED, tool_name=candidate)

            batch = execute_independent_batch(group, registry=self.registry, context=context,
                read_in_session=self.parallel_preload_reader, workers=self.parallel_workers, on_start=on_start)
            if batch is None:
                # Independent readers use the same immutable request context.
                # Merge once even when the database configuration is serial.
                results = [self._invoke(candidate, args, context, trace) for candidate, args in group]
            else:
                results = []
                for item, duration in batch:
                    results.append(item)
                    if trace is not None:
                        trace.add_event(AgentTraceEventType.CONTEXT_TOOL_COMPLETED,
                            AgentTraceStatus.SUCCEEDED if item.status == AgentToolStatus.SUCCEEDED else AgentTraceStatus.FAILED,
                            tool_name=item.tool_name, safe_error_code=item.safe_error_code, duration_ms=duration)
            context = merge_agent_tool_results(context, results, limits=self.limits)
        return context

    def _invoke(self, name, arguments, context, trace):
        check_turn_cancelled()
        started = perf_counter()
        if trace is not None:
            trace.add_event(AgentTraceEventType.CONTEXT_TOOL_STARTED, AgentTraceStatus.STARTED, tool_name=name)
        result = self.registry.invoke(name, arguments, context)
        if trace is not None:
            trace.add_event(
                AgentTraceEventType.CONTEXT_TOOL_COMPLETED,
                AgentTraceStatus.SUCCEEDED if result.status == AgentToolStatus.SUCCEEDED else AgentTraceStatus.FAILED,
                tool_name=name, safe_error_code=result.safe_error_code, duration_ms=(perf_counter() - started) * 1000,
            )
        return result

    def recheck_memory(self, context: AgentContext) -> AgentContext:
        if not context.runner_memory or self.runner_memory_reader is None:
            return context
        kinds = tuple(str(row["kind"]) for row in context.runner_memory)
        try:
            current = self.runner_memory_reader(context.user_id, self.clock().date(), kinds)
        except Exception:
            current = []
        return context.model_copy(update={"runner_memory": [row for row in context.runner_memory if row in current]})

    def _report_progress(self, stage: str, results: list[Any]) -> None:
        if self.progress_callback is None:
            return
        try:
            self.progress_callback(stage, results)
        except Exception:
            # A progress snapshot is auxiliary UX state, never an Agent input.
            # In particular, a transient database failure must not turn a Coach
            # analysis into a failed request.
            return

    def _bounded_context(self, context: AgentContext) -> AgentContext:
        return validate_bounded_context(context.model_dump(mode="python"), self.limits, compact=True)
