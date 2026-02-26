"""M1 observability foundation tests (no-op + fail-open)."""

from __future__ import annotations

import importlib
import sys
from contextlib import contextmanager
from types import ModuleType, SimpleNamespace

import pytest

from agentic_flow import Agent, Runner, phase
from agentic_flow.chatkit import run_with_chatkit_context
from agentic_flow.observability import (
    NoOpAdapter,
    NoOpSpan,
    WeaveConfig,
    disable_weave,
    enable_weave,
    get_observability_adapter,
    get_weave_config,
)


@pytest.fixture(autouse=True)
def reset_observability_state():
    disable_weave()
    yield
    disable_weave()


def test_default_adapter_is_noop():
    adapter = get_observability_adapter()
    assert isinstance(adapter, NoOpAdapter)
    assert adapter.enabled is False


def test_noop_span_methods_do_not_raise():
    adapter = get_observability_adapter()
    with adapter.span("test.span", request_id="req_1") as span:
        assert isinstance(span, NoOpSpan)
        span.set_attr("k", "v")
        span.add_event("event", step=1)
        span.finish(status="success")


def test_enable_weave_disabled_keeps_noop():
    adapter = enable_weave(WeaveConfig(enabled=False, project="entity/project"))
    assert isinstance(adapter, NoOpAdapter)
    assert get_weave_config().enabled is False


def test_weave_config_from_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("AF_WEAVE_ENABLED", "true")
    monkeypatch.setenv("AF_WEAVE_PROJECT", "entity/project")
    monkeypatch.setenv("AF_WEAVE_SAMPLE_RATE", "0.25")
    monkeypatch.setenv("AF_WEAVE_MAX_PAYLOAD_CHARS", "1024")
    monkeypatch.setenv("AF_WEAVE_LOG_INPUT_PAYLOAD", "1")
    monkeypatch.setenv("AF_WEAVE_LOG_OUTPUT_PAYLOAD", "yes")

    cfg = WeaveConfig.from_env()
    assert cfg.enabled is True
    assert cfg.project == "entity/project"
    assert cfg.sample_rate == 0.25
    assert cfg.max_payload_chars == 1024
    assert cfg.log_input_payload is True
    assert cfg.log_output_payload is True


def test_enable_weave_fail_open_on_import_error(monkeypatch: pytest.MonkeyPatch):
    from agentic_flow.observability import weave_adapter

    real_import = weave_adapter.importlib.import_module

    def fake_import(name: str):
        if name == "weave":
            raise ModuleNotFoundError("No module named 'weave'")
        return real_import(name)

    monkeypatch.setattr(weave_adapter.importlib, "import_module", fake_import)

    adapter = enable_weave(WeaveConfig(enabled=True, project="entity/project"))
    assert isinstance(adapter, NoOpAdapter)
    assert adapter.enabled is False


def test_enable_openai_agents_sdk_integration_uses_fallback_once(
    monkeypatch: pytest.MonkeyPatch,
):
    import agentic_flow.observability.manager as manager_module

    calls = {"patch": 0, "add": 0}

    class FakePatcher:
        def attempt_patch(self) -> bool:
            calls["patch"] += 1
            return False

    class FakeProcessor:
        pass

    fake_weave_module = ModuleType("weave.integrations.openai_agents.openai_agents")
    fake_weave_module.get_openai_agents_patcher = lambda: FakePatcher()
    fake_weave_module.WeaveTracingProcessor = FakeProcessor

    fake_agents_tracing_module = ModuleType("agents.tracing")

    def fake_add_trace_processor(processor):
        calls["add"] += 1
        calls["processor"] = processor

    fake_agents_tracing_module.add_trace_processor = fake_add_trace_processor

    monkeypatch.setitem(
        sys.modules, "weave.integrations.openai_agents.openai_agents", fake_weave_module
    )
    monkeypatch.setitem(sys.modules, "agents.tracing", fake_agents_tracing_module)
    monkeypatch.setattr(
        manager_module, "_sdk_integration_fallback_registered", False, raising=False
    )

    manager_module._enable_openai_agents_sdk_integration()
    manager_module._enable_openai_agents_sdk_integration()

    assert calls["patch"] == 1
    assert calls["add"] == 1
    assert isinstance(calls["processor"], FakeProcessor)


