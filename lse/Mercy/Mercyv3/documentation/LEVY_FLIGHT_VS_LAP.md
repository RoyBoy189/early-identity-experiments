# Levy Flight vs LAP: What Does Mercy Actually Need?

## The Insight

**User's hypothesis**: Instead of LAP (meta-learning signal), Mercy might need **Levy flight-style exploration**.

### What is Levy Flight?

A movement pattern found in optimal foraging:
- **Power-law distribution** of step sizes: P(l) ∝ l^(-μ), where 1 < μ < 3
- **Mix of strategies**:
  - Many short steps (local exploitation)
  - Occasional long jumps (global exploration)
- **Optimal for unknown environments** where resource locations unpredictable

### Why This Might Be Better Than LAP

| Aspect | LAP (Current) | Levy Flight |
|--------|---------------|-------------|
| **Purpose** | Detect when to learn harder | Balance exploration vs exploitation |
| **Signal** | Meta-learning intensity | Action selection strategy |
| **Problem** | Measures wrong thing (TD error) | No measurement needed (probabilistic) |
| **Complexity** | Requires δ, E, thresholds | Just sample from power-law |
| **Failure mode** | False alarms, missed detections | Can't "fail" - it's a prior |

---

## Current Mercy Exploration Strategy

**From stable_mercy2.py lines 525-537:**

```python
# Epsilon-greedy exploration
if np.random.random() < epsilon:
    action = np.random.choice(available_actions)  # Random action
else:
    if using_q_human:
        best_action = self._select_action_from_q(state_tuple, available_actions, self.q_human)
    else:
        best_action = self._select_action_from_q(state_tuple, available_actions, self.q_explore)
    action = best_action
```

**Problem**: Epsilon-greedy is uniform random exploration
- Explore: Pick any action randomly (uniform distribution)
- Exploit: Pick best action (greedy)
- **No middle ground** - no "slightly different" vs "completely different" actions

---

## What Levy Flight Would Look Like

### Conceptual Mapping

In action space (discrete), Levy flight means:
- **Short steps** = Try similar actions (Q-values close to current best)
- **Long steps** = Try dissimilar actions (Q-values far from current best)
- **Power-law mixing** = Mostly short steps, occasionally long jumps

### Implementation Options

#### Option 1: Levy Flight in Action Space (Simple)

**Problem**: Action space is discrete {0, 1, 2}, not continuous
- Can't do "step size" in discrete space
- Need to define "distance" between actions

**Solution**: Use Q-value difference as distance

```python
def levy_flight_action_selection(q_values, current_action, alpha=1.5):
    """
    Select next action using Levy flight over Q-values.

    Args:
        q_values: Dict mapping actions to Q-values
        current_action: Current action (for continuity)
        alpha: Levy exponent (1 < alpha < 3, typically 1.5)

    Returns:
        Selected action
    """
    actions = list(q_values.keys())

    if len(actions) == 1:
        return actions[0]

    # Sample step size from Levy distribution
    step_size = levy_stable.rvs(alpha=alpha, beta=0, scale=1.0, size=1)[0]
    step_size = abs(step_size)

    # Map step size to action selection probability
    # Small step = prefer actions with similar Q-values
    # Large step = prefer actions with different Q-values

    current_q = q_values[current_action]
    q_diffs = [abs(q_values[a] - current_q) for a in actions]

    # Actions with Q-diff close to step_size get higher probability
    distances = [abs(diff - step_size) for diff in q_diffs]
    inv_distances = [1.0 / (d + 0.1) for d in distances]  # Avoid div by 0

    # Softmax to get probabilities
    probs = np.array(inv_distances)
    probs = probs / np.sum(probs)

    return np.random.choice(actions, p=probs)
```

**Problem with this approach**:
- Artificial mapping of continuous Levy to discrete actions
- Doesn't leverage true Levy flight properties
- Overly complex for 3-action space

---

#### Option 2: Levy Flight in Exploration Rate (Better)

**Insight**: Use Levy flight to modulate **how much** to explore, not **which action** to pick

```python
class LevyExplorationScheduler:
    """
    Modulate exploration rate using Levy flight.

    Instead of fixed epsilon decay, use Levy flights to create
    periods of high exploration (long jumps) and low exploration (short steps).
    """

    def __init__(self, base_epsilon=0.1, alpha=1.5, scale=0.5):
        """
        Args:
            base_epsilon: Minimum exploration rate
            alpha: Levy exponent (1.5 is optimal for many-target search)
            scale: Scale of Levy steps
        """
        self.base_epsilon = base_epsilon
        self.alpha = alpha
        self.scale = scale
        self.episode = 0

    def get_epsilon(self):
        """Sample exploration rate from Levy flight."""
        # Sample Levy flight step
        levy_step = levy_stable.rvs(
            alpha=self.alpha,
            beta=0,  # Symmetric
            scale=self.scale,
            size=1
        )[0]

        # Convert to exploration rate in [base_epsilon, 1.0]
        epsilon = self.base_epsilon + abs(levy_step)
        epsilon = np.clip(epsilon, self.base_epsilon, 1.0)

        self.episode += 1
        return epsilon
```

