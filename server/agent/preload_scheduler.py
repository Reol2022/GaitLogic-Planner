"""Bounded, opt-in execution of independent read preloads."""
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
from time import perf_counter
from uuid import uuid4
from server.agent.capabilities import active_execution_context
from server.observability.tracing import active_trace_handle, active_tracer

from server.agent.turn_io import check_turn_cancelled
from server.agent.enums import AgentToolStatus
from server.agent.errors import AgentErrorCode
from server.agent.schemas import AgentToolResult

INDEPENDENT_READS = frozenset({
    "get_runner_state", "get_runner_state_history", "get_recent_training",
    "get_training_data_quality", "get_training_rules",
})
# Across requests, at most one additional read batch per worker process.
_BATCH_SLOT = BoundedSemaphore(1)


def independent_read(registry, name, context) -> bool:
    tool = registry.get(name)
    if name not in INDEPENDENT_READS or tool is None or not tool.independent_read:
        return False
    definition = tool.definition
    return (definition.read_only and not definition.requires_confirmation
            and context.intent in definition.allowed_intents)


def execute_independent_batch(preloads, *, registry, context, read_in_session, workers, on_start=None):
    """Return input-ordered results, or None to let the caller execute serially."""
    if workers <= 1 or len(preloads) < 2 or read_in_session is None:
        return None
    if any(not independent_read(registry, name, context) for name, _ in preloads):
        return None
    runtime = active_execution_context()
    if runtime is not None and runtime.remaining_seconds() == 0:
        return None
    if not _BATCH_SLOT.acquire(blocking=False):
        return None
    try:
        check_turn_cancelled()
        if runtime is not None and not runtime.reserve_tools([name for name, _ in preloads]):
            return None
        if on_start:
            for name, _ in preloads:
                on_start(name)

        tracer, handle = active_tracer(), active_trace_handle()

        def timed_read(name, arguments):
            start = perf_counter()
            try:
                local_context = context.model_copy(deep=True)
                if tracer is not None and handle is not None:
                    # Transfer only the no-content trace handle, not the
                    # request runtime, lease callback or database Session.
                    with tracer.span(handle, component="context", operation="parallel_preload",
                                     metadata={"tool_name": name}):
                        result = read_in_session(name, arguments, local_context)
                else:
                    result = read_in_session(name, arguments, local_context)
            except Exception:
                result = AgentToolResult(tool_call_id=uuid4(), tool_name=name, status=AgentToolStatus.FAILED,
                    safe_error_code=AgentErrorCode.AGENT_TOOL_EXECUTION_FAILED)
            return result, (perf_counter() - start) * 1000

        with ThreadPoolExecutor(max_workers=min(len(preloads), workers), thread_name_prefix="gilo-read") as pool:
            futures = [pool.submit(timed_read, name, arguments) for name, arguments in preloads]
            results = [future.result() for future in futures]
            check_turn_cancelled()
        for (name, arguments), (result, _) in zip(preloads, results, strict=True):
            registry.remember_result(name, arguments, context, result)
        return results
    finally:
        _BATCH_SLOT.release()