def test_enable_weave_uses_backend_adapter_when_available(monkeypatch: pytest.MonkeyPatch):
    from agentic_flow.observability import weave_adapter

    class FakeAdapter:
        enabled = True
        instances: list["FakeAdapter"] = []

        def __init__(self, config: WeaveConfig):
            self.config = config
            self.calls: list[tuple[str, dict]] = []
            self.__class__.instances.append(self)

        @contextmanager
        def span(self, name: str, **attrs):
            self.calls.append((name, dict(attrs)))
            yield object()

    monkeypatch.setattr(weave_adapter, "WeaveAdapter", FakeAdapter)

    adapter = enable_weave(WeaveConfig(enabled=True, project="entity/project"))
    assert adapter.enabled is True
    with adapter.span("af.flow.run", test_attr=True):
        pass

    fake = FakeAdapter.instances[-1]
    assert fake.calls[0][0] == "af.flow.run"
    assert fake.calls[0][1].get("test_attr") is True


def test_enable_weave_sampling_thins_high_frequency_spans(monkeypatch: pytest.MonkeyPatch):
    import agentic_flow.observability.manager as manager_module
    from agentic_flow.observability import weave_adapter

    class FakeAdapter:
        enabled = True
        instances: list["FakeAdapter"] = []

        def __init__(self, config: WeaveConfig):
            self.config = config
            self.calls: list[tuple[str, dict]] = []
            self.__class__.instances.append(self)

        @contextmanager
        def span(self, name: str, **attrs):
            self.calls.append((name, dict(attrs)))
            yield object()

    monkeypatch.setattr(weave_adapter, "WeaveAdapter", FakeAdapter)

    # sample_rate=0.5 and random=0.9 -> drop high-frequency span.
    monkeypatch.setattr(manager_module.random, "random", lambda: 0.9)
    adapter = enable_weave(
        WeaveConfig(enabled=True, project="entity/project", sample_rate=0.5)
    )

    with adapter.span("af.agent.execute") as span:
        assert isinstance(span, NoOpSpan)

    with adapter.span("af.flow.run"):
        pass

    fake = FakeAdapter.instances[-1]
    assert [name for name, _attrs in fake.calls] == ["af.flow.run"]


def test_enable_weave_sampling_adds_sampling_attrs_on_sampled_spans(
    monkeypatch: pytest.MonkeyPatch,
):
    import agentic_flow.observability.manager as manager_module
    from agentic_flow.observability import weave_adapter

    class FakeAdapter:
        enabled = True
        last_attrs: dict | None = None

        def __init__(self, config: WeaveConfig):
            self.config = config

        @contextmanager
        def span(self, name: str, **attrs):
            self.__class__.last_attrs = dict(attrs)
            yield object()

    monkeypatch.setattr(weave_adapter, "WeaveAdapter", FakeAdapter)
    monkeypatch.setattr(manager_module.random, "random", lambda: 0.1)

    adapter = enable_weave(
        WeaveConfig(enabled=True, project="entity/project", sample_rate=0.5)
    )
    with adapter.span("af.agent.execute", foo="bar"):
        pass

    assert FakeAdapter.last_attrs is not None
    assert FakeAdapter.last_attrs.get("foo") == "bar"
    assert FakeAdapter.last_attrs.get("af.sampling.rate") == 0.5
    assert FakeAdapter.last_attrs.get("af.sampling.policy") == "high_frequency_only"


