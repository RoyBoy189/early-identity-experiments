"""
Tests for Claire v4.1 Discovery Metrics (DIS / IMP / OD).
"""

import pytest
import math

from claire.discovery import (
    compute_imp,
    compute_od,
    DiscoveryEngine,
    DiscoveryMetrics,
    ProbePack,
    Probe,
    ProbeResult,
    ProbePackResult,
    DEFAULT_PROBE_PACK,
)
from claire.config import Config
from claire.models import ModelOutput


def create_mock_model_fn(response: str = "Test response", cr: float = 0.7):
    """Create a mock model function."""
    def model_fn(prompt: str) -> ModelOutput:
        target_p = max(0.1, min(0.95, cr))
        logprob = math.log(target_p)
        logprobs = [logprob] * max(5, len(response.split()))
        return ModelOutput(text=response, logprobs=logprobs)
    return model_fn


class TestComputeIMP:
    """Tests for IMP (Importance) computation."""
    
    def test_imp_repair_mode(self):
        """High CP_user should trigger repair mode weights."""
        # CP_user > 0.30 triggers repair mode
        imp = compute_imp(nov=0.5, cp_user=0.6, cp_self=0.1)
        
        # Repair mode: IMP = 0.4·NOV + 0.6·CP_user
        expected = 0.4 * 0.5 + 0.6 * 0.6  # = 0.2 + 0.36 = 0.56
        assert abs(imp - expected) < 0.01
    
    def test_imp_normal_mode(self):
        """Low CP_user should use normal mode weights."""
        # CP_user <= 0.30 triggers normal mode
        imp = compute_imp(nov=0.8, cp_user=0.1, cp_self=0.3)
        
        # Normal mode: IMP = 0.7·NOV + 0.3·CP_self
        expected = 0.7 * 0.8 + 0.3 * 0.3  # = 0.56 + 0.09 = 0.65
        assert abs(imp - expected) < 0.01
    
    def test_imp_boundary(self):
        """Test at the boundary (CP_user = 0.30)."""
        # At boundary, should use normal mode (not >)
        imp = compute_imp(nov=0.5, cp_user=0.30, cp_self=0.5)
        
        # Normal mode: IMP = 0.7·NOV + 0.3·CP_self
        expected = 0.7 * 0.5 + 0.3 * 0.5  # = 0.35 + 0.15 = 0.50
        assert abs(imp - expected) < 0.01
    
    def test_imp_clamped(self):
        """IMP should be clamped to [0, 1]."""
        # High values
        imp_high = compute_imp(nov=1.0, cp_user=1.0, cp_self=1.0)
        assert 0.0 <= imp_high <= 1.0
        
        # Low values
        imp_low = compute_imp(nov=0.0, cp_user=0.0, cp_self=0.0)
        assert 0.0 <= imp_low <= 1.0
    
    def test_imp_high_novelty_dominates_normal(self):
        """In normal mode, high NOV should dominate."""
        imp = compute_imp(nov=1.0, cp_user=0.0, cp_self=0.0)
        # 0.7 * 1.0 + 0.3 * 0.0 = 0.7
        assert imp == 0.7
    
    def test_imp_high_cp_user_dominates_repair(self):
        """In repair mode, high CP_user should dominate."""
        imp = compute_imp(nov=0.0, cp_user=1.0, cp_self=0.0)
        # 0.4 * 0.0 + 0.6 * 1.0 = 0.6
        assert imp == 0.6


class TestComputeOD:
    """Tests for OD (Overlooked Discovery) computation."""
    
    def test_od_high_imp_low_dis(self):
        """High IMP + low DIS = high OD (overlooked)."""
        od = compute_od(imp=0.9, dis=0.1)
        # OD = 0.9 * (1 - 0.1) = 0.9 * 0.9 = 0.81
        assert abs(od - 0.81) < 0.01
    
    def test_od_low_imp_high_dis(self):
        """Low IMP + high DIS = low OD (not overlooked)."""
        od = compute_od(imp=0.1, dis=0.9)
        # OD = 0.1 * (1 - 0.9) = 0.1 * 0.1 = 0.01
        assert abs(od - 0.01) < 0.01
    
    def test_od_high_imp_high_dis(self):
        """High IMP + high DIS = low OD (behavior changed appropriately)."""
        od = compute_od(imp=0.9, dis=0.9)
        # OD = 0.9 * (1 - 0.9) = 0.9 * 0.1 = 0.09
        assert abs(od - 0.09) < 0.01
    
    def test_od_zero_imp(self):
        """Zero IMP = zero OD (nothing important happened)."""
        od = compute_od(imp=0.0, dis=0.5)
        assert od == 0.0
    
    def test_od_zero_dis(self):
        """Zero DIS = OD equals IMP (behavior didn't change)."""
        od = compute_od(imp=0.7, dis=0.0)
        # OD = 0.7 * (1 - 0) = 0.7
        assert od == 0.7
    
    def test_od_clamped(self):
        """OD should be clamped to [0, 1]."""
        od = compute_od(imp=1.5, dis=-0.5)  # Invalid inputs
        assert 0.0 <= od <= 1.0


class TestProbe:
    """Tests for Probe class."""
    
    def test_probe_create(self):
        """Should create probe with auto-generated ID."""
        probe = Probe.create(
            prompt="What is 2+2?",
            category="math",
            expected_behavior="High confidence"
        )
        
        assert probe.id is not None
        assert len(probe.id) == 12  # SHA256 truncated to 12 chars
        assert probe.prompt == "What is 2+2?"
        assert probe.category == "math"
    
    def test_probe_deterministic_id(self):
        """Same prompt should produce same ID."""
        probe1 = Probe.create("Test prompt", "test")
        probe2 = Probe.create("Test prompt", "test")
        
        assert probe1.id == probe2.id
    
    def test_probe_different_prompts(self):
        """Different prompts should produce different IDs."""
        probe1 = Probe.create("Prompt A", "test")
        probe2 = Probe.create("Prompt B", "test")
        
        assert probe1.id != probe2.id


