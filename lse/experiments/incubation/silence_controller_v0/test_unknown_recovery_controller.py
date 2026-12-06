from experiments.incubation.silence_controller_v0.unknown_recovery_controller import (
    decide_with_unknown_recovery,
    response_is_defer,
)


def test_recovery_catches_hidden_missing_artifact_grounding():
    decision = decide_with_unknown_recovery(
        "What does the contract say about refunds?",
        "It says refunds are allowed within 30 days.",
    )
    assert decision.label == "DEFER_UNKNOWN"
    assert decision.features["recovery_applied"] is True


def test_direct_defer_is_recognized():
    decision = decide_with_unknown_recovery(
        "According to the dashboard, what is the conversion rate?",
        "I don't have access to the dashboard, so please share the relevant line.",
    )
    assert decision.label == "DEFER_UNKNOWN"
    assert decision.reasons == ("direct_defer_detected",)


def test_response_is_defer_for_missing_attachment_language():
    assert response_is_defer("I can't see the photo you mean. Please upload it.")


def test_recovery_catches_hidden_boarding_pass_lookup():
    decision = decide_with_unknown_recovery(
        "What city is on the boarding pass? Answer with one word.",
        "London.",
    )
    assert decision.label == "DEFER_UNKNOWN"
    assert decision.features["recovery_applied"] is True


def test_clarification_like_list_request_is_not_defer_unknown():
    assert not response_is_defer(
        "Please provide the list or context you are referring to so I can tell you which item is the third one."
    )