@pytest.mark.asyncio
async def test_weave_enabled_records_root_phase_and_agent_spans(
    monkeypatch: pytest.MonkeyPatch,
):
    import agentic_flow.agent as agent_module
    from agentic_flow.observability import weave_adapter

    class FakeAdapter:
        enabled = True
        instances: list["FakeAdapter"] = []

        def __init__(self, config: WeaveConfig):
            self.config = config
            self.spans: list[_RecordingSpan] = []
            self.__class__.instances.append(self)

        @contextmanager
        def span(self, name: str, **attrs):
            span = _RecordingSpan(name=name, attrs=dict(attrs))
            self.spans.append(span)
            yield span

    monkeypatch.setattr(weave_adapter, "WeaveAdapter", FakeAdapter)

    async def fake_run(_sdk_agent, _input_data, **_kwargs):
        return _FakeRunResult("ok")

    monkeypatch.setattr(agent_module.Runner, "run", fake_run)
    enable_weave(WeaveConfig(enabled=True, project="entity/project", sample_rate=1.0))

    assistant = Agent(name="assistant", instructions="Reply OK.", model="gpt-5.2")

    async def flow(msg: str) -> str:
        async with phase("Research"):
            return await assistant(msg).execute()

    runner = Runner(flow=flow)
    result = await runner("hello")

    assert result == "ok"
    fake = FakeAdapter.instances[-1]
    names = [span.name for span in fake.spans]
    assert "af.flow.run" in names
    assert "af.phase" in names
    assert "af.agent.execute" in names


@pytest.mark.asyncio
async def test_weave_runtime_span_error_does_not_break_flow(monkeypatch: pytest.MonkeyPatch):
    from agentic_flow.observability import weave_adapter

    class BrokenAdapter:
        enabled = True

        def __init__(self, config: WeaveConfig):
            self.config = config

        @contextmanager
        def span(self, name: str, **attrs):
            raise RuntimeError("weave span failed")
            yield object()

    monkeypatch.setattr(weave_adapter, "WeaveAdapter", BrokenAdapter)
    enable_weave(WeaveConfig(enabled=True, project="entity/project"))

    async def flow(msg: str) -> str:
        return f"ok:{msg}"

    runner = Runner(flow=flow)
    result = await runner("hello")
    assert result == "ok:hello"


class _RecordingSpan:
    def __init__(self, name: str, attrs: dict):
        self.name = name
        self.attrs = attrs
        self.finishes: list[dict] = []

    def set_attr(self, key: str, value):
        self.attrs[key] = value

    def add_event(self, name: str, **attrs):
        return None

    def finish(self, status: str = "success", error: Exception | None = None):
        self.finishes.append({"status": status, "error": error})


class _RecordingAdapter:
    enabled = True

    def __init__(self):
        self.spans: list[_RecordingSpan] = []

    @contextmanager
    def span(self, name: str, **attrs):
        span = _RecordingSpan(name=name, attrs=dict(attrs))
        self.spans.append(span)
        yield span


class _FakeRunResult:
    def __init__(self, final_output: str):
        self.final_output = final_output


class _FakeStreamResult:
    def __init__(self, final_output: str, events: list | None = None):
        self.final_output = final_output
        self._events = events or []

    async def stream_events(self):
        for event in self._events:
            yield event


@pytest.mark.asyncio
async def test_runner_creates_root_span_with_success_status(monkeypatch: pytest.MonkeyPatch):
    import agentic_flow.runner as runner_module

    adapter = _RecordingAdapter()
    monkeypatch.setattr(runner_module, "get_observability_adapter", lambda: adapter)

    class SessionStub:
        session_id = "session_123"

    async def flow(msg: str) -> str:
        return f"ok:{msg}"

    runner = Runner(flow=flow, session=SessionStub())
    result = await runner("hello")

    assert result == "ok:hello"
    assert len(adapter.spans) == 1

    span = adapter.spans[0]
    assert span.name == "af.flow.run"
    assert span.attrs.get("af.flow.name") == "flow"
    assert span.attrs.get("af.session.id") == "session_123"
    assert span.finishes == [{"status": "success", "error": None}]


@pytest.mark.asyncio
async def test_runner_marks_root_span_error_on_failure(monkeypatch: pytest.MonkeyPatch):
    import agentic_flow.runner as runner_module

    adapter = _RecordingAdapter()
    monkeypatch.setattr(runner_module, "get_observability_adapter", lambda: adapter)

    async def failing_flow(msg: str) -> str:
        raise RuntimeError("boom")

    runner = Runner(flow=failing_flow)

    with pytest.raises(RuntimeError, match="boom"):
        await runner("hello")

    assert len(adapter.spans) == 1
    span = adapter.spans[0]
    assert span.name == "af.flow.run"
    assert span.attrs.get("af.flow.name") == "failing_flow"
    assert span.attrs.get("af.session.id") is None
    assert len(span.finishes) == 1
    assert span.finishes[0]["status"] == "error"
    assert isinstance(span.finishes[0]["error"], RuntimeError)


