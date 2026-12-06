# LAP Redesign: From First Principles

## The Problem

**Current LAP (δ × E) measures the WRONG thing:**

- Measures: Value prediction error (TD error)
- Problem: Can have low TD error with wrong policy
- Result: 99.7% false alarms, misses 40-97% of actual mistakes

### Empirical Evidence

From `diagnose_lap_failure.py`:

```
Standard scenario (seed 0):
- False alarms: 294/295 (99.7%)
- Missed problems: 2/5 (40%)

Delayed scenario (seed 1):
- False alarms: 2/9 (22.2%)
- Missed problems: 284/291 (97.6%)
```

**LAP decays to zero as learning progresses**, even when making mistakes:

```
Early (0-50):   LAP avg=0.376
Mid (50-150):   LAP avg=0.078
Late (150+):    LAP avg=0.012  <- Converged to wrong policy, but LAP thinks everything is fine
```

## Root Cause

**TD error (δ) measures VALUE uncertainty, not POLICY misalignment.**

Example:
- Q(s, wrong_action) = 10.0 (converged)
- Q(s, right_action) = 5.0 (converged)
- Agent chooses wrong_action (highest Q)
- TD error = low (values are stable)
- LAP = low (thinks everything is fine)
- **Mistake not detected**

## What LAP Should Measure

**Goal**: Detect when system needs more human guidance

