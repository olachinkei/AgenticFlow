"""Weave-backed observability adapter.

This adapter is intentionally minimal for M1:
- Validates Weave import and optional initialization
- Provides a span context manager API compatible with NoOpAdapter
- Uses weave.attributes to attach span metadata contextually
"""

from __future__ import annotations

import importlib
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from .base import iter_attrs
from .config import WeaveConfig


@dataclass(slots=True)
class WeaveSpan:
    """M1 placeholder span object for API compatibility."""

    def set_attr(self, key: str, value: Any) -> None:
        return None

    def add_event(self, name: str, **attrs: Any) -> None:
        return None

    def finish(self, status: str = "success", error: Exception | None = None) -> None:
        return None


class WeaveAdapter:
    """Adapter using the Weave SDK when available."""

    enabled = True

    def __init__(self, config: WeaveConfig):
        self.config = config
        self._weave = importlib.import_module("weave")
        self._init_client(config)

    def _init_client(self, config: WeaveConfig) -> None:
        if not config.project:
            return

        kwargs: dict[str, Any] = {}
        if config.global_attributes:
            kwargs["global_attributes"] = dict(config.global_attributes)
        self._weave.init(config.project, **kwargs)

    @contextmanager
    def span(self, name: str, **attrs: Any):
        span_attrs = {"af.span.name": name}
        for key, value in iter_attrs(**attrs):
            span_attrs[key] = value
        with self._weave.attributes(span_attrs):
            yield WeaveSpan()
