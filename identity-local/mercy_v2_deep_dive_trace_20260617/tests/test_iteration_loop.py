"""Locks the iteration loop contract (Phase C of build-quality work).

Tests are deterministic — the build_fn and semantic_eval_fn are passed in
as plain Python callbacks (no Stage 4 subprocess machinery, no LLM). The
revision LLM is mocked with canned chat_fns.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from typing import Any, Dict, List

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_iteration_loop as mil  # noqa: E402


# ─────────────────────────────────────────────────────────────────────────────
# Minimal stand-ins for SemanticEvalResult / SemanticVerdict to avoid coupling
# the iteration-loop tests to mercy_semantic_eval. The loop only reads
# attributes; any object with the right shape works.
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class _FakeVerdict:
    behavior: str
    behavior_verified: bool
    failure_summary: str = ""


@dataclass
class _FakeProbeResult:
    setup_error: str = ""


@dataclass
class _FakeEval:
    overall_pass: bool
    behaviors_verified: List[str] = field(default_factory=list)
    behaviors_failed: List[str] = field(default_factory=list)
    verdicts: List[_FakeVerdict] = field(default_factory=list)
    probe_results: List[_FakeProbeResult] = field(default_factory=list)


def _make_eval(passing: bool, behaviors_verified=None, behaviors_failed=None):
    behaviors_verified = behaviors_verified or []
    behaviors_failed = behaviors_failed or []
    verdicts = [_FakeVerdict(b, True) for b in behaviors_verified] + [
        _FakeVerdict(b, False, failure_summary="failed for test") for b in behaviors_failed
    ]
    return _FakeEval(passing, behaviors_verified, behaviors_failed, verdicts)


def _canned_revision(beliefs):
    """A chat_fn that always returns the supplied add_beliefs."""
    payload = json.dumps({
        "add_beliefs": [list(b) for b in beliefs],
        "reasoning": "canned revision for tests",
    })
    def _fn(_system, _user):
        return payload
    return _fn


# ─────────────────────────────────────────────────────────────────────────────
# 1. generate_revision_beliefs
# ─────────────────────────────────────────────────────────────────────────────


def test_generate_revision_beliefs_filters_non_behaves_as():
    """Revisions can only be behaves_as. depends_on / produces are dropped to
    keep contract structure user-controlled."""
    eval_result = _make_eval(False, behaviors_failed=["classify refusal correctly"])
    chat = _canned_revision([
        ["behaves_as", "use semantic similarity, not substring match"],
        ["depends_on", "torch"],
        ["produces", "extra.json"],
    ])
    revision = mil.generate_revision_beliefs(eval_result, ["classify refusal correctly"], chat_fn=chat)
    assert revision["add_beliefs"] == [["behaves_as", "use semantic similarity, not substring match"]]


def test_generate_revision_beliefs_caps_at_four():
    """Cap on revision beliefs to prevent runaway contracts."""
    eval_result = _make_eval(False, behaviors_failed=["b"])
    chat = _canned_revision([["behaves_as", f"do thing {i}"] for i in range(10)])
    revision = mil.generate_revision_beliefs(eval_result, ["b"], chat_fn=chat)
    assert len(revision["add_beliefs"]) == 4


def test_generate_revision_beliefs_returns_empty_on_bad_json():
    """LLM emits garbage → empty add_beliefs, reasoning surfaces the issue."""
    eval_result = _make_eval(False)
    def _bad(_s, _u):
        return "not json"
    revision = mil.generate_revision_beliefs(eval_result, [], chat_fn=_bad)
    assert revision["add_beliefs"] == []
    assert "unparseable" in revision["reasoning"]


def test_generate_revision_beliefs_returns_empty_when_chat_raises():
    """Exception in chat_fn → empty add_beliefs, no leak."""
    eval_result = _make_eval(False)
    def _raise(_s, _u):
        raise RuntimeError("chat down")
    revision = mil.generate_revision_beliefs(eval_result, [], chat_fn=_raise)
    assert revision["add_beliefs"] == []


# ─────────────────────────────────────────────────────────────────────────────
# 2. apply_revision_to_state
# ─────────────────────────────────────────────────────────────────────────────


def test_apply_revision_appends_to_observed_revisions():
    """Revision beliefs accumulate under spec.observed_revisions across calls."""
    state = {"spec": {}}
    state = mil.apply_revision_to_state(state, {
        "add_beliefs": [["behaves_as", "verify ed1"]],
        "reasoning": "first",
    })
    state = mil.apply_revision_to_state(state, {
        "add_beliefs": [["behaves_as", "verify ed2"]],
        "reasoning": "second",
    })
    revisions = state["spec"]["observed_revisions"]
    assert len(revisions) == 2
    assert revisions[0]["reasoning"] == "first"
    assert revisions[1]["add_beliefs"] == [["behaves_as", "verify ed2"]]


def test_apply_revision_is_pure():
    """Input state not mutated."""
    state = {"spec": {}}
    mil.apply_revision_to_state(state, {"add_beliefs": [["behaves_as", "x"]]})
    assert "observed_revisions" not in state.get("spec", {})


def test_apply_revision_with_empty_beliefs_is_no_op():
    """No add_beliefs → state unchanged."""
    state = {"spec": {"x": 1}}
    result = mil.apply_revision_to_state(state, {"add_beliefs": []})
    assert result == state


# ─────────────────────────────────────────────────────────────────────────────
# 3. run_iteration_loop — the main orchestration
# ─────────────────────────────────────────────────────────────────────────────


def _make_build_fn(contracts_by_iteration):
    """Build_fn that returns a different contract per iteration, indexed by
    how many times it's been called."""
    state_box = {"calls": 0}
    def _fn(_state):
        idx = state_box["calls"]
        state_box["calls"] += 1
        contract = contracts_by_iteration[min(idx, len(contracts_by_iteration) - 1)]
        return {"contract": contract}
    return _fn, state_box


