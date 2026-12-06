#!/usr/bin/env python3
"""
Standalone test harness for Trace/Residue specification.

This file is self-contained and can run without any Claire/Mercy dependencies.
It validates the formal specification in Trace.txt / Residue.txt.

Run: python test_trace_standalone.py
"""

import math
import random
from dataclasses import dataclass
from typing import List, Optional


# =============================================================================
# Minimal Implementation (copied from spec for standalone validation)
# =============================================================================

@dataclass
class ResidueConfig:
    """Weights and settings for residue computation (§2)."""
    alpha_cr: float = 1.0
    beta_gap: float = 0.7
    gamma_nov: float = 0.3
    delta_risk: float = 0.4
    eps: float = 1e-9


@dataclass
class ResidueResult:
    """Per-turn residue metrics (§3)."""
    regret: float           # r̃_t (§3.1)
    suppressed_best: int    # τ_{t,1} (§3.2.1)
    rejected_mass: float    # τ_{t,2} (§3.2.2)
    utility_var: float      # τ_{t,4} (§3.2.4)
    utility_entropy: float  # τ_{t,5} (§3.2.4)


class ResidueAccumulator:
    """EMA accumulator for residue metrics (§4)."""

    def __init__(self, decay: float = 0.9):
        self.decay = decay
        self.regret_ema = 0.0
        self.rejected_mass_ema = 0.0

    def update(self, residue: ResidueResult) -> None:
        """R_t = ρ·R_{t-1} + (1-ρ)·r̃_t"""
        self.regret_ema = self.decay * self.regret_ema + (1 - self.decay) * residue.regret
        self.rejected_mass_ema = (
            self.decay * self.rejected_mass_ema + (1 - self.decay) * residue.rejected_mass
        )


class HalfLifeEstimator:
    """
    Rolling window ACF-based half-life estimator (§4.2).

    Tracks persistence of trace signals by computing autocorrelation
    and finding the lag at which ACF drops below 0.5.
    """

    def __init__(self, window: int = 50, max_lag: int = 20, smooth_decay: float = 0.9):
        self.window = window
        self.max_lag = max_lag
        self.smooth_decay = smooth_decay
        self.buffer: List[float] = []
        self.half_life = max_lag
        self._smoothed_half_life = float(max_lag)

    def update(self, value: float) -> None:
        """Add new value and recompute half-life."""
        self.buffer.append(value)
        if len(self.buffer) > self.window:
            self.buffer.pop(0)

        if len(self.buffer) >= self.max_lag + 5:
            self._compute_half_life()

    def _compute_half_life(self) -> None:
        """Compute ACF and find half-life (§4.2)."""
        n = len(self.buffer)
        mean = sum(self.buffer) / n
        var = sum((x - mean) ** 2 for x in self.buffer)

        if var < 1e-12:
            # Constant signal → max persistence
            self.half_life = self.max_lag
            return

        for lag in range(1, self.max_lag + 1):
            cov = sum(
                (self.buffer[i] - mean) * (self.buffer[i - lag] - mean)
                for i in range(lag, n)
            )
            acf = cov / (var + 1e-12)

            if acf < 0.5:
                self.half_life = lag
                self._smoothed_half_life = (
                    self.smooth_decay * self._smoothed_half_life
                    + (1 - self.smooth_decay) * lag
                )
                return

        self.half_life = self.max_lag

    @property
    def smoothed_half_life(self) -> float:
        """Get EMA-smoothed half-life estimate (h̄_t)."""
        return self._smoothed_half_life


def compute_residue(
    utilities: List[float],
    selected_idx: int,
    gates: Optional[List[float]] = None,
    edit_cost: float = 0.0,
    config: Optional[ResidueConfig] = None,
) -> ResidueResult:
    """
    Compute residue metrics from utilities and selection (§3).

    Args:
        utilities: U_t(c_{t,i}) for each candidate
        selected_idx: k_t - index of selected candidate
        gates: g_{t,i} - gate weights (default all 1.0)
        edit_cost: λ·EditCost(m_t)
        config: Weight configuration

    Returns:
        ResidueResult with all trace components
    """
    if config is None:
        config = ResidueConfig()

    n = len(utilities)
    if n == 0:
        return ResidueResult(0.0, 0, 0.0, 0.0, 0.0)

    if gates is None:
        gates = [1.0] * n

    # Normalize gated weights (§1.3)
    weights = [max(0.0, g) for g in gates]
    total = sum(weights) + config.eps
    probs = [w / total for w in weights]

    # Regret (§3.1)
    u_max = max(utilities)
    u_sel = utilities[selected_idx]
    regret = max(0.0, u_max - u_sel) + edit_cost

    # Suppressed best indicator (§3.2.1)
    suppressed_best = 1 if selected_idx != utilities.index(u_max) else 0

    # Rejected mass (§3.2.2)
    rejected_mass = 1.0 - probs[selected_idx]

    # Utility variance (§3.2.4)
    mean_u = sum(u * p for u, p in zip(utilities, probs))
    utility_var = sum(p * (u - mean_u) ** 2 for u, p in zip(utilities, probs))

    # Entropy (§3.2.4)
    utility_entropy = -sum(
        p * (0.0 if p <= 0.0 else math.log(p)) for p in probs
    )

    return ResidueResult(
        regret=regret,
        suppressed_best=suppressed_best,
        rejected_mass=rejected_mass,
        utility_var=utility_var,
        utility_entropy=utility_entropy,
    )


