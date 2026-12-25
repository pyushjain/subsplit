"""Transient tool progress. Only explicitly selected public fields reach the stream."""

import time
from collections.abc import Callable
from contextlib import contextmanager
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel

Phase = Literal[
    "INTENT",
    "MCP_DISCOVERY",
    "GET_OFFERS",
    "A2A_QUERY_PERKS",
    "ARBITRAGE",
    "PRISM_DELEGATE",
    "FALLBACK",
    "MCP_CHECKOUT",
    "PRISM_VERIFY",
    "AUDIO_READY",
]


class Step(BaseModel):
    id: str
    phase: Phase
    actor: str
    label: str
    status: Literal["running", "done", "error"] = "running"
    latency_ms: int | None = None
    detail: str | None = None


class Progress:
    def __init__(self, send: Callable[[Step], None] | None = None):
        self.send = send

    @contextmanager
    def step(self, phase: Phase, actor: str, label: str):
        event = Step(id=uuid4().hex, phase=phase, actor=actor, label=label)
        start = time.monotonic()
        if self.send:
            self.send(event.model_copy())
        try:
            yield event
            event.status = "done"
        except Exception:
            event.status = "error"
            raise
        finally:
            event.latency_ms = round((time.monotonic() - start) * 1000)
            if self.send:
                self.send(event)