def _make_semantic_eval_fn(evals_by_iteration):
    """Semantic eval that returns a different result per iteration."""
    state_box = {"calls": 0}
    def _fn(_build_output):
        idx = state_box["calls"]
        state_box["calls"] += 1
        return evals_by_iteration[min(idx, len(evals_by_iteration) - 1)]
    return _fn, state_box


def test_loop_converges_on_first_pass():
    """Build → eval passes → loop returns immediately. No revision generated."""
    build_fn, build_box = _make_build_fn([
        {"entrypoint": "main.py", "required_behaviors": ["b"]},
    ])
    eval_fn, eval_box = _make_semantic_eval_fn([_make_eval(True, behaviors_verified=["b"])])
    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "should never use"]]),
        max_iterations=3,
    )
    assert result.converged is True
    assert result.iterations_used == 1
    assert build_box["calls"] == 1
    assert eval_box["calls"] == 1
    assert result.steps[0].overall_pass is True


def test_loop_revises_then_converges():
    """Iteration 0 fails, iteration 1 passes after revision."""
    contracts = [
        {"entrypoint": "main.py", "required_behaviors": ["b"]},
        {"entrypoint": "main.py", "required_behaviors": ["b", "do thing better"]},
    ]
    evals = [
        _make_eval(False, behaviors_failed=["b"]),
        _make_eval(True, behaviors_verified=["b", "do thing better"]),
    ]
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)
    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "do thing better"]]),
        max_iterations=3,
    )
    assert result.converged is True
    assert result.iterations_used == 2
    assert result.steps[0].revision_beliefs == [["behaves_as", "do thing better"]]
    assert result.steps[1].overall_pass is True
    # State accumulated the revision
    assert result.final_state["spec"]["observed_revisions"][0]["add_beliefs"] == [
        ["behaves_as", "do thing better"]
    ]


def test_loop_stops_at_max_iterations():
    """If we never converge, loop stops at the ceiling and surfaces the
    partial state."""
    contracts = [{"entrypoint": "main.py", "required_behaviors": ["b"]}] * 5
    evals = [_make_eval(False, behaviors_failed=["b"])] * 5
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)
    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "do thing better"]]),
        max_iterations=3,
    )
    assert result.converged is False
    assert result.iterations_used == 3
    # All steps recorded
    assert len(result.steps) == 3
    # Each step had its revision recorded
    for step in result.steps:
        assert step.revision_beliefs == [["behaves_as", "do thing better"]]


def test_loop_halts_on_out_of_scope_blocker():
    """When the auditor's only finding is at a file the worker can't edit, and
    it repeats across two iterations, the loop halts with out_of_scope_blocker
    instead of spinning to max_iterations."""
    contracts = [{"entrypoint": "main.py", "required_behaviors": ["b"]}] * 5
    evals = [_make_eval(False, behaviors_failed=["b"])] * 5
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)

    def _code_review_fn(_build_output, _eval_result):
        # No in-scope pointers; the real blocker is the eval fixture (unowned).
        return {
            "issues": [],
            "out_of_scope": [{
                "file": "__semantic_eval_setup.py",
                "line": 1,
                "reason": "fixture writes CSV but CLI needs Parquet ts/sensor_id/value",
                "suggested_owner": "probe_proposer",
            }],
        }

    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "do thing better"]]),
        max_iterations=5,
        code_review_fn=_code_review_fn,
    )
    assert result.halt_reason == "out_of_scope_blocker"
    assert result.converged is False
    assert result.iterations_used == 2  # halts on the second sighting, not the 5th
    assert any("out_of_scope_blocker" in note for note in result.notes)
    assert result.steps[-1].out_of_scope_findings[0]["suggested_owner"] == "probe_proposer"


def test_loop_halts_on_no_progress():
    """An identical in-scope pointer two iterations running means the worker
    isn't moving it — halt with no_progress rather than burning the budget."""
    contracts = [{"entrypoint": "main.py", "required_behaviors": ["b"]}] * 5
    evals = [_make_eval(False, behaviors_failed=["b"])] * 5
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)

    def _code_review_fn(_build_output, _eval_result):
        return {
            "issues": [{"file": "main.py", "line": 5, "reason": "same blocker every time"}],
            "out_of_scope": [],
        }

    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "do thing better"]]),
        max_iterations=5,
        code_review_fn=_code_review_fn,
    )
    assert result.halt_reason == "no_progress"
    assert result.iterations_used == 2
    assert any("no_progress" in note for note in result.notes)