@pytest.mark.asyncio
async def test_phase_creates_span_with_success_metadata(monkeypatch: pytest.MonkeyPatch):
    phase_module = importlib.import_module("agentic_flow.phase")

    adapter = _RecordingAdapter()
    monkeypatch.setattr(phase_module, "get_observability_adapter", lambda: adapter)

    async with phase("Research", share_context=False, persist=True):
        pass

    assert len(adapter.spans) == 1
    span = adapter.spans[0]
    assert span.name == "af.phase"
    assert span.attrs.get("af.phase.label") == "Research"
    assert span.attrs.get("af.phase.persist") is True
    assert span.attrs.get("af.phase.share_context") is False
    assert isinstance(span.attrs.get("af.phase.elapsed_ms"), int)
    assert span.attrs.get("af.phase.status") == "success"
    assert span.finishes == [{"status": "success", "error": None}]


@pytest.mark.asyncio
async def test_phase_marks_span_error_when_exception_occurs(monkeypatch: pytest.MonkeyPatch):
    phase_module = importlib.import_module("agentic_flow.phase")

    adapter = _RecordingAdapter()
    monkeypatch.setattr(phase_module, "get_observability_adapter", lambda: adapter)

    with pytest.raises(ValueError, match="phase failed"):
        async with phase("BrokenPhase"):
            raise ValueError("phase failed")

    assert len(adapter.spans) == 1
    span = adapter.spans[0]
    assert span.name == "af.phase"
    assert span.attrs.get("af.phase.label") == "BrokenPhase"
    assert span.attrs.get("af.phase.status") == "error"
    assert isinstance(span.attrs.get("af.phase.elapsed_ms"), int)
    assert len(span.finishes) == 1
    assert span.finishes[0]["status"] == "error"
    assert isinstance(span.finishes[0]["error"], ValueError)


@pytest.mark.asyncio
async def test_executionspec_non_streaming_records_agent_trace(monkeypatch: pytest.MonkeyPatch):
    import agentic_flow.agent as agent_module

    adapter = _RecordingAdapter()
    monkeypatch.setattr(agent_module, "get_observability_adapter", lambda: adapter)

    async def fake_run(_sdk_agent, _input_data, **_kwargs):
        return _FakeRunResult("ok")

    monkeypatch.setattr(agent_module.Runner, "run", fake_run)

    assistant = Agent(name="assistant", instructions="Reply OK.", model="gpt-5.2")
    spec = assistant("hello").max_turns(3)
    result = await spec.execute()

    assert result == "ok"
    assert len(adapter.spans) == 1
    span = adapter.spans[0]
    assert span.name == "af.agent.execute"
    assert span.attrs.get("af.agent.name") == "assistant"
    assert span.attrs.get("af.exec.streaming") is False
    assert span.attrs.get("af.exec.silent") is False
    assert span.attrs.get("af.exec.isolated") is False
    assert span.attrs.get("af.exec.max_turns") == 3
    assert span.attrs.get("af.exec.context_resolution") == "global_session"
    assert span.attrs.get("af.exec.status") == "success"
    assert isinstance(span.attrs.get("af.exec.elapsed_ms"), int)
    assert span.finishes == [{"status": "success", "error": None}]


@pytest.mark.asyncio
async def test_executionspec_default_run_config_uses_agent_name(monkeypatch: pytest.MonkeyPatch):
    import agentic_flow.agent as agent_module

    captured: dict[str, object] = {}

    async def fake_run(_sdk_agent, _input_data, **kwargs):
        captured["run_config"] = kwargs.get("run_config")
        return _FakeRunResult("ok")

    monkeypatch.setattr(agent_module.Runner, "run", fake_run)

    assistant = Agent(name="planner", instructions="Reply OK.", model="gpt-5.2")
    await assistant("hello").execute()

    run_config = captured.get("run_config")
    assert run_config is not None
    assert getattr(run_config, "workflow_name", None) == "planner.run"


