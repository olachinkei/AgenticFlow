"""Global observability adapter management."""

from __future__ import annotations

import random
import logging
from contextlib import contextmanager
from typing import Any

from .config import WeaveConfig
from .noop import NoOpAdapter, NoOpSpan

logger = logging.getLogger(__name__)

_config: WeaveConfig = WeaveConfig()
_adapter: Any = NoOpAdapter()
_sdk_integration_fallback_registered: bool = False

_HIGH_FREQUENCY_SPANS: frozenset[str] = frozenset({"af.agent.execute"})


class _SafeSpan:
    """Error-isolating span proxy that never raises."""

    def __init__(self, raw_span: Any):
        self._raw_span = raw_span

    def set_attr(self, key: str, value: Any) -> None:
        method = getattr(self._raw_span, "set_attr", None)
        if method is None:
            return None
        try:
            method(key, value)
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("Failed to set span attribute '%s'. Ignored: %s", key, exc)
        return None

    def add_event(self, name: str, **attrs: Any) -> None:
        method = getattr(self._raw_span, "add_event", None)
        if method is None:
            return None
        try:
            method(name, **attrs)
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("Failed to add span event '%s'. Ignored: %s", name, exc)
        return None

    def finish(self, status: str = "success", error: Exception | None = None) -> None:
        method = getattr(self._raw_span, "finish", None)
        if method is None:
            return None
        try:
            method(status=status, error=error)
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("Failed to finish span. Ignored: %s", exc)
        return None


class _SafeAdapter:
    """Adapter wrapper that isolates observability failures from app execution."""

    def __init__(self, base_adapter: Any):
        self._base = base_adapter
        self.enabled = bool(getattr(base_adapter, "enabled", False))

    @contextmanager
    def span(self, name: str, **attrs: Any):
        try:
            context_manager = self._base.span(name, **attrs)
            raw_span = context_manager.__enter__()
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("Failed to start span '%s'. Continuing with no-op: %s", name, exc)
            yield NoOpSpan()
            return

        span = raw_span if isinstance(raw_span, NoOpSpan) else _SafeSpan(raw_span)
        try:
            yield span
        except Exception as body_exc:
            try:
                context_manager.__exit__(type(body_exc), body_exc, body_exc.__traceback__)
            except Exception as exit_exc:  # pragma: no cover - defensive
                logger.warning(
                    "Span '%s' close failed after app error. Ignored: %s",
                    name,
                    exit_exc,
                )
            raise
        else:
            try:
                context_manager.__exit__(None, None, None)
            except Exception as exit_exc:  # pragma: no cover - defensive
                logger.warning("Span '%s' close failed. Ignored: %s", name, exit_exc)


class _SamplingAdapter:
    """Sampling wrapper that thins high-frequency spans only."""

    enabled = True

    def __init__(self, base_adapter: Any, sample_rate: float):
        self._base = base_adapter
        self._sample_rate = max(0.0, min(1.0, sample_rate))

    def _should_sample(self, name: str) -> bool:
        if name not in _HIGH_FREQUENCY_SPANS:
            # Always keep low-frequency structural spans.
            return True
        if self._sample_rate >= 1.0:
            return True
        if self._sample_rate <= 0.0:
            return False
        return random.random() < self._sample_rate

    @contextmanager
    def span(self, name: str, **attrs: Any):
        if not self._should_sample(name):
            yield NoOpSpan()
            return

        if name in _HIGH_FREQUENCY_SPANS:
            attrs = {
                **attrs,
                "af.sampling.rate": self._sample_rate,
                "af.sampling.policy": "high_frequency_only",
            }

        with self._base.span(name, **attrs) as span:
            yield span


def get_weave_config() -> WeaveConfig:
    """Return current effective observability config."""
    return _config


def get_observability_adapter():
    """Return current observability adapter (Weave or no-op)."""
    return _adapter


def _enable_openai_agents_sdk_integration() -> None:
    """Enable Weave's OpenAI Agents SDK integration (best effort)."""
    global _sdk_integration_fallback_registered

    # If fallback registration succeeded once, skip repeated registration attempts.
    if _sdk_integration_fallback_registered:
        return

    try:
        from weave.integrations.openai_agents.openai_agents import (
            WeaveTracingProcessor,
            get_openai_agents_patcher,
        )

        patcher = get_openai_agents_patcher()
        if patcher.attempt_patch():
            return

        logger.warning(
            "Weave OpenAI Agents patcher returned False. "
            "Trying direct tracing processor registration fallback."
        )
        from agents.tracing import add_trace_processor

        add_trace_processor(WeaveTracingProcessor())
        _sdk_integration_fallback_registered = True
    except Exception as exc:  # pragma: no cover - defensive fail-open
        logger.warning(
            "Failed to enable Weave OpenAI Agents SDK integration. Continuing without it: %s",
            exc,
        )


def _safe_redact(redactor: Any, payload: Any, kind: str) -> Any | None:
    if redactor is None:
        return payload
    try:
        return redactor(payload)
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("Failed to redact %s payload. Dropping payload from trace: %s", kind, exc)
        return None


def _safe_serialize(payload: Any, kind: str) -> str | None:
    try:
        from ..utils import serialize_output

        return serialize_output(payload)
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("Failed to serialize %s payload. Dropping payload from trace: %s", kind, exc)
        return None


def _truncate(text: str, max_chars: int) -> str:
    if max_chars <= 0:
        return ""
    if len(text) <= max_chars:
        return text
    suffix = "...(truncated)"
    head = max_chars - len(suffix)
    if head <= 0:
        return text[:max_chars]
    return text[:head] + suffix


def prepare_input_payload(payload: Any) -> str | None:
    """Prepare input payload for trace attributes based on current config."""
    cfg = get_weave_config()
    if not cfg.log_input_payload:
        return None

    redacted = _safe_redact(cfg.redact_input, payload, "input")
    if redacted is None:
        return None

    serialized = _safe_serialize(redacted, "input")
    if serialized is None:
        return None

    return _truncate(serialized, cfg.max_payload_chars)


def prepare_output_payload(payload: Any) -> str | None:
    """Prepare output payload for trace attributes based on current config."""
    cfg = get_weave_config()
    if not cfg.log_output_payload:
        return None

    redacted = _safe_redact(cfg.redact_output, payload, "output")
    if redacted is None:
        return None

    serialized = _safe_serialize(redacted, "output")
    if serialized is None:
        return None

    return _truncate(serialized, cfg.max_payload_chars)


def disable_weave() -> None:
    """Force no-op adapter."""
    global _adapter, _config
    _config = WeaveConfig(enabled=False)
    _adapter = NoOpAdapter()


def enable_weave(config: WeaveConfig | None = None):
    """Enable Weave adapter when possible, otherwise fail-open to no-op.

    - If config.enabled is False: no-op adapter
    - If Weave import/init fails: warn + no-op adapter
    """
    global _adapter, _config
    _config = config if config is not None else WeaveConfig.from_env()

    if not _config.enabled:
        _adapter = NoOpAdapter()
        return _adapter

    try:
        from .weave_adapter import WeaveAdapter

        base_adapter = WeaveAdapter(_config)
        if _config.sample_rate < 1.0:
            base_adapter = _SamplingAdapter(base_adapter, _config.sample_rate)
        _adapter = _SafeAdapter(base_adapter)
        _enable_openai_agents_sdk_integration()
    except Exception as exc:  # pragma: no cover - defensive fail-open
        logger.warning("Failed to enable Weave adapter. Falling back to no-op: %s", exc)
        _adapter = NoOpAdapter()

    return _adapter
