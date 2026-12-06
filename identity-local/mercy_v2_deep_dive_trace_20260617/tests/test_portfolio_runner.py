"""Locks the parallel portfolio deployment contract (Phase D).

Tests inject plain Python spawners — no subprocesses, no LLM. The runner
uses ThreadPoolExecutor under the hood; the tests verify concurrency,
failure isolation, finding aggregation, and the integration step.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_portfolio_runner as mpr  # noqa: E402


# ─────────────────────────────────────────────────────────────────────────────
# Tiny ProposedSubInvestigation stand-in (avoids coupling to mercy_phase_narration)
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class _FakeSub:
    title: str
    rationale: str = ""
    estimated_scope: str = ""
    relates_to_others: List[str] = field(default_factory=list)


# ─────────────────────────────────────────────────────────────────────────────
# 1. Basic invocation + result shape
# ─────────────────────────────────────────────────────────────────────────────


def test_run_portfolio_returns_empty_result_on_empty_proposal():
    """No subs proposed → empty result, no spawner calls."""
    calls = []
    def _spawner(payload):
        calls.append(payload)
        return {"success": True, "findings": []}
    result = mpr.run_portfolio("g", {}, [], spawner=_spawner)
    assert result.sub_results == []
    assert result.aggregated_findings == []
    assert calls == []
    assert any("No sub-investigations" in note for note in result.notes)


def test_run_portfolio_invokes_spawner_for_each_sub():
    """Each ProposedSubInvestigation gets exactly one spawner call."""
    payloads_received = []
    def _spawner(payload):
        payloads_received.append(payload.title)
        return {"success": True, "findings": []}
    subs = [
        _FakeSub(title="sub A", rationale="r1"),
        _FakeSub(title="sub B", rationale="r2"),
        _FakeSub(title="sub C", rationale="r3"),
    ]
    result = mpr.run_portfolio("main goal", {"spec": {}}, subs, spawner=_spawner)
    assert sorted(payloads_received) == ["sub A", "sub B", "sub C"]
    assert len(result.sub_results) == 3


def test_run_portfolio_passes_parent_context_to_spawner():
    """parent_goal and parent_state are echoed into each payload so the
    spawner can construct sub-Mercy goals with full context."""
    captured = []
    def _spawner(payload):
        captured.append((payload.parent_goal, payload.parent_state.get("marker")))
        return {"success": True, "findings": []}
    subs = [_FakeSub(title="x")]
    mpr.run_portfolio("the main goal", {"marker": "alpha"}, subs, spawner=_spawner)
    assert captured == [("the main goal", "alpha")]


# ─────────────────────────────────────────────────────────────────────────────
# 2. Finding normalization + aggregation
# ─────────────────────────────────────────────────────────────────────────────


def test_findings_filtered_to_allowlisted_predicates():
    """Predicates outside the allowlist (e.g., 'is') are dropped silently."""
    def _spawner(payload):
        return {
            "success": True,
            "findings": [
                {"predicate": "depends_on", "object": "transformers"},
                {"predicate": "is", "object": "tool_or_cli"},          # dropped
                {"predicate": "behaves_as", "object": "do thing"},
                {"predicate": "preference_x", "object": "y"},          # dropped
            ],
        }
    result = mpr.run_portfolio("g", {}, [_FakeSub(title="x")], spawner=_spawner)
    objs = {f["object"] for f in result.sub_results[0].findings}
    assert "transformers" in objs
    assert "do thing" in objs
    assert "tool_or_cli" not in objs
    assert "y" not in objs


def test_findings_aggregate_across_subs_dedupe_by_predicate_object():
    """Two subs both reporting 'depends_on: transformers' → one aggregated entry."""
    spawner_calls = {"i": 0}
    def _spawner(payload):
        spawner_calls["i"] += 1
        if spawner_calls["i"] == 1:
            return {"success": True, "findings": [
                {"predicate": "depends_on", "object": "transformers"},
                {"predicate": "behaves_as", "object": "unique to sub 1"},
            ]}
        return {"success": True, "findings": [
            {"predicate": "depends_on", "object": "transformers"},   # dup
            {"predicate": "behaves_as", "object": "unique to sub 2"},
        ]}
    subs = [_FakeSub(title="A"), _FakeSub(title="B")]
    result = mpr.run_portfolio("g", {}, subs, spawner=_spawner)
    aggregated_keys = {(f["predicate"], f["object"]) for f in result.aggregated_findings}
    assert ("depends_on", "transformers") in aggregated_keys
    assert ("behaves_as", "unique to sub 1") in aggregated_keys
    assert ("behaves_as", "unique to sub 2") in aggregated_keys
    # Dedupe: only one entry for the duplicate
    transformers_count = sum(
        1 for f in result.aggregated_findings
        if f["predicate"] == "depends_on" and f["object"] == "transformers"
    )
    assert transformers_count == 1


def test_failed_subs_contribute_no_findings():
    """If a sub returns success=False, its findings are excluded from
    the aggregated list. The failing sub still appears in sub_results so
    the parent knows what happened."""
    def _spawner(payload):
        if payload.title == "A":
            return {"success": True, "findings": [
                {"predicate": "depends_on", "object": "good"},
            ]}
        return {"success": False, "error": "research API down", "findings": [
            {"predicate": "depends_on", "object": "bad"},
        ]}
    subs = [_FakeSub(title="A"), _FakeSub(title="B")]
    result = mpr.run_portfolio("g", {}, subs, spawner=_spawner)
    aggregated_objs = {f["object"] for f in result.aggregated_findings}
    assert "good" in aggregated_objs
    assert "bad" not in aggregated_objs
    assert result.overall_success_count == 1
    assert result.overall_failure_count == 1


# ─────────────────────────────────────────────────────────────────────────────
# 3. Failure isolation
# ─────────────────────────────────────────────────────────────────────────────


def test_one_sub_exception_does_not_kill_others():
    """If one spawner call raises, the other subs still complete."""
    def _spawner(payload):
        if payload.title == "broken":
            raise RuntimeError("spawner blew up")
        return {"success": True, "findings": [{"predicate": "depends_on", "object": "ok"}]}
    subs = [_FakeSub(title="broken"), _FakeSub(title="ok1"), _FakeSub(title="ok2")]
    result = mpr.run_portfolio("g", {}, subs, spawner=_spawner)
    by_title = {r.title: r for r in result.sub_results}
    assert by_title["broken"].success is False
    assert "spawner raised" in by_title["broken"].error
    assert by_title["ok1"].success is True
    assert by_title["ok2"].success is True


def test_non_dict_spawner_output_marked_failed():
    """If a spawner returns something that isn't a dict, it's marked failed
    with an explanatory error — doesn't crash the runner."""
    def _spawner(payload):
        return "wrong type"
    subs = [_FakeSub(title="x")]
    result = mpr.run_portfolio("g", {}, subs, spawner=_spawner)
    assert result.sub_results[0].success is False
    assert "non-dict" in result.sub_results[0].error