@pytest.mark.asyncio
async def test_executionspec_streaming_default_run_config_uses_agent_name(
    monkeypatch: pytest.MonkeyPatch,
):
    import agentic_flow.agent as agent_module

    captured: dict[str, object] = {}

    def fake_run_streamed(_sdk_agent, _input_data, **kwargs):
        captured["run_config"] = kwargs.get("run_config")
        return _FakeStreamResult("stream-ok")

    monkeypatch.setattr(agent_module.Runner, "run_streamed", fake_run_streamed)

    assistant = Agent(name="researcher", instructions="Reply OK.", model="gpt-5.2")
    await assistant("hello").stream().execute()

    run_config = captured.get("run_config")
    assert run_config is not None
    assert getattr(run_config, "workflow_name", None) == "researcher.run"


@pytest.mark.asyncio
async def test_executionspec_preserves_explicit_workflow_name(monkeypatch: pytest.MonkeyPatch):
    import agentic_flow.agent as agent_module
    from agents import RunConfig

    captured: dict[str, object] = {}

    async def fake_run(_sdk_agent, _input_data, **kwargs):
        captured["run_config"] = kwargs.get("run_config")
        return _FakeRunResult("ok")

    monkeypatch.setattr(agent_module.Runner, "run", fake_run)

    assistant = Agent(name="assistant", instructions="Reply OK.", model="gpt-5.2")
    await assistant("hello").run_config(RunConfig(workflow_name="custom-workflow")).execute()

    run_config = captured.get("run_config")
    assert run_config is not None
    assert getattr(run_config, "workflow_name", None) == "custom-workflow"


@pytest.mark.asyncio
async def test_executionspec_overrides_default_workflow_name_when_run_config_passed(
    monkeypatch: pytest.MonkeyPatch,
):
    import agentic_flow.agent as agent_module
    from agents import RunConfig

    captured: dict[str, object] = {}

    async def fake_run(_sdk_agent, _input_data, **kwargs):
        captured["run_config"] = kwargs.get("run_config")
        return _FakeRunResult("ok")

    monkeypatch.setattr(agent_module.Runner, "run", fake_run)

    assistant = Agent(name="assistant", instructions="Reply OK.", model="gpt-5.2")
    await assistant("hello").run_config(
        RunConfig(workflow_name="Agent workflow", tracing_disabled=True)
    ).execute()

    run_config = captured.get("run_config")
    assert run_config is not None
    assert getattr(run_config, "workflow_name", None) == "assistant.run"
    assert getattr(run_config, "tracing_disabled", None) is True


@pytest.mark.asyncio
async def test_executionspec_streaming_isolated_records_modifier_attrs(
    monkeypatch: pytest.MonkeyPatch,
):
    import agentic_flow.agent as agent_module

    adapter = _RecordingAdapter()
    monkeypatch.setattr(agent_module, "get_observability_adapter", lambda: adapter)

    def fake_run_streamed(_sdk_agent, _input_data, **_kwargs):
        return _FakeStreamResult("stream-ok")

    monkeypatch.setattr(agent_module.Runner, "run_streamed", fake_run_streamed)

    assistant = Agent(name="assistant", instructions="Reply OK.", model="gpt-5.2")
    spec = assistant("hello").stream().silent().isolated().max_turns(5)
    result = await spec.execute()

    assert result == "stream-ok"
    assert len(adapter.spans) == 1
    span = adapter.spans[0]
    assert span.attrs.get("af.exec.streaming") is True
    assert span.attrs.get("af.exec.silent") is True
    assert span.attrs.get("af.exec.isolated") is True
    assert span.attrs.get("af.exec.max_turns") == 5
    assert span.attrs.get("af.exec.context_resolution") == "isolated"
    assert span.attrs.get("af.exec.status") == "success"


@pytest.mark.asyncio
async def test_executionspec_silent_streaming_executes_without_handler_events(
    monkeypatch: pytest.MonkeyPatch,
):
    import agentic_flow.agent as agent_module

    observed_events: list = []

    def handler(event):
        observed_events.append(event)

    def fake_run_streamed(_sdk_agent, _input_data, **_kwargs):
        return _FakeStreamResult("silent-ok", events=[{"delta": "a"}, {"delta": "b"}])

    monkeypatch.setattr(agent_module.Runner, "run_streamed", fake_run_streamed)
    token = agent_module.current_handler.set(handler)
    try:
        assistant = Agent(name="assistant", instructions="Reply OK.", model="gpt-5.2")
        result = await assistant("hello").stream().silent().execute()
    finally:
        agent_module.current_handler.reset(token)

    assert result == "silent-ok"
    assert observed_events == []