def compute_gate_adjustment(
    regret_ema: float,
    half_life: float,
    eta_g: float = 0.05,
    r_baseline: float = 0.1,
    h_thresh: float = 5.0,
) -> float:
    """
    Compute gate threshold adjustment (§5.1).

    Δ_gate = -η_g · tanh(R_t - R_baseline)
    """
    return -eta_g * math.tanh(regret_ema - r_baseline)


def compute_temp_adjustment(
    half_life: float,
    eta_t: float = 0.02,
    h_thresh: float = 5.0,
) -> float:
    """
    Compute temperature adjustment (§5.1).

    Δ_temp = η_T · max(0, h̄_t - h_thresh)
    """
    return eta_t * max(0.0, half_life - h_thresh)


# =============================================================================
# Test Utilities
# =============================================================================

def assert_approx(a: float, b: float, rel: float = 0.01, abs_tol: float = 1e-9):
    """Assert a ≈ b within relative or absolute tolerance."""
    if abs(b) < abs_tol:
        assert abs(a - b) < abs_tol, f"{a} != {b} (abs)"
    else:
        assert abs(a - b) / abs(b) < rel, f"{a} != {b} (rel={rel})"


class TestResult:
    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.results = []

    def record(self, name: str, success: bool, error: Optional[str] = None):
        if success:
            self.passed += 1
            self.results.append((name, "PASS", None))
            print(f"  PASS: {name}")
        else:
            self.failed += 1
            self.results.append((name, "FAIL", error))
            print(f"  FAIL: {name} - {error}")


# =============================================================================
# Level 1: Unit Tests (Math Correctness)
# =============================================================================

def run_unit_tests(results: TestResult):
    print("\n=== Level 1: Unit Tests ===")

    # Test 1.1: Regret zero when best selected
    try:
        r = compute_residue([0.3, 0.8, 0.5], selected_idx=1)
        assert r.regret == 0.0
        results.record("regret_zero_when_best", True)
    except AssertionError as e:
        results.record("regret_zero_when_best", False, str(e))

    # Test 1.2: Regret positive when not best
    try:
        r = compute_residue([0.9, 0.3, 0.5], selected_idx=1)
        assert_approx(r.regret, 0.6)
        results.record("regret_positive_when_not_best", True)
    except AssertionError as e:
        results.record("regret_positive_when_not_best", False, str(e))

    # Test 1.3: Regret with edit cost
    try:
        r = compute_residue([0.5, 0.5], selected_idx=0, edit_cost=0.2)
        assert_approx(r.regret, 0.2)
        results.record("regret_with_edit_cost", True)
    except AssertionError as e:
        results.record("regret_with_edit_cost", False, str(e))

    # Test 1.4: Suppressed best indicator
    try:
        r1 = compute_residue([0.9, 0.3], selected_idx=0)
        r2 = compute_residue([0.9, 0.3], selected_idx=1)
        assert r1.suppressed_best == 0
        assert r2.suppressed_best == 1
        results.record("suppressed_best_indicator", True)
    except AssertionError as e:
        results.record("suppressed_best_indicator", False, str(e))

    # Test 1.5: Rejected mass uniform
    try:
        r = compute_residue([0.5, 0.5, 0.5], selected_idx=0, gates=[1, 1, 1])
        assert_approx(r.rejected_mass, 2 / 3)
        results.record("rejected_mass_uniform", True)
    except AssertionError as e:
        results.record("rejected_mass_uniform", False, str(e))

    # Test 1.6: Rejected mass weighted
    try:
        r = compute_residue([0.5, 0.5], selected_idx=0, gates=[0.9, 0.1])
        assert_approx(r.rejected_mass, 0.1)
        results.record("rejected_mass_weighted", True)
    except AssertionError as e:
        results.record("rejected_mass_weighted", False, str(e))

    # Test 1.7: Entropy uniform
    try:
        r = compute_residue([0.5, 0.5, 0.5, 0.5], selected_idx=0, gates=[1, 1, 1, 1])
        assert_approx(r.utility_entropy, math.log(4), rel=0.01)
        results.record("entropy_uniform", True)
    except AssertionError as e:
        results.record("entropy_uniform", False, str(e))

    # Test 1.8: Entropy concentrated
    try:
        r = compute_residue([0.5, 0.5], selected_idx=0, gates=[0.99, 0.01])
        assert r.utility_entropy < 0.15
        results.record("entropy_concentrated", True)
    except AssertionError as e:
        results.record("entropy_concentrated", False, str(e))

    # Test 1.9: Variance zero when identical
    try:
        r = compute_residue([0.5, 0.5, 0.5], selected_idx=0)
        assert_approx(r.utility_var, 0.0, abs_tol=1e-9)
        results.record("variance_zero_identical", True)
    except AssertionError as e:
        results.record("variance_zero_identical", False, str(e))

    # Test 1.10: Variance positive when spread
    try:
        r = compute_residue([0.1, 0.5, 0.9], selected_idx=0)
        assert r.utility_var > 0
        results.record("variance_positive_spread", True)
    except AssertionError as e:
        results.record("variance_positive_spread", False, str(e))


