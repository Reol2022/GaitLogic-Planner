"""Request-local transport hooks. Events never contain model text or reasoning."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Callable


class TurnCancelled(Exception):
    pass


@dataclass(frozen=True)
class TurnIO:
    native_stream: bool
    cancelled: Callable[[], bool]
    emit: Callable[[str, dict], None]


_CURRENT: ContextVar[TurnIO | None] = ContextVar("coach_turn_io", default=None)


def active_turn_io() -> TurnIO | None:
    return _CURRENT.get()


@contextmanager
def bind_turn_io(io: TurnIO):
    token = _CURRENT.set(io)
    try:
        yield
    finally:
        _CURRENT.reset(token)


def check_turn_cancelled() -> None:
    io = active_turn_io()
    if io and io.cancelled():
        raise TurnCancelled()