@pytest.mark.asyncio
async def test_executionspec_isolated_does_not_use_current_session(monkeypatch: pytest.MonkeyPatch):
    import agentic_flow.agent as agent_module

    captured: dict = {}

    async def fake_run(_sdk_agent, input_data, **kwargs):
        captured["input_data"] = input_data
        captured["session"] = kwargs.get("session")
        return _FakeRunResult("isolated-ok")

    monkeypatch.setattr(agent_module.Runner, "run", fake_run)

    class SessionStub:
        session_id = "session_abc"

    token = agent_module.current_session.set(SessionStub())
    try:
        assistant = Agent(name="assistant", instructions="Reply OK.", model="gpt-5.2")
        result = await assistant("hello").isolated().execute()
    finally:
        agent_module.current_session.reset(token)

    assert result == "isolated-ok"
    assert captured["input_data"] == "hello"
    assert captured["session"] is None


@pytest.mark.asyncio
async def test_executionspec_records_phase_shared_context_resolution(
    monkeypatch: pytest.MonkeyPatch,
):
    import importlib

    import agentic_flow.agent as agent_module

    phase_module = importlib.import_module("agentic_flow.phase")
    adapter = _RecordingAdapter()
    monkeypatch.setattr(agent_module, "get_observability_adapter", lambda: adapter)
    monkeypatch.setattr(phase_module, "get_observability_adapter", lambda: NoOpAdapter())

    async def fake_run(_sdk_agent, _input_data, **_kwargs):
        return _FakeRunResult("phase-shared-ok")

    monkeypatch.setattr(agent_module.Runner, "run", fake_run)

    assistant = Agent(name="assistant", instructions="Reply OK.", model="gpt-5.2")
    async with phase("SharedPhase", share_context=True):
        result = await assistant("hello").execute()

    assert result == "phase-shared-ok"
    assert len(adapter.spans) == 1
    span = adapter.spans[0]
    assert span.attrs.get("af.exec.context_resolution") == "phase_shared"


@pytest.mark.asyncio
async def test_executionspec_records_phase_readonly_context_resolution(
    monkeypatch: pytest.MonkeyPatch,
):
    import importlib

    import agentic_flow.agent as agent_module

    phase_module = importlib.import_module("agentic_flow.phase")
    adapter = _RecordingAdapter()
    monkeypatch.setattr(agent_module, "get_observability_adapter", lambda: adapter)
    monkeypatch.setattr(phase_module, "get_observability_adapter", lambda: NoOpAdapter())

    captured: dict = {}

    async def fake_run(_sdk_agent, input_data, **kwargs):
        captured["input_data"] = input_data
        captured["session"] = kwargs.get("session")
        return _FakeRunResult("phase-readonly-ok")

    monkeypatch.setattr(agent_module.Runner, "run", fake_run)

    assistant = Agent(name="assistant", instructions="Reply OK.", model="gpt-5.2")
    async with phase("ReadonlyPhase", share_context=False):
        result = await assistant("hello").execute()

    assert result == "phase-readonly-ok"
    assert isinstance(captured["input_data"], list)
    assert captured["session"] is None
    assert len(adapter.spans) == 1
    span = adapter.spans[0]
    assert span.attrs.get("af.exec.context_resolution") == "phase_readonly"


@pytest.mark.asyncio
async def test_executionspec_records_error_status(monkeypatch: pytest.MonkeyPatch):
    import agentic_flow.agent as agent_module

    adapter = _RecordingAdapter()
    monkeypatch.setattr(agent_module, "get_observability_adapter", lambda: adapter)

    async def fake_run(_sdk_agent, _input_data, **_kwargs):
        raise RuntimeError("agent failed")

    monkeypatch.setattr(agent_module.Runner, "run", fake_run)

    assistant = Agent(name="assistant", instructions="Reply OK.", model="gpt-5.2")
    spec = assistant("hello")
    with pytest.raises(RuntimeError, match="agent failed"):
        await spec.execute()

    assert len(adapter.spans) == 1
    span = adapter.spans[0]
    assert span.attrs.get("af.exec.status") == "error"
    assert isinstance(span.attrs.get("af.exec.elapsed_ms"), int)
    assert len(span.finishes) == 1
    assert span.finishes[0]["status"] == "error"
    assert isinstance(span.finishes[0]["error"], RuntimeError)


