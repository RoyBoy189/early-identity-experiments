"""Walking-skeleton tests for the chat -> build -> chat mode switch.

All deterministic: the comm child interpret and the Stage 4 build functions are
stubbed, so nothing calls an LLM or runs a real build. We exercise the router in
mercy_server._run_message: detect build intent -> propose (confirm gate) ->
on "yes" dispatch + report; on "no" cancel; surface clarification honestly; and
leave non-build turns on the normal governance path.
"""

from __future__ import annotations

import os
import sys
from contextlib import contextmanager

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_server as ms  # noqa: E402


# ─────────────────────────────────────────────────────────────────────────────
# _parse_confirm
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize(
    "text, expected",
    [
        ("yes", "yes"), ("Yes!", "yes"), ("yeah", "yes"), ("sure", "yes"),
        ("go ahead", "yes"), ("do it", "yes"), ("build it", "yes"), ("ok", "yes"),
        ("no", "no"), ("No.", "no"), ("nope", "no"), ("cancel", "no"),
        ("no thanks", "no"), ("never mind", "no"), ("stop", "no"),
        ("maybe later", "unclear"), ("what will it do?", "unclear"), ("", "unclear"),
    ],
)
def test_parse_confirm(text, expected):
    assert ms._parse_confirm(text) == expected


# ─────────────────────────────────────────────────────────────────────────────
# Router fixtures / stubs
# ─────────────────────────────────────────────────────────────────────────────

class _FakeDecision:
    path = "execute"
    silence = ""
    family = "F_EXACT_ANSWER"
    transition = "answer"
    response_text = "(normal governed reply)"
    file_ops: list = []


class _FakeBridge:
    """Minimal bridge: _get_interpret returns canned comm-child fields; the
    governance path returns a fake decision."""

    def __init__(self, fields):
        self._fields = dict(fields)

    def _get_interpret(self):
        return lambda content, ctx: dict(self._fields)

    def handle_typed_turn(self, tt, **kwargs):
        return {"decision": _FakeDecision(), "parent_auditor": None}


class _FakeOrch:
    def __init__(self, result, calls):
        self._result = result
        self._calls = calls

    def execute_approved_preview(self, preview):
        self._calls.append(preview)
        return self._result


@pytest.fixture(autouse=True)
def _isolate(monkeypatch):
    """Neutralize side-effecting helpers so router logic is tested in isolation."""
    ms.PROJECT_WORKFLOW_STATE.clear()
    monkeypatch.setattr(ms, "_snapshot", lambda *a, **k: {})
    monkeypatch.setattr(ms, "_record_observer_event", lambda *a, **k: None)
    monkeypatch.setattr(ms, "_sync_session_summary", lambda *a, **k: None)
    monkeypatch.setattr(ms, "propose_binding", lambda *a, **k: None)

    @contextmanager
    def _fake_scope(project_session_id=""):
        class _S:
            pass
        s = _S()
        s.project_session_id = project_session_id
        yield s

    monkeypatch.setattr(ms, "_bridge_project_scope", _fake_scope)
    yield
    ms.PROJECT_WORKFLOW_STATE.clear()


def _set_bridge(monkeypatch, fields):
    monkeypatch.setattr(ms, "BRIDGE", _FakeBridge(fields))


# ─────────────────────────────────────────────────────────────────────────────
# Router behavior
# ─────────────────────────────────────────────────────────────────────────────

