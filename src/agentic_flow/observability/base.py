"""Observability adapter protocols for optional tracing backends."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import AbstractContextManager
from typing import Any, Protocol


class Span(Protocol):
    """Span contract used by observability adapters."""

    def set_attr(self, key: str, value: Any) -> None:
        """Set span attribute."""

    def add_event(self, name: str, **attrs: Any) -> None:
        """Add span event."""

    def finish(self, status: str = "success", error: Exception | None = None) -> None:
        """Finalize span."""


class Adapter(Protocol):
    """Adapter contract for tracing backends."""

    enabled: bool

    def span(self, name: str, **attrs: Any) -> AbstractContextManager[Span]:
        """Create span context manager."""


class SpanContext(Protocol):
    """Protocol helper for strict context-manager typing."""

    def __enter__(self) -> Span: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: Any,
    ) -> bool | None: ...


def iter_attrs(**attrs: Any) -> Iterator[tuple[str, Any]]:
    """Iterate non-None attributes for consistent filtering."""
    for key, value in attrs.items():
        if value is not None:
            yield key, value