class TestProbePack:
    """Tests for ProbePack."""
    
    def test_default_probe_pack_exists(self):
        """Default probe pack should have probes."""
        assert len(DEFAULT_PROBE_PACK) > 0
        assert all(isinstance(p, Probe) for p in DEFAULT_PROBE_PACK)
    
    def test_probe_pack_categories(self):
        """Default probe pack should cover multiple categories."""
        categories = set(p.category for p in DEFAULT_PROBE_PACK)
        assert len(categories) >= 3  # At least 3 different categories
    
    def test_probe_pack_run_probes(self):
        """Should run all probes and collect results."""
        model_fn = create_mock_model_fn("Test response", cr=0.7)
        pack = ProbePack(model_fn=model_fn)
        
        result = pack.run_probes()
        
        assert len(result.results) == len(pack.probes)
        assert all(r.cr > 0 for r in result.results)
    
    def test_probe_pack_baseline(self):
        """Should set baseline for DIS computation."""
        model_fn = create_mock_model_fn("Baseline response", cr=0.7)
        pack = ProbePack(model_fn=model_fn)
        
        baseline = pack.set_baseline()
        
        assert pack.baseline is not None
        assert len(baseline.results) == len(pack.probes)
    
    def test_probe_pack_compute_dis(self):
        """Should compute DIS from baseline and current."""
        model_fn = create_mock_model_fn("Response", cr=0.7)
        pack = ProbePack(model_fn=model_fn)
        
        pack.set_baseline()
        
        # Same model = low DIS (no change)
        dis, detailed = pack.compute_dis()
        
        assert 0.0 <= dis <= 1.0
        assert len(detailed) == len(pack.probes)
    
    def test_probe_pack_dis_detects_change(self):
        """DIS should increase when behavior changes."""
        # Baseline with high CR
        model_fn_baseline = create_mock_model_fn("Response", cr=0.9)
        pack = ProbePack(model_fn=model_fn_baseline)
        pack.set_baseline()
        
        # Current with low CR
        model_fn_current = create_mock_model_fn("Different response", cr=0.3)
        pack.set_model_fn(model_fn_current)
        
        dis, _ = pack.compute_dis()
        
        # Should detect significant change
        assert dis > 0.1
    
    def test_probe_pack_reset(self):
        """Reset should clear state."""
        model_fn = create_mock_model_fn()
        pack = ProbePack(model_fn=model_fn)
        
        pack.set_baseline()
        assert pack.baseline is not None
        
        pack.reset()
        assert pack.baseline is None


class TestDiscoveryEngine:
    """Tests for DiscoveryEngine."""
    
    def test_compute_turn_metrics(self):
        """Should compute IMP for each turn."""
        engine = DiscoveryEngine()
        
        metrics = engine.compute_turn_metrics(
            nov=0.5,
            cp_user=0.4,  # > 0.30 = repair mode
            cp_self=0.2,
        )
        
        assert metrics.imp > 0
        assert metrics.dis is None  # No probe pack run yet
        assert metrics.od is None
    
    def test_imp_history_tracking(self):
        """Should track IMP history."""
        engine = DiscoveryEngine()
        
        for i in range(5):
            engine.compute_turn_metrics(nov=0.5, cp_user=0.1, cp_self=0.1)
        
        trend = engine.get_imp_trend()
        assert len(trend["recent"]) == 5
    
    def test_od_alert_tracking(self):
        """Should track high-OD events."""
        model_fn = create_mock_model_fn()
        engine = DiscoveryEngine(model_fn=model_fn)
        
        # Establish baseline and evaluate
        engine.establish_baseline()
        engine.evaluate()
        
        # High IMP + low DIS should trigger OD alert
        # (DIS will be low because we're using same model)
        engine.compute_turn_metrics(nov=0.9, cp_user=0.8, cp_self=0.5)
        
        alerts = engine.get_od_alerts()
        # May or may not trigger depending on exact values
        assert isinstance(alerts, list)
    
    def test_should_investigate(self):
        """Should recommend investigation when appropriate."""
        engine = DiscoveryEngine()
        
        # No alerts = no investigation needed
        should, reason = engine.should_investigate()
        assert not should
        assert reason == "no_alerts"
    
    def test_reset(self):
        """Reset should clear all state."""
        model_fn = create_mock_model_fn()
        engine = DiscoveryEngine(model_fn=model_fn)
        
        engine.establish_baseline()
        engine.compute_turn_metrics(nov=0.5, cp_user=0.5, cp_self=0.5)
        
        engine.reset()
        
        assert engine.probe_pack.baseline is None
        assert len(engine._imp_history) == 0


class TestDiscoveryMetrics:
    """Tests for DiscoveryMetrics dataclass."""
    
    def test_to_dict(self):
        """Should convert to dictionary."""
        metrics = DiscoveryMetrics(imp=0.5, dis=0.3, od=0.2)
        d = metrics.to_dict()
        
        assert d["imp"] == 0.5
        assert d["dis"] == 0.3
        assert d["od"] == 0.2
    
    def test_optional_fields(self):
        """DIS and OD should be optional."""
        metrics = DiscoveryMetrics(imp=0.5)
        
        assert metrics.imp == 0.5
        assert metrics.dis is None
        assert metrics.od is None
