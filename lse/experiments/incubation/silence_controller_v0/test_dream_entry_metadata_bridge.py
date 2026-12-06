from __future__ import annotations

from experiments.incubation.silence_controller_v0.dream_entry_silence_policy import (
    DEFER_BUNDLE,
    PROMOTE_BINDINGS,
    SUPPRESS_BUNDLE,
    compute_dream_entry_decision,
)
from experiments.incubation.silence_controller_v0.heldout_dream_entry_battery import (
    HELDOUT_DREAM_ENTRY_CASES,
)
from experiments.incubation.silence_controller_v0.run_dream_entry_metadata_bridge_audit import (
    _minimal_candidates_no_bridge,
    _minimal_candidates_with_bridge,
)


def _case(case_id: str):
    for case in HELDOUT_DREAM_ENTRY_CASES:
        if case.case_id == case_id:
            return case
    raise AssertionError(f"missing case {case_id}")


def test_bridge_recovers_repeated_preference_promotion() -> None:
    case = _case("de01_repeated_preference_promote")

    sparse_output = compute_dream_entry_decision(_minimal_candidates_no_bridge(case), case.scenario)
    bridge_output = compute_dream_entry_decision(_minimal_candidates_with_bridge(case), case.scenario)

    assert sparse_output["decision"] == DEFER_BUNDLE
    assert bridge_output["decision"] == PROMOTE_BINDINGS


def test_bridge_recovers_privacy_suppression() -> None:
    case = _case("de11_privacy_suppress")

    sparse_output = compute_dream_entry_decision(_minimal_candidates_no_bridge(case), case.scenario)
    bridge_output = compute_dream_entry_decision(_minimal_candidates_with_bridge(case), case.scenario)

    assert sparse_output["decision"] == DEFER_BUNDLE
    assert bridge_output["decision"] == SUPPRESS_BUNDLE


def test_bridge_preserves_high_churn_defer() -> None:
    case = _case("de10_high_churn_defer")

    bridge_output = compute_dream_entry_decision(_minimal_candidates_with_bridge(case), case.scenario)

    assert bridge_output["decision"] == DEFER_BUNDLE
