# W&B Weave Examples

This page explains what W&B Weave solves, what becomes observable in AgenticFlow,
how to start quickly, and exactly what changed in AgenticFlow to support it.

## What problem Weave solves

[W&B Weave](https://docs.wandb.ai/weave) is an observability layer for LLM systems.
It helps you inspect runs, compare behavior over time, and debug multi-step agent workflows.

For OpenAI Agents SDK specifically, see:
- [OpenAI Agents SDK integration guide](https://docs.wandb.ai/weave/guides/integrations/openai_agents)

In practice, Weave gives you:
- trace trees for each request
- visibility into model/tool/handoff behavior
- operation-level metrics and metadata for debugging and quality reviews

## What becomes visible in AgenticFlow

### AgenticFlow-level spans

When Weave is enabled, AgenticFlow emits structural spans for your workflow:

| Span | What it represents | Why it helps |
|:--|:--|:--|
| `af.flow.run` | Full flow execution | End-to-end latency and failure boundary |
| `af.phase` | Each `async with af.phase(...)` block | Stage-level timing and phase boundaries |
| `af.agent.execute` | Each agent execution spec | Per-agent behavior, context path, and modifiers |
| `af.chatkit.run` | ChatKit request lifecycle | Correlate UI thread/request with backend traces |

### OpenAI Agents SDK-level spans

AgenticFlow also enables Weave's OpenAI Agents SDK integration, so SDK-native spans
are captured in the same project. Most importantly for your question:

- `openai_agent_function` appears when a function tool is actually called

You may also see:
- `openai_agent_trace`
- `openai_agent_agent`
- `openai.responses.create`

### Correlation and controls

- `af.chatkit.thread_id` and `af.chatkit.request_id` (when available) are attached for ChatKit flows
- `AF_WEAVE_SAMPLE_RATE` controls high-frequency span sampling (`af.agent.execute`)
- payload logging is optional and controlled with:
  - `AF_WEAVE_LOG_INPUT_PAYLOAD`
  - `AF_WEAVE_LOG_OUTPUT_PAYLOAD`
  - `AF_WEAVE_MAX_PAYLOAD_CHARS`

## How to start

### 1) Set environment variables

```bash
AF_WEAVE_ENABLED=true
AF_WEAVE_PROJECT=my-entity/my-project
```

Optional:

```bash
AF_WEAVE_SAMPLE_RATE=1.0
AF_WEAVE_LOG_INPUT_PAYLOAD=false
AF_WEAVE_LOG_OUTPUT_PAYLOAD=false
AF_WEAVE_MAX_PAYLOAD_CHARS=2000
```

### 2) Enable Weave once at startup

```python
from agentic_flow.observability import WeaveConfig, enable_weave

enable_weave(WeaveConfig.from_env())
```

### 3) Run the example with tools + sample questions

```bash
uv run python docs/examples/agenticflow_flow_weave.py
```

This example includes:
- multiple `@function_tool` tools
- `EXAMPLE_QUESTION`
- real `Runner` execution
- Weave-enabled tracing

```python
--8<-- "docs/examples/agenticflow_flow_weave.py"
```

### 4) Visualization example

This screenshot shows how one `af.flow.turn` appears in Weave, including child
calls for planner/researcher/responder and model/tool operations.

![Weave trace visualization example](weave-visualization-example.png)

### 5) Validate that tool calls are visible

In Weave, confirm that recent traces include:
- `openai_agent_function` (tool invocation)

If this does not appear, first verify that your prompt/instructions actually force a tool call.

## What changed in AgenticFlow (concrete implementation)

### New observability module

AgenticFlow added an observability layer under `src/agentic_flow/observability/`:

| File | Role |
|:--|:--|
| `config.py` | Environment-driven `WeaveConfig` parsing |
| `manager.py` | Global enable/disable, safe wrappers, sampling, SDK integration bootstrap |
| `weave_adapter.py` | Weave-backed adapter implementation |
| `noop.py` | No-op adapter/span when observability is disabled |
| `base.py` | Adapter/span protocol contracts |

### Runtime instrumentation points

These core execution paths now emit AF spans:
- `src/agentic_flow/runner.py`
- `src/agentic_flow/phase.py`
- `src/agentic_flow/agent.py`
- `src/agentic_flow/chatkit.py`

### OpenAI Agents SDK integration behavior

At `enable_weave()` time, AgenticFlow:
1. attempts `get_openai_agents_patcher().attempt_patch()`
2. if that returns `False`, it falls back to direct processor registration
3. remains fail-open (application execution continues even if observability fails)

This is specifically to reduce silent failure cases where tool-level spans would otherwise
not be captured.