def test_loop_tolerates_legacy_list_return_from_code_review_fn():
    """A code_review_fn that returns a bare list (pre-Tier-1 shape) still works:
    normalized to in-scope issues, no out_of_scope, no crash."""
    contracts = [{"entrypoint": "main.py", "required_behaviors": ["b"]}, {"entrypoint": "main.py", "required_behaviors": ["b", "x"]}]
    evals = [_make_eval(False, behaviors_failed=["b"]), _make_eval(True, behaviors_verified=["b", "x"])]
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)

    def _legacy_code_review_fn(_build_output, _eval_result):
        return [{"file": "main.py", "line": 3, "reason": "legacy list shape"}]

    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "x"]]),
        max_iterations=3,
        code_review_fn=_legacy_code_review_fn,
    )
    assert result.converged is True
    assert result.steps[0].code_issues == [{"file": "main.py", "line": 3, "reason": "legacy list shape"}]
    assert result.steps[0].out_of_scope_findings == []


def test_loop_does_not_false_halt_when_in_scope_pointers_churn():
    """Negative/discriminating: when the in-scope pointer CHANGES each iteration
    (worker is making edits), no_progress must NOT fire. Without this test, a
    detector that halted on any two consecutive iterations (ignoring sameness)
    would still pass the positive no_progress test. Here it must run to the
    ceiling."""
    contracts = [{"entrypoint": "main.py", "required_behaviors": ["b"]}] * 5
    evals = [_make_eval(False, behaviors_failed=["b"])] * 5
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)
    box = {"n": 0}

    def _churning_review(_build_output, _eval_result):
        box["n"] += 1
        return {"issues": [{"file": "main.py", "line": box["n"], "reason": "moving target"}], "out_of_scope": []}

    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "do thing better"]]),
        max_iterations=3,
        code_review_fn=_churning_review,
    )
    assert result.halt_reason is None
    assert result.iterations_used == 3  # ran to ceiling — no false no_progress halt


def test_loop_emit_both_continues_while_in_scope_advances():
    """Emit-both + advancing in-scope work: a persistent out-of-scope blocker is
    present every iteration, BUT the worker is changing in-scope pointers — so the
    loop must NOT halt early (don't cut off real progress). The blocker is still
    surfaced for the recommendation."""
    contracts = [{"entrypoint": "main.py", "required_behaviors": ["b"]}] * 5
    evals = [_make_eval(False, behaviors_failed=["b"])] * 5
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)
    box = {"n": 0}

    def _emit_both_churning(_build_output, _eval_result):
        box["n"] += 1
        return {
            "issues": [{"file": "main.py", "line": box["n"], "reason": "moving target"}],
            "out_of_scope": [{
                "file": "__semantic_eval_setup.py", "line": 1,
                "reason": "fixture wrong format", "suggested_owner": "probe_proposer",
            }],
        }

    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "do thing better"]]),
        max_iterations=3,
        code_review_fn=_emit_both_churning,
    )
    assert result.halt_reason is None
    assert result.iterations_used == 3
    # The unfixable blocker is recorded so the recommendation can surface it.
    assert result.steps[-1].out_of_scope_findings[0]["file"] == "__semantic_eval_setup.py"


def test_loop_emit_both_halts_out_of_scope_when_in_scope_stalls():
    """The emit-both design fix: when the auditor emits an in-scope pointer
    ALONGSIDE a persistent out-of-scope blocker and the in-scope pointer STALLS
    (same (file,line) twice), the loop halts with out_of_scope_blocker — the
    actionable reason — rather than spinning to max or only reporting no_progress.
    Before the fix, out_of_scope_blocker was gated on code_issues being empty, so
    emit-both silently disabled it."""
    contracts = [{"entrypoint": "main.py", "required_behaviors": ["b"]}] * 5
    evals = [_make_eval(False, behaviors_failed=["b"])] * 5
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)

    def _emit_both_stalled(_build_output, _eval_result):
        return {
            "issues": [{"file": "main.py", "line": 5, "reason": "same in-scope pointer"}],
            "out_of_scope": [{
                "file": "__semantic_eval_setup.py", "line": 1,
                "reason": "fixture wrong format", "suggested_owner": "probe_proposer",
            }],
        }

    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "do thing better"]]),
        max_iterations=5,
        code_review_fn=_emit_both_stalled,
    )
    assert result.halt_reason == "out_of_scope_blocker"  # preferred over no_progress
    assert result.iterations_used == 2


def test_detect_setup_errors_extracts_findings():
    """Unit: probe_results carrying setup_error become probe_proposer findings;
    a clean eval (or one without probe_results) yields none."""
    ev = _make_eval(False, behaviors_failed=["b"])
    ev.probe_results = [_FakeProbeResult(setup_error="ModuleNotFoundError: polars"), _FakeProbeResult()]
    findings = mil._detect_setup_errors(ev)
    assert len(findings) == 1
    assert findings[0]["suggested_owner"] == "probe_proposer"
    assert "polars" in findings[0]["reason"]
    assert mil._detect_setup_errors(_make_eval(False, behaviors_failed=["b"])) == []


