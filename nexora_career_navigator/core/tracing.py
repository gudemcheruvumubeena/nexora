"""Small in-memory trace collector for transparent agent handoffs."""

from __future__ import annotations

import time
from contextlib import contextmanager
from collections.abc import Iterator

from nexora_career_navigator.core.schemas import AgentTraceEntry


@contextmanager
def timed_trace(
    trace: list[AgentTraceEntry], agent: str, input_summary: str
) -> Iterator[dict[str, str]]:
    """Append one trace entry after a successful operation."""
    started = time.perf_counter()
    result: dict[str, str] = {}
    try:
        yield result
    except Exception as exc:
        trace.append(
            AgentTraceEntry(
                agent=agent,
                input_summary=input_summary[:500],
                output_summary=str(exc)[:500],
                latency_ms=(time.perf_counter() - started) * 1000,
                status="error",
            )
        )
        raise
    trace.append(
        AgentTraceEntry(
            agent=agent,
            input_summary=input_summary[:500],
            output_summary=result.get("output", "Completed")[:500],
            latency_ms=(time.perf_counter() - started) * 1000,
        )
    )
