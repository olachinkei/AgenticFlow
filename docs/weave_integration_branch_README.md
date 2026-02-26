# weave_integration branch — proposal summary

Branch **`weave_integration`** is prepared locally as a proposal for W&B Weave observability support. It is **not** pushed yet (push requires write access to `daiichisankyo/AgenticFlow`).

## What’s in the branch

- **Observability layer**: Pluggable adapter (Weave + no-op), config via environment variables.
- **Instrumentation**: Spans for `af.flow.run`, `af.phase`, `af.agent.execute`, `af.chatkit.run`.
- **Docs**: Weave guide, example script, nav/index updates.
- **Tests**: No-op adapter behavior.
- Spec/todo content folded into the guide; CHANGELOG and samples updated.

Weave remains optional (no new default dependencies). Enable via `AF_WEAVE_ENABLED` and Weave project URL.

## Commit message (used on the branch)

```
feat(observability): W&B Weave integration (proposal)

Add optional observability layer for flow, phase, and agent execution.

- observability: pluggable adapter (Weave + no-op), config via env
- Instrumentation: af.flow.run, af.phase, af.agent.execute, af.chatkit.run
- Docs: weave guide, example script, nav and index updates
- Tests: no-op adapter behavior
- Spec/todo docs moved into guide; CHANGELOG and samples updated

Weave is optional; no new default dependencies. Enable via
AF_WEAVE_ENABLED and Weave project URL.
```

## How to push to the upstream repo (when you have access)

From the repo root:

```bash
git checkout weave_integration
git push -u origin weave_integration
```

No Pull Request is required for this step; the branch alone serves as the proposal.

## If you use a fork

If you push to your fork instead:

```bash
git push -u <your-fork-remote> weave_integration
```

A maintainer with access to `daiichisankyo/AgenticFlow` can then pull from your fork and push the branch to the upstream repo, or you can open a PR later if desired.