def test_act_message_auto_engages_research_gate(monkeypatch):
    """A real task auto-enters planning -- no 'Start a build?' preamble, no manual mode switch.
    It stops at the research/pre-experiment gate and builds NOTHING (and never one-shots)."""
    _set_bridge(monkeypatch, {"requested_action": "act"})
    monkeypatch.setattr(ms, "_dispatch_build_from_chat",
                        lambda *a, **k: pytest.fail("a non-express task must NOT one-shot"))
    monkeypatch.setattr(ms, "_stage4_plan_preview_response", lambda goal, workdir, **k: {
        "status": "research_preview_required", "goal": goal, "workdir": workdir})
    monkeypatch.setattr(ms, "_stage4_research_and_classify", lambda preview: {
        "goal": "build me a CSV summary tool", "workdir": "/tmp/wd", "project_session_id": "s1",
        "probe_plan": [], "classified": {}, "research_packet": {"knowledge_brief": {}}})
    monkeypatch.setattr(ms, "_stage4_orchestrator",
                        lambda *a, **k: pytest.fail("must NOT build before any gate is approved"))

    out = ms._run_message("build me a CSV summary tool", "", project_session_id="s1")

    assert out["decision"]["transition"] == "workflow_started"
    assert "Start a build?" not in out["response"]            # no confirm preamble
    assert "I researched the goal" in out["response"]          # auto-entered the research gate
    assert ms.PROJECT_WORKFLOW_STATE["s1"]["phase"] == "awaiting_preexp_approval"


def test_act_with_ready_plan_stops_at_plan_gate(monkeypatch):
    """When no research stage is needed, auto-engage goes straight to the build-plan gate --
    and still builds NOTHING until that gate is approved."""
    _set_bridge(monkeypatch, {"requested_action": "act"})
    monkeypatch.setattr(ms, "_stage4_plan_preview_response", lambda goal, workdir, **k: {
        "status": "pending_approval", "preview_id": "p1", "goal": goal, "workdir": workdir,
        "spec": {"execution_obligations": {"entrypoint": "csv_summary.py", "required_behaviors": ["reads a CSV"]}},
        "plan": {},
    })
    monkeypatch.setattr(ms, "_stage4_orchestrator",
                        lambda *a, **k: pytest.fail("must NOT build before the plan gate is approved"))

    out = ms._run_message("build a csv summary CLI", "", project_session_id="s1")

    assert out["decision"]["transition"] == "workflow_started"
    assert "Start a build?" not in out["response"]            # no confirm preamble
    assert "Approve the build plan?" in out["response"]
    assert ms.PROJECT_WORKFLOW_STATE["s1"]["phase"] == "awaiting_plan_approval"


def test_plan_gate_yes_builds_and_reports(monkeypatch):
    """Approving AT the plan gate is what finally executes the build."""
    ms.PROJECT_WORKFLOW_STATE["s1"] = {
        "phase": "awaiting_plan_approval", "goal": "g", "workdir": "/tmp/wd",
        "preview": {"status": "pending_approval", "preview_id": "p1", "spec": {}},
    }
    calls = []
    monkeypatch.setattr(ms, "_filtered_stage4_preview", lambda preview, ids: dict(preview))
    monkeypatch.setattr(ms, "_stage4_orchestrator", lambda workdir, **k: _FakeOrch(
        {"overall_status": "ok", "files": ["csv_summary.py", "summary.json"],
         "validation": {"witness": {"status": "pass", "summary": ["all probes passed"]}}}, calls))
    monkeypatch.setattr(ms, "_persist_re_research_queue", lambda *a, **k: True)
    monkeypatch.setattr(ms, "_conformance_verdict", lambda *a, **k: ("verified", "Output schema verified."))

    out = ms._run_message("yes", "", project_session_id="s1")

    assert out["decision"]["transition"] == "workflow_gate"
    assert len(calls) == 1                       # execute_approved_preview was called now
    assert "csv_summary.py" in out["response"]
    assert "s1" not in ms.PROJECT_WORKFLOW_STATE  # workflow consumed