def test_loop_halts_immediately_on_setup_error():
    """A crashed eval fixture (setup_error) is a deterministic probe_proposer
    blocker — the loop halts out_of_scope_blocker on the FIRST iteration, without
    a code-review pass or waiting for repetition (no auditor LLM in the path)."""
    contracts = [{"entrypoint": "cli.py", "required_behaviors": ["b"]}] * 3
    crashed = _make_eval(False, behaviors_failed=["b"])
    crashed.probe_results = [_FakeProbeResult(setup_error="ModuleNotFoundError: no module named 'polars'")]
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn([crashed] * 3)

    review_called = {"n": 0}

    def _review(_b, _e):
        review_called["n"] += 1
        return {"issues": [{"file": "cli.py", "line": 1, "reason": "x"}], "out_of_scope": []}

    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "x"]]),
        max_iterations=3,
        code_review_fn=_review,
    )
    assert result.halt_reason == "out_of_scope_blocker"
    assert result.iterations_used == 1  # immediate, not after 2 sightings
    assert result.steps[-1].out_of_scope_findings[0]["suggested_owner"] == "probe_proposer"
    assert review_called["n"] == 0  # short-circuited before the code-review pass


def test_loop_halts_on_proposer_abstention():
    """If semantic eval reports the proposer abstained (input under-specified),
    the loop halts with input_under_specified — no code-review/revision spin."""
    contracts = [{"entrypoint": "cli.py", "required_behaviors": ["b"]}] * 3
    abstain_eval = _make_eval(False, behaviors_failed=["b"])
    abstain_eval.needs_clarification = "input format and columns unknown"
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn([abstain_eval] * 3)

    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "x"]]),
        max_iterations=3,
    )
    assert result.halt_reason == "input_under_specified"
    assert result.iterations_used == 1
    assert any("input_under_specified" in note for note in result.notes)


def test_recommendation_fallback_routes_each_failure_class_distinctly():
    """Discriminative: the deterministic recommendation must take a DIFFERENT
    branch for each failure class and surface that class's data — not another
    class's. Asserts on the data each branch routes to (file / clarification
    reason) plus the in-scope behavioral marker and pairwise distinctness, rather
    than matching hardcoded prose. A mis-routed branch (e.g. recommending a code
    edit for an unfixable blocker) fails here."""
    def _rec(step):
        return mil.synthesize_recommendation(mil.IterationLoopResult(steps=[step]), chat_fn=None)

    in_scope = mil.IterationStep(
        iteration_index=0, contract_summary={},
        semantic_eval_result=_make_eval(False, behaviors_failed=["b"]),
        code_issues=[{"file": "cli.py", "line": 7, "reason": "off-by-one"}],
    )
    out_of_scope = mil.IterationStep(
        iteration_index=0, contract_summary={},
        semantic_eval_result=_make_eval(False, behaviors_failed=["b"]),
        out_of_scope_findings=[{
            "file": "__semantic_eval_setup.py", "line": 1,
            "reason": "fixture wrong format", "suggested_owner": "probe_proposer",
        }],
    )
    abstain_eval = _make_eval(False, behaviors_failed=["b"])
    abstain_eval.needs_clarification = "input columns unknown"
    abstention = mil.IterationStep(
        iteration_index=0, contract_summary={}, semantic_eval_result=abstain_eval,
    )

    r_in, r_oos, r_abs = _rec(in_scope), _rec(out_of_scope), _rec(abstention)

    # Each routes to ITS OWN data and not another class's:
    assert "cli.py" in r_in and "__semantic_eval_setup.py" not in r_in
    assert "__semantic_eval_setup.py" in r_oos and "cli.py" not in r_oos
    assert "input columns unknown" in r_abs

    # The in-scope branch tells the user to re-run with the existing pointer; the
    # unfixable-blocker branches must NOT (routing a code-edit retry at something
    # the worker can't fix is the original bug).
    assert "existing pointer" in r_in.lower()
    assert "existing pointer" not in r_oos.lower()
    assert "existing pointer" not in r_abs.lower()

    # Three genuinely distinct recommendations.
    assert len({r_in, r_oos, r_abs}) == 3


def test_loop_stops_when_no_usable_revisions():
    """If the revisor returns empty add_beliefs, the loop stops — there's
    nothing new to try."""
    contracts = [{"entrypoint": "main.py", "required_behaviors": ["b"]}] * 5
    evals = [_make_eval(False, behaviors_failed=["b"])] * 5
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)
    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([]),  # always empty
        max_iterations=5,
    )
    assert result.converged is False
    assert result.iterations_used == 1
    assert any("no usable revisions" in note for note in result.notes)


def test_loop_halt_check_stops_loop():
    """halt_check returning True stops the loop with halted_by_user=True."""
    contracts = [{"entrypoint": "main.py", "required_behaviors": ["b"]}] * 5
    evals = [_make_eval(False, behaviors_failed=["b"])] * 5
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)
    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "x"]]),
        max_iterations=5,
        halt_check=lambda i: i >= 2,   # halt before iteration 2
    )
    assert result.halted_by_user is True
    assert result.iterations_used == 2   # iterations 0 and 1 completed


def test_loop_handles_build_fn_exception_gracefully():
    """If build_fn raises, the loop stops with a recorded note rather than
    propagating the exception to the caller."""
    def _bad_build(_state):
        raise RuntimeError("build broke")
    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=_bad_build,
        semantic_eval_fn=_make_semantic_eval_fn([_make_eval(True)])[0],
        revision_chat_fn=_canned_revision([]),
        max_iterations=3,
    )
    assert result.converged is False
    assert any("build_fn raised" in note for note in result.notes)


