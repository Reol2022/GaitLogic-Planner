"""Capability runtime primitives.

Tools remain small read-only fact readers.  Skills use the same external
tool-calling contract, but may orchestrate several tools or an existing
workflow.  This module deliberately does not contain domain decisions.
"""
from __future__ import annotations

import json
from contextlib import contextmanager
from collections import Counter
from contextvars import ContextVar
from dataclasses import dataclass, field
from enum import Enum
from typing import Iterator
from time import monotonic

from server.agent.schemas import AgentContext, AgentToolResult


class CapabilityKind(str, Enum):
    TOOL = "tool"
    SKILL = "skill"


@dataclass(frozen=True)
class CapabilitySpec:
    name: str
    kind: CapabilityKind
    required_capabilities: tuple[str, ...] = ()
    optional_capabilities: tuple[str, ...] = ()
    cacheable: bool = True
    visible_to_model: bool = True


@dataclass
class ExecutionContext:
    """Request-scoped execution state; never persisted or put in prompts."""

    results: dict[str, AgentToolResult] = field(default_factory=dict)
    executed_capabilities: set[str] = field(default_factory=set)
    max_provider_attempts: int | None = None
    deadline: float | None = None
    attempted_provider_calls: int = 0
    max_input_tokens: int | None = None
    max_output_tokens: int | None = None
    reserved_input_tokens: int = 0
    reserved_output_tokens: int = 0
    max_tool_executions: int | None = None
    max_same_tool_executions: int | None = None
    attempted_tools: Counter[str] = field(default_factory=Counter)

    def reserve_tools(self, names: list[str]) -> bool:
        counts = self.attempted_tools + Counter(names)
        if ((self.max_tool_executions is not None and sum(counts.values()) > self.max_tool_executions)
                or (self.max_same_tool_executions is not None and any(
                    count > self.max_same_tool_executions for count in counts.values()))
                or self.remaining_seconds() == 0):
            return False
        self.attempted_tools = counts
        return True

    def remaining_seconds(self) -> float | None:
        return None if self.deadline is None else max(0.0, self.deadline - monotonic())

    def provider_attempt_available(self) -> bool:
        remaining = self.remaining_seconds()
        return ((self.max_provider_attempts is None or self.attempted_provider_calls < self.max_provider_attempts)
                and (remaining is None or remaining > 0))

    def reserve_provider_attempt(self, *, input_tokens: int = 0, output_tokens: int = 0) -> bool:
        if (not self.provider_attempt_available()
                or (self.max_input_tokens is not None and self.reserved_input_tokens + input_tokens > self.max_input_tokens)
                or (self.max_output_tokens is not None and self.reserved_output_tokens + output_tokens > self.max_output_tokens)):
            return False
        self.attempted_provider_calls += 1
        self.reserved_input_tokens += input_tokens
        # Reserve the entire allowed output including reasoning. A timeout
        # without reported usage cannot safely refund that reservation.
        self.reserved_output_tokens += output_tokens
        return True

    @staticmethod
    def cache_key(name: str, arguments: dict, context: AgentContext) -> str:
        # The snapshot is request-local. Include authority, intent and reference
        # date; different users, contexts or task dates can never hit the entry.
        return json.dumps([str(context.request_id), context.user_id, context.intent.value,
                           context.current_time.isoformat(), context.timezone, name, arguments],
                          sort_keys=True, ensure_ascii=True, separators=(",", ":"))

    def get(self, name: str, arguments: dict, context: AgentContext) -> AgentToolResult | None:
        return self.results.get(self.cache_key(name, arguments, context))

    def put(self, name: str, arguments: dict, result: AgentToolResult, context: AgentContext) -> None:
        self.executed_capabilities.add(name)
        if result.status.value != "SUCCEEDED":
            return
        freshness = result.data.get("freshness") if isinstance(result.data, dict) else None
        if isinstance(freshness, dict) and freshness.get("status") == "REFRESHED_AFTER_READ":
            # A newer data version was detected during the query. A repeat
            # must be allowed to read it rather than replay a known old result.
            self.results.pop(self.cache_key(name, arguments, context), None)
            return
        self.results[self.cache_key(name, arguments, context)] = result.model_copy(deep=True)

    def clear_after_write(self) -> None:
        self.results.clear()


_execution_context: ContextVar[ExecutionContext | None] = ContextVar(
    "gaitlogic_capability_execution_context", default=None
)


def active_execution_context() -> ExecutionContext | None:
    return _execution_context.get()


@contextmanager
def execution_context_scope(context: ExecutionContext | None = None) -> Iterator[ExecutionContext]:
    runtime = context or ExecutionContext()
    token = _execution_context.set(runtime)
    try:
        yield runtime
    finally:
        _execution_context.reset(token)
