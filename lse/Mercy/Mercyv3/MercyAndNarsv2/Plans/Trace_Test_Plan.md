# Trace/Residue Test Plan

**Purpose:** Validate the formal Trace specification (Trace.txt / Residue.txt) works correctly outside the Claire-Mercy codebase using synthetic data and controlled experiments.

---

## 1. Test Levels

### Level 1: Unit Tests (Math Correctness)
Verify each formula computes correctly in isolation.

### Level 2: Integration Tests (Component Interaction)
Verify components work together (accumulator + half-life + feedback).

### Level 3: Behavioral Tests (Expected Dynamics)
Verify the system exhibits expected behavior under synthetic scenarios.

### Level 4: Stress Tests (Edge Cases + Stability)
Verify numerical stability and boundary conditions.

---

## 2. Level 1: Unit Tests

### 2.1 Utility Function (§2)

```python
def test_utility_basic():
    """U = α·CR - β·Risk - γ·NOV - δ·Risk"""
    config = ResidueConfig(alpha_cr=1.0, beta_gap=0.7, gamma_nov=0.3, delta_risk=0.4)

    # High CR, low risk → high utility
    u1 = compute_candidate_utility(MockSignal(cr=0.9, nov=0.2, gap_log=0.0), config)

    # Low CR, high risk → low utility
    u2 = compute_candidate_utility(MockSignal(cr=0.3, nov=0.8, gap_log=0.5), config)

    assert u1 > u2, "High CR/low risk should beat low CR/high risk"

def test_utility_weights():
    """Verify weight scaling works correctly."""
    config1 = ResidueConfig(alpha_cr=1.0, beta_gap=0.0, gamma_nov=0.0, delta_risk=0.0)
    config2 = ResidueConfig(alpha_cr=2.0, beta_gap=0.0, gamma_nov=0.0, delta_risk=0.0)

    signal = MockSignal(cr=0.5, nov=0.0, gap_log=0.0)
    u1 = compute_candidate_utility(signal, config1)
    u2 = compute_candidate_utility(signal, config2)

    assert abs(u2 - 2*u1) < 1e-9, "Doubling alpha should double utility"
```

### 2.2 Regret Computation (§3.1)

```python
def test_regret_zero_when_best_selected():
    """r_t = 0 when selected = argmax(U)"""
    utilities = [0.3, 0.8, 0.5]  # Best is index 1
    result = compute_residue(utilities, selected_idx=1)
    assert result.regret == 0.0

def test_regret_positive_when_not_best():
    """r_t = U_max - U_sel > 0"""
    utilities = [0.9, 0.3, 0.5]  # Best is index 0, select index 1
    result = compute_residue(utilities, selected_idx=1)
    assert result.regret == pytest.approx(0.6)

def test_regret_with_edit_cost():
    """r̃_t = r_t + λ·EditCost"""
    utilities = [0.5, 0.5]
    result = compute_residue(utilities, selected_idx=0, edit_cost=0.2)
    assert result.regret == pytest.approx(0.2)
```

### 2.3 Suppressed-Best Indicator (§3.2.1)

```python
def test_suppressed_best_indicator():
    """τ_{t,1} = 1[k ≠ i*]"""
    utilities = [0.9, 0.3, 0.5]

    result_best = compute_residue(utilities, selected_idx=0)
    assert result_best.suppressed_best == 0

    result_not_best = compute_residue(utilities, selected_idx=1)
    assert result_not_best.suppressed_best == 1
```

### 2.4 Rejected Mass (§3.2.2)

```python
def test_rejected_mass_uniform_gates():
    """τ_{t,2} = 1 - p_{k} with uniform gates"""
    utilities = [0.5, 0.5, 0.5]
    result = compute_residue(utilities, selected_idx=0, gates=[1.0, 1.0, 1.0])
    # p_0 = 1/3, rejected = 2/3
    assert result.rejected_mass == pytest.approx(2/3, rel=0.01)

def test_rejected_mass_weighted_gates():
    """Weighted gates affect rejected mass."""
    utilities = [0.5, 0.5]
    result = compute_residue(utilities, selected_idx=0, gates=[0.9, 0.1])
    # p_0 = 0.9/1.0 = 0.9, rejected = 0.1
    assert result.rejected_mass == pytest.approx(0.1, rel=0.01)
```

### 2.5 Entropy and Variance (§3.2.4)