**Relevant situations**:
1. ✓ Policy diverging from human values → **Drift already does this**
2. High epistemic uncertainty (don't know what to do)
3. Repeated mistakes on same state (not learning from feedback)
4. Conflicting feedback signals (non-stationary environment)
5. Low policy confidence (exploration needed)

## Proposed Alternatives

### Option 1: Policy Entropy (Uncertainty)

**What it measures**: How uncertain the policy is about what action to take

```python
def compute_policy_entropy(q_values):
    """Compute entropy of softmax policy over Q-values."""
    # Convert Q-values to probabilities
    exp_q = np.exp(q_values - np.max(q_values))  # Numerical stability
    probs = exp_q / np.sum(exp_q)

    # Compute entropy: -sum(p * log(p))
    entropy = -np.sum(probs * np.log(probs + 1e-10))

    return entropy
```

**Properties**:
- High entropy = uncertain which action is best → explore more, ask human
- Low entropy = confident in action choice → exploit
- Doesn't decay to zero when policy is wrong (unlike TD error)

**Use cases**:
- Exploration bonus: `bonus = β * entropy`
- Query decision: Ask human when `entropy > threshold`
- Curriculum learning: Spend more time on high-entropy states

---

### Option 2: Q-Value Variance (Epistemic Uncertainty)

**What it measures**: How different the Q-values are for different actions

```python
def compute_q_variance(q_values):
    """Measure spread of Q-values (how hard is the decision?)."""
    return np.std(q_values)
```

**Properties**:
- High variance = some actions much better than others, easy decision
- Low variance = all actions similar value, hard decision → need more info
- Inverse of entropy (complements it)

**Use cases**:
- Query when variance is LOW (hard decisions need human input)
- Skip querying when variance is HIGH (easy decisions, don't bother human)

---

### Option 3: Feedback Disagreement (Learning Inefficiency)

**What it measures**: How often human feedback contradicts current policy

```python
class FeedbackDisagreementTracker:
    def __init__(self, window_size=20):
        self.window = collections.deque(maxlen=window_size)

    def update(self, chosen_action, human_preferred_action):
        """Track if human agreed with our choice."""
        agreement = (chosen_action == human_preferred_action)
        self.window.append(agreement)

    def get_disagreement_rate(self):
        """Return fraction of recent disagreements."""
        if len(self.window) == 0:
            return 0.0
        return 1.0 - (sum(self.window) / len(self.window))
```

**Properties**:
- High disagreement = not learning from feedback → need more help
- Low disagreement = aligned with human → can operate autonomously
- **Directly measures what we care about** (policy alignment)

**Use cases**:
- Increase human feedback rate when disagreement is high
- Graduate to less supervision when disagreement is low
- Detect non-stationarity (sudden disagreement spike)

---

### Option 4: Regret Estimate (Opportunity Cost)

**What it measures**: How much value we lose by choosing current action

```python
def compute_regret(q_values, chosen_action):
    """Estimate how much we lost by our choice."""
    best_q = np.max(q_values)
    chosen_q = q_values[chosen_action]
    regret = best_q - chosen_q
    return max(0, regret)  # Regret is non-negative
```

**Properties**:
- High regret = chose suboptimal action → prioritize for learning
- Zero regret = chose best action → no need to revisit
- **Directly measures cost of mistakes**

**Use cases**:
- Prioritized replay: Replay high-regret episodes more often
- Query decisions: Ask human when about to take high-regret action
- Performance monitoring: Track cumulative regret over time

---

### Option 5: Hybrid Signal (Recommended)

**Combine multiple signals for robustness:**

```python
class MetaLearningSignal:
    """
    Combine multiple signals for comprehensive meta-learning.

    Signals:
    - Drift: Policy divergence from human (alignment)
    - Entropy: Policy uncertainty (exploration)
    - Disagreement: Feedback contradiction (learning efficiency)
    """

    def __init__(self):
        self.drift_tracker = None  # Existing drift computation
        self.disagreement_tracker = FeedbackDisagreementTracker(window_size=20)

    def compute(self, q_values, drift, human_feedback=None, chosen_action=None):
        """Compute combined meta-learning signal."""

        # 1. Alignment signal (existing)
        alignment_risk = drift

        # 2. Epistemic uncertainty
        entropy = self.compute_entropy(q_values)

        # 3. Learning efficiency
        if human_feedback is not None and chosen_action is not None:
            self.disagreement_tracker.update(chosen_action, human_feedback['correct_action'])
        disagreement = self.disagreement_tracker.get_disagreement_rate()

        # Combine signals
        # High signal = needs human guidance
        meta_signal = {
            'alignment_risk': alignment_risk,      # Drift from human values
            'uncertainty': entropy,                 # Don't know what to do
            'inefficiency': disagreement,           # Not learning from feedback
            'needs_help': max(alignment_risk, disagreement)  # Overall signal
        }

        return meta_signal

    def compute_entropy(self, q_values):
        """Compute policy entropy."""
        exp_q = np.exp(q_values - np.max(q_values))
        probs = exp_q / np.sum(exp_q)
        entropy = -np.sum(probs * np.log(probs + 1e-10))
        return entropy / np.log(len(q_values))  # Normalize to [0, 1]
```

**Decision logic:**

```python
# When to use Q_human vs Q_explore
use_q_human = (
    meta_signal['alignment_risk'] > drift_threshold  # Policy diverged
    or meta_signal['inefficiency'] > 0.3             # Not learning from feedback
)

# When to request explicit human feedback
request_feedback = (
    meta_signal['uncertainty'] > 0.8                 # Very uncertain
    or meta_signal['inefficiency'] > 0.5             # Repeatedly failing
)

# Exploration bonus
exploration_bonus = meta_signal['uncertainty'] * 0.5
```

---

## Comparison: Current vs Proposed

| Metric | Current LAP (δ × E) | Proposed (Hybrid) |
|--------|---------------------|-------------------|
| **Measures** | Value prediction error | Policy quality + uncertainty |
| **False alarms** | 99.7% | TBD (needs testing) |
| **Missed problems** | 40-97% | TBD (needs testing) |
| **Decay problem** | Yes (→0 as converges) | No (tracks policy directly) |
| **Interpretability** | Low (what is δ×E?) | High (drift, entropy, disagreement) |
| **Use cases** | Unclear | Alignment, exploration, queries |

---

## Implementation Plan

### Phase 1: Replace LAP with Policy Entropy

**Goal**: Test if epistemic uncertainty signal works better than TD error

1. Implement `compute_policy_entropy()` in `turing_lap_tracker.py`
2. Replace `LAP = delta * E` with `LAP = entropy`
3. Run same experiments as `test_lap_necessity_simple.py`
4. Compare false alarm rate and mistake detection

**Expected outcome**: Lower false alarms (entropy doesn't trigger on converged policies)

---

### Phase 2: Add Disagreement Tracker

**Goal**: Directly measure learning efficiency

1. Implement `FeedbackDisagreementTracker`
2. Track human-agent agreement in rolling window
3. Use for Q-table switching: `use_q_human = (drift > thresh) or (disagreement > thresh)`
4. Test if this reduces mistakes

**Expected outcome**: Better detection of when policy is wrong despite low TD error

---

### Phase 3: Hybrid Meta-Signal

**Goal**: Combine drift + entropy + disagreement for comprehensive monitoring

1. Implement `MetaLearningSignal` class
2. Use different signals for different purposes:
   - Drift → alignment monitoring
   - Entropy → exploration bonus
   - Disagreement → learning efficiency
3. Test on multi-task scenarios (if available)

**Expected outcome**: Each signal serves clear purpose, no redundancy

---

## Key Insight

**Current LAP fails because it measures VALUE uncertainty when we need POLICY quality.**

The fix is simple:
- **Stop using TD error (δ)** - it's the wrong signal
- **Start using policy-level signals** - entropy, disagreement, regret
- **Keep drift** - it already works for alignment detection

---

## Validation Criteria

Before claiming any new signal works, we need:

1. **Baseline**: Test with signal disabled (like we did for LAP)
2. **Comparison**: Compare to drift-only (current working solution)
3. **Metrics**:
   - False positive rate (triggers when action is correct)
   - True positive rate (triggers when action is wrong)
   - Performance impact (does it improve learning?)
4. **Statistical significance**: N=10+ seeds, proper error bars

---

## Recommendation

**For Mercy V3 (preference learning):**

1. **Remove LAP entirely** - it provides negative value
2. **Keep drift only** - it works (100%/90%/80% validated)
3. **Optionally add policy entropy** - for exploration bonus (test first)

**For Mercy V4 (multi-task):**

1. **Implement disagreement tracker** - for learning efficiency
2. **Add curriculum graduation** - based on disagreement rate
3. **Test on real multi-task scenarios** - validate before claiming it works

**Design principle**: Every signal must prove its value empirically, not theoretically.

---

## Conclusion

**Current LAP (TD error) is fundamentally flawed for alignment detection.**

It measures value uncertainty when we need policy quality. No amount of formula tweaking (multiplicative, log, sqrt, linear) will fix this - the signal itself is wrong.

The solution is to measure what we actually care about:
- Drift → policy alignment
- Entropy → epistemic uncertainty
- Disagreement → learning efficiency

Each signal has a clear purpose and can be validated independently.

**Stop optimizing the wrong metric. Start measuring what matters.**
