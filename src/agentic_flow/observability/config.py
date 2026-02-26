"""Configuration for observability adapters."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_float(value: str | None, default: float) -> float:
    if value is None:
        return default
    try:
        parsed = float(value)
    except ValueError:
        return default
    return max(0.0, min(1.0, parsed))


def _parse_int(value: str | None, default: int) -> int:
    if value is None:
        return default
    try:
        parsed = int(value)
    except ValueError:
        return default
    return max(0, parsed)


@dataclass(slots=True)
class WeaveConfig:
    """Runtime configuration for Weave observability."""

    project: str | None = None
    enabled: bool = False
    sample_rate: float = 1.0
    max_payload_chars: int = 2000
    log_input_payload: bool = False
    log_output_payload: bool = False
    global_attributes: dict[str, Any] = field(default_factory=dict)
    redact_input: Callable[[Any], Any] | None = None
    redact_output: Callable[[Any], Any] | None = None

    @classmethod
    def from_env(cls) -> WeaveConfig:
        """Build config from AF_WEAVE_* environment variables."""
        return cls(
            project=os.getenv("AF_WEAVE_PROJECT"),
            enabled=_parse_bool(os.getenv("AF_WEAVE_ENABLED"), False),
            sample_rate=_parse_float(os.getenv("AF_WEAVE_SAMPLE_RATE"), 1.0),
            max_payload_chars=_parse_int(os.getenv("AF_WEAVE_MAX_PAYLOAD_CHARS"), 2000),
            log_input_payload=_parse_bool(os.getenv("AF_WEAVE_LOG_INPUT_PAYLOAD"), False),
            log_output_payload=_parse_bool(os.getenv("AF_WEAVE_LOG_OUTPUT_PAYLOAD"), False),
        )