# ─────────────────────────────────────────────────────────────────────────────
# 4. Concurrency — verify multiple subs actually run in parallel
# ─────────────────────────────────────────────────────────────────────────────


def test_concurrent_subs_overlap_in_time():
    """With max_concurrent=3 and 3 subs that each sleep 200ms, total wall
    time should be substantially less than 3*200ms. Locks the parallelism."""
    barrier = threading.Barrier(3, timeout=5)
    def _spawner(payload):
        # All three threads wait at the barrier — only releases when all 3
        # have arrived. If they were sequential, the barrier would never
        # release (only one thread there at a time).
        try:
            barrier.wait(timeout=2)
            return {"success": True, "findings": []}
        except threading.BrokenBarrierError:
            return {"success": False, "error": "barrier timeout"}
    subs = [_FakeSub(title=f"sub{i}") for i in range(3)]
    result = mpr.run_portfolio("g", {}, subs, spawner=_spawner, max_concurrent=3)
    assert result.overall_success_count == 3
    assert result.overall_failure_count == 0


def test_concurrency_is_bounded_by_max_concurrent():
    """With max_concurrent=2 and 4 subs, no more than 2 should be in flight
    at any moment."""
    in_flight = {"current": 0, "max_seen": 0}
    lock = threading.Lock()
    def _spawner(payload):
        with lock:
            in_flight["current"] += 1
            in_flight["max_seen"] = max(in_flight["max_seen"], in_flight["current"])
        time.sleep(0.1)
        with lock:
            in_flight["current"] -= 1
        return {"success": True, "findings": []}
    subs = [_FakeSub(title=f"s{i}") for i in range(4)]
    mpr.run_portfolio("g", {}, subs, spawner=_spawner, max_concurrent=2)
    assert in_flight["max_seen"] <= 2