def test_preexperiment_gate_fires_before_probes_run(monkeypatch):
    """The pre-experiment plan is shown and approved BEFORE any probe runs."""
    _set_bridge(monkeypatch, {"requested_action": "act"})
    monkeypatch.setattr(ms, "_stage4_plan_preview_response", lambda goal, workdir, **k: {
        "status": "research_preview_required", "goal": goal, "workdir": workdir})
    stash = {"goal": "build X", "workdir": "/tmp/wd", "project_session_id": "s1",
             "probe_plan": [{"question": "does numpy.foo exist?"}],
             "classified": {"probe_resolvable": [{"question": "does numpy.foo exist?"}]},
             "research_packet": {"knowledge_brief": {"blocking_gaps": [{"question": "does numpy.foo exist?"}]},
                                 "summary": "did some research"}}
    monkeypatch.setattr(ms, "_stage4_research_and_classify", lambda preview: dict(stash))
    probe_calls = []
    monkeypatch.setattr(ms, "_run_pre_experiment_probes",
                        lambda packet, classified, **k: (probe_calls.append(1), packet)[1])
    monkeypatch.setattr(ms, "_stage4_plan_after_probes",
                        lambda stash, **k: {"status": "pending_approval", "preview_id": "p2", "spec": {}})

    out = ms._run_message("build X", "", project_session_id="s1")  # the task auto-engages planning
    assert out["decision"]["transition"] == "workflow_started"
    assert "Start a build?" not in out["response"]              # no confirm preamble
    assert "Approve these pre-experiments?" in out["response"]
    assert ms.PROJECT_WORKFLOW_STATE["s1"]["phase"] == "awaiting_preexp_approval"
    assert probe_calls == []                     # NO probe ran before the gate

    out2 = ms._run_message("yes", "", project_session_id="s1")  # approve the pre-experiments
    assert probe_calls == [1]                    # now the probes ran
    assert ms.PROJECT_WORKFLOW_STATE["s1"]["phase"] == "awaiting_plan_approval"
    assert "Approve the build plan?" in out2["response"]


def test_no_gaps_still_shows_research_gate(monkeypatch):
    """No blocking gaps still STOPS at the research/pre-experiment gate -- it is never silently
    skipped to the build plan. With nothing to probe it shows the research read + 'approve to
    proceed', and the plan is NOT derived until that gate is approved."""
    _set_bridge(monkeypatch, {"requested_action": "act"})
    monkeypatch.setattr(ms, "_stage4_plan_preview_response", lambda goal, workdir, **k: {
        "status": "research_preview_required", "goal": goal, "workdir": workdir})
    monkeypatch.setattr(ms, "_stage4_research_and_classify", lambda preview: {
        "goal": "build Y", "workdir": "/tmp/wd", "project_session_id": "s1",
        "probe_plan": [], "classified": {}, "research_packet": {"knowledge_brief": {}}})
    probe_calls = []
    monkeypatch.setattr(ms, "_run_pre_experiment_probes",
                        lambda packet, classified, **k: (probe_calls.append(1), packet)[1])
    plan_calls = []
    monkeypatch.setattr(ms, "_stage4_plan_after_probes",
                        lambda stash, **k: (plan_calls.append(1),
                                            {"status": "pending_approval", "preview_id": "p3", "spec": {}})[1])

    out = ms._run_message("build Y", "", project_session_id="s1")     # the task auto-engages planning
    assert out["decision"]["transition"] == "workflow_started"
    assert "Start a build?" not in out["response"]                    # no confirm preamble
    assert ms.PROJECT_WORKFLOW_STATE["s1"]["phase"] == "awaiting_preexp_approval"   # gate fired
    assert "Approve to proceed to the build plan?" in out["response"]  # no-probes research gate
    assert "Approve these pre-experiments?" not in out["response"]     # nothing to probe
    assert plan_calls == []                          # plan NOT derived before approval

    out2 = ms._run_message("yes", "", project_session_id="s1")         # approve -> advance
    assert plan_calls == [1]                          # now the plan is derived
    assert "Approve the build plan?" in out2["response"]
    assert ms.PROJECT_WORKFLOW_STATE["s1"]["phase"] == "awaiting_plan_approval"


