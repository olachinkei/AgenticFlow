"""Observability entry points.

Public API decision for M1:
- expose enable_weave/disable_weave and WeaveConfig via submodule import
  (`from agentic_flow.observability import ...`)
- do not pollute top-level `agentic_flow` namespace yet
"""

from .config import WeaveConfig
from .manager import (
    disable_weave,
    enable_weave,
    get_observability_adapter,
    get_weave_config,
    prepare_input_payload,
    prepare_output_payload,
)
from .noop import NoOpAdapter, NoOpSpan

__all__ = [
    "WeaveConfig",
    "enable_weave",
    "disable_weave",
    "get_weave_config",
    "get_observability_adapter",
    "prepare_input_payload",
    "prepare_output_payload",
    "NoOpAdapter",
    "NoOpSpan",
]