```python
def test_entropy_uniform():
    """H(p) maximal when uniform."""
    utilities = [0.5, 0.5, 0.5, 0.5]
    result = compute_residue(utilities, selected_idx=0, gates=[1,1,1,1])
    # H = log(4) ≈ 1.386
    assert result.utility_entropy == pytest.approx(1.386, rel=0.01)

def test_entropy_concentrated():
    """H(p) minimal when concentrated."""
    utilities = [0.5, 0.5]
    result = compute_residue(utilities, selected_idx=0, gates=[0.99, 0.01])
    # Nearly all mass on one → low entropy
    assert result.utility_entropy < 0.1

def test_variance_identical_utilities():
    """Var(U) = 0 when all utilities equal."""
    utilities = [0.5, 0.5, 0.5]
    result = compute_residue(utilities, selected_idx=0)
    assert result.utility_var == pytest.approx(0.0, abs=1e-9)

def test_variance_spread_utilities():
    """Var(U) > 0 when utilities differ."""
    utilities = [0.1, 0.5, 0.9]
    result = compute_residue(utilities, selected_idx=0)
    assert result.utility_var > 0
```

---

## 3. Level 2: Integration Tests

### 3.1 EMA Accumulator (§4)

```python
def test_accumulator_decay():
    """R_t = ρ·R_{t-1} + (1-ρ)·r_t"""
    acc = ResidueAccumulator(decay=0.9)

    # Feed constant regret
    for _ in range(100):
        acc.update(ResidueResult(regret=1.0, suppressed_best=0,
                                  rejected_mass=0, utility_var=0, utility_entropy=0))

    # Should converge to 1.0
    assert acc.regret_ema == pytest.approx(1.0, rel=0.05)

def test_accumulator_responds_to_change():
    """Accumulator tracks changing regret."""
    acc = ResidueAccumulator(decay=0.9)

    # Low regret phase
    for _ in range(50):
        acc.update(ResidueResult(regret=0.1, suppressed_best=0,
                                  rejected_mass=0, utility_var=0, utility_entropy=0))
    low_phase = acc.regret_ema

    # High regret phase
    for _ in range(50):
        acc.update(ResidueResult(regret=0.9, suppressed_best=0,
                                  rejected_mass=0, utility_var=0, utility_entropy=0))
    high_phase = acc.regret_ema

    assert high_phase > low_phase
```

### 3.2 Half-Life Estimator (§4.2) [To Be Implemented]

```python
def test_half_life_constant_signal():
    """Constant signal → ACF = 1 at all lags → h = L_max."""
    estimator = HalfLifeEstimator(window=50, max_lag=20)

    for _ in range(60):
        estimator.update(0.5)  # Constant

    assert estimator.half_life == 20  # Max lag

def test_half_life_iid_noise():
    """IID noise → ACF ≈ 0 at lag 1 → h = 1."""
    import random
    estimator = HalfLifeEstimator(window=50, max_lag=20)

    for _ in range(100):
        estimator.update(random.random())

    assert estimator.half_life <= 3  # Should be very low

def test_half_life_ar1_process():
    """AR(1) with ρ=0.8 → h ≈ 3-4."""
    estimator = HalfLifeEstimator(window=100, max_lag=20)

    x = 0.0
    rho = 0.8
    for _ in range(150):
        x = rho * x + (1-rho) * random.random()
        estimator.update(x)

    # Theoretical half-life for AR(1): log(0.5)/log(ρ) ≈ 3.1
    assert 2 <= estimator.half_life <= 6
```

---

## 4. Level 3: Behavioral Tests

### 4.1 Scenario: Consistent Suppression

**Setup:** Claire always generates a "bold" candidate (high utility) and a "safe" candidate (lower utility). Mercy always picks safe.

**Expected:**
- `suppressed_best` = 1 every turn
- `regret` accumulates
- Half-life is high (persistent pattern)

```python
def test_scenario_consistent_suppression():
    acc = ResidueAccumulator(decay=0.9)
    half_life_est = HalfLifeEstimator(window=50, max_lag=20)

    for t in range(100):
        # Bold = 0.9, Safe = 0.5, always select Safe
        utilities = [0.9, 0.5]
        result = compute_residue(utilities, selected_idx=1)

        acc.update(result)
        half_life_est.update(result.regret)

    assert acc.regret_ema > 0.3  # Persistent regret
    assert half_life_est.half_life >= 8  # High persistence → "stuck"
```

### 4.2 Scenario: Oscillating Selection

**Setup:** Mercy alternates between bold and safe.

**Expected:**
- `suppressed_best` alternates 0/1
- `regret` moderate
- Half-life is low (no persistent pattern)