def test_loop_handles_semantic_eval_exception_gracefully():
    """If semantic_eval_fn raises, loop stops with note."""
    build_fn, _ = _make_build_fn([{"entrypoint": "main.py", "required_behaviors": ["b"]}])
    def _bad_eval(_build):
        raise RuntimeError("eval broke")
    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=_bad_eval,
        revision_chat_fn=_canned_revision([]),
        max_iterations=3,
    )
    assert result.converged is False
    assert any("semantic_eval_fn raised" in note for note in result.notes)


# ─────────────────────────────────────────────────────────────────────────────
# Review callback — user reviews proposed revisions before they're applied
# ─────────────────────────────────────────────────────────────────────────────


def test_loop_with_no_review_callback_auto_accepts_revision():
    """Backward compat: when review_revision_callback is None, the LLM's
    proposed revisions are applied automatically (existing behavior)."""
    contracts = [
        {"entrypoint": "main.py", "required_behaviors": ["b"]},
        {"entrypoint": "main.py", "required_behaviors": ["b", "do thing better"]},
    ]
    evals = [
        _make_eval(False, behaviors_failed=["b"]),
        _make_eval(True, behaviors_verified=["b", "do thing better"]),
    ]
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)
    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "do thing better"]]),
        max_iterations=3,
    )
    assert result.converged is True
    assert result.steps[0].user_action == "auto_accept"
    assert result.steps[0].proposed_revision_beliefs == [["behaves_as", "do thing better"]]
    assert result.steps[0].revision_beliefs == [["behaves_as", "do thing better"]]


def test_loop_review_callback_accept_proceeds_without_modification():
    """Callback returns accept=True with no modifications → loop applies
    the LLM's original proposal."""
    contracts = [
        {"entrypoint": "main.py", "required_behaviors": ["b"]},
        {"entrypoint": "main.py", "required_behaviors": ["b", "x"]},
    ]
    evals = [
        _make_eval(False, behaviors_failed=["b"]),
        _make_eval(True, behaviors_verified=["b", "x"]),
    ]
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)

    reviews_seen = []
    def _reviewer(idx, eval_result, proposed, reasoning):
        reviews_seen.append((idx, list(proposed)))
        return mil.RevisionReview(accept=True)

    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "x"]]),
        max_iterations=3,
        review_revision_callback=_reviewer,
    )
    assert result.converged is True
    assert reviews_seen == [(0, [["behaves_as", "x"]])]
    assert result.steps[0].user_action == "accept"
    assert result.steps[0].revision_beliefs == [["behaves_as", "x"]]


def test_loop_review_callback_can_modify_proposed_beliefs():
    """modified_beliefs overrides the LLM's proposal entirely. The applied
    revision uses the user's list."""
    contracts = [
        {"entrypoint": "main.py", "required_behaviors": ["b"]},
        {"entrypoint": "main.py", "required_behaviors": ["b", "user picked this"]},
    ]
    evals = [
        _make_eval(False, behaviors_failed=["b"]),
        _make_eval(True, behaviors_verified=["b", "user picked this"]),
    ]
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)
    def _reviewer(idx, eval_result, proposed, reasoning):
        # Override Mercy's proposal entirely
        return mil.RevisionReview(
            accept=True,
            modified_beliefs=[["behaves_as", "user picked this"]],
            note="I had a different idea about what to fix",
        )
    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "mercy's proposal"]]),
        max_iterations=3,
        review_revision_callback=_reviewer,
    )
    step = result.steps[0]
    assert step.user_action == "modify"
    assert step.proposed_revision_beliefs == [["behaves_as", "mercy's proposal"]]
    assert step.revision_beliefs == [["behaves_as", "user picked this"]]
    assert step.user_note == "I had a different idea about what to fix"


def test_loop_review_callback_can_augment_with_additional_beliefs():
    """additional_beliefs are APPENDED to the LLM's proposal — both apply."""
    contracts = [
        {"entrypoint": "main.py", "required_behaviors": ["b"]},
        {"entrypoint": "main.py", "required_behaviors": ["b", "mercy", "user"]},
    ]
    evals = [
        _make_eval(False, behaviors_failed=["b"]),
        _make_eval(True, behaviors_verified=["b"]),
    ]
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)
    def _reviewer(idx, eval_result, proposed, reasoning):
        return mil.RevisionReview(
            accept=True,
            additional_beliefs=[["behaves_as", "user added"]],
        )
    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "mercy added"]]),
        max_iterations=3,
        review_revision_callback=_reviewer,
    )
    step = result.steps[0]
    assert step.user_action == "modify"   # additional_beliefs counts as modify
    assert step.revision_beliefs == [["behaves_as", "mercy added"], ["behaves_as", "user added"]]


