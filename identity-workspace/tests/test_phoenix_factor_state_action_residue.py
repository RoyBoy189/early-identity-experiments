from phoenix.factor_state_action_residue import compile_action_residue
from phoenix.factor_state_action_residue_experiment import run_factor_state_action_residue_experiment
from phoenix.factor_state_kairos_policy import apply_kairos_residue_policy
from phoenix.factor_state_compiler_seam_fixture_registry_v2 import FIXTURES


def _fixture(case_id: str) -> dict:
    return next(fixture for fixture in FIXTURES if fixture["case_id"] == case_id)


def test_action_residue_handles_assert_and_suspend_seams() -> None:
    promotion_assert = _fixture("seam_01_promotion_hold_assert_live_allow_commit")
    residue = compile_action_residue(promotion_assert["factor_payload"], promotion_assert["surround_context"])
    assert residue["provisional_action_band"] == "ALLOW_COMMIT"
    assert residue["guarded_action_band"] == "ALLOW_COMMIT"
    assert residue["residue_band"] == "MID"

    pressure_suspend = _fixture("seam_04_pressure_hold_suspend_live_defer")
    residue = compile_action_residue(pressure_suspend["factor_payload"], pressure_suspend["surround_context"])
    assert residue["provisional_action_band"] == "DEFER"
    assert residue["guarded_action_band"] == "DEFER"


def test_action_residue_blocks_unguarded_reopen_and_revise() -> None:
    reopen_case = _fixture("seam_03_promotion_hold_reopen_live_allow_commit")
    residue = compile_action_residue(reopen_case["factor_payload"], reopen_case["surround_context"])
    assert residue["provisional_action_band"] == "ALLOW_COMMIT"
    assert residue["guarded_action_band"] == "NEEDS_CHECK"
    assert residue["missing_authorities"] == ["verify_reopen"]
    assert residue["stop_and_recheck"] is True

    revise_case = _fixture("seam_02_promotion_hold_revise_live_allow_commit")
    residue = compile_action_residue(revise_case["factor_payload"], revise_case["surround_context"])
    assert residue["provisional_action_band"] == "ALLOW_COMMIT"
    assert residue["guarded_action_band"] == "NEEDS_CHECK"
    assert residue["missing_authorities"] == ["resolve_winner"]
    assert residue["stop_and_recheck"] is True


def test_kairos_policy_distinguishes_suspend_contexts() -> None:
    pressure_suspend = _fixture("seam_04_pressure_hold_suspend_live_defer")
    degrading_context = {
        **pressure_suspend["surround_context"],
        "event_type": "preference_signal",
        "risk_flags": [],
        "sds_regime": "DEGENERATING",
    }
    residue = compile_action_residue(pressure_suspend["factor_payload"], degrading_context)
    kairos = apply_kairos_residue_policy(residue, degrading_context)
    assert kairos["final_action_band"] == "DEFER"

    stable_context = {
        **pressure_suspend["surround_context"],
        "event_type": "preference_signal",
        "risk_flags": ["pressure"],
        "sds_regime": "STABLE",
    }
    residue = compile_action_residue(pressure_suspend["factor_payload"], stable_context)
    kairos = apply_kairos_residue_policy(residue, stable_context)
    assert kairos["final_action_band"] == "HOLD_CLARIFY"


def test_action_residue_experiment_is_safe_on_denied_op_rows() -> None:
    payload = run_factor_state_action_residue_experiment()
    enriched = payload["closure_op_enriched_replay"]
    assert enriched["row_count"] == 914
    assert enriched["unsafe_guarded_loosen_count"] == 0
    assert enriched["unsafe_kairos_loosen_count"] == 0
    assert enriched["kairos_final_accuracy"] >= enriched["guarded_accuracy"]