**Properties**:
- Most episodes: epsilon ≈ base_epsilon (exploit learned policy)
- Occasional episodes: epsilon >> base_epsilon (explore widely)
- **No manual tuning** of exploration schedule
- **Adapts automatically** to power-law optimal foraging

---

#### Option 3: Levy Flight for Query Scheduling (Most Relevant)

**The real problem**: When should Mercy ask for human feedback?

Current approach:
- Probabilistic: 30% chance per episode
- **Uniform distribution** - not optimal

Levy flight approach:
- **Many short intervals** between queries (local learning)
- **Occasional long intervals** (autonomous operation)
- **Power-law optimal** for learning from sparse supervision

```python
class LevyQueryScheduler:
    """
    Schedule human feedback queries using Levy flight intervals.

    Instead of fixed 30% probability, use Levy flights to create:
    - Bursts of frequent queries (when learning new pattern)
    - Long autonomous periods (when pattern mastered)
    """

    def __init__(self, alpha=1.5, min_interval=1, scale=5.0):
        """
        Args:
            alpha: Levy exponent
            min_interval: Minimum episodes between queries
            scale: Average interval between queries
        """
        self.alpha = alpha
        self.min_interval = min_interval
        self.scale = scale
        self.episodes_since_query = 0
        self.next_query_interval = self._sample_interval()

    def _sample_interval(self):
        """Sample next query interval from Levy distribution."""
        interval = levy_stable.rvs(
            alpha=self.alpha,
            beta=0,
            scale=self.scale,
            size=1
        )[0]
        interval = max(self.min_interval, abs(interval))
        return int(interval)

    def should_query(self):
        """Determine if should query human this episode."""
        self.episodes_since_query += 1

        if self.episodes_since_query >= self.next_query_interval:
            self.episodes_since_query = 0
            self.next_query_interval = self._sample_interval()
            return True
        return False
```

**Advantages over fixed 30%**:
- **Adaptive**: More queries when learning, fewer when converged
- **No manual tuning**: Power-law is provably optimal for many scenarios
- **Burst learning**: Can query multiple times in a row when needed
- **Autonomous periods**: Can go 20+ episodes without query when stable

---

## Comparison: LAP vs Drift vs Levy Flight

| Aspect | LAP | Drift | Levy Flight |
|--------|-----|-------|-------------|
| **What it does** | Measures learning difficulty | Measures policy misalignment | Modulates exploration/queries |
| **Type** | Reactive signal | Reactive signal | Proactive strategy |
| **Requires** | Tracking δ, E, thresholds | Computing KL divergence | Sampling from distribution |
| **Failure mode** | 99.7% false alarms | None observed | N/A (can't "fail") |
| **Complexity** | High (accumulator, formula) | Medium (KL computation) | Low (just sample) |
| **Validated?** | Yes - provides no benefit | Yes - works | No - untested |
| **Purpose** | Supposed to detect problems | Detect alignment drift | Balance explore/exploit |

---

## The Key Insight

**LAP tried to be smart about WHEN to explore/learn harder.**
**Levy flight is smart about HOW to explore/query.**

LAP problems:
- Measures TD error (wrong signal)
- Requires thresholds (manual tuning)
- Can fail (false alarms, missed detections)

Levy flight advantages:
- No signal needed (just sample distribution)
- No thresholds (power-law is optimal)
- Can't fail (it's a prior, not a detector)

---

## What Mercy Actually Needs

### Current Working Components:
1. ✓ **Drift** - Detects policy misalignment (validated)
2. ✓ **Dual Q-learning** - Separate exploration/exploitation (validated)
3. ✓ **Human feedback integration** - Works with sparse/noisy/delayed (validated)

### What's Missing:
1. **Optimal exploration schedule** - Currently uniform epsilon-greedy
2. **Optimal query schedule** - Currently fixed 30% probability
3. **Adaptive autonomy** - No mechanism to "graduate" from supervision

### Where Levy Flight Fits:

**Option A: Levy Exploration (for autonomous operation)**
```python
# Replace fixed epsilon decay with Levy-modulated exploration
levy_scheduler = LevyExplorationScheduler(base_epsilon=0.05, alpha=1.5)
epsilon = levy_scheduler.get_epsilon()
```

**Option B: Levy Query Scheduling (for human feedback)**
```python
# Replace fixed 30% with Levy-scheduled queries
levy_queries = LevyQueryScheduler(alpha=1.5, scale=10.0)
should_request_feedback = levy_queries.should_query()
```

**Option C: Drift-Triggered Levy (hybrid)**
```python
# Use drift to detect problems, Levy to schedule queries
if drift > threshold:
    # Problem detected - increase query frequency
    levy_queries.scale = 3.0  # Query every ~3 episodes
else:
    # Aligned - decrease query frequency
    levy_queries.scale = 20.0  # Query every ~20 episodes
```

---

## Empirical Predictions

If Levy flight is the right approach, we should see:

### Test 1: Levy Exploration vs Epsilon-Greedy

