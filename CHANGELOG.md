# Changelog

All notable changes to this project are documented in this file.

The format is based on Keep a Changelog and this project follows Semantic Versioning.

## [Unreleased]

### Added

- Optional Weave observability under `agentic_flow.observability`:
  - no-op adapter and fail-open manager
  - root span: `af.flow.run`
  - phase span: `af.phase`
  - agent span: `af.agent.execute`
  - ChatKit correlation attributes: `af.chatkit.thread_id`, `af.chatkit.request_id`
  - data hygiene controls: `redact_input`, `redact_output`, payload-size caps, payload logging flags
  - sampling support with high-frequency-only policy (`af.agent.execute`)
- Weave guides and examples:
  - `docs/en/guides/weave.md` (single consolidated integration guide)
  - minimal CLI and ChatKit samples with Weave enabled
- Regression tests for observability behavior:
  - no-op mode
  - enabled root/phase/agent traces
  - context resolution and modifiers (`.silent()`, `.isolated()`)
  - sampling behavior
  - failure isolation (observability errors do not break flow execution)

### Changed

- Observability remains opt-in (`enabled=False` by default) and introduces no behavior change for existing users when disabled.
- Release planning for the Weave integration is treated as a minor release target because changes are additive and backward compatible.
- Agent execution now auto-populates OpenAI SDK `RunConfig.workflow_name` from the AF agent name when not explicitly set (or when left at the SDK default `"Agent workflow"`), using the `<agent>.run` pattern (for example, `planner.run`).
- Existing explicit `run_config.workflow_name` values continue to take precedence when users provide a custom non-default name.
- `docs/examples/agenticflow_flow_weave.py` now relies on the core runtime behavior for trace naming instead of injecting per-agent `RunConfig` in example code.

### Removed

- Removed `docs/examples/multi_agent_weave.py` to keep the Weave examples focused on a single maintained flow sample.
