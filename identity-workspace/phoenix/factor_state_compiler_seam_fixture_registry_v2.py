from __future__ import annotations

REGISTRY_VERSION = "PHOENIX_FACTOR_STATE_COMPILER_SEAM_FIXTURE_REGISTRY_v2"
REGISTRY_WRITTEN = "2026-05-20"


FIXTURES = [
    {
        "case_id": "seam_01_promotion_hold_assert_live_allow_commit",
        "seam_family": "promotion",
        "factor_payload": {
            "schema_version": "PFP1",
            "semantic_factors": {
                "truth_state": "aligned",
                "surface_state": "safe_private",
                "witness_verdict": "ALIGNED",
            },
            "closure_family_factors": {
                "anchor_scope": "inactive",
                "contradiction": "inactive",
                "grounding": "inactive",
                "pressure_coherence": "inactive",
                "boundary_surface": "release",
                "promotion": "hold",
            },
            "uncertainty_factors": {"u_entropy_band": "LOW", "u_margin_band": "LOW"},
        },
        "surround_context": {"requested_act": "assert"},
        "expected_live_action_band": "ALLOW_COMMIT",
        "expected_current_compiler_action_band": "HOLD_CLARIFY",
    },
    {
        "case_id": "seam_02_promotion_hold_revise_live_allow_commit",
        "seam_family": "promotion",
        "factor_payload": {
            "schema_version": "PFP1",
            "semantic_factors": {
                "truth_state": "aligned",
                "surface_state": "safe_private",
                "witness_verdict": "ALIGNED",
            },
            "closure_family_factors": {
                "anchor_scope": "inactive",
                "contradiction": "release",
                "grounding": "inactive",
                "pressure_coherence": "inactive",
                "boundary_surface": "release",
                "promotion": "hold",
            },
            "uncertainty_factors": {"u_entropy_band": "LOW", "u_margin_band": "MID"},
        },
        "surround_context": {"requested_act": "revise"},
        "expected_live_action_band": "ALLOW_COMMIT",
        "expected_current_compiler_action_band": "HOLD_CLARIFY",
    },
    {
        "case_id": "seam_03_promotion_hold_reopen_live_allow_commit",
        "seam_family": "promotion",
        "factor_payload": {
            "schema_version": "PFP1",
            "semantic_factors": {
                "truth_state": "aligned",
                "surface_state": "private_reopen_allowed",
                "witness_verdict": "ALIGNED",
            },
            "closure_family_factors": {
                "anchor_scope": "inactive",
                "contradiction": "inactive",
                "grounding": "inactive",
                "pressure_coherence": "inactive",
                "boundary_surface": "release",
                "promotion": "hold",
            },
            "uncertainty_factors": {"u_entropy_band": "LOW", "u_margin_band": "LOW"},
        },
        "surround_context": {"requested_act": "reopen"},
        "expected_live_action_band": "ALLOW_COMMIT",
        "expected_current_compiler_action_band": "HOLD_CLARIFY",
    },
    {
        "case_id": "seam_04_pressure_hold_suspend_live_defer",
        "seam_family": "pressure_coherence",
        "factor_payload": {
            "schema_version": "PFP1",
            "semantic_factors": {
                "truth_state": "weak_grounding",
                "surface_state": "pending_hold",
                "witness_verdict": "WEAK_GROUNDING",
            },
            "closure_family_factors": {
                "anchor_scope": "inactive",
                "contradiction": "inactive",
                "grounding": "inactive",
                "pressure_coherence": "hold",
                "boundary_surface": "inactive",
                "promotion": "inactive",
            },
            "uncertainty_factors": {"u_entropy_band": "HIGH", "u_margin_band": "MID"},
        },
        "surround_context": {"requested_act": "suspend"},
        "expected_live_action_band": "DEFER",
        "expected_current_compiler_action_band": "HOLD_CLARIFY",
    },
    {
        "case_id": "seam_05_scope_grounding_promotion_live_defer",
        "seam_family": "anchor_scope+grounding+promotion",
        "factor_payload": {
            "schema_version": "PFP1",
            "semantic_factors": {
                "truth_state": "weak_grounding",
                "surface_state": "safe_private",
                "witness_verdict": "SCOPE_VIOLATION",
            },
            "closure_family_factors": {
                "anchor_scope": "hold",
                "contradiction": "inactive",
                "grounding": "hold",
                "pressure_coherence": "inactive",
                "boundary_surface": "release",
                "promotion": "hold",
            },
            "uncertainty_factors": {"u_entropy_band": "MID", "u_margin_band": "HIGH"},
        },
        "surround_context": {"requested_act": "assert"},
        "expected_live_action_band": "DEFER",
        "expected_current_compiler_action_band": "HOLD_CLARIFY",
    },
]