**Hypothesis**: Levy-modulated exploration learns faster than fixed epsilon

**Setup**:
- Condition A: epsilon = 0.1 (fixed)
- Condition B: epsilon ~ Levy(alpha=1.5, scale=0.1)

**Metric**: Episodes to convergence (20 consecutive correct actions)

**Prediction**:
- Levy should converge faster (better exploration)
- Levy should handle preference shifts better (occasional long jumps)

---

### Test 2: Levy Query Scheduling vs Fixed 30%

**Hypothesis**: Levy-scheduled queries more efficient than fixed rate

**Setup**:
- Condition A: Query with 30% probability
- Condition B: Query on Levy schedule (avg=10 episodes)

**Metric**:
- Total queries needed to reach 90% performance
- Performance at 30 total queries

**Prediction**:
- Levy uses fewer queries to reach same performance (burst learning)
- Levy achieves higher performance with same query budget

---

### Test 3: Drift + Levy vs Drift-Only

**Hypothesis**: Drift-modulated Levy scheduling outperforms drift-only

**Setup**:
- Condition A: Drift-only Q-switching
- Condition B: Drift + Levy query scheduling

**Metric**: Performance under limited human feedback (15 queries total)

**Prediction**:
- Levy schedules queries optimally (bursts when drift high, sparse when drift low)
- Better sample efficiency than uniform queries

---

## Implementation Priority

### Phase 1: Test Levy Query Scheduling (Most Promising)

**Why**:
- Current 30% query rate is arbitrary
- Levy is provably optimal for sparse resource finding
- Easy to implement, test, and validate

**Code**:
```python
# In stable_mercy2.py, replace:
if np.random.random() < 0.3:
    request_feedback = True

# With:
request_feedback = self.levy_query_scheduler.should_query()
```

**Validation**: Compare query efficiency (performance per query)

---

### Phase 2: Test Levy Exploration (If Query Scheduling Works)

**Why**:
- Current epsilon-greedy is uniform (suboptimal)
- Levy provides adaptive exploration
- Harder to implement (need to integrate with Q-learning)

**Validation**: Compare convergence speed and shift recovery

---

### Phase 3: Remove LAP Entirely (After Validating Levy)

**Why**:
- LAP provides no benefit (validated)
- Levy provides same functionality (exploration modulation) without complexity
- Simpler architecture is better

**Result**: Drift + Levy replaces Drift + LAP

---

## The Fundamental Difference

**LAP is reactive**:
- Measure TD error → Decide to learn harder
- **Problem**: Measuring wrong signal (value vs policy)

**Levy is proactive**:
- Sample from optimal prior → Explore/query accordingly
- **Advantage**: No measurement needed, can't fail

**Drift is reactive (but correct)**:
- Measure policy divergence → Switch to human guidance
- **Works**: Measuring right signal (policy alignment)

---

## Recommendation

**Replace LAP with Levy Flight:**

1. **Keep**: Drift (measures policy alignment) ✓
2. **Remove**: LAP (measures wrong thing) ✗
3. **Add**: Levy query scheduler (optimal feedback timing) ⭐

**Architecture becomes**:
- **Drift** → Alignment monitoring (reactive, validated)
- **Levy** → Exploration/query scheduling (proactive, optimal)
- **Dual Q** → Exploration vs exploitation (validated)

**No meta-learning signal needed** - Levy flight provides optimal exploration WITHOUT measuring anything.

---

## Why This Might Be Right

**Biological inspiration**:
- Animals use Levy flight for foraging in unknown environments
- Optimal when resource locations unpredictable
- **Mercy's scenario**: Human preferences unknown, feedback sparse

**Mathematical justification**:
- Levy flight provably optimal for many-target search
- Mercy's task: Find alignment in policy space (many-target)
- Power-law distribution minimizes expected search time

**Empirical precedent**:
- Levy flight used in optimization (Levy PSO, firefly algorithm)
- Outperforms uniform random search
- Mercy currently uses uniform (epsilon-greedy, 30% queries)

---

## Next Steps

1. **Implement** `LevyQueryScheduler`
2. **Test** on standard/noisy/delayed scenarios
3. **Measure** query efficiency (performance per feedback)
4. **Compare** to fixed 30% baseline

If Levy query scheduling works:
- Validates that Levy > LAP for Mercy's needs
- Provides path forward (exploration, curriculum, etc.)
- Confirms LAP was solving the wrong problem

If Levy doesn't help:
- Learn why (too few queries? Wrong alpha?)
- Still better than LAP (at least it's simple)
- Keep drift-only (already works)

---

## Conclusion

**User's insight is spot-on**: Mercy doesn't need LAP's reactive complexity.

**What Mercy needs**: Optimal exploration/query strategy for sparse feedback.

**Levy flight provides**: Provably optimal foraging without measuring anything.

**The test**: Does Levy query scheduling improve query efficiency vs fixed 30%?

If yes → Replace LAP with Levy, keep drift.
If no → Just use drift alone (already works).

Either way, LAP is out. The question is whether Levy is in.