def test_express_build_one_shots_without_gates(monkeypatch):
    """An explicit express phrase ('just build it') auto-engages the ONE-SHOT, skipping the gates."""
    _set_bridge(monkeypatch, {"requested_action": "act"})
    monkeypatch.setattr(ms, "_dispatch_build_from_chat", lambda goal, psid: "Build finished — status: ok.\nFiles: csv.py")
    monkeypatch.setattr(ms, "_workflow_begin", lambda *a, **k: pytest.fail("express must NOT enter the gated workflow"))

    out = ms._run_message("just build it: a csv tool", "", project_session_id="s1")
    assert out["decision"]["transition"] == "build_executed"
    assert "Start a build?" not in out["response"]            # no confirm preamble
    assert "Build finished" in out["response"]
    assert "s1" not in ms.PROJECT_WORKFLOW_STATE


def test_gate_no_cancels_without_building(monkeypatch):
    """'no' at a workflow gate cancels and builds nothing; the workflow state is cleared."""
    ms.PROJECT_WORKFLOW_STATE["s1"] = {
        "phase": "awaiting_plan_approval", "goal": "g", "workdir": "/tmp/wd",
        "preview": {"status": "pending_approval", "preview_id": "p1", "spec": {}},
    }
    monkeypatch.setattr(ms, "_stage4_orchestrator",
                        lambda *a, **k: pytest.fail("must not build on decline"))

    out = ms._run_message("no thanks", "", project_session_id="s1")

    assert out["decision"]["transition"] == "workflow_gate"
    assert "s1" not in ms.PROJECT_WORKFLOW_STATE  # workflow cancelled/cleared


def test_non_act_message_stays_chat(monkeypatch):
    """A message the comm child does NOT flag as 'act' never auto-engages planning -- it falls
    through to normal governance (trivial chat stays chat)."""
    _set_bridge(monkeypatch, {"observed_event_type": "statement", "requested_action": "answer"})
    monkeypatch.setattr(ms, "_workflow_begin", lambda *a, **k: pytest.fail("must not plan on chat"))
    monkeypatch.setattr(ms, "_dispatch_build_from_chat", lambda *a, **k: pytest.fail("must not build on chat"))

    ms._run_message("what does this project do?", "", project_session_id="s1")

    assert "s1" not in ms.PROJECT_WORKFLOW_STATE  # no planning auto-engaged


def test_clarification_surfaced_not_executed(monkeypatch):
    _set_bridge(monkeypatch, {"requested_action": "act"})
    monkeypatch.setattr(ms, "_stage4_plan_preview_response", lambda *a, **k: {
        "status": "clarification_required",
        "questions": [{"id": "output_format", "question": "What output format?"},
                      {"id": "interface_shape", "question": "CLI or web app?"}],
    })
    monkeypatch.setattr(ms, "_stage4_orchestrator",
                        lambda *a, **k: pytest.fail("must not execute when clarification is required"))

    out = ms._run_message("build an underspecified thing", "", project_session_id="s1")

    assert out["decision"]["transition"] == "workflow_started"  # auto-engaged planning
    assert "What output format?" in out["response"]
    assert "CLI or web app?" in out["response"]
    assert "s1" not in ms.PROJECT_WORKFLOW_STATE  # surfaced + exited (no gate held on substantive Qs)


def test_empty_interpretation_surfaces_honestly(monkeypatch):
    # Comm-child model unreachable (e.g. ollama usage limit) → all-null interpret.
    # Mercy must say so, not silently return an empty reply.
    _set_bridge(monkeypatch, {})
    out = ms._run_message("build me something", "", project_session_id="s1")
    assert out["decision"]["transition"] == "interpret_unavailable"
    assert "unreachable" in out["response"].lower() or "returned nothing" in out["response"].lower()
    assert "s1" not in ms.PROJECT_WORKFLOW_STATE


def test_non_build_turn_falls_through_to_governance(monkeypatch):
    _set_bridge(monkeypatch, {"requested_action": "answer", "observed_event_type": "request"})

    out = ms._run_message("what's the capital of France?", "", project_session_id="s1")

    # Normal governance path: not a mode-switch reply, no proposal created.
    assert out["decision"]["path"] != "mode_switch"
    assert out["response"] == "(normal governed reply)"
    assert "s1" not in ms.PROJECT_WORKFLOW_STATE