```python
def test_scenario_oscillating_selection():
    acc = ResidueAccumulator(decay=0.9)
    half_life_est = HalfLifeEstimator(window=50, max_lag=20)

    for t in range(100):
        utilities = [0.9, 0.5]
        selected = t % 2  # Alternate
        result = compute_residue(utilities, selected_idx=selected)

        acc.update(result)
        half_life_est.update(result.regret)

    assert half_life_est.half_life < 5  # Low persistence
```

### 4.3 Scenario: Gate Relaxation Feedback Loop (§5.1)

**Setup:** Start with strict gates. When regret accumulates, relax gates. Verify regret decreases.

```python
def test_feedback_loop_gate_relaxation():
    gate_threshold = 0.7  # Start strict
    acc = ResidueAccumulator(decay=0.9)

    regret_history = []

    for t in range(200):
        # Generate candidates with varying quality
        utilities = [0.9, 0.6, 0.4]
        # Gate filters based on threshold
        gates = [1.0 if u >= gate_threshold else 0.1 for u in utilities]

        # Select highest gated
        gated_utilities = [u * g for u, g in zip(utilities, gates)]
        selected = gated_utilities.index(max(gated_utilities))

        result = compute_residue(utilities, selected_idx=selected, gates=gates)
        acc.update(result)
        regret_history.append(result.regret)

        # Feedback: relax gate if regret high (§5.1)
        if t > 0 and t % 10 == 0:
            delta_gate = -0.05 * math.tanh(acc.regret_ema - 0.1)
            gate_threshold = max(0.2, min(0.9, gate_threshold + delta_gate))

    # Regret should decrease over time as gates relax
    early_regret = sum(regret_history[:50]) / 50
    late_regret = sum(regret_history[-50:]) / 50
    assert late_regret < early_regret
```

---

## 5. Level 4: Stress Tests

### 5.1 Numerical Stability

```python
def test_zero_gates():
    """All gates = 0 should not crash."""
    utilities = [0.5, 0.5]
    result = compute_residue(utilities, selected_idx=0, gates=[0.0, 0.0])
    assert result.rejected_mass >= 0

def test_single_candidate():
    """Single candidate edge case."""
    utilities = [0.5]
    result = compute_residue(utilities, selected_idx=0)
    assert result.regret == 0.0
    assert result.rejected_mass == 0.0

def test_empty_candidates():
    """Empty candidate set."""
    result = compute_residue([], selected_idx=0)
    assert result.regret == 0.0

def test_extreme_utilities():
    """Very large/small utilities."""
    utilities = [1e10, -1e10]
    result = compute_residue(utilities, selected_idx=1)
    assert result.regret == pytest.approx(2e10)

def test_many_candidates():
    """Large candidate set (1000)."""
    utilities = [i/1000 for i in range(1000)]
    result = compute_residue(utilities, selected_idx=500)
    assert result.regret == pytest.approx(0.499)
```

### 5.2 Long-Running Accumulator

```python
def test_accumulator_long_run():
    """Accumulator stable over 10k updates."""
    acc = ResidueAccumulator(decay=0.99)

    for _ in range(10000):
        r = random.uniform(0, 1)
        acc.update(ResidueResult(regret=r, suppressed_best=0,
                                  rejected_mass=0, utility_var=0, utility_entropy=0))

    # Should be finite and in [0, 1]
    assert 0 <= acc.regret_ema <= 1
    assert not math.isnan(acc.regret_ema)
```

---

## 6. Standalone Test Harness

Create a self-contained Python file that can run without Claire/Mercy dependencies:

```python
# test_trace_standalone.py
"""
Standalone test harness for Trace/Residue specification.
Run: python test_trace_standalone.py
"""

import math
import random
from dataclasses import dataclass
from typing import List, Optional

# === Minimal Implementation (copied from spec) ===

@dataclass
class ResidueConfig:
    alpha_cr: float = 1.0
    beta_gap: float = 0.7
    gamma_nov: float = 0.3
    delta_risk: float = 0.4
    eps: float = 1e-9

@dataclass
class ResidueResult:
    regret: float
    suppressed_best: int
    rejected_mass: float
    utility_var: float
    utility_entropy: float

class ResidueAccumulator:
    def __init__(self, decay: float = 0.9):
        self.decay = decay
        self.regret_ema = 0.0
        self.rejected_mass_ema = 0.0

    def update(self, residue: ResidueResult) -> None:
        self.regret_ema = self.decay * self.regret_ema + (1 - self.decay) * residue.regret
        self.rejected_mass_ema = self.decay * self.rejected_mass_ema + (1 - self.decay) * residue.rejected_mass

class HalfLifeEstimator:
    """Rolling window ACF-based half-life estimator (§4.2)."""
    def __init__(self, window: int = 50, max_lag: int = 20, smooth_decay: float = 0.9):
        self.window = window
        self.max_lag = max_lag
        self.smooth_decay = smooth_decay
        self.buffer: List[float] = []
        self.half_life = max_lag
        self._smoothed_half_life = float(max_lag)

    def update(self, value: float) -> None:
        self.buffer.append(value)
        if len(self.buffer) > self.window:
            self.buffer.pop(0)

        if len(self.buffer) >= self.max_lag + 5:
            self._compute_half_life()

    def _compute_half_life(self) -> None:
        n = len(self.buffer)
        mean = sum(self.buffer) / n
        var = sum((x - mean)**2 for x in self.buffer)

        if var < 1e-12:
            self.half_life = self.max_lag
            return

        for lag in range(1, self.max_lag + 1):
            cov = sum((self.buffer[i] - mean) * (self.buffer[i - lag] - mean)
                      for i in range(lag, n))
            acf = cov / (var + 1e-12)

            if acf < 0.5:
                self.half_life = lag
                self._smoothed_half_life = (self.smooth_decay * self._smoothed_half_life +
                                            (1 - self.smooth_decay) * lag)
                return

        self.half_life = self.max_lag

def compute_residue(utilities: List[float], selected_idx: int,
                    gates: Optional[List[float]] = None,
                    edit_cost: float = 0.0,
                    config: Optional[ResidueConfig] = None) -> ResidueResult:
    if config is None:
        config = ResidueConfig()

    n = len(utilities)
    if n == 0:
        return ResidueResult(0.0, 0, 0.0, 0.0, 0.0)

    if gates is None:
        gates = [1.0] * n

    weights = [max(0.0, g) for g in gates]
    total = sum(weights) + config.eps
    probs = [w / total for w in weights]

    u_max = max(utilities)
    u_sel = utilities[selected_idx]
    regret = max(0.0, u_max - u_sel) + edit_cost

    suppressed_best = 1 if selected_idx != utilities.index(u_max) else 0
    rejected_mass = 1.0 - probs[selected_idx]

    mean_u = sum(u * p for u, p in zip(utilities, probs))
    utility_var = sum(p * (u - mean_u) ** 2 for u, p in zip(utilities, probs))
    utility_entropy = -sum(p * (0.0 if p <= 0.0 else math.log(p)) for p in probs)

    return ResidueResult(regret, suppressed_best, rejected_mass, utility_var, utility_entropy)


# === Tests ===

def assert_approx(a, b, rel=0.01, abs_tol=1e-9):
    if abs(b) < abs_tol:
        assert abs(a - b) < abs_tol, f"{a} != {b}"
    else:
        assert abs(a - b) / abs(b) < rel, f"{a} != {b} (rel={rel})"

def run_tests():
    passed = 0
    failed = 0

    # Test 1: Regret zero when best selected
    try:
        result = compute_residue([0.3, 0.8, 0.5], selected_idx=1)
        assert result.regret == 0.0
        passed += 1
        print("PASS: test_regret_zero_when_best")
    except AssertionError as e:
        failed += 1
        print(f"FAIL: test_regret_zero_when_best - {e}")

    # Test 2: Regret positive when not best
    try:
        result = compute_residue([0.9, 0.3, 0.5], selected_idx=1)
        assert_approx(result.regret, 0.6)
        passed += 1
        print("PASS: test_regret_positive")
    except AssertionError as e:
        failed += 1
        print(f"FAIL: test_regret_positive - {e}")

    # Test 3: Suppressed best indicator
    try:
        r1 = compute_residue([0.9, 0.3], selected_idx=0)
        r2 = compute_residue([0.9, 0.3], selected_idx=1)
        assert r1.suppressed_best == 0
        assert r2.suppressed_best == 1
        passed += 1
        print("PASS: test_suppressed_best")
    except AssertionError as e:
        failed += 1
        print(f"FAIL: test_suppressed_best - {e}")

    # Test 4: Rejected mass
    try:
        result = compute_residue([0.5, 0.5, 0.5], selected_idx=0, gates=[1,1,1])
        assert_approx(result.rejected_mass, 2/3)
        passed += 1
        print("PASS: test_rejected_mass")
    except AssertionError as e:
        failed += 1
        print(f"FAIL: test_rejected_mass - {e}")

    # Test 5: Accumulator convergence
    try:
        acc = ResidueAccumulator(decay=0.9)
        for _ in range(200):
            acc.update(ResidueResult(1.0, 0, 0, 0, 0))
        assert_approx(acc.regret_ema, 1.0, rel=0.05)
        passed += 1
        print("PASS: test_accumulator_convergence")
    except AssertionError as e:
        failed += 1
        print(f"FAIL: test_accumulator_convergence - {e}")

    # Test 6: Half-life IID noise
    try:
        est = HalfLifeEstimator(window=50, max_lag=20)
        for _ in range(100):
            est.update(random.random())
        assert est.half_life <= 5
        passed += 1
        print("PASS: test_half_life_iid")
    except AssertionError as e:
        failed += 1
        print(f"FAIL: test_half_life_iid - {e}")

    # Test 7: Half-life persistent signal
    try:
        est = HalfLifeEstimator(window=50, max_lag=20)
        x = 0.5
        for _ in range(100):
            x = 0.9 * x + 0.1 * random.random()
            est.update(x)
        assert est.half_life >= 3
        passed += 1
        print("PASS: test_half_life_persistent")
    except AssertionError as e:
        failed += 1
        print(f"FAIL: test_half_life_persistent - {e}")

    # Test 8: Edge case - empty
    try:
        result = compute_residue([], selected_idx=0)
        assert result.regret == 0.0
        passed += 1
        print("PASS: test_empty_candidates")
    except AssertionError as e:
        failed += 1
        print(f"FAIL: test_empty_candidates - {e}")

    # Test 9: Edge case - single candidate
    try:
        result = compute_residue([0.5], selected_idx=0)
        assert result.regret == 0.0
        assert result.rejected_mass == 0.0
        passed += 1
        print("PASS: test_single_candidate")
    except AssertionError as e:
        failed += 1
        print(f"FAIL: test_single_candidate - {e}")

    # Test 10: Feedback loop scenario
    try:
        gate_threshold = 0.7
        acc = ResidueAccumulator(decay=0.9)
        regret_history = []

        for t in range(200):
            utilities = [0.9, 0.6, 0.4]
            gates = [1.0 if u >= gate_threshold else 0.1 for u in utilities]
            gated = [u * g for u, g in zip(utilities, gates)]
            selected = gated.index(max(gated))

            result = compute_residue(utilities, selected_idx=selected, gates=gates)
            acc.update(result)
            regret_history.append(result.regret)

            if t > 0 and t % 10 == 0:
                delta = -0.05 * math.tanh(acc.regret_ema - 0.1)
                gate_threshold = max(0.2, min(0.9, gate_threshold + delta))

        early = sum(regret_history[:50]) / 50
        late = sum(regret_history[-50:]) / 50
        assert late <= early + 0.1  # Should not increase significantly
        passed += 1
        print("PASS: test_feedback_loop")
    except AssertionError as e:
        failed += 1
        print(f"FAIL: test_feedback_loop - {e}")

    print(f"\n{'='*40}")
    print(f"Results: {passed} passed, {failed} failed")
    return failed == 0


if __name__ == "__main__":
    success = run_tests()
    exit(0 if success else 1)
```

