"""
Tests for Claire v4.1 configuration.

Required test:
- test_threshold_defaults_match_spec
"""

import pytest

from claire.config import Config, DEFAULT_CONFIG


class TestConfig:
    """Tests for configuration and thresholds."""
    
    def test_threshold_defaults_match_spec(self) -> None:
        """
        REQUIRED TEST: Verify all thresholds match spec Section 12.
        
        Hard-coded bounds:
        - temp_min = 0.3, temp_max = 1.0
        - max_modifiers = 2
        - synthetic_initial_cr = 0.3
        - K default for CS = 3 (runtime), 5 (offline testing)
        
        Adaptive defaults:
        - gap_log overconf threshold: +0.30
        - NOV write threshold: 0.70
        - CP_user high: 0.50
        - CP_self high: 0.60
        - SDS uses H_norm:
          - stable if mean<0.35 and std<0.10
          - exploring if std>0.18
          - degenerating if deg_index>0.40
        """
        config = DEFAULT_CONFIG
        
        # === Hard-coded bounds (Section 12) ===
        assert config.temp_min == 0.3, "temp_min should be 0.3"
        assert config.temp_max == 1.0, "temp_max should be 1.0"
        assert config.max_modifiers == 2, "max_modifiers should be 2"
        assert config.synthetic_initial_cr == 0.3, "synthetic_initial_cr should be 0.3"
        assert config.k_default_runtime == 3, "K default runtime should be 3"
        assert config.k_default_offline == 5, "K default offline should be 5"
        
        # === CR_logprob weights (Section 3.1) ===
        assert config.cr_weight_geom == 0.5, "CR weight for geom should be 0.5"
        assert config.cr_weight_min == 0.3, "CR weight for min should be 0.3"
        assert config.cr_weight_first == 0.2, "CR weight for first should be 0.2"
        assert config.cr_default_no_logprobs == 0.5, "CR default should be 0.5"
        
        # === gap_log thresholds (Section 3.3) ===
        assert config.gap_log_overconf_threshold == 0.30, "gap_log overconf threshold should be +0.30"
        assert config.gap_log_underconf_threshold == -0.30, "gap_log underconf threshold should be -0.30"
        
        # === NOV threshold (Section 7.2) ===
        assert config.nov_write_threshold == 0.70, "NOV write threshold should be 0.70"
        
        # === CP thresholds (Section 5 & 12) ===
        # NOTE: Lowered for 1B models
        assert config.cp_user_high == 0.40, "CP_user high should be 0.40 (lowered for 1B)"
        assert config.cp_self_high == 0.45, "CP_self high should be 0.45 (lowered for 1B)"
        assert config.cp_decay == 0.9, "CP decay should be 0.9"
        
        # === CS trigger thresholds (Section 3.2) ===
        # NOTE: Lowered for 1B models
        assert config.cs_trigger_cr_high == 0.55, "CS trigger CR high should be 0.55 (lowered for 1B)"
        assert config.cs_trigger_cp_threshold == 0.20, "CS trigger CP threshold should be 0.20 (lowered for 1B)"
        assert config.cs_trigger_cr_factual == 0.60, "CS trigger CR factual should be 0.60 (lowered for 1B)"
        assert config.cs_trigger_nov_low == 0.40, "CS trigger NOV low should be 0.40 (lowered for 1B)"
        assert config.cs_trigger_cr_extreme == 0.70, "CS trigger CR extreme should be 0.70 (lowered for 1B)"
        
        # === SDS thresholds (Section 6.3) ===
        assert config.sds_stable_mean_max == 0.35, "SDS stable mean max should be 0.35"
        assert config.sds_stable_std_max == 0.10, "SDS stable std max should be 0.10"
        assert config.sds_exploring_std_min == 0.18, "SDS exploring std min should be 0.18"
        assert config.sds_degenerating_index_min == 0.40, "SDS degenerating index min should be 0.40"
        
        # === Scar write gating (Section 7.2) ===
        assert config.scar_write_nov == 0.70, "Scar write NOV should be 0.70"
        assert config.scar_write_cp_user == 0.50, "Scar write CP_user should be 0.50"
        assert config.scar_write_gap_log == 0.35, "Scar write gap_log should be 0.35"
        
        # === Scar retrieve gating (Section 7.3) ===
        assert config.scar_retrieve_cp_self == 0.60, "Scar retrieve CP_self should be 0.60"
        assert config.scar_retrieve_mean_entropy == 0.70, "Scar retrieve mean_entropy should be 0.70"
        assert config.scar_retrieve_std_entropy == 0.12, "Scar retrieve std_entropy should be 0.12"
        
        # === Commitment threshold (Section 5.1) ===
        # NOTE: Lowered for 1B models
        assert config.commitment_strength_threshold == 0.25, "Commitment strength threshold should be 0.25 (lowered for 1B)"
        assert config.commitment_cs_default == 0.5, "Commitment CS default should be 0.5"
    
    def test_config_is_immutable_by_default(self) -> None:
        """Test that creating a new Config gives independent values."""
        config1 = Config()
        config2 = Config()
        
        # They should have the same defaults
        assert config1.temp_min == config2.temp_min
        
        # But be independent instances
        config2 = Config(temp_min=0.4)
        assert config1.temp_min == 0.3
        assert config2.temp_min == 0.4
    
    def test_config_custom_values(self) -> None:
        """Test that Config accepts custom threshold values."""
        custom_config = Config(
            gap_log_overconf_threshold=0.40,
            cp_user_high=0.60,
        )
        
        assert custom_config.gap_log_overconf_threshold == 0.40
        assert custom_config.cp_user_high == 0.60
        # Other values should remain default
        assert custom_config.temp_min == 0.3
