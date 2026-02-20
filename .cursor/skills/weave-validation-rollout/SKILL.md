---
name: weave-validation-rollout
description: Plans and executes validation, documentation, and staged rollout for W&B Weave integration in AgenticFlow. Use when finalizing integration quality gates and release readiness.
---

# Weave Validation and Rollout

## Purpose

Ensure Weave integration is provably safe and useful before release.

## Use This Skill When

- The user asks to validate Weave integration quality
- Tests/docs/examples for observability are missing
- A staged release plan is needed

## Required Context

- `docs/weave-integration-spec.md`
- `docs/weave-integration-todo.md`
- Existing test suite under `tests/`
- Existing docs under `docs/en/`

## Workflow

1. **Build validation matrix**
   - Disabled mode parity
   - Enabled mode hierarchy (root/phase/agent)
   - Context resolution branches
   - Failure isolation and privacy checks

2. **Implement critical tests first**
   - No-op behavior without Weave
   - Fail-open when tracing raises
   - `.isolated()` and `phase(persist=True)` semantics preserved
   - ChatKit correlation when context is present

3. **Add docs and runnable examples**
   - Quick start (enable Weave + first trace)
   - Safety config (redaction, payload limit, sampling)
   - Troubleshooting section

4. **Define rollout gates**
   - Gate 1: local tests green
   - Gate 2: sample app smoke test
   - Gate 3: optional beta usage feedback

5. **Publish release notes**
   - Opt-in behavior
   - Backward compatibility
   - Known limits

## Release Readiness Checklist

- [ ] P0 tests complete and passing
- [ ] Docs include quick start + safety defaults
- [ ] MVP value statement is demonstrable
- [ ] No regression in non-Weave usage path

## Output Template

```markdown
# Validation & Rollout Report

## Scope Covered
- ...

## Test Results
- ...

## Docs/Examples Added
- ...

## Rollout Decision
- Ready / Not ready

## Risks and Mitigations
- ...
```

## Guardrails

- Do not ship based only on happy-path demos.
- Do not skip disabled-mode compatibility checks.
- Do not treat observability failures as acceptable if they leak sensitive data.