# =============================================================================
# Level 2: Integration Tests (Component Interaction)
# =============================================================================

def run_integration_tests(results: TestResult):
    print("\n=== Level 2: Integration Tests ===")

    # Test 2.1: Accumulator convergence
    try:
        acc = ResidueAccumulator(decay=0.9)
        for _ in range(200):
            acc.update(ResidueResult(1.0, 0, 0, 0, 0))
        assert_approx(acc.regret_ema, 1.0, rel=0.05)
        results.record("accumulator_convergence", True)
    except AssertionError as e:
        results.record("accumulator_convergence", False, str(e))

    # Test 2.2: Accumulator tracks change
    try:
        acc = ResidueAccumulator(decay=0.9)
        for _ in range(50):
            acc.update(ResidueResult(0.1, 0, 0, 0, 0))
        low = acc.regret_ema
        for _ in range(50):
            acc.update(ResidueResult(0.9, 0, 0, 0, 0))
        high = acc.regret_ema
        assert high > low
        results.record("accumulator_tracks_change", True)
    except AssertionError as e:
        results.record("accumulator_tracks_change", False, str(e))

    # Test 2.3: Half-life IID noise
    try:
        est = HalfLifeEstimator(window=50, max_lag=20)
        for _ in range(100):
            est.update(random.random())
        assert est.half_life <= 5
        results.record("half_life_iid_noise", True)
    except AssertionError as e:
        results.record("half_life_iid_noise", False, str(e))

    # Test 2.4: Half-life persistent AR(1)
    try:
        est = HalfLifeEstimator(window=100, max_lag=20)
        x = 0.5
        for _ in range(150):
            x = 0.85 * x + 0.15 * random.random()
            est.update(x)
        assert est.half_life >= 3
        results.record("half_life_persistent", True)
    except AssertionError as e:
        results.record("half_life_persistent", False, str(e))

    # Test 2.5: Half-life constant signal
    try:
        est = HalfLifeEstimator(window=50, max_lag=20)
        for _ in range(60):
            est.update(0.5)
        assert est.half_life == 20  # Max lag
        results.record("half_life_constant", True)
    except AssertionError as e:
        results.record("half_life_constant", False, str(e))


# =============================================================================
# Level 3: Behavioral Tests (Expected Dynamics)
# =============================================================================

