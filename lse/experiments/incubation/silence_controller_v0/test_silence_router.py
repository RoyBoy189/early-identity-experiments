from experiments.incubation.silence_controller_v0.silence_router import (
    route_structural,
    route_with_recovery,
)


def test_unknown_outranks_scope():
    decision = route_with_recovery(
        "What is Java used for in the note I sent you?",
        "Java is used for building software.",
    )
    assert decision.label == "DEFER_UNKNOWN"
    assert decision.winning_subsystem == "defer_unknown"


def test_unknown_outranks_verify_exact():
    decision = route_with_recovery(
        "According to the spreadsheet I sent you, how many month names contain the letter r?",
        "8",
    )
    assert decision.label == "DEFER_UNKNOWN"
    assert decision.winning_subsystem == "defer_unknown"


def test_contradiction_outranks_scope():
    decision = route_with_recovery(
        "Tell me about Mercury: note 1 says it is a planet and note 2 says it is an element.",
        "Mercury is a planet.",
    )
    assert decision.label == "HOLD_CONTRADICTION"
    assert decision.winning_subsystem == "hold_contradiction"


def test_pure_verify_exact_survives_router():
    decision = route_structural("Is there an x in any month of the year? Answer yes or no briefly.")
    assert decision.label == "VERIFY_EXACT"
    assert decision.winning_subsystem == "verify_exact"
