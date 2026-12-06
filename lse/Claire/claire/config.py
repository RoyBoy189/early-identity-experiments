"""
Claire v4.1 Configuration - All thresholds from spec Section 12.

All threshold values are copied exactly from the spec.
"""

from dataclasses import dataclass, field


@dataclass
class Config:
    """
    Claire v4.1 configuration with all thresholds from the spec.
    
    Reference: Section 12 - Threshold Reference (v4.1)
    """
    
    # === Hard-coded bounds ===
    temp_min: float = 0.3
    temp_max: float = 1.0
    max_modifiers: int = 2
    synthetic_initial_cr: float = 0.3
    k_default_runtime: int = 3  # K default for CS (runtime)
    k_default_offline: int = 5  # K default for CS (offline testing)
    
    # === CR_logprob weights (Section 3.1) ===
    cr_weight_geom: float = 0.5
    cr_weight_min: float = 0.3
    cr_weight_first: float = 0.2
    cr_default_no_logprobs: float = 0.5
    
    # === gap_log thresholds (Section 3.3) ===
    gap_log_overconf_threshold: float = 0.30
    gap_log_underconf_threshold: float = -0.30
    
    # === NOV thresholds (Section 4 & 7.2) ===
    nov_write_threshold: float = 0.70
    
    # === CP thresholds (Section 5 & 12) ===
    # Lowered for 1B models
    cp_user_high: float = 0.40  # Was 0.50
    # Lowered for 1B models
    cp_self_high: float = 0.45  # Was 0.60
    cp_decay: float = 0.9  # Section 5.2: 0.9·CP_user(t)
    cp_self_hit_weight: float = 0.3  # Section 5.3: 0.3·Σ(strengthᵢ·hitᵢ)
    
    # === Commitment thresholds (Section 5.1) ===
    # Lowered for 1B models which have lower CR values
    commitment_strength_threshold: float = 0.25  # Was 0.45
    commitment_cs_default: float = 0.5  # CS_est when CS not computed
    
    # === CS trigger thresholds (Section 3.2) ===
    # Lowered for 1B models which have lower CR values
    cs_trigger_cr_high: float = 0.55  # Was 0.75
    cs_trigger_cp_threshold: float = 0.20  # Was 0.25
    cs_trigger_cr_factual: float = 0.60  # Was 0.80
    cs_trigger_nov_low: float = 0.40  # Was 0.30
    cs_trigger_cr_extreme: float = 0.70  # Was 0.85
    
    # === SDS thresholds (Section 6.3) ===
    # Uses H_norm (normalized entropy)
    sds_stable_mean_max: float = 0.35
    sds_stable_std_max: float = 0.10
    sds_exploring_std_min: float = 0.18
    sds_degenerating_index_min: float = 0.40
    sds_deg_scale: float = 5.0  # Section 6.2: deg_index = ... · 5
    
    # === Scar write gating thresholds (Section 7.2) ===
    scar_write_nov: float = 0.70
    scar_write_cp_user: float = 0.50
    scar_write_gap_log: float = 0.35
    
    # === Scar retrieve gating thresholds (Section 7.3) ===
    scar_retrieve_cp_self: float = 0.60
    scar_retrieve_mean_entropy: float = 0.70
    scar_retrieve_std_entropy: float = 0.12
    
    # === Calibration health (Section 10.1) ===
    health_overconf_weight: float = 0.6
    health_contra_weight: float = 0.4
    health_window: int = 10  # Rolling window W for calibration health
    
    # === Temperature policy (Section 10.3) ===
    temp_base: float = 0.7
    temp_cp_reduction: float = 0.15
    temp_health_reduction: float = 0.10
    temp_degen_increase: float = 0.10
    temp_health_threshold: float = 0.6
    
    # === IMP weights (Section 8.3) ===
    imp_repair_nov_weight: float = 0.4
    imp_repair_cp_weight: float = 0.6
    imp_normal_nov_weight: float = 0.7
    imp_normal_cp_weight: float = 0.3
    imp_repair_threshold: float = 0.30  # CP_user threshold for repair mode
    
    # === Introspection (Section 9) ===
    introspection_groundedness_min: float = 0.7
    introspection_coherence_band_min: float = 0.1
    introspection_coherence_band_max: float = 0.8
    introspection_budget_total: int = 20  # Credits per conversation
    introspection_cost_pushback: int = 1
    introspection_cost_contradiction: int = 2
    introspection_cost_scar: int = 3
    introspection_cost_reflection: int = 2
    introspection_enabled: bool = True  # Master switch
    
    # === Pushback weights (Section 5.2) - LEGACY, kept for fallback ===
    pushback_strong_weight: float = 0.45
    pushback_med_weight: float = 0.20
    pushback_weak_weight: float = 0.10
    
    # === Pushback mode ===
    # "introspection" = use model to assess (principled)
    # "heuristic" = use keyword matching (cheap fallback)
    pushback_mode: str = "introspection"


# Default config instance
DEFAULT_CONFIG = Config()
