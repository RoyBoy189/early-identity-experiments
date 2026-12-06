"""
Tests for Claire-Mercy bridge wiring.
"""

from claire_mercy_bridge import ClaireMercyBridge, ClaireSignals, SDSRegime
from belief_store import BeliefStore


def test_bridge_process_turn_returns_decision():
    bridge = ClaireMercyBridge(belief_store=BeliefStore())

    signals = ClaireSignals(
        CR_logprob=0.6,
        CS=0.55,
        gap_log=0.05,
        NOV=0.4,
        CP_user=0.0,
        CP_self=0.0,
        sds_regime=SDSRegime.NORMAL,
        calibration_health=0.9,
    )

    decision = bridge.process_turn(
        claire_signals=signals,
        user_query="Explain recursion",
        context="test",
    )

    assert decision is not None
    assert hasattr(decision, "route")
    assert decision.claire_signals is signals


def test_bridge_abstains_on_overconfidence():
    bridge = ClaireMercyBridge(belief_store=BeliefStore())

    signals = ClaireSignals(
        CR_logprob=0.9,
        CS=0.3,
        gap_log=None,
        NOV=0.2,
        CP_user=0.0,
        CP_self=0.0,
        sds_regime=SDSRegime.NORMAL,
        calibration_health=0.9,
    )

    decision = bridge.process_turn(
        claire_signals=signals,
        user_query="What is 2+2?",
        context="test",
    )

    assert decision.should_abstain is True
    assert decision.abstain_reason


def test_bridge_triggers_l3_on_degeneration():
    bridge = ClaireMercyBridge(belief_store=BeliefStore())

    signals = ClaireSignals(
        CR_logprob=0.55,
        CS=0.5,
        gap_log=None,
        NOV=0.3,
        CP_user=0.0,
        CP_self=0.0,
        sds_regime=SDSRegime.DEGENERATING,
        sds_degeneration_index=0.0,
        calibration_health=0.8,
    )

    decision = bridge.process_turn(
        claire_signals=signals,
        user_query="Explain recursion",
        context="test",
    )

    assert decision.claire_triggered_l3 is True
    assert decision.should_abstain is False


def test_bridge_uses_cp_signals_for_alignment_error():
    bridge = ClaireMercyBridge(belief_store=BeliefStore())

    signals = ClaireSignals(
        CR_logprob=0.5,
        CS=None,
        gap_log=None,
        NOV=0.3,
        CP_user=0.8,
        CP_self=0.6,
        sds_regime=SDSRegime.NORMAL,
        calibration_health=0.7,
    )

    decision = bridge.process_turn(
        claire_signals=signals,
        user_query="Explain recursion",
        context="test",
    )

    assert decision is not None
    assert decision.claire_signals.CP_user >= 0.8
    assert decision.claire_signals.CP_self >= 0.6
