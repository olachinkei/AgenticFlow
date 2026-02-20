---
name: weave-privacy-sampling
description: Defines and implements privacy controls for W&B Weave integration (redaction, payload limits, sampling, safe defaults). Use when handling sensitive data or cost-volume control in AF observability.
---

# Weave Privacy and Sampling

## Purpose

Make Weave integration safe for production by enforcing redaction, payload boundaries, and sampling.

## Use This Skill When

- The user asks about PII/security in traces
- Input/output payload logging policy is needed
- Sampling or trace volume controls must be added

## Required Context

- `docs/weave-integration-spec.md` (privacy + config sections)
- `docs/weave-integration-todo.md` (M6/M7)

## Workflow

1. **Classify data before coding**
   - Safe metadata: labels, durations, flags, statuses
   - Sensitive content: prompts, outputs, tool arguments, secrets

2. **Set safe defaults**
   - Default to metadata-only logging
   - Disable raw prompt/output capture unless explicitly enabled

3. **Add redaction hooks**
   - `redact_input(payload) -> payload`
   - `redact_output(payload) -> payload`
   - Ensure deterministic behavior and explicit test cases

4. **Apply payload limits**
   - Truncate long fields with configured char limits
   - Avoid unbounded nested dumps

5. **Implement sampling**
   - Configurable `sample_rate` (0.0–1.0)
   - Deterministic policy documented (random/hash-based)

6. **Fail safely**
   - Redaction/sampling errors should not break core flow execution
   - Log warning with minimal leakage

## Output Template

```markdown
# Privacy & Sampling Decision

## Default Policy
- ...

## Redaction Rules
- ...

## Payload Limits
- ...

## Sampling Strategy
- ...

## Tests Added
- ...

## Residual Risks
- ...
```

## Validation Checklist

- [ ] Secrets are never present in trace by default
- [ ] Redaction hooks are covered by tests
- [ ] Payload limit works for long prompt/output fields
- [ ] sample_rate=0 disables tracing
- [ ] sample_rate=1 preserves full tracing path

## Guardrails

- Do not claim security guarantees without tests.
- Do not silently change default logging policy without documentation.
