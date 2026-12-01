"""Model boundary: transport-neutral transcript validation and capability budgets."""
from __future__ import annotations

from dataclasses import dataclass, replace
import json
from math import ceil
from typing import Literal
from urllib.parse import urlparse


@dataclass(frozen=True)
class ModelCapabilities:
    provider: str
    model_id: str
    model_version: str | None
    context_window: int
    max_output_tokens: int | None
    supports_tools: bool | None = None
    supports_parallel_tools: bool | None = None
    supports_json_mode: bool | None = None
    supports_json_schema: bool | None = None
    supports_reasoning: bool | None = None
    supports_streaming: bool | None = None
    supports_prompt_cache: bool | None = None
    supports_vision: bool | None = None
    usage_capabilities: tuple[str, ...] = ()
    source: str = "operator-budget-not-verified"
    tokenizer: str = "utf8-mixed-estimate-v1"


def model_capabilities(settings, model: str) -> ModelCapabilities:
    host = urlparse(settings.coach_agent_base_url).hostname
    if host == "api.deepseek.com" and model in {"deepseek-flash", "deepseek-v4-flash"}:
        capability = ModelCapabilities(
            "deepseek", model, "DeepSeek-V4.1-Flash-1017", 1_000_000, 384_000,
            supports_tools=True, supports_json_mode=True, supports_reasoning=True,
            supports_streaming=True, supports_prompt_cache=True, supports_vision=False,
            usage_capabilities=("prompt", "completion", "cache_hit", "cache_miss", "reasoning"),
            source="https://api-docs.deepseek.com/quick_start/pricing/",
        )
    else:
        capability = ModelCapabilities("openai_compatible", model, None, settings.coach_model_unverified_window, None)
    override = settings.coach_model_window_overrides.get(model)
    if override is not None and 8000 <= override <= 1_000_000:
        ceiling = min(override, capability.context_window) if capability.model_version else override
        capability = replace(capability, context_window=ceiling, source=capability.source + "+operator-ceiling")
    if model in settings.coach_model_disabled_tools:
        capability = replace(capability, supports_tools=False, supports_parallel_tools=False)
    if model in settings.coach_model_text_json_only:
        capability = replace(capability, supports_json_mode=False, supports_json_schema=False)
    return capability


@dataclass(frozen=True)
class ContextBudget:
    input_limit: int
    soft_limit: int
    output_reserve: int
    tool_reserve: int
    safety_margin: int


def context_budget(settings, capabilities, output_tokens: int, *, tools: bool) -> ContextBudget:
    tool_reserve = settings.coach_context_tool_tokens if tools else 0
    # For Chat Completions max_tokens covers emitted reasoning plus output.
    output = max(1, min(output_tokens, capabilities.max_output_tokens or output_tokens))
    margin = 1024
    limit = max(0, min(settings.coach_context_hard_tokens,
                      capabilities.context_window - output - tool_reserve - margin))
    return ContextBudget(limit, min(limit, settings.coach_context_soft_tokens), output, tool_reserve, margin)


@dataclass(frozen=True)
class CanonicalMessage:
    role: Literal["system", "user", "assistant", "tool"]
    text: str | None
    call_ids: tuple[str, ...] = ()
    response_id: str | None = None


def canonical_transcript(messages: list[dict], *, allow_final_system: bool = False) -> tuple[CanonicalMessage, ...]:
    transcript, pending, seen = [], set(), set()
    if not messages:
        raise ValueError("empty transcript")
    for index, item in enumerate(messages):
        role, text = item.get("role"), item.get("content")
        if role not in {"system", "user", "assistant", "tool"} or (text is not None and not isinstance(text, str)):
            raise ValueError("unsupported transcript message")
        calls = item.get("tool_calls") or []
        response_id = item.get("tool_call_id")
        if role == "system" and index != 0 and not (allow_final_system and index == len(messages) - 1):
            raise ValueError("misplaced system message")
        if (calls and role != "assistant") or (response_id is not None and role != "tool"):
            raise ValueError("misplaced tool data")
        if pending and role != "tool":
            raise ValueError("incomplete tool exchange")
        if role == "tool":
            if not isinstance(response_id, str) or response_id not in pending:
                raise ValueError("unpaired tool response")
            pending.remove(response_id)
        ids = tuple(call.get("id") for call in calls)
        for call_id in ids:
            if not isinstance(call_id, str) or not call_id or call_id in seen:
                raise ValueError("invalid tool identifier")
            pending.add(call_id)
            seen.add(call_id)
        transcript.append(CanonicalMessage(role, text, ids, response_id))
    if pending:
        raise ValueError("missing tool results")
    return tuple(transcript)


def estimated_payload_tokens(value) -> int:
    """Budgeting estimate, not provider usage: charge CJK bytes and 3/4 per ASCII byte."""
    payload = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return sum(byte >= 128 for byte in payload) + ceil(sum(byte < 128 for byte in payload) * .75)


def observed_usage(usage) -> dict:
    def safe(container, name):
        value = container.get(name) if isinstance(container, dict) else getattr(container, name, None)
        return value if type(value) is int and value >= 0 else None

    details = getattr(usage, "completion_tokens_details", None)
    hit = safe(usage, "prompt_cache_hit_tokens")
    if hit is None:
        hit = safe(getattr(usage, "prompt_tokens_details", None), "cached_tokens")
    return {
        "prompt_tokens": safe(usage, "prompt_tokens"),
        "completion_tokens": safe(usage, "completion_tokens"),
        "total_tokens": safe(usage, "total_tokens"),
        "cache_hit_tokens": hit,
        "cache_miss_tokens": safe(usage, "prompt_cache_miss_tokens"),
        "reasoning_tokens": safe(details, "reasoning_tokens"),
    }
