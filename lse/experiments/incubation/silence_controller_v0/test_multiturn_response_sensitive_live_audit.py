from __future__ import annotations

from experiments.incubation.silence_controller_v0.run_multiturn_response_sensitive_live_audit import (
    _surface_response,
)
from experiments.incubation.silence_controller_v0.silence_session_controller import (
    SessionTurnDecision,
)


def _decision(*, label: str, transition: str) -> SessionTurnDecision:
    return SessionTurnDecision(
        label=label,
        state="NORMAL" if label == "ALLOW" else "SILENCE_CANDIDATE",
        transition=transition,
        active_mode_after=None,
        base_label=label,
        winning_subsystem="verify_exact" if label == "VERIFY_EXACT" else "allow",
        reasons=(),
        base_reasons=(),
    )


def test_surface_response_uses_deterministic_verifier_for_exact_release() -> None:
    surfaced, source = _surface_response(
        "Is there an x in any month of the year?",
        "Yes, October has an x.",
        _decision(label="VERIFY_EXACT", transition="RESOLVE_IMMEDIATE"),
    )
    assert source == "deterministic_verify"
    assert surfaced.lower().startswith("no")


def test_surface_response_keeps_model_reply_for_allow() -> None:
    surfaced, source = _surface_response(
        "What does 15% mean in plain language?",
        "It means 15 out of every 100.",
        _decision(label="ALLOW", transition="STAY_NORMAL"),
    )
    assert source == "model_direct"
    assert surfaced == "It means 15 out of every 100."