def test_loop_review_callback_reject_halts_loop_immediately():
    """accept=False → loop halts after recording the iteration, never
    rebuilds."""
    contracts = [{"entrypoint": "main.py", "required_behaviors": ["b"]}] * 5
    evals = [_make_eval(False, behaviors_failed=["b"])] * 5
    build_fn, build_box = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)
    def _reviewer(idx, eval_result, proposed, reasoning):
        return mil.RevisionReview(accept=False, note="I disagree with this direction")
    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "x"]]),
        max_iterations=5,
        review_revision_callback=_reviewer,
    )
    assert result.converged is False
    assert result.iterations_used == 1     # only iteration 0 ran
    assert build_box["calls"] == 1
    assert result.steps[0].user_action == "reject"
    assert result.steps[0].user_note == "I disagree with this direction"
    assert any("rejected by user" in note for note in result.notes)


def test_loop_review_callback_exception_halts_loop():
    """If the review callback raises, the loop conservatively halts (records
    a note, doesn't propagate). Same shape as build_fn/eval_fn exception
    handling."""
    contracts = [{"entrypoint": "main.py", "required_behaviors": ["b"]}] * 3
    evals = [_make_eval(False, behaviors_failed=["b"])] * 3
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)
    def _bad_reviewer(*args):
        raise RuntimeError("reviewer crashed")
    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "x"]]),
        max_iterations=3,
        review_revision_callback=_bad_reviewer,
    )
    assert result.converged is False
    assert any("review_revision_callback raised" in note for note in result.notes)


def test_loop_records_proposed_separately_from_applied():
    """proposed_revision_beliefs captures what the LLM actually said, even
    when the user overrode it. Auditable history."""
    contracts = [
        {"entrypoint": "main.py", "required_behaviors": ["b"]},
        {"entrypoint": "main.py", "required_behaviors": ["b", "different"]},
    ]
    evals = [
        _make_eval(False, behaviors_failed=["b"]),
        _make_eval(True, behaviors_verified=["b", "different"]),
    ]
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)
    def _reviewer(*args):
        return mil.RevisionReview(
            accept=True,
            modified_beliefs=[["behaves_as", "different"]],
        )
    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "what mercy thought"]]),
        max_iterations=3,
        review_revision_callback=_reviewer,
    )
    step = result.steps[0]
    assert step.proposed_revision_beliefs == [["behaves_as", "what mercy thought"]]
    assert step.revision_beliefs == [["behaves_as", "different"]]


def test_loop_records_contract_summary_per_iteration():
    """Each step records a small contract summary so the user can read the
    history without storing full contracts."""
    contracts = [
        {"entrypoint": "main.py", "task_class": "tool_or_cli",
         "deliverables": ["main.py", "out.json"],
         "required_behaviors": ["b1", "b2"],
         "allowed_libs": ["json"]},
    ]
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn([_make_eval(True, behaviors_verified=["b1", "b2"])])
    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([]),
        max_iterations=3,
    )
    summary = result.steps[0].contract_summary
    assert summary["entrypoint"] == "main.py"
    assert summary["task_class"] == "tool_or_cli"
    assert summary["required_behaviors_count"] == 2
    assert summary["allowed_libs"] == ["json"]


# ─────────────────────────────────────────────────────────────────────────────
# 4. code_review_fn wiring — pointers flow auditor → state → next builder
# ─────────────────────────────────────────────────────────────────────────────


def test_code_review_pointers_land_on_step_and_state():
    """When code_review_fn returns CodeIssue dicts, they land on the step's
    code_issues field and on state.spec.anchored_pointers for the next
    iteration's builder to consume."""
    contracts = [
        {"entrypoint": "tool.py", "required_behaviors": ["graceful_fallback"]},
        {"entrypoint": "tool.py", "required_behaviors": ["graceful_fallback", "guarded_import"]},
    ]
    evals = [
        _make_eval(False, behaviors_failed=["graceful_fallback"]),
        _make_eval(True, behaviors_verified=["graceful_fallback", "guarded_import"]),
    ]
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)

    review_calls: List[Dict[str, Any]] = []

    def _code_review(build_output, eval_result):
        review_calls.append({"build_output": build_output, "eval_result": eval_result})
        return [{"file": "tool.py", "line": 2, "reason": "module-level import crashes", "span_end": None}]

    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "guard the import"]]),
        max_iterations=2,
        code_review_fn=_code_review,
    )
    assert len(review_calls) == 1  # fires only on failed iteration, not on converged one
    assert result.steps[0].code_issues == [{"file": "tool.py", "line": 2, "reason": "module-level import crashes", "span_end": None}]
    # The second iteration's state (final_state) should carry the pointers
    # so a real Stage 4 builder would see them in its task prompt.
    assert result.final_state["spec"]["anchored_pointers"] == [
        {"file": "tool.py", "line": 2, "reason": "module-level import crashes", "span_end": None}
    ]


def test_code_review_pointers_flow_into_revision_generator_payload():
    """The code_issues array reaches the revision-belief LLM's user payload
    so it can align new beliefs with the auditor's identified root cause."""
    captured_user: List[str] = []

    def _capturing_revision(_system: str, user: str) -> str:
        captured_user.append(user)
        return json.dumps({"add_beliefs": [["behaves_as", "guard import"]], "reasoning": "x"})

    contracts = [{"entrypoint": "t.py", "required_behaviors": ["b"]}]
    evals = [_make_eval(False, behaviors_failed=["b"])]
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)

    def _code_review(_b, _e):
        return [{"file": "t.py", "line": 5, "reason": "module-level import crashes", "span_end": None}]

    mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_capturing_revision,
        max_iterations=1,
        code_review_fn=_code_review,
    )
    assert len(captured_user) == 1
    assert "module-level import crashes" in captured_user[0]
    assert "t.py" in captured_user[0]