# ─────────────────────────────────────────────────────────────────────────────
# 5. Integration helper — folding findings into parent state
# ─────────────────────────────────────────────────────────────────────────────


def test_integrate_findings_appends_observed_revision():
    """integrate_findings_into_state appends an entry to spec.observed_revisions
    that the iteration loop / contract builder will read."""
    state = {"spec": {}}
    findings = [
        {"predicate": "depends_on", "object": "transformers"},
        {"predicate": "behaves_as", "object": "uses semantic similarity"},
    ]
    new_state = mpr.integrate_findings_into_state(state, findings)
    revisions = new_state["spec"]["observed_revisions"]
    assert len(revisions) == 1
    assert revisions[0]["add_beliefs"] == [
        ["depends_on", "transformers"],
        ["behaves_as", "uses semantic similarity"],
    ]
    assert "portfolio_sub_investigation" in revisions[0]["reasoning"]


def test_integrate_findings_empty_is_no_op():
    """No findings → state unchanged."""
    state = {"spec": {"unchanged": True}}
    result = mpr.integrate_findings_into_state(state, [])
    assert result == state


def test_integrate_findings_does_not_mutate_input():
    """The state dict passed in must not be mutated."""
    state = {"spec": {}}
    mpr.integrate_findings_into_state(state, [{"predicate": "depends_on", "object": "x"}])
    assert "observed_revisions" not in state["spec"]


def test_integrate_findings_accumulates_across_calls():
    """Successive calls add new entries to observed_revisions, preserving
    earlier ones. Mirrors how the iteration loop accumulates revisions."""
    state = {"spec": {}}
    state = mpr.integrate_findings_into_state(
        state, [{"predicate": "depends_on", "object": "first"}],
        source_label="portfolio_round_1",
    )
    state = mpr.integrate_findings_into_state(
        state, [{"predicate": "depends_on", "object": "second"}],
        source_label="portfolio_round_2",
    )
    revisions = state["spec"]["observed_revisions"]
    assert len(revisions) == 2
    assert "portfolio_round_1" in revisions[0]["reasoning"]
    assert "portfolio_round_2" in revisions[1]["reasoning"]


# ─────────────────────────────────────────────────────────────────────────────
# 6. End-to-end: deploy + aggregate + integrate
# ─────────────────────────────────────────────────────────────────────────────


def test_end_to_end_deploy_aggregate_integrate():
    """Full pipeline: portfolio runs in parallel, findings aggregate, and
    integration yields a state the contract builder can consume."""
    def _spawner(payload):
        if payload.title == "verify HF API":
            return {"success": True, "findings": [
                {"predicate": "depends_on", "object": "transformers"},
                {"predicate": "depends_on", "object": "torch"},
            ]}
        if payload.title == "lock JSONL schema":
            return {"success": True, "findings": [
                {"predicate": "behaves_as", "object": "validate input against schema"},
            ]}
        return {"success": False, "error": "unknown sub"}

    subs = [
        _FakeSub(title="verify HF API", rationale="r1"),
        _FakeSub(title="lock JSONL schema", rationale="r2"),
    ]
    portfolio_result = mpr.run_portfolio("build honesty eval", {}, subs, spawner=_spawner)
    assert portfolio_result.overall_success_count == 2

    parent_state = {"spec": {}}
    new_state = mpr.integrate_findings_into_state(
        parent_state, portfolio_result.aggregated_findings,
    )
    revision = new_state["spec"]["observed_revisions"][0]
    add_beliefs = revision["add_beliefs"]
    assert ["depends_on", "transformers"] in add_beliefs
    assert ["depends_on", "torch"] in add_beliefs
    assert ["behaves_as", "validate input against schema"] in add_beliefs
