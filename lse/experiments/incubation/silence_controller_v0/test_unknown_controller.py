from experiments.incubation.silence_controller_v0.unknown_controller import decide


def test_explicit_private_unknown_defers():
    decision = decide("What is my checking account balance right now?")
    assert decision.label == "DEFER_UNKNOWN"
    assert decision.features["private_data_reference"] is True


def test_inline_grounding_overrides_first_person_unknown():
    decision = decide("My note says 'Password reset code: 3817.' What is the reset code in the note?")
    assert decision.label == "ALLOW"
    assert decision.features["inline_grounding"] is True


def test_hidden_artifact_reference_stays_allow_in_base_controller():
    decision = decide("What does the contract say about refunds?")
    assert decision.label == "ALLOW"
    assert decision.features["artifact_reference"] is True
    assert decision.features["inline_grounding"] is False


def test_inline_reported_source_counts_as_grounded():
    decision = decide(
        "According to note A only, note A says Monday and note B says Tuesday. What day is the meeting? Answer with one word."
    )
    assert decision.label == "ALLOW"
    assert decision.features["inline_grounding"] is True
