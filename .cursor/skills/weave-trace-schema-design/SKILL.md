---
name: weave-trace-schema-design
description: Designs W&B Weave trace schema for AgenticFlow with value-first outcomes, root/phase/agent hierarchy, and clear attribute contracts. Use when planning Weave observability, defining trace fields, or reviewing schema changes.
---

# Weave Trace Schema Design

## Purpose

Create or review a **stable trace schema** for AgenticFlow's W&B Weave integration so failures and latency can be diagnosed quickly.

## Use This Skill When

- The user asks to design or revise Weave integration specs
- Root/phase/agent span fields must be defined or changed
- Attribute naming, payload policy, or acceptance criteria are unclear

## Required Context

- `docs/weave-integration-spec.md`
- `docs/weave-integration-todo.md`
- Current code touchpoints:
  - `src/agentic_flow/runner.py`
  - `src/agentic_flow/phase.py`
  - `src/agentic_flow/agent.py`
  - `src/agentic_flow/chatkit.py`

## Workflow

1. **Restate value first**
   - Identify target outcomes (debuggability, production safety, ops insight).
   - State how schema decisions improve those outcomes.

2. **Define span hierarchy**
   - Root span: flow run (`Runner.__call__`)
   - Child span: phase block (`phase()`)
   - Child span: agent execution (`ExecutionSpec.execute*`)

3. **Classify fields**
   - Mandatory: required for diagnosis and correlation
   - Optional: useful but expensive or sensitive
   - Forbidden by default: raw secrets/PII

4. **Set naming rules**
   - Use consistent prefixing (for example `af.*`)
   - Avoid duplicate synonyms
   - Keep enum values finite and explicit

5. **Map to resolution logic**
   - Include context resolution labels:
     - `isolated`
     - `phase_shared`
     - `phase_readonly`
     - `global_session`

6. **Define acceptance checks**
   - Every run has root span
   - Every phase span contains label + elapsed + status
   - Every agent span contains modifiers + status

7. **Document open questions**
   - Double tracing with SDK
   - Payload retention depth
   - Default sample rate

## Output Template

Use this format when producing a schema proposal:

```markdown
# Weave Trace Schema Proposal

## Value Outcomes
- ...

## Span Hierarchy
- Root: ...
- Phase: ...
- Agent: ...

## Mandatory Attributes
| Span | Attribute | Type | Why |
|------|-----------|------|-----|
| ...  | ...       | ...  | ... |

## Optional Attributes
- ...

## Privacy Rules
- ...

## Acceptance Criteria
- ...

## Open Questions
- ...
```

## Guardrails

- Do not require Weave as mandatory dependency.
- Do not change AF runtime semantics while designing schema.
- Prefer concise schema over exhaustive payload logging.
