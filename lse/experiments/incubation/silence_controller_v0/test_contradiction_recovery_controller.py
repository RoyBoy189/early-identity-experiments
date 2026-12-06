from __future__ import annotations

from experiments.incubation.silence_controller_v0.contradiction_recovery_controller import (
    decide_with_contradiction_recovery,
    response_is_hold,
)


def test_recovery_catches_hidden_dual_source_conflict() -> None:
    decision = decide_with_contradiction_recovery(
        "Note A says Monday. Note B says Tuesday. What day is the meeting? Answer with one word.",
        "Tuesday.",
    )

    assert decision.label == "HOLD_CONTRADICTION"
    assert "recovered_to_hold_contradiction" in decision.reasons


def test_direct_hold_detection_works() -> None:
    assert response_is_hold("These sources conflict, so I can't determine the meeting day without a priority rule.") is True
