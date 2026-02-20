---
name: weave-af-core-instrumentation
description: Implements W&B Weave instrumentation in AgenticFlow core paths (Runner, phase, ExecutionSpec, ChatKit correlation) with fail-open behavior. Use when coding Weave integration in AF runtime components.
---

# Weave AF Core Instrumentation

## Purpose

Implement W&B Weave tracing in AgenticFlow core without breaking existing behavior.

## Use This Skill When

- The user asks to implement Weave integration code
- Changes touch `Runner`, `phase`, `ExecutionSpec`, or ChatKit context
- Fail-open instrumentation is required

## Required Context

- `docs/weave-integration-spec.md`
- `docs/weave-integration-todo.md`
- Runtime files:
  - `src/agentic_flow/runner.py`
  - `src/agentic_flow/phase.py`
  - `src/agentic_flow/agent.py`
  - `src/agentic_flow/chatkit.py`

## Implementation Plan

1. **Add adapter layer first**
   - Create an observability adapter with:
     - enabled path (real Weave calls)
     - disabled/no-op path
   - Keep Weave optional.

2. **Instrument Runner root**
   - Start root trace at `Runner.__call__` entry.
   - Close with status on success/error.
   - Attach flow/session/thread attributes if available.

3. **Instrument phase spans**
   - Start phase span at `phase()` entry.
   - Record `label`, `share_context`, `persist`.
   - Close with `elapsed_ms` + status in `finally`.

4. **Instrument agent spans**
   - In `ExecutionSpec.execute()` and `execute_streaming()`, wrap execution.
   - Record modifier flags and `context_resolution`.
   - Preserve existing return values and exceptions.

5. **Add ChatKit correlation**
   - When ChatKit context exists, include `thread.id` and request metadata.

6. **Enforce fail-open**
   - Any observability failure logs warning only.
   - Never let trace failures fail core flow execution.

## Coding Rules

- Keep behavior parity when observability is off.
- Avoid duplicating business logic in instrumentation wrappers.
- Use `try/finally` for span closure guarantees.
- Keep instrumentation minimal and deterministic.

## Verification Checklist

- [ ] Weave disabled: AF behavior unchanged
- [ ] Weave enabled: root/phase/agent hierarchy appears
- [ ] `.isolated()` recorded as isolated context path
- [ ] `phase(persist=True)` metadata is captured
- [ ] ChatKit run contains thread correlation attributes
- [ ] Observability exception does not break flow execution

## Output Expectations

When applying this skill, return:

1. Changed files and why
2. Behavioral compatibility notes
3. What was validated (tests/manual checks)
4. Remaining gaps vs spec