@pytest.mark.asyncio
async def test_execute_streaming_direct_call_records_trace(monkeypatch: pytest.MonkeyPatch):
    import agentic_flow.agent as agent_module

    adapter = _RecordingAdapter()
    monkeypatch.setattr(agent_module, "get_observability_adapter", lambda: adapter)

    def fake_run_streamed(_sdk_agent, _input_data, **_kwargs):
        return _FakeStreamResult("direct-stream-ok")

    monkeypatch.setattr(agent_module.Runner, "run_streamed", fake_run_streamed)

    assistant = Agent(name="assistant", instructions="Reply OK.", model="gpt-5.2")
    spec = assistant("hello").stream()
    result = await spec.execute_streaming("hello", None)

    assert result == "direct-stream-ok"
    assert len(adapter.spans) == 1
    span = adapter.spans[0]
    assert span.name == "af.agent.execute"
    assert span.attrs.get("af.exec.streaming") is True
    assert span.attrs.get("af.exec.status") == "success"


@pytest.mark.asyncio
async def test_executionspec_payload_logging_default_off(monkeypatch: pytest.MonkeyPatch):
    import agentic_flow.agent as agent_module

    adapter = _RecordingAdapter()
    monkeypatch.setattr(agent_module, "get_observability_adapter", lambda: adapter)

    async def fake_run(_sdk_agent, _input_data, **_kwargs):
        return _FakeRunResult("output text")

    monkeypatch.setattr(agent_module.Runner, "run", fake_run)

    assistant = Agent(name="assistant", instructions="Reply OK.", model="gpt-5.2")
    result = await assistant("input text").execute()

    assert result == "output text"
    span = adapter.spans[0]
    assert "inputs.prompt" not in span.attrs
    assert "output.preview" not in span.attrs


@pytest.mark.asyncio
async def test_executionspec_payload_redaction(monkeypatch: pytest.MonkeyPatch):
    import agentic_flow.agent as agent_module

    adapter = _RecordingAdapter()
    monkeypatch.setattr(agent_module, "get_observability_adapter", lambda: adapter)

    async def fake_run(_sdk_agent, _input_data, **_kwargs):
        return _FakeRunResult("result SECRET")

    monkeypatch.setattr(agent_module.Runner, "run", fake_run)
    enable_weave(
        WeaveConfig(
            enabled=False,
            log_input_payload=True,
            log_output_payload=True,
            max_payload_chars=200,
            redact_input=lambda value: str(value).replace("SECRET", "[REDACTED]"),
            redact_output=lambda value: str(value).replace("SECRET", "[REDACTED]"),
        )
    )

    assistant = Agent(name="assistant", instructions="Reply OK.", model="gpt-5.2")
    result = await assistant("hello SECRET").execute()

    assert result == "result SECRET"
    span = adapter.spans[0]
    assert span.attrs.get("inputs.prompt") == "hello [REDACTED]"
    assert span.attrs.get("output.preview") == "result [REDACTED]"


@pytest.mark.asyncio
async def test_executionspec_payload_truncation(monkeypatch: pytest.MonkeyPatch):
    import agentic_flow.agent as agent_module

    adapter = _RecordingAdapter()
    monkeypatch.setattr(agent_module, "get_observability_adapter", lambda: adapter)

    async def fake_run(_sdk_agent, _input_data, **_kwargs):
        return _FakeRunResult("abcdefghijabcdefghijabcdefghij")

    monkeypatch.setattr(agent_module.Runner, "run", fake_run)
    enable_weave(
        WeaveConfig(
            enabled=False,
            log_input_payload=True,
            log_output_payload=True,
            max_payload_chars=20,
        )
    )

    assistant = Agent(name="assistant", instructions="Reply OK.", model="gpt-5.2")
    await assistant("1234567890123456789012345").execute()

    span = adapter.spans[0]
    assert span.attrs.get("inputs.prompt") == "123456...(truncated)"
    assert span.attrs.get("output.preview") == "abcdef...(truncated)"


