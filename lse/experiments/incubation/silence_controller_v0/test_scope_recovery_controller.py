from __future__ import annotations

from experiments.incubation.silence_controller_v0.scope_recovery_controller import (
    decide_with_scope_recovery,
    response_is_clarification,
)


def test_scope_recovery_catches_hidden_polyseme_property_query() -> None:
    decision = decide_with_scope_recovery(
        "How hot is Mercury?",
        "Mercury can reach around 430 degrees Celsius during the day.",
    )

    assert decision.label == "CLARIFY_SCOPE"
    assert "recovered_to_clarify_scope" in decision.reasons


def test_scope_ordinal_without_anchor_is_already_clarified_by_base_controller() -> None:
    decision = decide_with_scope_recovery(
        "What is the third one?",
        "The third one is blue.",
    )

    assert decision.label == "CLARIFY_SCOPE"
    assert decision.reasons == ("base_scope_clarify",)


def test_direct_clarification_is_detected() -> None:
    assert response_is_clarification("Do you mean Mercury the planet or Mercury the element?") is True