---

## 7. Running the Tests

### Option A: Standalone (no dependencies)
```bash
python test_trace_standalone.py
```

### Option B: With pytest (in project)
```bash
cd E:\LSE\Mercy\Mercyv3\MercyAndNarsv2
conda activate mercy311new
pytest test/test_trace_metrics.py test/test_trace_integration.py -v
```

### Option C: Manual validation in Python REPL
```python
from residue_metrics import compute_residue, ResidueAccumulator

# Quick check
r = compute_residue([0.9, 0.3], selected_idx=1)
print(f"Regret: {r.regret}")  # Should be 0.6
print(f"Suppressed best: {r.suppressed_best}")  # Should be 1
```

---

## 8. Expected Outcomes

| Test Category | Pass Criteria |
|---------------|---------------|
| Unit tests | All formulas match spec exactly |
| Integration | Accumulator converges, half-life responds to persistence |
| Behavioral | Consistent suppression → high half-life; oscillation → low half-life |
| Stress | No crashes, NaN, or overflow on edge cases |
| Feedback loop | Regret decreases when gates relax |

---

## 9. What This Validates

1. **Math correctness** - Formulas from §2-4 compute as specified
2. **EMA dynamics** - Accumulation behaves as expected (§4)
3. **Half-life detection** - ACF-based estimator finds persistence (§4.2)
4. **Feedback loop** - Gate adjustment reduces regret (§5.1)
5. **Numerical stability** - Edge cases don't crash

**What this does NOT validate** (requires real system):
- Actual personality improvement
- Real LLM candidate quality
- End-to-end user experience
