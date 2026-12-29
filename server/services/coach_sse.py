"""SSE transport over the existing durable Coach turn lease."""
import asyncio
import json
from threading import Event

from starlette.concurrency import run_in_threadpool

from server.common.exceptions import ConflictError, NotFoundError


async def stream_coach_turn(worker):
    """Run the synchronous admission/gateway in a worker, relay safe events."""
    loop = asyncio.get_running_loop()
    queue = asyncio.Queue(maxsize=48)
    stop = Event()

    def enqueue(kind, data):
        if not queue.full() and not stop.is_set():
            queue.put_nowait((kind, data))

    def emit(kind, data):
        if not stop.is_set():
            loop.call_soon_threadsafe(enqueue, kind, data)

    def run():
        try:
            # Do not cancel the bounded server turn on transient client disconnect / gateway timeout.
            # Explicit user cancellation clears processing_lease_id in DB and cancels via lease probe.
            result = worker(emit, lambda: False)
            return "cancelled" if result.lifecycle == "cancelled" else "final", result.model_dump(mode="json")
        except ConflictError:
            return "error", {"code": "COACH_TURN_CONFLICT"}
        except NotFoundError:
            return "error", {"code": "COACH_TURN_NOT_FOUND"}
        except Exception:
            return "error", {"code": "COACH_TURN_STREAM_FAILED"}

    def frame(kind, data):
        return f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n"

    task = asyncio.create_task(run_in_threadpool(run))
    try:
        yield frame("stage", {"stage": "QUEUED"})
        while not task.done():
            getter = asyncio.create_task(queue.get())
            try:
                done, _ = await asyncio.wait({task, getter}, timeout=10, return_when=asyncio.FIRST_COMPLETED)
                if getter in done:
                    yield frame(*getter.result())
                elif not done:
                    yield ": keepalive\n\n"
            finally:
                if not getter.done():
                    getter.cancel()
        while not queue.empty():
            yield frame(*queue.get_nowait())
        kind, data = task.result()
        # The worker has committed the validated message before any answer event.
        # Legacy clients ignore this additive event and read the same final result.
        response = data.get("response") or {}
        if kind == "final" and data.get("status") == "completed" and response.get("presentation"):
            yield frame("answer", {"conversation_id": data["conversation_id"], "message_id": data["message_id"], "content": data["content"]})
        yield frame(kind, data)
    finally:
        # A browser disconnect is observed on the next worker checkpoint.
        # Do not cancel the coroutine waiting for the retained worker: it
        # still needs to invalidate or finalize the durable lease.
        stop.set()