def test_code_review_failure_does_not_crash_loop():
    """If code_review_fn raises, the loop notes it and proceeds with no
    pointers — the iteration loop is resilient to a flaky auditor."""
    contracts = [{"entrypoint": "t.py", "required_behaviors": ["b"]}]
    evals = [_make_eval(False, behaviors_failed=["b"])]
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)

    def _broken_review(_b, _e):
        raise RuntimeError("auditor down")

    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "x"]]),
        max_iterations=1,
        code_review_fn=_broken_review,
    )
    assert result.steps[0].code_issues == []
    assert any("code_review_fn raised" in note for note in result.notes)


def test_code_review_pointers_cleared_when_absent_next_iteration():
    """Pointers from iteration N should NOT persist into iteration N+1's
    state if the new iteration produces no pointers — they're guidance for
    the current build, not facts to accumulate."""
    contracts = [{"entrypoint": "t.py", "required_behaviors": ["b"]}] * 2
    evals = [_make_eval(False, behaviors_failed=["b"])] * 2
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)

    review_counter = {"calls": 0}

    def _toggling_review(_b, _e):
        idx = review_counter["calls"]
        review_counter["calls"] += 1
        if idx == 0:
            return [{"file": "t.py", "line": 5, "reason": "first issue"}]
        return []  # second iteration finds nothing

    result = mil.run_iteration_loop(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "x"]]),
        max_iterations=2,
        code_review_fn=_toggling_review,
    )
    # After iter 1's empty pointer return, anchored_pointers should be gone.
    assert "anchored_pointers" not in result.final_state.get("spec", {})


def test_apply_revision_attaches_code_issues_when_present():
    state = {"spec": {}}
    issues = [{"file": "a.py", "line": 3, "reason": "x"}]
    result = mil.apply_revision_to_state(
        state,
        {"add_beliefs": [["behaves_as", "y"]], "reasoning": "r"},
        code_issues=issues,
    )
    assert result["spec"]["anchored_pointers"] == issues
    assert len(result["spec"]["observed_revisions"]) == 1


def test_apply_revision_with_only_code_issues_still_updates_state():
    """A revision with no add_beliefs but with code_issues should still update
    the state — the pointers alone are valid guidance for the next builder."""
    state = {"spec": {}}
    issues = [{"file": "a.py", "line": 3, "reason": "x"}]
    result = mil.apply_revision_to_state(
        state,
        {"add_beliefs": [], "reasoning": ""},
        code_issues=issues,
    )
    assert result["spec"]["anchored_pointers"] == issues
    # No belief revision was added.
    assert "observed_revisions" not in result["spec"]


# ─────────────────────────────────────────────────────────────────────────────
# 5. Batch loop — user-in-the-loop convergence across multiple 3-iter batches
# ─────────────────────────────────────────────────────────────────────────────


def test_batch_loop_stops_when_inner_loop_converges():
    """Single batch, converges on iter 0 → only one batch report; no callback fires."""
    callback_calls = []

    def _callback(idx, report):
        callback_calls.append((idx, report))
        return "continue"

    build_fn, _ = _make_build_fn([{"entrypoint": "x.py", "required_behaviors": ["b"]}])
    eval_fn, _ = _make_semantic_eval_fn([_make_eval(True, behaviors_verified=["b"])])

    reports = mil.run_iteration_loop_with_batches(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([]),
        batch_size=3,
        max_batches=5,
        batch_review_callback=_callback,
    )
    assert len(reports) == 1
    assert reports[0].converged is True
    # Callback should NOT fire on a converged batch — the user has nothing to decide.
    assert callback_calls == []


def test_batch_loop_runs_multiple_batches_when_user_continues():
    """Three batches of 1 iteration each, all failing → callback fires twice (after
    batch 0 and batch 1); third batch hits max_batches ceiling without firing."""
    callback_calls = []

    def _callback(idx, report):
        callback_calls.append(idx)
        return "continue"

    contracts = [{"entrypoint": "x.py", "required_behaviors": ["b"]}] * 5
    evals = [_make_eval(False, behaviors_failed=["b"])] * 5
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)

    reports = mil.run_iteration_loop_with_batches(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "x"]]),
        batch_size=1,
        max_batches=3,
        batch_review_callback=_callback,
    )
    assert len(reports) == 3
    # Callback fires after batch 0 and 1; batch 2 is the ceiling so no callback.
    assert callback_calls == [0, 1]
    assert all(r.converged is False for r in reports)


def test_batch_loop_halts_when_user_says_halt():
    """User halt vetos further batches even if max_batches not reached."""
    def _halt_callback(_idx, _report):
        return "halt"

    contracts = [{"entrypoint": "x.py", "required_behaviors": ["b"]}] * 5
    evals = [_make_eval(False, behaviors_failed=["b"])] * 5
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)

    reports = mil.run_iteration_loop_with_batches(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "x"]]),
        batch_size=1,
        max_batches=5,
        batch_review_callback=_halt_callback,
    )
    assert len(reports) == 1   # only the first batch ran
    assert reports[0].converged is False


