"""Fold native Chat Completions deltas into the existing structured validator."""
from contextlib import suppress
from time import perf_counter
from types import SimpleNamespace

from server.agent.errors import AgentErrorCode
from server.agent.capabilities import active_execution_context
from server.agent.model_contract import observed_usage
from server.agent.providers.errors import AgentProviderError
from server.agent.turn_io import check_turn_cancelled
from server.provider_reliability import ProviderFailureCategory


def fold_chat_stream(stream, io, *, output_limit: int, started: float):
    text, reasoning, calls = [], [], {}
    finish = model = usage = None
    byte_budget = max(65536, min(1_048_576, output_limit * 16))
    used, first = 0, False
    try:
        for chunk in stream:
            check_turn_cancelled()
            runtime = active_execution_context()
            if runtime is not None and runtime.remaining_seconds() == 0:
                raise AgentProviderError(AgentErrorCode.AGENT_CALL_LIMIT_EXCEEDED, category=ProviderFailureCategory.PROVIDER_BAD_REQUEST)
            model = getattr(chunk, "model", None) or model
            usage = getattr(chunk, "usage", None) or usage
            choices = getattr(chunk, "choices", None) or ()
            if not choices:
                continue
            choice = choices[0]
            delta = choice.delta
            finish = choice.finish_reason or finish
            pieces = (getattr(delta, "content", None), getattr(delta, "reasoning_content", None))
            for target, part in zip((text, reasoning), pieces):
                if part:
                    target.append(part)
                    used += len(part.encode())
            native = getattr(delta, "tool_calls", None) or ()
            for entry in native:
                index = entry.index
                if type(index) is not int or not 0 <= index < 20:
                    raise ValueError("invalid native tool index")
                record = calls.setdefault(index, {"id": "", "name": "", "arguments": []})
                if entry.id:
                    if record["id"] and record["id"] != entry.id:
                        raise ValueError("tool identifier changed")
                    record["id"] = entry.id
                function = getattr(entry, "function", None)
                if function:
                    name = getattr(function, "name", None)
                    if name:
                        record["name"] += name
                        used += len(name.encode())
                    arguments = getattr(function, "arguments", None)
                    if arguments:
                        record["arguments"].append(arguments)
                        used += len(arguments.encode())
            if not first and (any(pieces) or native):
                first = True
                io.emit("provider_first_delta", {"ms": round((perf_counter() - started) * 1000, 2)})
            if used > byte_budget:
                raise ValueError("native response exceeds local buffer")
        check_turn_cancelled()
        if finish not in {"stop", "tool_calls", "length"} or (calls and finish != "tool_calls"):
            raise ValueError("missing or unexpected native finish")
        if calls and (list(sorted(calls)) != list(range(len(calls))) or any(not row["id"] or not row["name"] for row in calls.values())):
            raise ValueError("incomplete native tool call")
        if finish == "tool_calls" and not calls:
            raise ValueError("missing native tool calls")
        if usage is not None:
            io.emit("usage", observed_usage(usage))
        io.emit("provider_finished", {"reason": finish, "tool_count": len(calls)})
        assembled = [SimpleNamespace(id=row["id"], type="function", function=SimpleNamespace(
            name=row["name"], arguments="".join(row["arguments"])
        )) for _, row in sorted(calls.items())]
        return SimpleNamespace(model=model, usage=usage, choices=[SimpleNamespace(
            finish_reason=finish, message=SimpleNamespace(content="".join(text), reasoning_content="".join(reasoning), tool_calls=assembled)
        )])
    except (AttributeError, ValueError, TypeError) as exc:
        raise AgentProviderError(AgentErrorCode.AGENT_MODEL_OUTPUT_INVALID,
                                 category=ProviderFailureCategory.PROVIDER_TOOL_PROTOCOL_ERROR) from exc
    finally:
        with suppress(Exception):
            stream.close()