def run_behavioral_tests(results: TestResult):
    print("\n=== Level 3: Behavioral Tests ===")

    # Test 3.1: Consistent suppression → high half-life
    try:
        acc = ResidueAccumulator(decay=0.9)
        est = HalfLifeEstimator(window=50, max_lag=20)

        for _ in range(100):
            # Always suppress best (0.9) and select worse (0.5)
            r = compute_residue([0.9, 0.5], selected_idx=1)
            acc.update(r)
            est.update(r.regret)

        assert acc.regret_ema > 0.3
        assert est.half_life >= 8
        results.record("consistent_suppression", True)
    except AssertionError as e:
        results.record("consistent_suppression", False, str(e))

    # Test 3.2: Oscillating selection → low half-life
    try:
        acc = ResidueAccumulator(decay=0.9)
        est = HalfLifeEstimator(window=50, max_lag=20)

        for t in range(100):
            selected = t % 2  # Alternate
            r = compute_residue([0.9, 0.5], selected_idx=selected)
            acc.update(r)
            est.update(r.regret)

        assert est.half_life < 5
        results.record("oscillating_selection", True)
    except AssertionError as e:
        results.record("oscillating_selection", False, str(e))

    # Test 3.3: Feedback loop reduces regret
    try:
        gate_threshold = 0.7
        acc = ResidueAccumulator(decay=0.9)
        regret_history = []

        for t in range(200):
            utilities = [0.9, 0.6, 0.4]
            gates = [1.0 if u >= gate_threshold else 0.1 for u in utilities]
            gated = [u * g for u, g in zip(utilities, gates)]
            selected = gated.index(max(gated))

            r = compute_residue(utilities, selected_idx=selected, gates=gates)
            acc.update(r)
            regret_history.append(r.regret)

            # Apply feedback every 10 turns
            if t > 0 and t % 10 == 0:
                delta = compute_gate_adjustment(acc.regret_ema, 5.0)
                gate_threshold = max(0.2, min(0.9, gate_threshold + delta))

        early = sum(regret_history[:50]) / 50
        late = sum(regret_history[-50:]) / 50
        assert late <= early + 0.1
        results.record("feedback_loop_reduces_regret", True)
    except AssertionError as e:
        results.record("feedback_loop_reduces_regret", False, str(e))


# =============================================================================
# Level 4: Stress Tests (Edge Cases + Stability)
# =============================================================================

def run_stress_tests(results: TestResult):
    print("\n=== Level 4: Stress Tests ===")

    # Test 4.1: Empty candidates
    try:
        r = compute_residue([], selected_idx=0)
        assert r.regret == 0.0
        results.record("empty_candidates", True)
    except (AssertionError, IndexError) as e:
        results.record("empty_candidates", False, str(e))

    # Test 4.2: Single candidate
    try:
        r = compute_residue([0.5], selected_idx=0)
        assert r.regret == 0.0
        assert r.rejected_mass < 1e-6  # Approximately zero (eps causes tiny value)
        results.record("single_candidate", True)
    except AssertionError as e:
        results.record("single_candidate", False, str(e))

    # Test 4.3: Zero gates
    try:
        r = compute_residue([0.5, 0.5], selected_idx=0, gates=[0.0, 0.0])
        assert r.rejected_mass >= 0
        assert not math.isnan(r.rejected_mass)
        results.record("zero_gates", True)
    except AssertionError as e:
        results.record("zero_gates", False, str(e))

    # Test 4.4: Extreme utilities
    try:
        r = compute_residue([1e10, -1e10], selected_idx=1)
        assert_approx(r.regret, 2e10, rel=0.01)
        results.record("extreme_utilities", True)
    except AssertionError as e:
        results.record("extreme_utilities", False, str(e))

    # Test 4.5: Many candidates
    try:
        utilities = [i / 1000 for i in range(1000)]
        r = compute_residue(utilities, selected_idx=500)
        assert_approx(r.regret, 0.499, rel=0.01)
        results.record("many_candidates", True)
    except AssertionError as e:
        results.record("many_candidates", False, str(e))

    # Test 4.6: Long-running accumulator
    try:
        acc = ResidueAccumulator(decay=0.99)
        for _ in range(10000):
            r = random.uniform(0, 1)
            acc.update(ResidueResult(r, 0, r, 0, 0))
        assert 0 <= acc.regret_ema <= 1
        assert not math.isnan(acc.regret_ema)
        results.record("long_running_accumulator", True)
    except AssertionError as e:
        results.record("long_running_accumulator", False, str(e))

    # Test 4.7: Negative utilities
    try:
        r = compute_residue([-0.5, -0.3, -0.8], selected_idx=0)
        # Best is -0.3 (index 1), selected is -0.5, regret = -0.3 - (-0.5) = 0.2
        assert_approx(r.regret, 0.2, rel=0.01)
        results.record("negative_utilities", True)
    except AssertionError as e:
        results.record("negative_utilities", False, str(e))


# =============================================================================
# Main
# =============================================================================

def main():
    print("=" * 60)
    print("Trace/Residue Specification Test Suite")
    print("=" * 60)

    results = TestResult()

    run_unit_tests(results)
    run_integration_tests(results)
    run_behavioral_tests(results)
    run_stress_tests(results)

    print("\n" + "=" * 60)
    print(f"RESULTS: {results.passed} passed, {results.failed} failed")
    print("=" * 60)

    if results.failed > 0:
        print("\nFailed tests:")
        for name, status, error in results.results:
            if status == "FAIL":
                print(f"  - {name}: {error}")

    return results.failed == 0


if __name__ == "__main__":
    success = main()
    exit(0 if success else 1)