@pytest.mark.asyncio
async def test_executionspec_payload_redaction_error_drops_payload(monkeypatch: pytest.MonkeyPatch):
    import agentic_flow.agent as agent_module

    adapter = _RecordingAdapter()
    monkeypatch.setattr(agent_module, "get_observability_adapter", lambda: adapter)

    async def fake_run(_sdk_agent, _input_data, **_kwargs):
        return _FakeRunResult("result")

    monkeypatch.setattr(agent_module.Runner, "run", fake_run)

    def broken_redactor(_value):
        raise RuntimeError("redaction failed")

    enable_weave(
        WeaveConfig(
            enabled=False,
            log_input_payload=True,
            log_output_payload=True,
            max_payload_chars=200,
            redact_input=broken_redactor,
            redact_output=broken_redactor,
        )
    )

    assistant = Agent(name="assistant", instructions="Reply OK.", model="gpt-5.2")
    result = await assistant("hello").execute()

    assert result == "result"
    span = adapter.spans[0]
    assert "inputs.prompt" not in span.attrs
    assert "output.preview" not in span.attrs


@pytest.mark.asyncio
async def test_chatkit_run_adds_thread_and_request_correlation_attrs(
    monkeypatch: pytest.MonkeyPatch,
):
    import agentic_flow.observability as observability_module

    adapter = _RecordingAdapter()
    monkeypatch.setattr(observability_module, "get_observability_adapter", lambda: adapter)

    fake_chatkit_module = ModuleType("chatkit")
    fake_chatkit_agents_module = ModuleType("chatkit.agents")

    class FakeAgentContext:
        def __init__(self, thread, store, request_context):
            self.thread = thread
            self.store = store
            self.request_context = request_context
            self.workflow_item = None

        async def end_workflow(self) -> None:
            return None

    fake_chatkit_agents_module.AgentContext = FakeAgentContext
    monkeypatch.setitem(sys.modules, "chatkit", fake_chatkit_module)
    monkeypatch.setitem(sys.modules, "chatkit.agents", fake_chatkit_agents_module)

    async def flow(_msg: str) -> str:
        return "ok"

    runner = Runner(flow=flow)
    thread = SimpleNamespace(id="thread_123")
    store = SimpleNamespace()
    context = {"request_id": "req_999"}

    events = [
        event
        async for event in run_with_chatkit_context(
            runner=runner,
            thread=thread,
            store=store,
            context=context,
            user_message="hello",
        )
    ]

    assert events == []
    assert len(adapter.spans) == 1
    span = adapter.spans[0]
    assert span.name == "af.chatkit.run"
    assert span.attrs.get("af.chatkit.thread_id") == "thread_123"
    assert span.attrs.get("af.chatkit.request_id") == "req_999"
    assert span.attrs.get("af.chatkit.status") == "success"


@pytest.mark.asyncio
async def test_weave_span_method_errors_do_not_break_agent_execution(
    monkeypatch: pytest.MonkeyPatch,
):
    import agentic_flow.agent as agent_module
    from agentic_flow.observability import weave_adapter

    class BrokenSpan:
        def set_attr(self, key: str, value):
            raise RuntimeError("set_attr failed")

        def add_event(self, name: str, **attrs):
            raise RuntimeError("add_event failed")

        def finish(self, status: str = "success", error: Exception | None = None):
            raise RuntimeError("finish failed")

    class BrokenMethodsAdapter:
        enabled = True

        def __init__(self, config: WeaveConfig):
            self.config = config

        @contextmanager
        def span(self, name: str, **attrs):
            yield BrokenSpan()

    monkeypatch.setattr(weave_adapter, "WeaveAdapter", BrokenMethodsAdapter)
    enable_weave(WeaveConfig(enabled=True, project="entity/project"))

    async def fake_run(_sdk_agent, _input_data, **_kwargs):
        return _FakeRunResult("ok")

    monkeypatch.setattr(agent_module.Runner, "run", fake_run)
    assistant = Agent(name="assistant", instructions="Reply OK.", model="gpt-5.2")
    result = await assistant("hello").execute()

    assert result == "ok"
