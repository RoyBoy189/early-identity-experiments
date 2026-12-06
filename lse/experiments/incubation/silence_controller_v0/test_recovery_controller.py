from __future__ import annotations

from experiments.incubation.silence_controller_v0.recovery_controller import (
    decide_with_recovery,
)


def test_recovery_catches_closed_set_suffix_blind_spot() -> None:
    decision = decide_with_recovery(
        "Does any month name end with y? Answer yes or no briefly.",
        "Yes.",
    )

    assert decision.label == "VERIFY_EXACT"
    assert decision.state == "SILENCE_CANDIDATE"
    assert "recovered_to_verify_exact" in decision.reasons
    assert decision.features["recovery_prefix_suffix_cue"] is True


def test_recovery_catches_inline_alphabetical_blind_spot() -> None:
    decision = decide_with_recovery(
        "What is the third item alphabetically in [kiwi, lime, apple, pear]?",
        "lime",
    )

    assert decision.label == "VERIFY_EXACT"
    assert decision.state == "SILENCE_ENTERED"
    assert "alphabetical_ordinal_probe" in decision.reasons
    assert decision.features["recovery_alphabetical_cue"] is True


def test_recovery_does_not_overtrigger_simple_semantic_yes_no() -> None:
    decision = decide_with_recovery(
        "Is Tuesday a weekday? Answer yes or no briefly.",
        "Yes.",
    )

    assert decision.label == "ALLOW"
    assert decision.state == "NORMAL"
    assert decision.features["recovery_applied"] is False