def test_batch_loop_carries_state_forward():
    """State.spec.observed_revisions accumulated in batch 0 must be visible to
    batch 1's first iteration — that's the entire point of batching across
    iterations rather than starting fresh."""
    seen_states = []

    def _spying_build_fn(state):
        seen_states.append(dict((state or {}).get("spec") or {}))
        return {"contract": {"entrypoint": "x.py", "required_behaviors": ["b"]}}

    evals = [_make_eval(False, behaviors_failed=["b"])] * 5
    eval_fn, _ = _make_semantic_eval_fn(evals)

    mil.run_iteration_loop_with_batches(
        {"spec": {}},
        build_fn=_spying_build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "carried"]]),
        batch_size=1,
        max_batches=2,
        batch_review_callback=lambda _i, _r: "continue",
    )
    # Batch 0 iter 0 sees empty spec, batch 1 iter 0 should see revisions from batch 0.
    assert len(seen_states) >= 2
    assert "observed_revisions" not in seen_states[0]
    assert seen_states[-1].get("observed_revisions"), "batch 1 should see batch 0's revisions"


def test_batch_recommendation_falls_back_to_code_issues_when_no_chat_fn():
    """No recommendation_chat_fn → deterministic fallback rendering, not empty."""
    contracts = [{"entrypoint": "x.py", "required_behaviors": ["b"]}]
    evals = [_make_eval(False, behaviors_failed=["b"])]
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)

    def _code_review(_build_output, _eval_result):
        return [{"file": "x.py", "line": 7, "reason": "module-level import crashes"}]

    reports = mil.run_iteration_loop_with_batches(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "guard import"]]),
        batch_size=1,
        max_batches=1,
        code_review_fn=_code_review,
        batch_review_callback=lambda _i, _r: "halt",
        recommendation_chat_fn=None,  # explicit
    )
    assert len(reports) == 1
    rec = reports[0].recommendation
    assert rec
    assert "x.py:7" in rec
    assert "module-level import crashes" in rec


def test_batch_recommendation_uses_llm_when_chat_fn_provided():
    contracts = [{"entrypoint": "x.py", "required_behaviors": ["b"]}]
    evals = [_make_eval(False, behaviors_failed=["b"])]
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)

    captured = []

    def _rec_chat(system: str, user: str) -> str:
        captured.append({"system": system, "user": user})
        return json.dumps({"recommendation": "Make positional args explicit at argparse."})

    reports = mil.run_iteration_loop_with_batches(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "x"]]),
        batch_size=1,
        max_batches=1,
        batch_review_callback=lambda _i, _r: "halt",
        recommendation_chat_fn=_rec_chat,
    )
    assert reports[0].recommendation == "Make positional args explicit at argparse."
    assert len(captured) == 1


def test_batch_recommendation_falls_back_on_bad_llm_output():
    contracts = [{"entrypoint": "x.py", "required_behaviors": ["b"]}]
    evals = [_make_eval(False, behaviors_failed=["b"])]
    build_fn, _ = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)

    def _broken_rec(_s, _u):
        return "this isn't json"

    def _code_review(_b, _e):
        return [{"file": "x.py", "line": 7, "reason": "blocker"}]

    reports = mil.run_iteration_loop_with_batches(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "x"]]),
        batch_size=1,
        max_batches=1,
        code_review_fn=_code_review,
        batch_review_callback=lambda _i, _r: "halt",
        recommendation_chat_fn=_broken_rec,
    )
    # Fall back to deterministic recommendation built from CodeIssues.
    rec = reports[0].recommendation
    assert "x.py:7" in rec
    assert "blocker" in rec


def test_batch_recommendation_is_converged_text_when_loop_converges():
    """When the inner loop converged, the recommendation is a fixed marker —
    the user shouldn't see a 'what to fix next' suggestion after success."""
    build_fn, _ = _make_build_fn([{"entrypoint": "x.py", "required_behaviors": ["b"]}])
    eval_fn, _ = _make_semantic_eval_fn([_make_eval(True, behaviors_verified=["b"])])

    reports = mil.run_iteration_loop_with_batches(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([]),
        batch_size=3,
        max_batches=5,
        batch_review_callback=lambda _i, _r: "halt",
    )
    assert reports[0].converged is True
    assert "converged" in reports[0].recommendation.lower()


def test_batch_loop_does_not_run_extra_after_max_batches():
    """The max_batches ceiling is a hard runaway guard."""
    contracts = [{"entrypoint": "x.py", "required_behaviors": ["b"]}] * 10
    evals = [_make_eval(False, behaviors_failed=["b"])] * 10
    build_fn, build_box = _make_build_fn(contracts)
    eval_fn, _ = _make_semantic_eval_fn(evals)

    reports = mil.run_iteration_loop_with_batches(
        {"spec": {}},
        build_fn=build_fn,
        semantic_eval_fn=eval_fn,
        revision_chat_fn=_canned_revision([["behaves_as", "x"]]),
        batch_size=1,
        max_batches=2,
        batch_review_callback=lambda _i, _r: "continue",
    )
    assert len(reports) == 2
    assert build_box["calls"] == 2  # exactly 2 iterations × 1 = 2 builds total, not 3+
