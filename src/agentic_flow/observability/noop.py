"""No-op observability adapter used when tracing is disabled/unavailable."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class NoOpSpan:
    """Span that intentionally does nothing."""

    def set_attr(self, key: str, value: Any) -> None:
        return None

    def add_event(self, name: str, **attrs: Any) -> None:
        return None

    def finish(self, status: str = "success", error: Exception | None = None) -> None:
        return None


class NoOpAdapter:
    """Adapter that drops all tracing calls."""

    enabled = False

    @contextmanager
    def span(self, name: str, **attrs: Any):
        yield NoOpSpan()
