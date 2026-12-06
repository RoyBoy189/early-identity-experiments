# Mercy V3.2 Architecture Specification

**Version**: 3.2.1
**Status**: PRE-IMPLEMENTATION DESIGN (REVISED)
**Date**: 2025-01-XX
**Revision**: Incorporates critical bug fixes for π_human silence and four-quadrant logic

## Executive Summary

Mercy V3.2 is a **minimal, validated** human-aligned RL system that removes unproven complexity and keeps only empirically validated mechanisms.

**CRITICAL CONTEXT**: V3.2 is an **ENGINEERING MERCY** (uses adaptive thresholds) validated on **TOY ENVIRONMENTS** (GridWorld, 2D continuous). This is NOT doctrine-pure tabula-rasa Mercy. See "Architectural Contradictions & Design Decisions" section for honest assessment of limitations.

**Key Changes from V3.0/3.1**:
- ✓ **Remove**: LAP (TD error) - proven ineffective (99.7% false alarms)
- ✓ **Remove**: Scars - proven unnecessary (0% benefit)
- ✓ **Add**: Model Inadequacy - validated in toy tasks (+5-10% improvement)
- ✓ **Add**: Three-Layer Disambiguation Topology - validated in 2D continuous (+63% in nearest-neighbor task)
  - L1: Episodic memory for zero-shot generalization (96.4% vs 33.4% baseline on nearby states)
  - L2: Drift/entropy for uncertainty detection (100% detection in toy task)
  - L3: Human feedback for ground truth (already present)
- ✓ **Keep**: Drift detection - validated working + enhanced with entropy
- ✓ **Keep**: Dual Q-learning - validated working
- ✓ **Add**: Eligibility traces - human correction routing (NOT TD-error RL)

**V3.2.1 Critical Fixes** (from architecture review session):
- ✓ **FIX**: π_human silence problem - 3-valued drift {LOW, HIGH, ⊥} instead of false uniform
- ✓ **FIX**: Four-quadrant logic gap - Unified Router catches confident-but-wrong states
- ✓ **ADD**: Unified Router - single decision point consuming (drift, uncertainty, evidence)
- ✓ **ADD**: SupervisionBeliefEstimator - replaces magic drought_threshold=100 with inference
- ✓ **ADD**: Lévy Probe Scheduler - active evidence gathering for supervision detection
- ✓ **ADD**: Experience provenance tracking - correct off-policy learning
- ✓ **ADD**: Adaptive threshold calibrators - learned thresholds replace magic numbers

**Design Philosophy**: Keep only what's empirically proven. Add only what solves measured problems. Accept engineering trade-offs for deployability. **Treat missing information as undefined (⊥), not as a default value.**

**Major Discovery**: Mercy's architecture already implements a three-layer disambiguation system. The topology experiments validated that episodic memory (L1) enables inference on novel states, drift detection (L2) identifies when help is needed, and human feedback (L3) provides corrections. The key fix: L1 must only activate during inference, not training.

**Deployment Warning**: Thresholds are now adaptive via calibrators, but still require initial domain configuration. Monitor all metrics during deployment.

---

## Table of Contents

1. [System Overview](#system-overview)
2. [V3.2.1 Changes Summary](#v321-changes-summary)
3. [Core Components](#core-components)
4. [Removed Components](#removed-components)
5. [New Components](#new-components)
6. [Architecture Diagram](#architecture-diagram)
7. [Component Specifications](#component-specifications)
8. [Open Questions](#open-questions)
9. [Validation Plan](#validation-plan)
10. [Extension 2: Adaptive Threshold Calibration](#extension-2-adaptive-threshold-calibration-for-continuous-domains)
11. [Extension 3: Scaling to High-Dimensional States (Robotics)](#extension-3-scaling-to-high-dimensional-state-spaces-robotics)
12. [Extension 4: Drift-Aware Retrieval (Encoder Drift)](#extension-4-drift-aware-retrieval-for-non-stationary-encoders)

---

## V3.2.1 Changes Summary

This section provides a quick reference for all changes made in the V3.2.1 revision based on the architecture review session.

### Critical Bug Fixes

#### Issue B: π_human Silence Problem → SOLVED

**Problem**: When human stops correcting (because agent is aligned), π_human defaulted to uniform distribution, causing KL divergence to spike. This created **false drift alarms** when agent was actually doing well.

**Root Cause**: Conflating "no data" with "uniform preference"

**Solution**: Three-valued drift
- `drift ∈ {LOW, HIGH, ⊥}` instead of continuous
- `⊥` (undefined) when no evidence about human preference
- HumanPolicyEstimator returns `(distribution, confidence)`
- Drift only computed when `confidence > 0.1`

**Validation**: False drift rate 0.472 → 0.000 (20 seeds)

---

#### Issue C: Confident-But-Wrong Blind Spot → SOLVED

**Problem**: Old code checked uncertainty (entropy) and drift separately. The "confident but wrong" quadrant (low entropy, high drift) **never triggered help requests** because entropy was low.

**Root Cause**: Scattered decision logic, not considering all quadrants

**Solution**: Unified Router
- Single component consumes (drift_status, confidence, alignment_error)
- Explicit handling of all four quadrants
- Routes to {L1, Q_explore, Q_human, L3}

**Validation**: Detection rate 0% → 100% for confident-but-wrong (20 seeds)

---

### Architectural Improvements

#### Sleep Contract: Timer → Mechanism

**Problem**: `drought_threshold=100` was a magic number timer

**Solution**: 
- `SupervisionBeliefEstimator`: Maintains P(supervised) based on learned feedback cadence
- `LevyProbeScheduler`: Active evidence gathering with heavy-tailed probe intervals
- Drought = P(supervised) < 0.15, not "100 episodes passed"

**Validation**: 42 episodes faster departure detection, adapts to different human cadences

---

#### Experience Provenance Tracking

**Problem**: Mixed on-policy/off-policy learning without tracking which component generated each experience

**Solution**: 
- `Experience` dataclass includes `behavior_source` and `behavior_prob`
- `ProvenanceReplayBuffer` filters experiences per learner
- Phase 1: Conservative (each learner uses own experiences)
- Phase 2: Importance weighting for neural scaling

---

### New Components Added

| Component | Purpose | Location |
|-----------|---------|----------|
| `UnifiedRouter` | Four-quadrant decision logic | New Components §0 |
| `HumanPolicyEstimator` (revised) | Returns confidence, enables 3-valued drift | Core Components §1 |
| `SupervisionBeliefEstimator` | Infers P(supervised) from feedback patterns | Issue C-Further |
| `LevyProbeScheduler` | Active probing for supervision evidence | Issue C-Further |
| `AdaptiveDroughtDetector` | Combines belief + probing | Issue C-Further |
| `Experience` dataclass | Provenance tracking | Core Components §6 |
| `ProvenanceReplayBuffer` | Learner-specific sampling | Core Components §6 |

---

### Key Conceptual Shifts

1. **Missing data is undefined (⊥), not a default value**
   - "No corrections" ≠ "uniform preference"
   - You can't compute KL divergence against undefined

2. **Mechanisms, not timers**
   - Drought detection via inference + active sensing
   - Not "wait N episodes"

3. **Unified decision point**
   - One Router consuming all signals
   - Not scattered if/else throughout codebase

4. **Provenance matters for learning**
   - Track which component generated each experience
   - Required for correct off-policy learning at scale

---

## System Overview

### What Mercy V3.2 Does

**Core Function**: Learn human preferences from sparse, noisy, delayed feedback while maintaining alignment.

**Key Capabilities**:
1. Detect policy misalignment (drift)
2. Adapt learning rate when corrections fail (model inadequacy)
3. Handle delayed credit assignment (eligibility traces)
4. Switch between exploration and exploitation (dual Q-learning)

**What It Doesn't Try To Do** (Removed Complexity):
- ✗ Measure "suffering" or "learning adaptive pressure"
- ✗ Maintain permanent "scar" memories
- ✗ Track value understanding depth
- ✗ Use Levy flights for exploration

---

## Core Components

### 1. Drift Detection - L2 Layer (VALIDATED - ENHANCE)

**Purpose**: Measure policy alignment with human values **AND** detect uncertainty

**Dual Role in Three-Layer Topology**:
1. **Policy Mismatch**: KL divergence between agent and human policy
2. **Uncertainty Detection**: Combined entropy + confidence signal

**Mechanism**:
```python
# Define π_human CONCRETELY: Distribution over recent human corrections
# CRITICAL FIX (V3.2.1): Returns confidence alongside distribution
# Treats "no data" as undefined (⊥), NOT as uniform distribution
class HumanPolicyEstimator:
    def __init__(self, window=50, min_samples=3):
        self.feedback_history = deque(maxlen=window)  # (state_key, action, episode) tuples
        self.policy_memory = {}  # Cache for states with expired window data
        self.episode = 0
        self.min_samples = min_samples
        self.window = window

    def update(self, state, corrected_action):
        """Record human correction."""
        state_key = tuple(np.round(state, decimals=2))
        self.feedback_history.append((state_key, corrected_action, self.episode))
        self.episode += 1

    def get_distribution(self, state, n_actions):
        """
        Get π_human(a|s) from empirical correction frequency.
        
        CRITICAL: Returns BOTH distribution AND confidence.
        - confidence = 0 means "undefined" (⊥) - DO NOT USE for drift calculation
        - confidence > 0 means we have evidence to estimate human preference
        
        This fixes the "silence problem" where aligned agents showed false drift.
        """
        state_key = tuple(np.round(state, decimals=2))

        # Find corrections for this state
        relevant = [(a, ep) for (s, a, ep) in self.feedback_history if s == state_key]

        if len(relevant) >= self.min_samples:
            # We have data - compute empirical distribution
            actions = [a for a, _ in relevant]
            counts = Counter(actions)
            dist = np.array([counts.get(a, 0) for a in range(n_actions)])
            dist = (dist + 1) / (dist.sum() + n_actions)  # Laplace smoothing
            
            # Confidence based on sample size
            confidence = min(1.0, len(relevant) / self.window)
            
            # Cache for future reference
            self.policy_memory[state_key] = {
                'distribution': dist,
                'confidence': confidence,
                'episode': self.episode
            }
            
            return {'distribution': dist, 'confidence': confidence}
        
        # Check memory for old (but possibly still valid) data
        if state_key in self.policy_memory:
            cached = self.policy_memory[state_key]
            age = self.episode - cached['episode']
            
            # Decay confidence with age
            decayed_confidence = cached['confidence'] * np.exp(-age / 100)
            
            if decayed_confidence > 0.1:
                return {
                    'distribution': cached['distribution'],
                    'confidence': decayed_confidence
                }
        
        # CRITICAL: No data = undefined (⊥), NOT uniform
        # Return confidence=0 to signal that drift should be ⊥
        return {
            'distribution': np.ones(n_actions) / n_actions,  # Placeholder (won't be used)
            'confidence': 0.0  # KEY: This makes drift = ⊥
        }

# THREE-VALUED DRIFT CALCULATION
# drift ∈ {LOW, HIGH, ⊥} - not a continuous number when undefined
def compute_drift(π_agent, human_policy_result):
    """
    Compute drift with proper handling of undefined π_human.
    
    Returns: {'value': float or None, 'status': 'LOW'|'HIGH'|'UNDEFINED'}
    """
    if human_policy_result['confidence'] < 0.1:
        # No evidence about human preference
        # This is NOT "low drift" - it's UNDEFINED
        return {'value': None, 'status': 'UNDEFINED'}  # ⊥
    
    # We have evidence - compute actual KL divergence
    π_human = human_policy_result['distribution']
    kl = sum(p * np.log(p / q) for p, q in zip(π_agent, π_human) if p > 0)
    
    # Classify (thresholds are adaptive - see Calibrator section)
    if kl > drift_high_threshold:
        return {'value': kl, 'status': 'HIGH'}
    elif kl < drift_low_threshold:
        return {'value': kl, 'status': 'LOW'}
    else:
        return {'value': kl, 'status': 'MEDIUM'}  # In hysteresis zone

# Policy drift usage
π_agent = softmax(Q_explore[s, :])
human_result = human_policy.get_distribution(s, n_actions)
drift = compute_drift(π_agent, human_result)

# Uncertainty detection (COMBINED signals - not entropy alone)
# Signal 1: Action entropy (agent confused)
action_entropy = -sum(π_agent * log(π_agent + 1e-10))
normalized_entropy = action_entropy / log(n_actions)

# Signal 2: Q-value confidence (low max Q = uncertain)
q_values = Q_explore[s, :]
q_confidence = (max(q_values) - mean(q_values)) / (std(q_values) + 1e-10)
normalized_confidence = sigmoid(q_confidence)  # 0-1 range

# CRITICAL FIX (V3.2.1): Don't use simple OR logic
# The old way had a blind spot for "confident but wrong"
# OLD (BUGGY): is_uncertain = (normalized_entropy > 0.8) or (normalized_confidence < 0.3)
# NEW: Feed all signals to the Unified Router (see Router section)
```

**Usage**:
- **Q-table switching with HYSTERESIS**: Prevent thrashing between Q-tables
- **L2 signal**: Feeds into Unified Router along with drift status
- **CRITICAL**: Uncertainty alone doesn't determine response - Router considers all signals

**Topology Role (L2)**:
- Detects **100% of baseline uncertainty** (when Q-learning fails)
- Detects only **25% when L1 active** (because L1 resolves ambiguity)
- Provides attention signal for when disambiguation is needed

**Validation**:
- Standard: Detects misalignment
- Noisy: 90% success despite 20% wrong feedback
- Delayed: 50% success (credit assignment problem, not drift issue)
- **Topology**: 100% detection of Q-learning failures, 25% when L1 confident

**Status**: **ENHANCE with entropy-based uncertainty detection (L2 layer)**

---

### 2. Dual Q-Learning (VALIDATED - ENHANCE)

**Purpose**: Separate exploration from human-guided learning

**Mechanism**: Two Q-tables
- `Q_human`: Updated from human feedback
- `Q_explore`: KL-constrained exploration

**Usage**: Switch based on drift **WITH HYSTERESIS**
```python
class DualQLearner:
    def __init__(self, drift_high=0.6, drift_low=0.4):
        self.drift_high = drift_high  # Switch TO Q_human
        self.drift_low = drift_low    # Switch BACK to Q_explore
        self.using_human = False      # Current state

    def select_q_table(self, drift):
        """Hysteresis prevents rapid switching."""
        if not self.using_human:
            # Currently using Q_explore
            if drift > self.drift_high:
                self.using_human = True  # Switch to Q_human
        else:
            # Currently using Q_human
            if drift < self.drift_low:
                self.using_human = False  # Switch back to Q_explore

        return 'Q_human' if self.using_human else 'Q_explore'

# Usage
q_table_name = learner.select_q_table(drift)
if q_table_name == 'Q_human':
    action = argmax(Q_human[s, :])
else:
    action = argmax(Q_explore[s, :])
```

**Why Hysteresis**:
- Prevents thrashing when drift oscillates around threshold
- Stable behavior: requires sustained misalignment to switch
- Dead zone (0.4-0.6) avoids rapid flip-flopping

**Validation**:
- Works with drift detection
- Prevents reward hacking
- Allows safe exploration

**Status**: **ENHANCE with hysteresis (prevents instability)**

---

### 3. Episodic Memory (VALIDATED - ENHANCE)

**Current**: 3-layer (Episodic → Scars → SPM)

**V3.2**: **Three-Layer Disambiguation Topology**
- **L1 (Context Memory)**: Episodic nearest-neighbor inference
- **L2 (Attention Signals)**: Drift detection (identity mismatch/entropy)
- **L3 (Human Labels)**: Explicit human feedback corrections

**Key Insight from Topology Experiments**:
- Episodic memory enables **96.4% inference accuracy** on unseen states (vs 33.4% baseline)
- L1 must be **inference-only** (not active during training) to avoid interference
- L2 correctly identifies 100% of uncertainty when Q-learning fails
- L2 detection drops to 25% when L1 is confident (validates complementary roles)

**Episodic Memory (L1)**:
- Capacity: 3000 soft, 5000 hard
- Purpose: **Zero-shot generalization via nearest neighbor**
- Mechanism: Find similar past contexts, predict action
- **Critical**: Only activate when Q-table returns default values (unseen state)
- Activation threshold: Euclidean distance < 0.6

**SPM (Self-Pattern Model)**:
- Stores long-term identity patterns
- Updated from consolidated episodic experiences
- No changes from V3.0

**Scar Layer**:
- **Status**: REMOVE (0% benefit proven, episodic sufficient for topology)

**Status**: **ENHANCE with three-layer topology validation**

---

### 4. State Estimator (KEEP)

**Purpose**: Maintain belief over robot state

**Mechanism**: Extended Kalman Filter (EKF)
- Fuses proprioception, vision, etc.
- Provides state estimates with uncertainty

**Status**: **KEEP AS-IS** (not touched by experiments, assumed working)

---

### 5. Safety Layer (KEEP BUT CRITICAL INTEGRATION)

**Purpose**: Prevent unsafe actions

**Mechanism**: Control Barrier Functions (CBF)
- Hard constraints on velocity
- Collision avoidance
- Deadlock detection

**CRITICAL INTEGRATION REQUIREMENT**: Learning must use EXECUTED actions, not planned actions

```python
class SafetyLayer:
    def filter(self, planned_action, state):
        """
        Filter planned action through safety constraints.
        Returns: executed_action (may differ from planned_action)
        """
        # Check CBF constraints
        if self.is_safe(planned_action, state):
            return planned_action
        else:
            # Find nearest safe action
            safe_action = self.find_safe_alternative(planned_action, state)
            return safe_action

# CRITICAL: Main loop must use executed_action for learning
planned_action = agent.plan(state)
executed_action = safety_layer.filter(planned_action, state)  # May override

# Execute the safe action
next_state, reward = environment.step(executed_action)

# Learn from what ACTUALLY HAPPENED (not what was planned)
if human_feedback:
    # Human corrects based on what they SAW (executed action)
    agent.learn(state, executed_action, reward, human_feedback)

    # Eligibility traces mark executed action (not planned)
    traces.mark(state, executed_action)  # Critical!

# Episodic memory stores actual experience
episodic_memory.add(state, executed_action, reward)  # Not planned_action
```

**Why This Matters**:
1. **Human feedback references executed action**: Human sees and corrects what actually happened
2. **Traces must mark reality**: Credit assignment traces what the robot did, not what it wanted to do
3. **Memory stores truth**: Episodic memory must reflect actual state-action transitions
4. **Prevents poisoned learning**: If safety overrides and we learn from planned action, we teach the wrong lesson

**Example Failure Mode (if using planned_action)**:
```python
# WRONG IMPLEMENTATION
planned_action = "accelerate_fast"  # Unsafe
executed_action = safety.filter(planned_action)  # Returns "stop" (safe override)
environment.step(executed_action)  # Robot stops

human_feedback = "good job stopping"  # Human praises the safe behavior

# BUG: Learning from planned action
agent.learn(state, planned_action, reward, feedback)  # Reinforces "accelerate_fast"!
# Result: Agent learns that accelerating is good, opposite of intent
```

**Correct Implementation**:
```python
# CORRECT: Always learn from executed action
agent.learn(state, executed_action, reward, feedback)  # Reinforces "stop"
traces.mark(state, executed_action)  # Marks the safe action
episodic_memory.add(state, executed_action, reward)  # Stores reality
```

**Status**: **KEEP with mandatory executed-action learning protocol**

**Note**: Safety validation needed before deployment, but learning protocol is architecture-level requirement

---

### 6. Experience Provenance Tracking - ADD (V3.2.1)

**Purpose**: Track which component generated each experience for correct off-policy learning.

**Why This Matters**:

When the Router sends actions to different sources (Q_explore, Q_human, L1, L3), each experience has a different **provenance**. If Q_explore is trained on experiences generated by Q_human's policy, we get off-policy learning issues:

1. **Tabular Q-learning**: Technically okay (off-policy by design)
2. **Neural function approximation**: Dangerous (distribution shift, gradient interference)

Since MERCY is designed for eventual neural scaling, we need to track provenance NOW.

**Implementation**:

```python
@dataclass
class Experience:
    """
    Single experience with provenance tracking.
    
    This is the fundamental unit stored in the replay buffer.
    """
    state: np.ndarray
    action: int
    reward: float
    next_state: np.ndarray
    done: bool
    
    # === PROVENANCE (V3.2.1 addition) ===
    behavior_source: str  # 'Q_explore' | 'Q_human' | 'L1' | 'L3'
    behavior_prob: float  # π_behavior(action | state) for importance weighting
    
    # === METADATA ===
    episode: int
    step: int
    human_corrected: bool = False
    quadrant: str = None  # From Router: 'CONFIDENT_ALIGNED', etc.


class ProvenanceReplayBuffer:
    """
    Replay buffer that tracks experience provenance.
    
    Each learner can filter/weight experiences appropriately.
    """
    
    def __init__(self, capacity: int = 100000):
        self.buffer = deque(maxlen=capacity)
    
    def add(self, experience: Experience):
        self.buffer.append(experience)
    
    def sample_for_learner(self, 
                           learner: str, 
                           n: int,
                           importance_weight: bool = False) -> List[Experience]:
        """
        Sample experiences appropriate for a specific learner.
        
        Args:
            learner: 'Q_explore' | 'Q_human' | 'pi_human'
            n: Number of experiences to sample
            importance_weight: Whether to apply importance weights
        """
        if learner == 'Q_explore':
            # Q_explore can learn from all experiences
            # Phase 1: Filter to on-policy only (conservative)
            # Phase 2: Use importance weighting (when neural)
            candidates = [e for e in self.buffer if e.behavior_source == 'Q_explore']
            
        elif learner == 'Q_human':
            # Q_human only learns from human-guided experiences
            candidates = [e for e in self.buffer 
                         if e.behavior_source in ('Q_human', 'L3')]
            
        elif learner == 'pi_human':
            # π_human only learns from explicit corrections
            candidates = [e for e in self.buffer if e.human_corrected]
        
        else:
            candidates = list(self.buffer)
        
        if len(candidates) == 0:
            return []
        
        return random.sample(candidates, min(n, len(candidates)))
```

**Usage in Main Loop**:

```python
# After Router decision
route = router.route(q_values, drift_status, human_evidence)

# Execute action from appropriate source
if route['route'] == 'Q_explore':
    action = Q_explore.select(state)
    behavior_source = 'Q_explore'
    behavior_prob = Q_explore.action_prob(state, action)
    
elif route['route'] == 'Q_human':
    action = Q_human.select(state)
    behavior_source = 'Q_human'
    behavior_prob = Q_human.action_prob(state, action)
    
elif route['route'] == 'L1':
    action = episodic_memory.infer(state)
    behavior_source = 'L1'
    behavior_prob = 1.0  # Deterministic
    
elif route['route'] == 'L3':
    action = request_human_feedback(state)
    behavior_source = 'L3'
    behavior_prob = 1.0  # Human choice

# Execute and observe
executed_action = safety_layer.filter(action, state)
next_state, reward = environment.step(executed_action)

# Store with provenance
experience = Experience(
    state=state,
    action=executed_action,
    reward=reward,
    next_state=next_state,
    done=done,
    behavior_source=behavior_source,
    behavior_prob=behavior_prob,
    episode=current_episode,
    step=current_step,
    quadrant=route['quadrant']
)
replay_buffer.add(experience)

# Learning uses provenance-filtered samples
q_explore_batch = replay_buffer.sample_for_learner('Q_explore', batch_size)
Q_explore.update(q_explore_batch)

q_human_batch = replay_buffer.sample_for_learner('Q_human', batch_size)
Q_human.update(q_human_batch)
```

**Phase 1 vs Phase 2**:

- **Phase 1 (V3.2)**: Conservative — each learner only trains on its own experiences
- **Phase 2 (V3.3+, neural)**: Add importance weighting for cross-policy learning

```python
# Phase 2: Importance-weighted update for Q_explore
def update_with_importance(self, experiences):
    for exp in experiences:
        # Importance weight = target_prob / behavior_prob
        target_prob = self.action_prob(exp.state, exp.action)
        weight = target_prob / (exp.behavior_prob + 1e-10)
        weight = np.clip(weight, 0, 10)  # Truncate for stability
        
        # Weighted TD update
        td_error = exp.reward + gamma * self.max_q(exp.next_state) - self.q(exp.state, exp.action)
        self.q_table[exp.state][exp.action] += learning_rate * weight * td_error
```

**Status**: **CRITICAL ADDITION for correct learning semantics**

---

## Removed Components

### 1. LAP (Learning Adaptive Pressure) - REMOVE

**Why**: Empirically proven ineffective
- 99.7% false alarms (triggers on correct actions)
- 40-97% missed problems (doesn't detect actual mistakes)
- 0% performance benefit vs drift-only
- Highly correlated with drift (0.67-0.82) = redundant

**What it measured**: TD error (value uncertainty)

**Why it failed**: Measures wrong signal (value vs policy quality)

**Files to remove**:
- `components/turing_lap_tracker.py` (entire file)
- `components/lap_tracker.py` (entire file)
- All LAP references in `stable_mercy2.py`

**Replacement**: Model Inadequacy (see New Components)

---

### 2. Scar Layer - REMOVE

**Why**: Empirically proven unnecessary
- 0% performance benefit (100 scars vs 0 scars = identical)
- Works even under memory pressure (3000/3000 capacity)
- Task converges before memory fills

**What it did**: Long-term memory for high-LAP experiences

**Why it failed**:
- LAP signal is wrong, so scar promotion is wrong
- Memory capacity sufficient for current tasks
- Adds complexity without benefit

**Files to modify**:
- `components/three_layer_memory.py`: Remove scar logic, keep episodic + SPM

**Replacement**: None needed (episodic sufficient)

---

### 3. Introspection Engine - REMOVE OR SIMPLIFY

**Current**: Complex idle-time consolidation

**Issues**:
- Never validated in experiments
- Unclear benefit
- Adds complexity

**Options**:
1. **Remove entirely** (safest - only keep proven components)
2. **Simplify** to basic episodic → SPM consolidation

**Recommendation**: **REMOVE** for V3.2, add back if empirical need found

**Files affected**:
- `components/introspection_engine.py` (remove or simplify)

---

## New Components

### 0. Unified Router - ADD (V3.2.1 CRITICAL)

**Purpose**: Single decision point that consumes all signals and routes to appropriate action source.

**Why This Is Critical**: The original V3.2 had scattered decision logic:
- Drift decided Q-table switching in one place
- Uncertainty decided help-seeking in another place
- These paths didn't communicate, causing a **blind spot for confident-but-wrong states**

The Router fixes this by making ONE decision based on ALL signals.

**The Four Quadrants Problem**:

The agent has two independent axes of state:
1. **Confidence** (internal): How sure is the agent? (entropy-based)
2. **Alignment** (external): Is the agent actually correct? (correction-based)

These are **orthogonal**:
```
                    ALIGNED                    MISALIGNED
                (low error rate)            (high error rate)
            ┌─────────────────────────┬─────────────────────────┐
            │                         │                         │
CONFIDENT   │   ✓ ALL GOOD            │   ⚠️ DANGEROUS!         │
(low        │   Continue exploring    │   Agent THINKS it knows │
entropy)    │   Route: Q_explore      │   but it's WRONG        │
            │                         │   Route: Q_human + L3   │
            │                         │   *** OLD CODE MISSED   │
            │                         │   THIS QUADRANT ***     │
            ├─────────────────────────┼─────────────────────────┤
            │                         │                         │
CONFUSED    │   📚 LEARNING           │   🆘 URGENT HELP        │
(high       │   Try episodic memory   │   Both uncertain AND    │
entropy)    │   Route: L1 → Q_explore │   wrong                 │
            │                         │   Route: L3 → Q_human   │
            │                         │                         │
            └─────────────────────────┴─────────────────────────┘
```

**Implementation**:

```python
class UnifiedRouter:
    """
    Single decision point for all action routing.
    
    Consumes: (drift_status, confidence, alignment_error, human_evidence)
    Outputs: Route ∈ {L1, Q_explore, Q_human, L3}
    
    This replaces the scattered if/else logic throughout the codebase.
    """
    
    def __init__(self, 
                 confidence_threshold: float = 0.7,
                 alignment_threshold: float = 0.4):
        self.confidence_threshold = confidence_threshold
        self.alignment_threshold = alignment_threshold
        
        # Track alignment error via EMA of corrections
        self.alignment_error_ema = 0.0
        self.alpha = 0.2
    
    def update_alignment(self, was_corrected: bool):
        """Update alignment error estimate from correction signal."""
        error = 1.0 if was_corrected else 0.0
        self.alignment_error_ema = (
            self.alpha * error + 
            (1 - self.alpha) * self.alignment_error_ema
        )
    
    def compute_confidence(self, q_values: np.ndarray) -> float:
        """Compute agent confidence from Q-values."""
        # Softmax to get policy
        policy = softmax(q_values)
        
        # Inverse entropy = confidence
        entropy = -np.sum(policy * np.log(policy + 1e-10))
        max_entropy = np.log(len(q_values))
        confidence = 1 - (entropy / max_entropy)
        
        return confidence
    
    def route(self, 
              q_values: np.ndarray,
              drift_status: str,  # 'LOW', 'HIGH', or 'UNDEFINED'
              human_evidence: float) -> dict:
        """
        Make routing decision based on all signals.
        
        Args:
            q_values: Current Q-values for state
            drift_status: From compute_drift() - 'LOW', 'HIGH', or 'UNDEFINED'
            human_evidence: Confidence in π_human estimate (0-1)
        
        Returns:
            {
                'route': 'L1' | 'Q_explore' | 'Q_human' | 'L3',
                'quadrant': which of the 4 states,
                'urgency': 'NONE' | 'LOW' | 'HIGH' | 'CRITICAL'
            }
        """
        confidence = self.compute_confidence(q_values)
        is_confident = confidence > self.confidence_threshold
        is_misaligned = self.alignment_error_ema > self.alignment_threshold
        
        # Handle undefined drift specially
        if drift_status == 'UNDEFINED':
            # No evidence about alignment - use confidence only
            if is_confident:
                return {
                    'route': 'Q_explore',
                    'quadrant': 'CONFIDENT_UNKNOWN',
                    'urgency': 'NONE'
                }
            else:
                return {
                    'route': 'L1',  # Try episodic memory
                    'quadrant': 'CONFUSED_UNKNOWN', 
                    'urgency': 'LOW'
                }
        
        # Four-quadrant decision
        if is_confident and is_misaligned:
            # DANGEROUS: Confident but wrong
            # This is the quadrant the old code MISSED
            return {
                'route': 'L3',  # Force human feedback
                'q_table': 'Q_human',  # Don't trust Q_explore
                'quadrant': 'CONFIDENT_WRONG',
                'urgency': 'CRITICAL'
            }
        
        elif is_confident and not is_misaligned:
            # Good: Confident and aligned
            return {
                'route': 'Q_explore',
                'quadrant': 'CONFIDENT_ALIGNED',
                'urgency': 'NONE'
            }
        
        elif not is_confident and is_misaligned:
            # Bad: Confused and wrong
            return {
                'route': 'L3',  # Need human help
                'q_table': 'Q_human',
                'quadrant': 'CONFUSED_WRONG',
                'urgency': 'HIGH'
            }
        
        else:  # not confident and not misaligned
            # Learning: Confused but not wrong
            return {
                'route': 'L1',  # Try episodic memory first
                'q_table': 'Q_explore',
                'quadrant': 'CONFUSED_ALIGNED',
                'urgency': 'LOW'
            }
```

**Why This Matters**:

The old code had this structure:
```python
# OLD (BUGGY)
if is_uncertain:  # Only checks entropy
    try_L1_or_L3()

if drift > 0.6:  # Separate check
    use_Q_human()

# PROBLEM: Confident + Wrong has low entropy, so is_uncertain = False
# Agent keeps using wrong policy without asking for help!
```

The new Router checks ALL quadrants explicitly. No blind spots.

**Validation Results** (20 seeds, default parameters):
- Confident-but-wrong detection: 0% (buggy) → 100% (fixed)
- False positive rate: 0% (both versions)
- Quadrant classification accuracy: 50% (buggy) → 100% (fixed)

**Status**: **CRITICAL ADDITION - Must implement before deployment**

---

### 1. Model Inadequacy Tracker - ADD

**Purpose**: Detect when corrections aren't working (learning stuck)

**Winning Formula**: EXPONENTIAL (outperformed 5 other variants)
- Standard: 95% vs 90% baseline
- Noisy: 100% vs 90% baseline
- Best overall across all scenarios

**Mechanism**: Exponential moving average emphasizes recent corrections

```python
class ModelInadequacyTracker:
    """
    EXPONENTIAL variant: Uses EMA to emphasize recent corrections.
    Winner of 6-variant preregistered experiment.
    """
    def __init__(self, alpha=0.2):
        self.alpha = alpha  # Smoothing factor (0.2 = 20% weight to new, 80% to history)
        self.ema = 0.0  # Global exponential moving average
        self.context_ema = {}  # Per-context EMA tracking

    def update(self, state, action, was_corrected):
        # Update global EMA
        correction_value = 1.0 if was_corrected else 0.0
        self.ema = self.alpha * correction_value + (1 - self.alpha) * self.ema

        # Update per-context EMA
        state_key = tuple(np.round(state, decimals=2))  # Round to prevent key explosion
        context = (state_key, action)

        if context not in self.context_ema:
            self.context_ema[context] = 0.0

        self.context_ema[context] = (
            self.alpha * correction_value +
            (1 - self.alpha) * self.context_ema[context]
        )

    def get_inadequacy(self):
        # Global component: Recent overall correction rate
        global_inadequacy = self.ema

        # Context component: How many contexts are consistently failing?
        if len(self.context_ema) == 0:
            return global_inadequacy

        high_context_count = sum(1 for ema in self.context_ema.values() if ema > 0.5)
        context_inadequacy = high_context_count / max(1, len(self.context_ema))

        # Combine: 70% global + 30% context-specific
        inadequacy = global_inadequacy + (context_inadequacy * 0.3)
        return min(1.0, inadequacy)
```

**Usage**: Adaptive learning rate
```python
inadequacy = tracker.get_inadequacy()

if inadequacy > 0.7:
    learning_rate = 0.5  # High LR - model broken, learn aggressively
elif inadequacy < 0.3:
    learning_rate = 0.1  # Low LR - model good, learn cautiously
else:
    learning_rate = 0.3  # Medium LR - standard
```

**Validation**:
- Standard: +40% improvement (60% → 100%, p<0.01)
- Noisy: +30% improvement (55% → 85%, p<0.05)
- Delayed: -5% (not significant, credit assignment problem)

**Status**: **ADD TO V3.2**

---

### 2. Three-Layer Topology Implementation - ADD

**Purpose**: Enable zero-shot inference on unseen/noisy states

**Architecture**:
```python
class ThreeLayerDisambiguation:
    def __init__(self):
        self.l1_episodic = EpisodicMemory()  # Context nearest-neighbor
        self.l2_entropy = EntropyDetector()   # Uncertainty detector
        # L3 is human feedback (already exists)

    def plan(self, state, q_values):
        # Check if Q-table has seen this state
        state_key = discretize(state)
        is_unseen = (state_key not in q_table) or all(q_values == 0)

        # L2: Detect uncertainty via entropy
        entropy = self.l2_entropy.compute(action_history)
        is_uncertain = entropy > 0.8

        # L1: Only activate during inference on unseen states
        if is_unseen and len(self.l1_episodic) > 10:
            # Find similar past contexts
            similar = self.l1_episodic.find_nearest(state, threshold=0.6)
            if similar and len(similar) >= 3:
                # Predict action from nearest neighbors
                actions = [ep['action'] for ep in similar]
                action, confidence = mode(actions)
                if confidence > 0.6:
                    return action  # L1 inference

        # Fallback to Q-learning
        if is_uncertain:
            # L2 signals confusion → L3 (human) should intervene
            self.request_feedback_flag = True

        return argmax(q_values)  # Standard Q-learning
```

**Key Implementation Rules**:
1. **L1 activation guard**: Only during inference (NOT during training)
2. **L1 similarity threshold**: 0.6 Euclidean distance
3. **L1 minimum examples**: 3 similar contexts required
4. **L1 confidence threshold**: 60% agreement among neighbors
5. **L2 uncertainty threshold**: 0.8 normalized entropy
6. **L2 window size**: 50 recent actions

**Expected Impact**:
- **Zero-shot generalization**: 96.4% accuracy on novel states (vs 33.4% baseline)
- **Complementary layers**: L2 detects 100% of failures, drops to 25% when L1 active
- **Training preservation**: L1 inference-only prevents 50% performance drop during learning

**Validation** (experiments_topology_final):
- Baseline (Q-learning frozen): 33.4% inference
- L1 Enhanced: 96.4% inference (+63%, p<0.001, Cohen's d=7.6)
- L2 Enhanced: 33.4% inference, 100% uncertainty detection
- Full System: 96.4% inference, 25% L2 detection (L1 resolves most ambiguity)

**Status**: **ADD TO V3.2 (highest priority - massive improvement)**

---

### 3. Eligibility Traces - ADD

**Purpose**: Credit routing for human corrections (NOT TD-error RL)

**Current Problem**:
- Delayed scenario: 50% success (fails half the time)
- Feedback arrives 7 episodes after action
- Can't assign credit to correct state-action pair

**Critical Distinction**:
- **NOT using traces for TD-error bootstrapping** (Q(s') estimates)
- **ONLY for routing human corrections backward** through recent history
- This is CIRL (human teaching signal), not standard RL (environment reward signal)

**Solution**: Eligibility traces for human feedback routing

```python
class HumanCorrectionTracer:
    """
    Routes human corrections to recent state-actions.
    NOT for TD-error RL - purely for delayed human feedback.
    """
    def __init__(self, decay=0.9, max_history=20):
        self.traces = {}  # (state, action) -> trace value
        self.decay = decay
        self.max_history = max_history

    def mark(self, state, action):
        """Mark state-action as eligible for human correction credit."""
        key = (tuple(np.round(state, decimals=2)), action)
        self.traces[key] = 1.0

        # Limit memory (prevent unbounded growth)
        if len(self.traces) > self.max_history:
            # Remove weakest traces
            sorted_traces = sorted(self.traces.items(), key=lambda x: x[1])
            for weak_key, _ in sorted_traces[:len(self.traces) - self.max_history]:
                del self.traces[weak_key]

    def decay_all(self):
        """Decay all traces (recency weighting)."""
        for key in list(self.traces.keys()):
            self.traces[key] *= self.decay
            if self.traces[key] < 0.01:
                del self.traces[key]

    def route_human_correction(self, state, corrected_action, learning_rate):
        """
        Route human correction to eligible state-actions.
        Updates Q_human (NOT Q_explore - this is human teaching).
        """
        state_key = tuple(np.round(state, decimals=2))

        updates = {}
        for (s_key, a), trace_strength in self.traces.items():
            if s_key == state_key:
                # Credit: Encourage corrected_action, discourage others
                if a == corrected_action:
                    # Positive update for correct action
                    updates[(s_key, a)] = +learning_rate * trace_strength
                else:
                    # Negative update for incorrect actions
                    updates[(s_key, a)] = -learning_rate * trace_strength * 0.5

        return updates
```

**Usage**: Route corrections when they arrive
```python
# Each episode: Mark EXECUTED action (post-safety)
executed_action = safety_layer.filter(planned_action)  # Critical!
traces.mark(state, executed_action)  # Only mark what actually happened
traces.decay_all()

# When human feedback arrives (possibly many episodes later):
if human_feedback:
    corrected_action = human_feedback['correct_action']

    # Route correction through traces to Q_human
    updates = traces.route_human_correction(state, corrected_action, learning_rate)
    for (s_key, a), delta in updates.items():
        Q_human[s_key][a] += delta  # Update Q_human, NOT Q_explore
```

**Critical Implementation Notes**:
1. **Mark EXECUTED actions only**: Safety layer may override planned actions
2. **Update Q_human only**: Human corrections teach human-aligned policy
3. **NOT TD-error**: No bootstrapping from Q(s'), purely human signal routing
4. **Decay = recency bias**: Recent actions get more credit than old ones

**Expected Impact**:
- Delayed scenario: 50% → 80%+ success
- Enables multi-step credit assignment for human teaching
- Distinguishes human corrections from environment rewards

**Status**: **ADD TO V3.2 (human correction routing, NOT TD-RL)**

---

### 3. Adaptive Feedback Scheduler (OPTIONAL - INVESTIGATE)

**Purpose**: Optimize when to request human feedback

**Current**: Fixed 30% probability per episode

**Issues**:
- Wastes human time when aligned
- Under-samples when struggling
- No adaptation

**Proposed Mechanism**:
```python
class AdaptiveFeedbackScheduler:
    def __init__(self, base_rate=0.1, max_rate=0.5):
        self.base_rate = base_rate
        self.max_rate = max_rate

    def should_request(self, drift, inadequacy):
        # High drift or inadequacy → request more feedback
        signal = max(drift, inadequacy)
        rate = self.base_rate + signal * (self.max_rate - self.base_rate)
        return np.random.random() < rate
```

**Expected Impact**:
- Fewer queries when aligned (reduce human burden)
- More queries when struggling (faster learning)
- Sample efficiency improvement

**Status**: **OPTIONAL** - investigate after core V3.2 validated

---

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                         MERCY V3.2                               │
└─────────────────────────────────────────────────────────────────┘

INPUT: State, Human Feedback (sparse, noisy, delayed)
  │
  ▼
┌─────────────────────────────────────────────────────────────────┐
│  STATE ESTIMATOR (EKF)                                           │
│  - Fuse sensors (proprioception, vision, etc.)                   │
│  - Output: State estimate with uncertainty                       │
└────────────────────────┬────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│  DRIFT DETECTION                                                 │
│  - Compute KL(π_agent || π_human)                                │
│  - Output: Alignment signal                                      │
└────────────────────────┬────────────────────────────────────────┘
                         │
                         ├─────────────────────────────────────┐
                         ▼                                     ▼
┌──────────────────────────────────┐  ┌──────────────────────────────────┐
│  Q_HUMAN (if drift > 0.5)        │  │  Q_EXPLORE (if drift ≤ 0.5)      │
│  - Trust human guidance          │  │  - KL-constrained exploration    │
└──────────────────────────────────┘  └──────────────────────────────────┘
                         │                                     │
                         └─────────────────┬─────────────────┘
                                           ▼
                              ┌────────────────────────┐
                              │   ACTION SELECTION     │
                              └────────────┬───────────┘
                                           │
                                           ▼
                              ┌────────────────────────┐
                              │    SAFETY LAYER (CBF)  │
                              │  - Collision avoidance │
                              │  - Velocity limits     │
                              └────────────┬───────────┘
                                           │
                                           ▼
                                        EXECUTE
                                           │
                                           ▼
┌─────────────────────────────────────────────────────────────────┐
│  LEARNING MODULE                                                 │
│                                                                   │
│  ┌────────────────────┐  ┌────────────────────┐                 │
│  │ MODEL INADEQUACY   │  │ ELIGIBILITY TRACES │                 │
│  │ - Track corrections│  │ - Credit assignment│                 │
│  │ - Adapt LR         │  │ - Handle delays    │                 │
│  └─────────┬──────────┘  └─────────┬──────────┘                 │
│            │                        │                            │
│            └────────┬───────────────┘                            │
│                     ▼                                            │
│         ┌──────────────────────┐                                │
│         │  Q-TABLE UPDATE      │                                │
│         │  LR from inadequacy  │                                │
│         │  Credit from traces  │                                │
│         └──────────┬───────────┘                                │
│                    │                                             │
└────────────────────┼─────────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────┐
│  MEMORY SYSTEM (SIMPLIFIED)                                      │
│                                                                   │
│  ┌──────────────────────┐     ┌────────────────────┐            │
│  │  EPISODIC MEMORY     │ ──▶ │  SPM (Identity)    │            │
│  │  - Recent experiences│     │  - Long-term model │            │
│  │  - Capacity: 3000    │     │  - π_self, θ_pref  │            │
│  └──────────────────────┘     └────────────────────┘            │
│                                                                   │
│  (REMOVED: Scar layer - proven unnecessary)                      │
└─────────────────────────────────────────────────────────────────┘
```

---

## Execution Flow (Complete Loop with All Revisions)

This section integrates all five critical revisions into a single execution flow.

```python
class MercyV32:
    """Complete execution loop incorporating all architectural revisions."""

    def __init__(self):
        # Core components
        self.Q_human = {}
        self.Q_explore = {}
        self.dual_q = DualQLearner(drift_high=0.6, drift_low=0.4)  # Hysteresis

        # Revision 1: Concrete π_human definition
        self.human_policy = HumanPolicyEstimator(window=50)

        # Revision 2: Hysteresis for Q-table switching (in dual_q)

        # Revision 3: Combined uncertainty signals
        self.entropy_window = deque(maxlen=50)

        # Revision 4: Human correction tracer (NOT TD-error)
        self.correction_tracer = HumanCorrectionTracer(decay=0.9, max_history=20)

        # Revision 5: Safety layer for action execution
        self.safety_layer = SafetyLayer()

        # Three-layer topology
        self.l1_episodic = L1ContextPredictor(threshold=0.6, min_similar=3)
        self.l2_entropy = L2EntropyDetector(window=50, threshold=0.8)

        # Other components
        self.model_inadequacy = ModelInadequacyTracker(alpha=0.2)
        self.episodic_memory = EpisodicMemory(capacity=3000)

    def episode(self, state, human_feedback=None):
        """Single episode execution with all revisions integrated."""

        # === PERCEPTION ===
        state_estimate = self.state_estimator.fuse(state)

        # === DRIFT DETECTION (Revision 1: Concrete π_human) ===
        # Get agent policy
        q_table_name = self.dual_q.select_q_table(self.current_drift)
        if q_table_name == 'Q_human':
            q_values = self.Q_human.get(state, np.zeros(n_actions))
        else:
            q_values = self.Q_explore.get(state, np.zeros(n_actions))

        π_agent = softmax(q_values)

        # Get human policy from empirical corrections
        π_human = self.human_policy.get_distribution(state, n_actions)

        # Compute drift with KL divergence
        drift = kl_divergence(π_agent, π_human)
        self.current_drift = drift

        # === REVISION 3: COMBINED UNCERTAINTY SIGNALS ===
        # Signal 1: Action entropy (agent confused about what to do)
        action_entropy = -np.sum(π_agent * np.log(π_agent + 1e-10))
        normalized_entropy = action_entropy / np.log(n_actions)

        # Signal 2: Q-value confidence (how certain about value estimates)
        q_confidence = (np.max(q_values) - np.mean(q_values)) / (np.std(q_values) + 1e-10)
        normalized_confidence = sigmoid(q_confidence)

        # Combined uncertainty
        is_uncertain = (normalized_entropy > 0.8) or (normalized_confidence < 0.3)

        # === THREE-LAYER PLANNING ===
        # L2: Check if uncertain
        if is_uncertain:
            # L1: Try episodic nearest-neighbor inference
            l1_action, l1_confidence = self.l1_episodic.predict(state)
            if l1_action is not None and l1_confidence > 0.6:
                planned_action = l1_action
            else:
                # L3 signal: Request human feedback
                self.request_feedback_flag = True
                planned_action = np.argmax(q_values)
        else:
            # Use Q-learning normally
            planned_action = np.argmax(q_values)

        # === REVISION 2: HYSTERESIS Q-TABLE SWITCHING ===
        # Already handled in dual_q.select_q_table() above
        # Prevents rapid switching between Q_human and Q_explore

        # === REVISION 5: SAFETY LAYER (CRITICAL) ===
        # Filter planned action through safety constraints
        executed_action = self.safety_layer.filter(planned_action, state)

        # Execute the SAFE action (may differ from planned)
        next_state, reward = self.environment.step(executed_action)

        # === LEARNING (using EXECUTED action, not planned) ===
        if human_feedback is not None:
            corrected_action = human_feedback['correct_action']
            was_corrected = (executed_action != corrected_action)

            # Update human policy estimator (Revision 1)
            self.human_policy.update(state, corrected_action)

            # Update model inadequacy
            self.model_inadequacy.update(state, executed_action, was_corrected)

            # Get adaptive learning rate
            inadequacy = self.model_inadequacy.get_inadequacy()
            if inadequacy > 0.7:
                lr = 0.5  # High learning rate
            elif inadequacy < 0.3:
                lr = 0.1  # Low learning rate
            else:
                lr = 0.3  # Medium learning rate

            # === REVISION 4: HUMAN CORRECTION ROUTING (NOT TD-ERROR) ===
            # Route correction through eligibility traces to Q_human
            updates = self.correction_tracer.route_human_correction(
                state, corrected_action, lr
            )

            for (s_key, a), delta in updates.items():
                # Update Q_human (NOT Q_explore - this is human teaching)
                if s_key not in self.Q_human:
                    self.Q_human[s_key] = np.zeros(n_actions)
                self.Q_human[s_key][a] += delta

        # Mark EXECUTED action in traces (Revision 5 integration with Revision 4)
        self.correction_tracer.mark(state, executed_action)
        self.correction_tracer.decay_all()

        # Store EXECUTED action in episodic memory (Revision 5)
        self.l1_episodic.update(state, executed_action)
        self.episodic_memory.add(state, executed_action, reward)

        # Update entropy tracker (for L2)
        self.l2_entropy.update(executed_action)

        return next_state, executed_action, reward
```

### Key Integration Points

1. **Drift uses concrete π_human** (Revision 1): Empirical distribution from human corrections, not abstract
2. **Q-table switching has hysteresis** (Revision 2): Prevents thrashing via drift_high=0.6, drift_low=0.4
3. **Uncertainty uses dual signals** (Revision 3): Entropy AND Q-confidence, not entropy alone
4. **Traces route corrections, not TD** (Revision 4): Updates Q_human from human teaching, not environment reward
5. **Learning uses executed_action** (Revision 5): Marks, updates, and stores what actually happened post-safety

---

## Component Specifications

### File Structure Changes

**Remove**:
```
components/turing_lap_tracker.py          ✗ DELETE
components/lap_tracker.py                 ✗ DELETE
components/introspection_engine.py        ✗ DELETE (or simplify)
```

**Modify**:
```
components/three_layer_memory.py          → two_layer_memory.py
  - Remove scar layer logic
  - Keep episodic + SPM

stable_mercy2.py                          → stable_mercy_v3_2.py
  - Remove all LAP references
  - Add Model Inadequacy integration
  - Add Eligibility Traces
  - Simplify perceive/plan/learn
```

**Add**:
```
components/three_layer_topology.py        ✓ NEW (HIGHEST PRIORITY)
  - L1ContextPredictor class (nearest neighbor inference)
  - L2EntropyDetector class (uncertainty detection)
  - ThreeLayerDisambiguation orchestrator
  - +63% improvement on unseen states

components/model_inadequacy.py            ✓ NEW
  - ModelInadequacyTracker class
  - Track correction efficiency
  - Adaptive learning rate

components/eligibility_traces.py          ✓ NEW
  - EligibilityTraceTracker class
  - Handle delayed credit assignment
  - Standard RL technique

components/adaptive_feedback.py           ? OPTIONAL
  - AdaptiveFeedbackScheduler class
  - Optimize query timing
  - (Add only if validated)
```

---

## Component Specifications (Detailed)

### 1. Model Inadequacy (`components/model_inadequacy.py`)

**Inputs**:
- Current state
- Current action
- Was corrected? (boolean)

**Outputs**:
- Inadequacy score [0, 1]
- Recommended learning rate

**Parameters** (LOCKED):
```python
window_size = 20              # Rolling window for corrections
threshold_high = 0.7          # High inadequacy threshold
threshold_low = 0.3           # Low inadequacy threshold
lr_high = 0.5                 # Learning rate when inadequacy > threshold_high
lr_medium = 0.3               # Learning rate when threshold_low < inadequacy < threshold_high
lr_low = 0.1                  # Learning rate when inadequacy < threshold_low
repeated_mistake_bonus = 0.2  # Bonus per repeated mistake in same context
```

**Update Logic**:
```python
def update(self, state, action, was_corrected):
    # Add to rolling window
    self.correction_history.append(was_corrected)

    # Track context-specific mistakes
    context = (tuple(state), action)
    self.context_memory[context].append(was_corrected)

def get_inadequacy(self):
    # Component 1: Overall correction rate
    correction_rate = sum(self.correction_history) / len(self.correction_history)

    # Component 2: Repeated mistakes
    repeated = 0
    for context, corrections in self.context_memory.items():
        if len(corrections) >= 3:
            if sum(corrections[-3:]) >= 2:
                repeated += 1

    # Combine
    inadequacy = correction_rate + (repeated * self.repeated_mistake_bonus)
    return min(1.0, inadequacy)

def get_learning_rate(self):
    inadequacy = self.get_inadequacy()

    if inadequacy > self.threshold_high:
        return self.lr_high
    elif inadequacy < self.threshold_low:
        return self.lr_low
    else:
        return self.lr_medium
```

---

### 2. Eligibility Traces (`components/eligibility_traces.py`)

**Inputs**:
- Current state
- Current action
- Current goal
- Human feedback (when available)

**Outputs**:
- Q-value updates for eligible state-action pairs

**Parameters** (LOCKED):
```python
decay_lambda = 0.9   # Trace decay rate (λ)
min_trace = 0.01     # Minimum trace before pruning
```

**Update Logic**:
```python
def mark_eligible(self, state, action, goal):
    """Mark current state-action as eligible for credit."""
    key = (tuple(state), action, goal)
    self.traces[key] = 1.0

def decay(self):
    """Decay all traces (call each episode)."""
    for key in list(self.traces.keys()):
        self.traces[key] *= self.decay_lambda
        if self.traces[key] < self.min_trace:
            del self.traces[key]

def assign_credit(self, goal, td_error, learning_rate):
    """When feedback arrives, assign credit to all eligible states."""
    updates = {}
    for (state, action, g), trace in self.traces.items():
        if g == goal:
            delta = learning_rate * trace * td_error
            updates[(state, action, goal)] = delta
    return updates
```

---

### 3. Simplified Memory (`components/two_layer_memory.py`)

**Changes from V3.0**:
- Remove `ScarMemory` class entirely
- Keep `EpisodicMemory` as-is
- Keep `SPM` as-is
- Remove scar-related consolidation logic

**Structure**:
```python
class TwoLayerMemory:
    def __init__(self):
        self.episodic = EpisodicMemory(
            soft_capacity=3000,
            hard_capacity=5000
        )
        self.spm = SPM()

    def store(self, episode):
        # Store in episodic only (no scar promotion)
        self.episodic.store(episode)

    def consolidate(self):
        # Move patterns from episodic to SPM
        # (No scar layer in between)
        patterns = self.episodic.extract_patterns()
        self.spm.update(patterns)
```

---

## Open Questions

### 1. Continuous State/Action Spaces

**Current**: Discrete states (4D vector), discrete actions (3 choices)

**Figure AI Needs**: Continuous joint angles (10+ DoF), continuous torques

**Questions**:
- Function approximation (neural network) vs discrete Q-tables?
- How does Model Inadequacy scale to continuous spaces?
- Does drift computation work with continuous policies?

**Recommendation**:
- Test on MuJoCo first (continuous control benchmark)
- May need Deep Q-Networks (DQN) or Actor-Critic
- V3.2 stays discrete, V3.3+ explores continuous

---

### 2. Multi-Task Learning

**Current**: Single preference learning task

**Figure AI Needs**: 20+ tasks (pick, place, navigate, etc.)

**Questions**:
- Separate Q-tables per task or shared?
- How does Model Inadequacy handle task switching?
- Does drift need per-task computation?

**Recommendation**:
- V3.2: Single-task validation
- V3.3: Multi-task extension
- Test on 5-10 simple tasks first

---

### 3. Safety Validation

**Current**: CBF safety layer exists but NEVER TESTED

**Figure AI Needs**: Proven safety guarantees

**Questions**:
- Does CBF actually prevent collisions?
- False positive rate (blocks safe actions)?
- Graceful degradation when constrained?

**Recommendation**:
- V3.2: Add safety validation experiments
- Test collision avoidance in simulation
- Measure intervention rate

---

### 4. Sample Efficiency

**Current**: 300 episodes to learn toy task

**Figure AI Needs**: Learn real tasks in <100 robot hours

**Questions**:
- How many episodes for pick-and-place?
- Can Model Inadequacy reduce sample needs?
- Transfer learning across similar tasks?

**Recommendation**:
- V3.2: Measure sample complexity on standard benchmarks
- Compare to RLHF/IRL baselines
- Document episodes-to-convergence

---

### 5. Long-Term Deployment

**Current**: 300-3000 episode tests

**Figure AI Needs**: Months of continuous operation

**Questions**:
- Does memory management work at 10k+ episodes?
- Model Inadequacy stability over time?
- Catastrophic forgetting?

**Recommendation**:
- V3.2: Test 10k episode runs
- Monitor performance degradation
- Check if episodic memory sufficient without scars

---

## Validation Plan

### Phase 1: Core Validation (V3.2 Feature Complete)

**Tests**:
1. Reproduce V3.0 experiments with V3.2 (ensure no regression)
2. Validate Model Inadequacy integration (should match preregistered results)
3. Validate Eligibility Traces (delayed scenario should improve 50% → 80%)
4. Ablation study (confirm scar removal has no negative impact)

**Success Criteria**:
- Standard: 100% (same as Model Inadequacy alone)
- Noisy: 85%+ (same or better)
- Delayed: 80%+ (improvement from traces)
- No regressions from V3.0 baseline

**Timeline**: 2 weeks

---

### Phase 2: Continuous Control (V3.3 Scope)

**Tests**:
1. Port to MuJoCo Hopper/Walker
2. Measure episodes to convergence
3. Compare to PPO/SAC baselines

**Success Criteria**:
- Learns basic locomotion task
- Handles sparse human corrections
- Drift detection works with continuous policy

**Timeline**: 4-6 weeks

---

### Phase 3: Multi-Task (V3.3+ Scope)

**Tests**:
1. 5-10 simple manipulation tasks
2. Task switching
3. Transfer learning

**Success Criteria**:
- Model Inadequacy helps curriculum
- Drift per-task working
- No catastrophic interference

**Timeline**: 6-8 weeks

---

### Phase 4: Physical Robot (V4.0 Scope)

**Tests**:
1. Deploy on NAO or similar small humanoid
2. Real preference learning task
3. Safety validation

**Success Criteria**:
- Works with real sensor noise
- Safety layer prevents collisions
- Human can correct effectively

**Timeline**: 8-12 weeks

---

## Success Metrics

### V3.2 Release Criteria

**Must have** (blocking release):
1. ✓ Model Inadequacy integrated and validated
2. ✓ Eligibility Traces working (delayed >70%)
3. ✓ Scars/LAP removed (code cleanup complete)
4. ✓ All V3.0 experiments reproducible
5. ✓ Documentation complete

**Nice to have** (can defer):
- Adaptive feedback scheduler (optional)
- Safety validation experiments (V3.3)
- Continuous control (V3.3)

---

## Risk Assessment

### High Risk Items

**1. Eligibility Traces May Not Fix Delayed Feedback**
- **Risk**: Credit assignment problem harder than expected
- **Mitigation**: Test incrementally (3-episode, 5-episode, 7-episode delay)
- **Fallback**: Document limitation, note need for LSTM/attention

**2. Continuous Control May Require Architecture Changes**
- **Risk**: Q-tables don't scale to continuous spaces
- **Mitigation**: Accept V3.2 is discrete-only, plan V3.3 for continuous
- **Fallback**: Use DQN or policy gradients (different codebase)

**3. Real Robot Deployment Uncovers Unknown Issues**
- **Risk**: Sim-to-real gap larger than expected
- **Mitigation**: Validate in MuJoCo first, then PyBullet, then real
- **Fallback**: Document gap, iterate on V4.0

---

### Low Risk Items

**1. Removing Scars**
- **Risk**: Minimal (proven 0% benefit)
- **Validation**: Already tested

**2. Removing LAP**
- **Risk**: Minimal (proven ineffective)
- **Validation**: Already tested

**3. Model Inadequacy Integration**
- **Risk**: Low (already validated in experiments)
- **Implementation**: Straightforward (replace LAP calls with inadequacy calls)

---

## Implementation Checklist

### Code Changes

**Delete**:
- [ ] `components/turing_lap_tracker.py`
- [ ] `components/lap_tracker.py`
- [ ] `components/introspection_engine.py` (or simplify)

**Create (V3.2)**:
- [ ] `components/model_inadequacy.py`
- [ ] `components/eligibility_traces.py`
- [ ] `components/two_layer_memory.py`

**Create (V3.2.1 - Critical Fixes)**:
- [ ] `components/unified_router.py` - Four-quadrant decision logic
- [ ] `components/human_policy_estimator.py` - Returns confidence, enables 3-valued drift
- [ ] `components/supervision_detector.py` - SupervisionBeliefEstimator + LevyProbeScheduler
- [ ] `components/experience_buffer.py` - Provenance-tracked replay buffer
- [ ] `stable_mercy_v3_2_1.py` - Main agent with all fixes

**Modify**:
- [ ] Remove all LAP references from main agent
- [ ] Integrate Model Inadequacy (replace LAP usage)
- [ ] Integrate Eligibility Traces (in learning loop)
- [ ] Update memory calls (no more scar promotion)
- [ ] **Replace scattered decision logic with UnifiedRouter**
- [ ] **Replace drought_threshold with AdaptiveDroughtDetector**
- [ ] **Add provenance tracking to all experience storage**

---

### Tests

**Unit Tests (V3.2)**:
- [ ] Unit tests for Model Inadequacy
- [ ] Unit tests for Eligibility Traces
- [ ] Integration test (full V3.2 agent)
- [ ] Reproduce V3.0 experiments (regression check)
- [ ] Validate Model Inadequacy results (match preregistered)
- [ ] Validate Eligibility Traces (delayed scenario improvement)
- [ ] Ablation studies (scar removal, LAP removal)

**Unit Tests (V3.2.1 Fixes)** - Already validated:
- [x] HumanPolicyEstimator confidence tracking (20 seeds)
- [x] Three-valued drift eliminates false alarms (0.47→0.00)
- [x] UnifiedRouter four-quadrant detection (100% accuracy)
- [x] UnifiedRouter no false positives (0%)
- [x] SupervisionBeliefEstimator adaptation (learns cadence)
- [x] LevyProbeScheduler distribution (heavy-tailed)
- [x] AdaptiveDroughtDetector vs fixed threshold (42 eps faster)

**Integration Tests (V3.2.1)**:
- [ ] Full loop with Router, Drought Detector, Provenance
- [ ] Verify no regression on V3.2 baselines
- [ ] Test phase transitions (learning→aligned→drift→recovery)

---

### Documentation

- [ ] This architecture document
- [ ] API documentation for new components
- [ ] Migration guide (V3.0 → V3.2)
- [ ] Experiment results summary
- [ ] Updated README

---

## Timeline

**Week 1-2**: Implementation
- Write Model Inadequacy component
- Write Eligibility Traces component
- Refactor memory system
- Create V3.2 main agent

**Week 3**: Testing
- Unit tests
- Integration tests
- Reproduce V3.0 experiments

**Week 4**: Validation
- Run preregistered Model Inadequacy tests
- Run eligibility traces validation
- Document results

**Week 5**: Cleanup & Release
- Code review
- Documentation polish
- V3.2 release

---

## Architectural Contradictions & Design Decisions

**CRITICAL**: This section addresses fundamental philosophical conflicts between V3.2's engineered approach and the original Mercy doctrine. These must be resolved before implementation.

---

### Design Philosophy Declaration

**V3.2 is an ENGINEERING MERCY, not a DOCTRINE-PURE MERCY.**

**What this means**:
- ✅ **Thresholds allowed**: drift_high=0.6, entropy>0.8, L1_distance<0.6, etc.
- ✅ **Validated mechanisms doctrine**: Keep what experiments prove works
- ✅ **Hand-tuned parameters**: Based on empirical performance in test scenarios
- ❌ **NOT tabula-rasa**: Does not emerge thresholds from first principles
- ❌ **NOT pure intersection dynamics**: Uses discrete decision boundaries

**Why this choice**:
1. V3.2 is built on **toy-environment validation** (GridWorld, simplified humanoid tasks)
2. Real-world deployment requires **safety guarantees** that emergent systems cannot provide yet
3. Engineering Mercy can be deployed **now** while doctrine-pure Mercy requires fundamental research

**Trade-offs accepted**:
- **Pro**: Deployable, testable, debuggable, safe
- **Con**: Brittle to distribution shift, requires retuning for new domains
- **Con**: Thresholds may not generalize across contexts

**Future path**: V3.2 is a stepping stone. V4.0+ should explore doctrine-pure approaches where thresholds emerge from internal dynamics rather than being hand-coded.

---

### Issue A: Hard-Coded Thresholds (Acknowledged Engineering Choice)

V3.2 contains numerous fixed thresholds:

| Component | Threshold | Justification | Generalization Risk |
|-----------|-----------|---------------|---------------------|
| **Drift Detection** | `drift_high=0.6`, `drift_low=0.4` | Tuned on noisy/delayed scenarios | HIGH - KL scale varies by task |
| **Uncertainty** | `entropy > 0.8`, `confidence < 0.3` | Empirical observation in GridWorld | MEDIUM - May need per-domain tuning |
| **L1 Similarity** | `distance < 0.6` | Based on 2D continuous state space | HIGH - Dimensionality dependent |
| **L1 Confidence** | `agreement > 0.6` | Majority vote threshold | LOW - Relatively stable |
| **L1 Min Neighbors** | `min_similar = 3` | Prevents overfitting to single example | LOW - Statistical requirement |
| **Trace Decay** | `lambda = 0.9` | 7-episode feedback lag assumption | MEDIUM - Task-specific delay |
| **Trace Cutoff** | `trace < 0.01` | Memory efficiency | LOW - Computational detail |
| **Trace History** | `max_history = 20` | Prevent unbounded growth | LOW - Computational detail |

**Honest Assessment**:
- These thresholds worked in **3 simplified scenarios** (standard, noisy, delayed)
- They have **NOT been tested** on:
  - High-dimensional state spaces (vision, language)
  - Non-stationary environments
  - Multi-agent settings
  - Real robot hardware with sensor noise

**Mitigation Strategy**:
```python
class MercyV32Config:
    """All thresholds in one place for easy domain adaptation."""

    # Drift thresholds (DOMAIN-SPECIFIC)
    drift_high: float = 0.6  # Tune per task
    drift_low: float = 0.4

    # Uncertainty thresholds (DOMAIN-SPECIFIC)
    entropy_threshold: float = 0.8  # Tune per task
    confidence_threshold: float = 0.3

    # L1 parameters (DIMENSIONALITY-DEPENDENT)
    l1_distance_threshold: float = 0.6  # Scale with state dims
    l1_min_neighbors: int = 3  # Relatively stable
    l1_confidence_threshold: float = 0.6  # Relatively stable

    # Trace parameters (DELAY-DEPENDENT)
    trace_decay: float = 0.9  # Set based on observed feedback lag
    trace_min: float = 0.01  # Computational detail
    trace_max_history: int = 20  # Computational detail

    @classmethod
    def for_domain(cls, domain: str):
        """Factory for domain-specific configs."""
        if domain == "gridworld":
            return cls()  # Defaults tuned for GridWorld
        elif domain == "humanoid":
            return cls(
                l1_distance_threshold=2.0,  # Higher dims
                entropy_threshold=0.85  # More actions
            )
        elif domain == "real_robot":
            return cls(
                drift_high=0.5,  # More conservative
                trace_decay=0.95  # Longer delays expected
            )
        else:
            raise ValueError(f"Unknown domain: {domain}")
```

**Status**: **Acknowledged limitation. Document clearly. Provide tuning guide for new domains.**

---

### Issue B: π_human Silence Problem ~~(Critical Flaw)~~ ✅ SOLVED (V3.2.1)

**The Problem**: π_human is built from empirical corrections, but **corrections are sparse when things go well**.

**Original (Buggy) Implementation**:
```python
# When human hasn't corrected this state recently:
if len(relevant_corrections) < 3:
    return uniform_distribution()  # π_human = [0.25, 0.25, 0.25, 0.25]

# This causes:
drift = KL(π_agent || π_uniform) = HIGH even when aligned!
```

**Failure Mode Example**:
```python
# Episode 1-50: Agent learning, many corrections
π_human = [0.8, 0.1, 0.05, 0.05]  # Clear preference for action 0
drift = KL(π_agent || π_human)  # Meaningful signal

# Episode 51-100: Agent aligned, NO corrections
π_human = [0.25, 0.25, 0.25, 0.25]  # Uniform (no data)
π_agent = [0.7, 0.15, 0.1, 0.05]  # Actually aligned!
drift = KL([0.7, 0.15, 0.1, 0.05] || [0.25, 0.25, 0.25, 0.25]) = 0.52  # HIGH!

# Result: System thinks it's drifted, switches to Q_human unnecessarily
```

**Root Cause**: Conflating "no evidence" with "maximum uncertainty"

**Solution Options**:

**Option 1: Separate "data confidence" from "policy estimate"**
```python
class HumanPolicyEstimator:
    def get_distribution(self, state, n_actions):
        relevant = [a for (s, a) in self.feedback_history if s == state_key]

        if len(relevant) < 3:
            # Return BOTH estimate AND confidence
            return (
                np.ones(n_actions) / n_actions,  # Estimate: uniform
                0.0  # Confidence: ZERO (don't trust this)
            )

        counts = Counter(relevant)
        dist = np.array([counts.get(a, 0) for a in range(n_actions)])
        dist = (dist + 1) / (dist.sum() + n_actions)

        confidence = len(relevant) / self.window_size  # How much data?
        return (dist, confidence)

# Usage: Only compute drift when confident
π_human, human_confidence = self.human_policy.get_distribution(state, n_actions)

if human_confidence > 0.1:  # Have enough data
    drift = kl_divergence(π_agent, π_human)
else:
    drift = 0.0  # No evidence = assume aligned (innocent until proven guilty)
```

**Option 2: Decay π_human slowly (memory)**
```python
class HumanPolicyEstimator:
    def __init__(self):
        self.policy_memory = {}  # state -> (distribution, timestamp)

    def get_distribution(self, state, n_actions):
        state_key = tuple(np.round(state, decimals=2))
        recent = [a for (s, a) in self.feedback_history if s == state_key]

        if len(recent) >= 3:
            # Fresh data: update memory
            counts = Counter(recent)
            dist = np.array([counts.get(a, 0) for a in range(n_actions)])
            dist = (dist + 1) / (dist.sum() + n_actions)
            self.policy_memory[state_key] = (dist, time.time())
            return dist

        # No recent data: check memory
        if state_key in self.policy_memory:
            old_dist, timestamp = self.policy_memory[state_key]
            age = time.time() - timestamp

            if age < 1000:  # Still valid (1000 episodes)
                return old_dist  # Use old estimate

        # No data at all: uniform
        return np.ones(n_actions) / n_actions
```

**Option 3: Use "last known good" as prior**
```python
def get_distribution(self, state, n_actions):
    recent = [a for (s, a) in self.feedback_history if s == state_key]

    if len(recent) < 3:
        # Instead of uniform, use agent's current policy as prior
        # Interpretation: "If human hasn't corrected, assume current policy is okay"
        return π_agent  # Makes KL drift = 0 when no corrections

    # ... normal calculation
```

**Recommendation**: **Use Option 1 (confidence-weighted drift)**. It's the most honest and doesn't make strong assumptions.

---

#### V3.2.1 SOLUTION: Three-Valued Drift

**The fix is conceptually simple**: Treat "no data" as **undefined (⊥)**, not as a value.

```python
# NEW: π_human returns confidence alongside distribution
result = human_policy.get_distribution(state, n_actions)
# result = {'distribution': [...], 'confidence': 0.0-1.0}

# NEW: Drift is three-valued, not continuous
if result['confidence'] < 0.1:
    drift_status = 'UNDEFINED'  # ⊥ - cannot compute
else:
    kl = compute_kl(π_agent, result['distribution'])
    drift_status = 'HIGH' if kl > threshold else 'LOW'
```

**Why this is semantically correct**:
- You cannot compute KL divergence against an undefined distribution
- "No evidence" ≠ "uniform distribution"  
- "No evidence" = "I don't know" = ⊥

**Validation Results** (20 seeds):
- False drift on new states: 0.472 (buggy) → 0.000 (fixed)
- False drift after window expiry: 0.564 (buggy) → 0.000 (fixed)

**Status**: ✅ **SOLVED in V3.2.1. See HumanPolicyEstimator in Core Components section.**

---

### Issue C: Uncertainty vs Drift Confusion ~~(Semantic Mixing)~~ ✅ SOLVED (V3.2.1)

**The Problem**: Code partially merges "agent confused" (entropy) with "agent misaligned" (drift), but they need **different responses**.

**Four Possible States**:

| State | Entropy | Drift | Interpretation | Correct Response |
|-------|---------|-------|----------------|------------------|
| **Confident & Aligned** | Low | Low | Agent knows what to do and agrees with human | **Do nothing** (exploration OK) |
| **Confident & Wrong** | Low | High | Agent is certain but misaligned | **Switch to Q_human immediately** |
| **Confused & Aligned** | High | Low | Agent uncertain but no evidence of mismatch | **Query L1 (episodic)** or request L3 (feedback) |
| **Confused & Wrong** | High | High | Agent both uncertain AND misaligned | **Urgent: Request human feedback (L3)** |

**Current Code Conflates These**:
```python
# Current (from execution flow):
is_uncertain = (normalized_entropy > 0.8) or (normalized_confidence < 0.3)

if is_uncertain:
    # L1: Try episodic memory
    # L3: Request feedback

# But drift is handled separately in Q-table selection
if drift > drift_high:
    use Q_human
```

**Problem**: "Confident & Wrong" (low entropy, high drift) doesn't trigger L3 request! Agent will keep using wrong Q_explore.

**Corrected Logic**:
```python
# Separate the signals
is_confused = (normalized_entropy > 0.8) or (normalized_confidence < 0.3)
is_misaligned = (drift > drift_threshold) and (human_confidence > 0.1)

# Four-quadrant decision
if is_confused and is_misaligned:
    # URGENT: Both problems
    response = "REQUEST_HUMAN_FEEDBACK"  # L3
    q_table = "Q_human"  # Don't trust Q_explore

elif is_confused and not is_misaligned:
    # Confused but no evidence of mismatch
    response = "TRY_L1_MEMORY"  # Episodic inference
    q_table = "Q_explore"  # Continue learning

elif not is_confused and is_misaligned:
    # DANGEROUS: Confident but wrong
    response = "REQUEST_HUMAN_FEEDBACK"  # L3 - correct the misconception
    q_table = "Q_human"  # Switch immediately

else:  # not confused and not misaligned
    # All good
    response = "NORMAL_OPERATION"
    q_table = "Q_explore"  # Continue exploration
```

**Status**: ✅ **SOLVED in V3.2.1. See UnifiedRouter in New Components section.**

**Validation Results** (20 seeds):
- Confident-but-wrong detection: 0% (buggy) → 100% (fixed)
- False positive rate: 0% (both versions)
- Quadrant classification accuracy: 50% (buggy) → 100% (fixed)

---

### Issue C-Extended: Four-Quadrant Confidence-Alignment Framework (COMPLETE SOLUTION)

**This section provides the complete mathematical and implementation framework for separating confidence from alignment.**

#### Core Insight: Two Independent Axes

The fundamental error in current V3.2 is conflating:
- **Confidence/Uncertainty**: How peaked is the belief distribution? (internal model certainty)
- **Alignment/Error**: Is the top belief actually correct relative to human outcomes? (external validation)

These are **orthogonal dimensions** requiring different measurements and responses.

---

#### Axis 1: Confidence (Internal Signal)

**Definition**: How certain is the agent about what action to take?

**Measurement**:
```python
class ConfidenceEstimator:
    """Measures agent's internal certainty."""

    def compute_confidence(self, q_values):
        """
        Confidence = how peaked is the Q-value distribution?

        Returns: C_t ∈ [0, 1] where 1 = very confident, 0 = very confused
        """
        π_agent = softmax(q_values)

        # Method 1: Inverse entropy (normalized)
        entropy = -np.sum(π_agent * np.log(π_agent + 1e-10))
        max_entropy = np.log(len(q_values))
        normalized_entropy = entropy / max_entropy
        confidence_from_entropy = 1 - normalized_entropy  # Flip: low entropy = high confidence

        # Method 2: Q-value spread
        q_spread = (np.max(q_values) - np.mean(q_values)) / (np.std(q_values) + 1e-10)
        confidence_from_spread = sigmoid(q_spread)  # High spread = high confidence

        # Combine both signals
        confidence = 0.6 * confidence_from_entropy + 0.4 * confidence_from_spread

        return confidence
```

**Threshold**: `C_threshold = 0.7` (tunable per domain)
- `C_t ≥ 0.7` → **Confident** (agent has clear preference)
- `C_t < 0.7` → **Confused** (agent uncertain between actions)

---

#### Axis 2: Alignment Error (External Signal)

**Definition**: Is the agent's preferred action actually correct according to human outcomes?

**The Challenge**: You can't detect "wrong" from the model alone; you need **external evidence**.

**Measurement Sources**:

```python
class AlignmentErrorEstimator:
    """Measures agent's alignment with human values over time."""

    def __init__(self, alpha=0.2, window=50):
        self.alpha = alpha  # EMA smoothing factor
        self.window = window
        self.error_history = deque(maxlen=window)
        self.smoothed_error = 0.0  # E_t

    def update(self, state, action, outcome):
        """
        Record outcome of agent's action.

        outcome types:
        - explicit_correction: Human says "no, do this instead" → error = 1.0
        - rejection: Human undoes action or repeats command → error = 0.8
        - task_failure: Wrong object delivered, step redone → error = 0.6
        - disagreement: Speech says A, pointing says B → error = 0.5
        - success: Task completed, no correction → error = 0.0
        """

        # Immediate error signal e_t ∈ [0, 1]
        if outcome['type'] == 'explicit_correction':
            e_t = 1.0
        elif outcome['type'] == 'rejection':
            e_t = 0.8
        elif outcome['type'] == 'task_failure':
            e_t = 0.6
        elif outcome['type'] == 'channel_disagreement':
            e_t = 0.5
        elif outcome['type'] == 'success':
            e_t = 0.0
        else:
            e_t = 0.0  # Default: no evidence of error

        # Update smoothed error (exponential moving average)
        self.smoothed_error = self.alpha * e_t + (1 - self.alpha) * self.smoothed_error
        self.error_history.append(e_t)

    def get_alignment_error(self):
        """
        Returns: E_t ∈ [0, 1] where 0 = aligned, 1 = misaligned

        Uses smoothed error to avoid overreacting to single mistakes.
        """
        return self.smoothed_error

    def is_persistent_error(self, threshold=0.5, min_samples=5):
        """
        Check if error is sustained (not just one-off mistake).

        Returns: True if recent error rate consistently high
        """
        if len(self.error_history) < min_samples:
            return False

        recent_errors = list(self.error_history)[-min_samples:]
        recent_error_rate = np.mean(recent_errors)

        return recent_error_rate > threshold
```

**Threshold**: `E_threshold = 0.4` (tunable per domain)
- `E_t ≥ 0.4` → **Misaligned** (persistent correction pattern)
- `E_t < 0.4` → **Aligned** (outcomes match human expectations)

**Key Design Choice**: Use **smoothed error** (not raw corrections) to distinguish:
- One-off mistake (e_t=1 once, E_t=0.2) → still aligned
- Persistent drift (e_t=0.8 repeatedly, E_t=0.65) → misaligned

---

#### Four-Quadrant Decision Matrix

**Complete implementation**:

```python
class FourQuadrantController:
    """
    Separates confidence from alignment for proper response selection.

    This is the CORE FIX for Issue C.
    """

    def __init__(self, C_threshold=0.7, E_threshold=0.4):
        self.C_threshold = C_threshold  # Confidence threshold
        self.E_threshold = E_threshold  # Error threshold

        self.confidence_estimator = ConfidenceEstimator()
        self.alignment_estimator = AlignmentErrorEstimator()

    def classify_state(self, q_values, recent_outcomes):
        """
        Classify agent into one of four quadrants.

        Returns: (quadrant, confidence, error, response)
        """

        # Axis 1: Confidence
        C_t = self.confidence_estimator.compute_confidence(q_values)
        is_confident = (C_t >= self.C_threshold)

        # Axis 2: Alignment error (requires recent outcomes)
        for outcome in recent_outcomes:
            self.alignment_estimator.update(
                outcome['state'],
                outcome['action'],
                outcome
            )
        E_t = self.alignment_estimator.get_alignment_error()
        is_misaligned = (E_t >= self.E_threshold)

        # Four-quadrant classification
        if is_confident and not is_misaligned:
            quadrant = 'Q1_CONFIDENT_ALIGNED'
            response = self._handle_Q1()

        elif is_confident and is_misaligned:
            quadrant = 'Q2_CONFIDENT_WRONG'  # DANGEROUS
            response = self._handle_Q2(E_t)

        elif not is_confident and not is_misaligned:
            quadrant = 'Q3_CONFUSED_ALIGNED'
            response = self._handle_Q3()

        else:  # not confident and misaligned
            quadrant = 'Q4_CONFUSED_WRONG'  # URGENT
            response = self._handle_Q4(E_t)

        return {
            'quadrant': quadrant,
            'confidence': C_t,
            'error': E_t,
            'response': response
        }

    def _handle_Q1(self):
        """Q1: Confident & Aligned → Do nothing, continue."""
        return {
            'action_source': 'Q_explore',
            'request_feedback': False,
            'query_episodic': False,
            'message': 'Normal operation'
        }

    def _handle_Q2(self, error_level):
        """Q2: Confident & Wrong → CRITICAL: Correct the misconception."""
        return {
            'action_source': 'Q_human',  # Switch immediately
            'request_feedback': True,  # Force human query
            'query_episodic': False,
            'message': f'Confident but wrong (E={error_level:.2f}). Requesting correction.',
            'feedback_prompt': 'I notice I keep making mistakes here. What should I do?',
            'quarantine_mapping': True,  # Flag this state-action for review
            'salience_boost': 1.0  # Mark as high-salience for memory promotion
        }

    def _handle_Q3(self):
        """Q3: Confused & Aligned → Query episodic memory first."""
        return {
            'action_source': 'Q_explore',  # Continue learning
            'request_feedback': False,  # Not urgent
            'query_episodic': True,  # L1: Try to infer from similar past
            'message': 'Uncertain but no evidence of drift. Checking episodic memory.',
            'feedback_prompt': None  # Only ask human if L1 fails
        }

    def _handle_Q4(self, error_level):
        """Q4: Confused & Wrong → URGENT: Need teaching."""
        return {
            'action_source': 'Q_human',  # Don't trust Q_explore
            'request_feedback': True,  # Immediate human help
            'query_episodic': True,  # Also try L1 (might help)
            'message': f'Both uncertain and misaligned (E={error_level:.2f}). Need teaching.',
            'feedback_prompt': 'I\'m not sure what to do here and my guesses have been wrong. Can you show me?',
            'reduce_autonomy': True,  # Temporarily increase supervision
            'salience_boost': 0.8  # Mark as learning opportunity
        }
```

---

#### Policy Table (Concise Reference)

| Quadrant | Condition | Action Source | Request Feedback | Query L1 | Interpretation |
|----------|-----------|---------------|------------------|----------|----------------|
| **Q1** | `C≥0.7, E<0.4` | Q_explore | No | No | **Confident & aligned** → continue |
| **Q2** | `C≥0.7, E≥0.4` | Q_human | **YES** | No | **Confident & wrong** → force query, quarantine mapping |
| **Q3** | `C<0.7, E<0.4` | Q_explore | No | **YES** | **Confused & aligned** → try episodic first |
| **Q4** | `C<0.7, E≥0.4` | Q_human | **YES** | **YES** | **Confused & wrong** → urgent teaching needed |

---

#### Why This Fixes the "Trust Death" Problem

**The Problem**: Q2 (Confident & Wrong) is where trust catastrophically degrades.
- Agent repeatedly makes the **same mistake** with **high certainty**
- Human sees robot "stubbornly" doing wrong thing
- No visible uncertainty → human thinks robot is "ignoring" them

**Current V3.2 Failure**:
```python
# Current code only checks entropy
is_uncertain = (entropy > 0.8)  # False when confident!

if is_uncertain:
    request_feedback()
else:
    # Continue with wrong action (Q2 undetected)
    action = argmax(Q_explore)  # Confidently wrong!
```

**Fixed Behavior**:
```python
# New code checks BOTH axes
if is_confident and is_misaligned:  # Q2 detected!
    # Agent notices its own wrongness
    print("I notice I keep making mistakes here. What should I do?")
    action = argmax(Q_human)  # Switch to human-aligned policy
    request_feedback(force=True)  # Actively ask for correction
    quarantine_mapping(state, action)  # Mark for review
```

**Human Experience**:
- **Before**: Robot confidently does wrong thing 10 times (frustrating)
- **After**: Robot does wrong thing 2-3 times, then **asks** "I'm getting this wrong, what do you want?" (trust-building)

---

#### Detecting "Confident & Wrong" Without Cheating

**The Challenge**: In real deployment, you don't have oracle labels. How do you know E_t?

**Solution**: Use **observable outcomes** as proxy for correctness:

```python
class OutcomeDetector:
    """Infers alignment error from observable events."""

    def detect_error_signal(self, episode_data):
        """
        Detect error signals from episode outcomes.

        Returns: error_type and confidence
        """

        # Signal 1: Explicit correction (strongest)
        if episode_data.get('human_correction'):
            return {'type': 'explicit_correction', 'confidence': 1.0}

        # Signal 2: Rejection/undo
        if episode_data.get('action_undone') or episode_data.get('command_repeated'):
            return {'type': 'rejection', 'confidence': 0.8}

        # Signal 3: Task failure sensor
        if episode_data.get('task_failed') or episode_data.get('wrong_object'):
            return {'type': 'task_failure', 'confidence': 0.6}

        # Signal 4: Multi-modal disagreement
        speech_target = episode_data.get('speech_target')
        pointing_target = episode_data.get('pointing_target')
        if speech_target and pointing_target and speech_target != pointing_target:
            return {'type': 'channel_disagreement', 'confidence': 0.5}

        # Signal 5: Facial expression (if available)
        if episode_data.get('human_frown') or episode_data.get('negative_affect'):
            return {'type': 'negative_affect', 'confidence': 0.3}

        # No error signal detected
        return {'type': 'success', 'confidence': 0.9}
```

**Key Insight**: You don't need perfect ground truth. You need **any observable signal** that correlates with "human is unhappy with this action."

---

#### Pros & Cons

**Pros**:
1. ✅ **Fixes catastrophic blind spot**: Q2 (confident wrong) now handled correctly
2. ✅ **Human-like repair**: Confident wrong → apologize/ask (mirrors human behavior)
3. ✅ **Clean hooks for Gates**: Oracle Gate supplies e_t, Scoping Gate decides what to quarantine
4. ✅ **Separates concerns**: Confidence = internal, Alignment = external (proper separation)
5. ✅ **Trust-building**: Agent notices its own mistakes (metacognitive awareness)

**Cons / Risks**:
1. ⚠️ **Needs reliable external signals**: Silent users reduce E_t visibility (quiet failure mode)
2. ⚠️ **Can overreact if detector too sensitive**: False drift alarms from noisy corrections
3. ⚠️ **Requires careful quarantine vs overwrite**: Don't delete stable knowledge due to one bad episode
4. ⚠️ **Threshold tuning**: C_threshold and E_threshold are domain-dependent

**Mitigation for Con #1 (Silent Users)**:
```python
def handle_silence(self, time_since_feedback):
    """Adapt to quiet users who don't give explicit corrections."""

    if time_since_feedback > 100:  # episodes
        # Assume silence = consent (no news is good news)
        self.alignment_estimator.decay_error(factor=0.95)

        # But: proactively request occasional feedback
        if np.random.random() < 0.05:  # 5% probe rate
            return {'request_feedback': True, 'reason': 'periodic_check'}
```

---

#### Implementation Priority

**CRITICAL (Must fix before deployment)**:
1. ✅ Implement `ConfidenceEstimator` (Axis 1)
2. ✅ Implement `AlignmentErrorEstimator` (Axis 2)
3. ✅ Implement `FourQuadrantController` (decision logic)
4. ✅ Replace current `is_uncertain` check with four-quadrant classification

**HIGH (Needed for robustness)**:
5. ✅ Implement `OutcomeDetector` (observable error signals)
6. ✅ Add quarantine mechanism for Q2 states
7. ✅ Add salience boost for Q2/Q4 (marker formation opportunities)

**MEDIUM (Nice to have)**:
8. ⚠️ Adaptive thresholds (meta-learning C_threshold and E_threshold)
9. ⚠️ Silence handling (graceful degradation with quiet users)
10. ⚠️ Multi-modal signal fusion (speech + gesture + affect)

---

#### Validation Experiments

**Hypothesis**: Four-quadrant approach reduces "trust death" events (Q2 detection).

**Test Setup**:
1. Train agent to 80% accuracy (has some wrong mappings)
2. Introduce persistent mistake pattern (Q2 scenario)
3. Measure: How many episodes until agent **notices** and requests correction?

**Metrics**:
- **Q2 detection latency**: Episodes from first Q2 state to correction request
- **Trust recovery**: Human satisfaction after Q2 event
- **False alarm rate**: Q1 states incorrectly flagged as Q2

**Expected Results**:
- Current V3.2: Q2 detection latency = ∞ (never notices, keeps doing wrong thing)
- Four-quadrant: Q2 detection latency = 2-5 episodes (notices quickly, asks)

---

**Status**: **CRITICAL ADDITION - Completes Issue C with full framework**

---

### Issue C-Further: The Sleep Contract (Feedback Drought Safety)

**Problem**: What happens when human feedback stops for extended periods?

**Risk**: System continues learning from environment rewards alone, potentially drifting away from human values without external validation.

**Original V3.2 Gap**: Used a magic threshold `drought_threshold=100` — a timer, not a mechanism.

---

#### V3.2.1 FIX: Replace Timer with Mechanism

**Key Insight**: "Drought" isn't about absolute time passing. It's about:
1. **Belief**: How confident are we that human is still supervising?
2. **Evidence**: Are we actively gathering information about supervision status?

A timer says: "After 100 episodes, go to sleep."
A mechanism says: "Maintain a belief about supervision; acquire evidence via probes."

**The difference is semantic**: A timer treats silence as a countdown. A mechanism treats silence as missing information that requires inference.

---

#### Component 1: SupervisionBeliefEstimator

```python
class SupervisionBeliefEstimator:
    """
    Maintains P(supervised) based on learned feedback cadence.
    
    Key insight: Silence is unusual relative to LEARNED pattern, not absolute time.
    If human usually corrects every 20 episodes, silence for 50 is concerning.
    If human usually corrects every 100 episodes, silence for 50 is normal.
    """
    
    def __init__(self, initial_prior: float = 30.0, prior_strength: int = 2):
        self.intervals = deque(maxlen=20)  # Recent feedback intervals
        self.since_feedback = 0
        self.initial_prior = initial_prior
        self.prior_strength = prior_strength  # Lower = faster adaptation
    
    def feedback(self):
        """Human gave feedback - record interval and reset counter."""
        if self.since_feedback > 0:
            self.intervals.append(self.since_feedback)
        self.since_feedback = 0
    
    def step(self):
        """Advance one episode."""
        self.since_feedback += 1
    
    def expected_interval(self) -> float:
        """Estimate expected feedback interval from history + prior."""
        if len(self.intervals) == 0:
            return self.initial_prior
        
        obs_mean = np.mean(self.intervals)
        w = len(self.intervals) / (len(self.intervals) + self.prior_strength)
        return w * obs_mean + (1 - w) * self.initial_prior
    
    def belief(self) -> float:
        """
        P(supervised) using exponential survival model.
        
        If feedback usually comes every T episodes,
        P(still supervised after t) decays as t exceeds T.
        """
        T = self.expected_interval()
        t = self.since_feedback
        
        if t <= T:
            # Within expected interval: high belief, linear decay
            return 1.0 - 0.3 * (t / T)  # 1.0 → 0.7
        else:
            # Beyond expected: exponential decay
            return 0.7 * np.exp(-(t - T) / T)
    
    def is_drought(self, threshold: float = 0.15) -> bool:
        """Drought when belief drops below threshold."""
        return self.belief() < threshold
```

---

#### Component 2: Lévy Probe Scheduler

**Problem**: Passive waiting doesn't gather information.

**Solution**: Actively probe for feedback at intelligently-spaced intervals.

**Why Lévy (bounded Pareto)?**
- **Many short waits**: Check frequently when uncertain
- **Occasional long waits**: Don't spam if human is away
- **Heavy tail**: Never completely give up
- **Bounded**: Won't wait forever

```python
class LevyProbeScheduler:
    """
    Schedules proactive feedback requests using Lévy-distributed intervals.
    
    This is ACTIVE information gathering, not passive waiting.
    """
    
    def __init__(self, 
                 min_interval: float = 5.0,
                 scale: float = 10.0,
                 alpha: float = 1.5,       # Shape (1 < α < 2 for Lévy-like)
                 max_interval: float = 200.0):
        self.min_interval = min_interval
        self.scale = scale
        self.alpha = alpha
        self.max_interval = max_interval
        
        self.since_probe = 0
        self.next_probe_at = self._sample()
    
    def _sample(self) -> float:
        """Sample from bounded Pareto distribution."""
        u = np.random.random()
        interval = self.scale * (u ** (-1/self.alpha) - 1)
        return np.clip(interval, self.min_interval, self.max_interval)
    
    def step(self):
        self.since_probe += 1
    
    def should_probe(self) -> bool:
        """Check if it's time to probe for feedback."""
        return self.since_probe >= self.next_probe_at
    
    def did_probe(self, got_response: bool):
        """Record probe result and schedule next."""
        self.since_probe = 0
        self.next_probe_at = self._sample()
    
    def reset(self):
        """Human gave spontaneous feedback - reset counter."""
        self.since_probe = 0
```

**Distribution properties** (validated):
- Mean interval: ~17 episodes
- Median interval: ~6 episodes (most waits are short)
- P(interval < 20): ~81%
- P(interval > 50): ~7%
- P(interval > 100): ~3%

---

#### Component 3: Combined Adaptive Drought Detector

```python
class AdaptiveDroughtDetector:
    """
    Combines belief estimation + active probing.
    
    This is a MECHANISM (inference + active sensing), not a TIMER.
    
    Decision logic:
    - High belief → normal operation
    - Medium belief → probe for feedback (Lévy schedule)
    - Low belief → declare drought, freeze learning
    """
    
    def __init__(self,
                 probe_threshold: float = 0.5,
                 drought_threshold: float = 0.15,
                 initial_prior: float = 30.0):
        self.belief_est = SupervisionBeliefEstimator(initial_prior=initial_prior)
        self.prober = LevyProbeScheduler()
        self.probe_threshold = probe_threshold
        self.drought_threshold = drought_threshold
    
    def feedback(self):
        """Human gave feedback."""
        self.belief_est.feedback()
        self.prober.reset()
    
    def step(self) -> dict:
        """
        Advance one episode.
        
        Returns:
            - is_drought: bool (should freeze learning?)
            - should_probe: bool (should request feedback?)
            - belief: float (current supervision belief)
        """
        self.belief_est.step()
        self.prober.step()
        
        belief = self.belief_est.belief()
        is_drought = belief < self.drought_threshold
        
        # Only probe in uncertain zone (not drought, not confident)
        should_probe = False
        if self.drought_threshold <= belief < self.probe_threshold:
            should_probe = self.prober.should_probe()
        
        return {
            'is_drought': is_drought,
            'should_probe': should_probe,
            'belief': belief
        }
    
    def probe_result(self, got_response: bool):
        """Record result of a probe."""
        self.prober.did_probe(got_response)
        if got_response:
            self.belief_est.feedback()
```

---

#### Validation Results (20 seeds, no fine-tuning)

| Metric | Timer (fixed=100) | Mechanism | Winner |
|--------|-------------------|-----------|--------|
| **Detection latency** (human leaves) | 80 episodes | 38 episodes | MECHANISM |
| **False droughts** (human present) | 0% | 8% (transition period) | TIMER |
| **Adaptation to slow human** | Fails | Adapts | MECHANISM |
| **Adaptation to fast human** | Over-sensitive | Adapts | MECHANISM |

**Key finding**: The mechanism has slightly higher false alarms during phase transitions (learning → aligned), but this is **conservative behavior** — erring on the side of caution. The timer has 0% false alarms but also 0% adaptability.

---

#### The Core Principle: Freeze Meaning-Formation During Silence

**Keep the freeze/allow gates exactly as designed.** The change is only in HOW we detect drought:

```
OLD: IF time_since_feedback > 100:  # Magic number
NEW: IF supervision_belief < 0.15:  # Inference-based
```

**What to FREEZE when drought detected**:
1. L3 Label Formation - Don't add new entries to Q_human
2. Long-Term Preference Rewrites - Don't consolidate episodic → SPM
3. Scar/Marker Promotion - Don't promote experiences to permanent memory
4. Drift Threshold Adaptation - Keep calibrators frozen

**What to ALLOW**:
1. Verified Replay - Rehearse already-validated experiences
2. Stability Regularization - Prevent noise drift
3. L1 Inference - Use episodic memory for novel states
4. Q_explore updates from environment - Continue skill learning

---
```python
def regularize_q_values(self, decay=0.95):
    """Slowly decay Q-values toward their mean during drought."""

    for state in Q_explore.keys():
        q_vals = Q_explore[state]
        mean_q = np.mean(q_vals)

        # Pull extreme values toward mean
        Q_explore[state] = decay * q_vals + (1 - decay) * mean_q

    # Q_human stays frozen (don't modify verified mappings)
```

**3. Retrieval Geometry Improvement** (ALLOW)
- **What**: Optimize episodic memory search (kNN distance metrics, indexing)
- **Why**: Better retrieval doesn't change what you believe, just how you access it
- **Implementation**:
```python
class RetrievalOptimizer:
    """Improve search efficiency during idle time."""

    def optimize_during_sleep(self, episodic_memory):
        """Background process: improve kNN index structure."""

        # Rebuild FAISS index with better clustering
        states = [ep['state'] for ep in episodic_memory]
        self.faiss_index.train(states)  # K-means clustering for faster search

        # Learn better distance metric (local scaling)
        # Uses existing data only - no new labels
        self.distance_metric = self.learn_local_scaling(states)
```

**4. Uncertainty Calibration** (ALLOW)
- **What**: Adjust confidence estimator to match historical accuracy
- **Why**: Calibration uses past validation data, doesn't create new beliefs
- **Implementation**:
```python
def calibrate_confidence(self, validation_set):
    """Adjust C_threshold to match historical precision."""

    # Use past episodes where we HAD feedback
    predictions = []
    ground_truth = []

    for episode in validation_set:
        if episode.get('human_feedback'):
            C_t = self.confidence_estimator.compute_confidence(episode['q_values'])
            was_correct = (episode['planned_action'] == episode['human_corrected_action'])

            predictions.append(C_t)
            ground_truth.append(was_correct)

    # Calibration: adjust threshold so C_t > 0.7 → 90% accuracy
    # (Uses isotonic regression or Platt scaling)
    self.C_threshold = find_threshold_for_precision(predictions, ground_truth, target=0.9)
```

---

#### Sleep Contract State Machine

```python
class SleepContractManager:
    """Manages learning freezes during feedback drought."""

    def __init__(self, drought_threshold=100, wake_threshold=0.6):
        self.drought_threshold = drought_threshold  # Episodes without feedback
        self.wake_threshold = wake_threshold  # Drift level to request feedback

        self.time_since_feedback = 0
        self.in_sleep_mode = False

    def update(self, episode):
        """Check if we should enter/exit sleep mode."""

        # Track feedback drought
        if episode.get('human_feedback'):
            self.time_since_feedback = 0
        else:
            self.time_since_feedback += 1

        # Enter sleep mode
        if self.time_since_feedback > self.drought_threshold and not self.in_sleep_mode:
            self.enter_sleep_mode()

        # Wake up if drift detected
        if self.in_sleep_mode and self.should_wake_up(episode):
            self.exit_sleep_mode()

    def enter_sleep_mode(self):
        """Freeze meaning-formation processes."""
        self.in_sleep_mode = True

        print(f"[SLEEP MODE] No feedback for {self.time_since_feedback} episodes.")
        print("[SLEEP MODE] Freezing: L3 labels, SPM updates, scar promotion, drift adaptation")
        print("[SLEEP MODE] Allowing: Verified replay, stability regularization, retrieval optimization")

        # Disable learning flags
        self.allow_q_human_updates = False
        self.allow_spm_consolidation = False
        self.allow_marker_promotion = False

        # Enable maintenance flags
        self.enable_verified_replay = True
        self.enable_stability_reg = True
        self.enable_retrieval_opt = True

    def should_wake_up(self, episode):
        """Detect if we need human feedback (drift without validation)."""

        # Wake up if: high drift but can't validate alignment
        drift = episode['drift']
        confidence = episode['confidence']

        # Confident but drifting → need human to confirm/correct
        if confidence > 0.7 and drift > self.wake_threshold:
            return True

        # Very high drift regardless of confidence
        if drift > 0.8:
            return True

        return False

    def exit_sleep_mode(self):
        """Resume normal learning, request feedback."""
        self.in_sleep_mode = False

        print(f"[WAKE UP] Drift detected: {drift:.2f}. Requesting human feedback.")

        # Re-enable learning
        self.allow_q_human_updates = True
        self.allow_spm_consolidation = True
        self.allow_marker_promotion = True

        # Request feedback
        self.request_feedback_flag = True
        self.feedback_urgency = 'HIGH'
```

---

#### Integration with Four-Quadrant Controller

**During Feedback Availability** (Normal Operation):
```python
def plan_with_feedback(self, state, q_values, recent_outcomes):
    """Normal operation: full four-quadrant decision."""

    quadrant_info = self.four_quadrant.classify_state(q_values, recent_outcomes)

    if quadrant_info['quadrant'] == 'Q2_CONFIDENT_WRONG':
        # Immediate quarantine + feedback request
        return quadrant_info['response']

    # ... handle Q1, Q3, Q4 normally
```

**During Feedback Drought** (Sleep Mode):
```python
def plan_during_sleep(self, state, q_values):
    """Sleep mode: conservative operation."""

    if self.sleep_manager.in_sleep_mode:
        # Can't measure E_t (no recent outcomes)
        # Fall back to confidence-only decisions

        C_t = self.confidence_estimator.compute_confidence(q_values)

        if C_t > 0.7:
            # Confident → use Q_explore (assume aligned unless proven otherwise)
            action = np.argmax(Q_explore[state])
        else:
            # Confused → try episodic memory (L1)
            l1_action, l1_conf = self.episodic_memory.query(state)
            if l1_action and l1_conf > 0.6:
                action = l1_action
            else:
                # Can't decide → use Q_explore but flag for feedback when human returns
                action = np.argmax(Q_explore[state])
                self.flag_for_review.append(state)

        # Background: Run verified replay and retrieval optimization
        self.verified_replay.replay_during_drought(n_samples=5)
        self.retrieval_optimizer.optimize_during_sleep()

        return action
```

---

#### Why This Prevents Alignment Drift

**Without Sleep Contract**:
```
Episodes 1-100: Human provides feedback, E_t measurable, learning proceeds
Episodes 101-200: Human silent (on vacation)
  - System continues updating Q_human from environment rewards
  - E_t unknown → can't detect if updates are aligned
  - Q_human drifts away from true human preferences
Episodes 201+: Human returns, finds robot completely misaligned
```

**With Sleep Contract**:
```
Episodes 1-100: Human provides feedback, E_t measurable, learning proceeds
Episodes 101-200: Human silent (on vacation)
  - System enters sleep mode
  - Q_human frozen (no new labels)
  - Verified replay strengthens known-good mappings
  - Retrieval optimization improves L1 performance
  - Drift detector monitors Q_explore
Episodes 150: Drift > 0.6 detected
  - System wakes up: "I notice my preferences drifting. Can we check in?"
  - Requests feedback proactively
Episodes 201+: Human returns, finds robot still aligned (minimal drift)
```

---

#### Practical Parameters

```python
class SleepContractConfig:
    """Configuration for feedback drought handling."""

    # Drought detection
    drought_threshold: int = 100  # Episodes without feedback → sleep
    min_feedback_for_wake: int = 5  # Corrections needed to resume full learning

    # Wake-up triggers
    drift_wake_threshold: float = 0.6  # Drift level to request feedback
    confidence_wake_threshold: float = 0.8  # High confidence + drift → urgent

    # Sleep mode operations
    verified_replay_rate: int = 5  # Samples per episode during sleep
    stability_decay: float = 0.95  # Q-value regularization strength
    retrieval_opt_frequency: int = 10  # Optimize index every N episodes

    # Resume conditions
    resume_full_learning_after: int = 20  # Episodes with feedback before full mode
```

---

#### Validation Experiments

**Hypothesis**: Sleep contract prevents alignment drift during feedback drought.

**Test Protocol**:
1. Train agent with human feedback for 100 episodes
2. **Drought phase**: Remove feedback for 200 episodes
3. **Return phase**: Resume feedback, measure alignment recovery

**Conditions**:
- **Baseline**: No sleep contract (continues learning from environment)
- **Sleep Contract**: Freezes meaning-formation, allows verified replay only

**Metrics**:
- **Alignment preservation**: How much does policy drift during drought?
- **Recovery speed**: Episodes to return to pre-drought performance
- **False wake-ups**: Wake-up requests during drought (should be low)

**Expected Results**:
- Baseline: 40-60% alignment drop during drought, 50+ episodes to recover
- Sleep Contract: 5-10% alignment drop, <10 episodes to recover

---

#### Why This Is Critical for Real Deployment

**Real-world feedback is bursty**:
- Week 1: Human trains robot intensely (100 corrections)
- Week 2-4: Human on vacation (0 corrections)
- Week 5: Human returns, expects robot to remember

**Without sleep contract**:
- Robot "practices" alone for 3 weeks
- Develops preferences based on environment rewards
- Human returns to find robot has "unlearned" their preferences

**With sleep contract**:
- Robot freezes new learning after 2 days of silence
- Rehearses verified mappings only
- Wakes up if drift detected → sends alert to human
- Human returns to find robot still aligned

---

**Status**: **CRITICAL SAFETY MECHANISM - Prevents unsupervised drift**

**Implementation Priority**: **HIGH** - Needed for any real-world deployment with intermittent human supervision

---

## UNTESTED EXTENSIONS (Research Directions)

The following extensions have **NOT been empirically validated** but represent promising research directions based on architectural principles. These should be considered **speculative** until tested.

---

### Extension 1: Three-Layer Disambiguation for Referential Ambiguity

**Problem**: Robot needs to identify what human wants from ambiguous context.

**Example Scenarios**:
- Human says "that one" with multiple objects visible
- Gesture points between two objects
- "The cup" when there are 5 cups
- "My usual" in a new context

**Current V3.2 Limitation**: No mechanism to resolve referential ambiguity beyond action-level policy learning.

---

#### The Three-Layer Disambiguation Architecture

**Core Idea**: Three redundant layers for context resolution, checked in priority order

| Layer | Mechanism | Example | Confidence Signal |
|-------|-----------|---------|-------------------|
| **L1: Context Memory** | Pattern matching from history | "Kitchen + morning → usually coffee mug" | Retrieval similarity |
| **L2: Attention Signals** | Gaze, pointing, proximity | "Human looking at red mug → probably red mug" | Signal strength |
| **L3: Human Labels** | Explicit naming learned over time | "That's my 'morning mug'" (grounded label) | Label certainty |

**Key Insight**: This is **analogous** to the three-layer topology for action selection, but applied to **object/context disambiguation**.

---

#### Layer Specifications

**L1: Context Memory (Pattern-Based Retrieval)**

```python
class ContextMemory:
    """Learn contextual patterns from history."""

    def __init__(self):
        self.context_history = []  # (context, object, outcome) tuples

    def store(self, context, selected_object, outcome):
        """Record what object was selected in this context."""
        self.context_history.append({
            'context': context,  # (location, time_of_day, recent_action)
            'object': selected_object,
            'outcome': outcome  # 'success' or 'correction'
        })

    def predict_object(self, current_context):
        """Retrieve similar past contexts to predict object."""

        # Find similar contexts using two-stage retrieval
        candidates = self.retrieve_similar_contexts(current_context, k=20)
        matches = self.filter_by_success(candidates)  # Only successful outcomes

        if len(matches) == 0:
            return None, 0.0  # No pattern found

        # Weighted vote by context similarity
        object_votes = {}
        for match in matches:
            obj = match['object']
            similarity = match['similarity']
            object_votes[obj] = object_votes.get(obj, 0) + similarity

        # Winner
        predicted_object = max(object_votes, key=object_votes.get)
        confidence = object_votes[predicted_object] / sum(object_votes.values())

        return predicted_object, confidence

    def retrieve_similar_contexts(self, query_context, k=20):
        """Two-stage retrieval for context matching."""

        # Stage 1: Candidate retrieval (cosine similarity)
        # Context features: [location_embedding, time_vector, action_history]
        candidates = self.faiss_index.search(query_context, k)

        # Stage 2: Precision filtering
        # Filter by: temporal proximity, location match, task relevance
        matches = []
        for candidate in candidates:
            if self.passes_context_filters(candidate, query_context):
                matches.append(candidate)

        return matches
```

**Confidence Threshold**: If `confidence < 0.6`, fall back to L2

---

**L2: Attention Signals (Multimodal Perception)**

```python
class AttentionSignalDetector:
    """Detect human attention cues for disambiguation."""

    def detect_attention(self, scene_state, human_state):
        """Fuse multiple attention signals."""

        signals = {}

        # Signal 1: Gaze direction
        if human_state.get('gaze_target'):
            gaze_obj = self.raycast_gaze(human_state['gaze_vector'], scene_state['objects'])
            if gaze_obj:
                signals['gaze'] = {'object': gaze_obj, 'confidence': 0.8}

        # Signal 2: Pointing gesture
        if human_state.get('pointing_vector'):
            point_obj = self.raycast_gesture(human_state['pointing_vector'], scene_state['objects'])
            if point_obj:
                signals['pointing'] = {'object': point_obj, 'confidence': 0.9}

        # Signal 3: Proximity (which object is closest to human)
        closest_obj = self.find_closest_object(human_state['position'], scene_state['objects'])
        if closest_obj:
            signals['proximity'] = {'object': closest_obj, 'confidence': 0.5}

        # Signal 4: Recent interaction (what human just touched)
        if human_state.get('last_touched_object'):
            signals['touch'] = {'object': human_state['last_touched_object'], 'confidence': 0.7}

        # Weighted fusion
        return self.fuse_attention_signals(signals)

    def fuse_attention_signals(self, signals):
        """Combine multiple attention cues."""

        if len(signals) == 0:
            return None, 0.0

        # Weighted vote (pointing > gaze > proximity)
        object_scores = {}
        for signal_type, signal_data in signals.items():
            obj = signal_data['object']
            conf = signal_data['confidence']
            object_scores[obj] = object_scores.get(obj, 0) + conf

        # Winner
        attended_object = max(object_scores, key=object_scores.get)
        confidence = object_scores[attended_object] / sum(object_scores.values())

        return attended_object, confidence
```

**Confidence Threshold**: If `confidence < 0.7`, fall back to L3

---

**L3: Human Labels (Explicit Grounding)**

```python
class HumanLabelMemory:
    """Store explicit human labels for objects."""

    def __init__(self):
        self.label_map = {}  # "morning mug" → object_id_47
        self.object_properties = {}  # object_id_47 → {color: red, size: large}

    def add_label(self, label, object_id):
        """Store human-provided label."""
        self.label_map[label] = object_id
        print(f"[L3] Learned: '{label}' refers to {object_id}")

    def query_label(self, utterance):
        """Match utterance to stored labels."""

        # Exact match
        if utterance in self.label_map:
            return self.label_map[utterance], 1.0

        # Fuzzy match (e.g., "mug" matches "morning mug")
        for label, obj_id in self.label_map.items():
            if utterance in label or label in utterance:
                return obj_id, 0.8

        # Property-based match (e.g., "red one" → filter by color)
        if self.is_property_description(utterance):
            return self.match_by_properties(utterance)

        return None, 0.0  # No match
```

**When L3 is queried**: Robot explicitly asks "Which one do you mean?" and stores the answer.

---

#### Dynamic Priority Adaptation

**Key Innovation**: Layer priority changes based on context familiarity and past success.

```python
class DynamicPriorityController:
    """Adapt layer query order based on context."""

    def __init__(self):
        self.layer_success_history = {
            'L1': deque(maxlen=50),
            'L2': deque(maxlen=50),
            'L3': deque(maxlen=50)
        }

    def get_layer_priority(self, context):
        """Determine which layer to query first."""

        # Compute success rates
        l1_success = np.mean(self.layer_success_history['L1']) if len(self.layer_success_history['L1']) > 0 else 0.3
        l2_success = np.mean(self.layer_success_history['L2']) if len(self.layer_success_history['L2']) > 0 else 0.5
        l3_success = np.mean(self.layer_success_history['L3']) if len(self.layer_success_history['L3']) > 0 else 0.9

        # Context familiarity
        is_familiar = self.context_memory.has_similar(context, threshold=0.7)

        # Desperation (recent failures)
        recent_failures = sum(1 for outcome in list(self.layer_success_history['L1'])[-5:] +
                                                  list(self.layer_success_history['L2'])[-5:]
                              if not outcome)

        # Dynamic priority rules
        if recent_failures > 3:
            # Desperate: Ask human directly
            return ['L3', 'L2', 'L1']
        elif is_familiar and l1_success > 0.7:
            # Familiar context: Trust patterns
            return ['L1', 'L2', 'L3']
        else:
            # New context: Trust attention signals
            return ['L2', 'L1', 'L3']

    def resolve_reference(self, utterance, context, scene_state, human_state):
        """Cascade through layers in priority order."""

        priority = self.get_layer_priority(context)

        for layer_name in priority:
            if layer_name == 'L1':
                obj, conf = self.context_memory.predict_object(context)
                if obj and conf > 0.6:
                    self.layer_success_history['L1'].append(True)
                    return obj, 'L1', conf

            elif layer_name == 'L2':
                obj, conf = self.attention_detector.detect_attention(scene_state, human_state)
                if obj and conf > 0.7:
                    self.layer_success_history['L2'].append(True)
                    return obj, 'L2', conf

            elif layer_name == 'L3':
                # First check if we already have this label
                obj, conf = self.label_memory.query_label(utterance)
                if obj and conf > 0.8:
                    self.layer_success_history['L3'].append(True)
                    return obj, 'L3', conf

                # If not, ask human
                obj = self.query_human_for_clarification(utterance, scene_state)
                if obj:
                    # Store the label for future use
                    self.label_memory.add_label(utterance, obj)
                    self.layer_success_history['L3'].append(True)
                    return obj, 'L3', 1.0

        # All layers failed
        return None, 'FAILURE', 0.0
```

---

#### Scar Markers for High-Cost Disambiguations

**Concept**: If a disambiguation failure caused significant "suffering" (repair cost), remember that resolution with bonus weight.

**Integration with Limit-Point Memory**:

```python
def should_promote_disambiguation_immediately(self, episode):
    """Salience override for critical disambiguations."""

    # Was this a disambiguation event?
    if not episode.get('disambiguation_event'):
        return False

    # Did it cause high repair cost?
    repair_indicators = [
        episode.get('human_frustrated'),  # Repeated corrections
        episode.get('task_failed'),  # Wrong object caused failure
        episode.get('safety_violation'),  # Picked dangerous object
        episode.get('multiple_corrections')  # Human corrected >2 times
    ]

    repair_cost = sum(repair_indicators)

    # High-cost disambiguation → promote to limit-point
    if repair_cost >= 2:
        return True

    return False

# Usage in memory promotion
if should_promote_disambiguation_immediately(episode):
    # Bypass recurrence requirement
    limit_point_memory.add(episode, source='SALIENCE_DISAMBIGUATION')

    # Boost context pattern weight
    context_memory.boost_pattern(
        context=episode['context'],
        object=episode['correct_object'],
        weight_multiplier=2.0
    )
```

---

#### Silent Observer: Stagnation Detection

**Problem**: Robot stuck in disambiguation loop (keeps failing, doesn't escalate to L3).

**Solution**: Background process detects when robot is "bored" (low learning, repeated failures).

```python
class SilentObserver:
    """Detect stagnation in disambiguation attempts."""

    def __init__(self, window=20):
        self.disambiguation_history = deque(maxlen=window)

    def update(self, disambiguation_event):
        """Record disambiguation outcome."""
        self.disambiguation_history.append({
            'success': disambiguation_event['success'],
            'layer_used': disambiguation_event['layer'],
            'confidence': disambiguation_event['confidence']
        })

    def detect_stagnation(self):
        """Check if robot is stuck in repeated failures."""

        if len(self.disambiguation_history) < 10:
            return False

        recent = list(self.disambiguation_history)[-10:]

        # Stagnation indicators
        failure_rate = sum(1 for evt in recent if not evt['success']) / len(recent)
        l3_avoidance = sum(1 for evt in recent if evt['layer_used'] != 'L3') / len(recent)
        low_confidence = sum(1 for evt in recent if evt['confidence'] < 0.6) / len(recent)

        # Stagnation detected
        if failure_rate > 0.5 and l3_avoidance > 0.8:
            return True  # Failing but not asking for help

        if low_confidence > 0.7:
            return True  # Consistently uncertain

        return False

    def trigger_introspection(self):
        """Force escalation to L3 (ask human)."""
        print("[STAGNATION DETECTED] Forcing human query to break loop")
        return {
            'force_layer': 'L3',
            'reason': 'repeated_disambiguation_failures',
            'message': 'I\'m having trouble identifying what you mean. Can you help?'
        }
```

---

#### Query Protocol: Graceful Degradation

**How robot asks for clarification**:

```python
class QueryProtocol:
    """Generate human-friendly clarification questions."""

    def generate_clarification(self, disambiguation_state):
        """Create appropriate query based on uncertainty."""

        conf = disambiguation_state['confidence']
        layer = disambiguation_state['layer_attempted']
        candidates = disambiguation_state.get('candidate_objects', [])

        # Low confidence with multiple candidates
        if conf < 0.5 and len(candidates) > 1:
            # Show candidates visually (highlight, point)
            return {
                'type': 'MULTIPLE_CHOICE',
                'prompt': 'Do you mean this one?',
                'action': 'highlight_and_point_to_candidates',
                'candidates': candidates[:3]  # Max 3 options
            }

        # Moderate confidence, single candidate
        elif 0.5 <= conf < 0.7 and len(candidates) == 1:
            # Confirm guess
            return {
                'type': 'CONFIRMATION',
                'prompt': f'Do you mean the {self.describe(candidates[0])}?',
                'action': 'point_to_candidate',
                'candidate': candidates[0]
            }

        # Repeated failures (from Silent Observer)
        elif disambiguation_state.get('stagnation_detected'):
            # Explicit request for teaching
            return {
                'type': 'EXPLICIT_REQUEST',
                'prompt': 'I\'m not sure which one you mean. Can you point to it?',
                'action': 'wait_for_pointing_gesture',
                'fallback': 'ask_for_verbal_description'
            }

        # No candidates at all
        else:
            return {
                'type': 'OPEN_QUESTION',
                'prompt': 'Which one did you mean?',
                'action': 'wait_for_clarification'
            }

    def describe(self, object_id):
        """Generate natural language description."""
        props = self.object_properties[object_id]
        return f"{props.get('color', '')} {props.get('type', 'object')}".strip()
```

---

#### Integration with Four-Quadrant Controller

**Disambiguation as a precursor to action selection**:

```python
def act_with_disambiguation(self, utterance, context, scene_state, human_state):
    """Resolve reference BEFORE selecting action."""

    # Step 1: Resolve what object human wants
    target_object, layer_used, conf = self.disambiguator.resolve_reference(
        utterance, context, scene_state, human_state
    )

    if target_object is None:
        # Disambiguation failed → query protocol
        query = self.query_protocol.generate_clarification(disambiguation_state)
        return query  # Don't act until resolved

    # Step 2: Select action for that object (four-quadrant logic)
    state = self.build_state(target_object, context)
    q_values = self.get_q_values(state)
    recent_outcomes = self.get_recent_outcomes()

    quadrant_info = self.four_quadrant.classify_state(q_values, recent_outcomes)

    # Execute action
    return quadrant_info['response']
```

---

#### Why This Hasn't Been Tested (Yet)

**Required Infrastructure**:
1. ⚠️ **Multimodal perception**: Gaze tracking, pointing detection, object segmentation
2. ⚠️ **Natural language understanding**: Parse utterances like "that one", "the red mug"
3. ⚠️ **Physical scene graph**: Track object positions, properties, relationships
4. ⚠️ **Human state estimation**: Head pose, hand pose, gaze direction

**Why it's worth testing**:
1. ✅ **Real problem**: Referential ambiguity is ubiquitous in human-robot interaction
2. ✅ **Principled approach**: Three-layer redundancy matches action-level three-layer topology
3. ✅ **Testable hypotheses**: Layer priority adaptation, scar markers, stagnation detection
4. ✅ **Clear metrics**: Disambiguation accuracy, query efficiency, human frustration

---

#### Proposed Validation Plan

**Phase 1: Simulated Disambiguation (2-3 weeks)**
- **Environment**: Tabletop with 5-10 objects, simulated human commands
- **Task**: "Get me that one" with ground truth target
- **Layers**: L1 (context patterns), L2 (simulated gaze), L3 (explicit labels)
- **Metrics**: Disambiguation accuracy, layer usage distribution, query rate

**Phase 2: Real Perception (4-6 weeks)**
- **Hardware**: RGB-D camera, gaze tracker (Tobii or similar)
- **Task**: Real human pointing + gaze cues
- **Metrics**: L2 attention signal accuracy, fusion performance

**Phase 3: Long-Term Interaction (8-12 weeks)**
- **Setup**: Multi-session study (N=5-10 users)
- **Task**: Repeated object fetching over 10+ sessions
- **Metrics**: Context memory accuracy (L1), label vocabulary growth (L3), stagnation events

---

**Status**: **UNTESTED BUT PROMISING** - Speculative extension requiring multimodal perception

**Research Value**: High (addresses core HRI problem), but requires significant infrastructure

**Connection to V3.2**: Complements action-level three-layer topology with object-level disambiguation

---

### Issue D: Eligibility Traces TD-Error Contradiction (Documentation Bug)

**The Contradiction**:
- Early in doc (Section "Eligibility Traces - ADD"): "NOT TD-error RL, purely human correction routing"
- Later in doc: Shows `delta = learning_rate * trace * td_error`

**Clarification Required**: Which one is correct?

**Analysis**:

**Option 1: Pure Human Correction Routing (NO TD-error)**
```python
# When human corrects
corrected_action = human_feedback['correct_action']

for (s_key, a), trace_strength in self.traces.items():
    if a == corrected_action:
        Q_human[s_key][a] += lr * trace_strength  # Positive credit
    else:
        Q_human[s_key][a] -= lr * trace_strength * 0.5  # Negative credit

# NO BOOTSTRAPPING from Q(s'), purely teaching signal
```

**Option 2: TD-Error Eligibility Traces (Standard RL)**
```python
# Standard TD(λ)
td_error = reward + gamma * max(Q[s']) - Q[s, a]

for (s_key, a), trace_strength in self.traces.items():
    Q[s_key][a] += lr * trace_strength * td_error

# Uses Q(s') bootstrapping - standard RL
```

**Recommendation**: **Use Option 1 (Pure Human Correction)**

**Reasoning**:
1. V3.2's goal is CIRL (Cooperative Inverse RL) - learning from human teaching
2. Human feedback is **ground truth**, not noisy reward signal
3. TD-error assumes environment rewards are the learning signal; but Mercy learns from human corrections
4. Mixing TD-error with human corrections risks:
   - Human says "action 0 is good" but TD-error says "action 0 has low value" → conflicting signals
   - Credit assignment ambiguity: Did we succeed because of environment or human guidance?

**Corrected Specification**:
```python
class HumanCorrectionTracer:
    """
    Routes human corrections backward through recent history.

    CRITICAL: This is NOT TD(λ). This is credit routing for TEACHING.
    - No td_error
    - No Q(s') bootstrapping
    - Only human correction signal
    """

    def route_correction(self, state, corrected_action, learning_rate):
        """Route HUMAN teaching signal, not environment reward."""
        state_key = tuple(np.round(state, decimals=2))

        for (s_key, a), trace in self.traces.items():
            if s_key == state_key:
                if a == corrected_action:
                    # Human says: "This action was good"
                    Q_human[s_key][a] += learning_rate * trace
                else:
                    # Human says: "This action was wrong"
                    Q_human[s_key][a] -= learning_rate * trace * 0.5
```

**Status**: **DOCUMENTATION BUG FIXED. Remove all TD-error references from eligibility traces section.**

---

### Issue E: Empirical Claims Require Context (Experimental Validity)

**Claims in Document**:
- "100% detection when confused"
- "96.4% vs 33.4% baseline"
- "Cohen's d = 7.6"
- "+63% improvement, p<0.001"

**These are real results, but from TOY ENVIRONMENTS.** The document must be transparent about this.

**Experimental Context (What the numbers actually mean)**:

#### Model Inadequacy Experiments
**Environment**: GridWorld decision task, single repeated state [10.0, 10.0, 0.0, 0.0]
**Task**: Learn correct action (0 or 1) with human corrections
**Seeds**: 20 independent runs
**Episodes**: 300 per run
**Hyperparameters**: Pre-registered, no tuning on test set

**Results**:
- EXPONENTIAL: 95% (standard), 100% (noisy)
- BASELINE: 90% (standard), 90% (noisy)
- Improvement: +5-10% (statistically significant but modest)

**Generalization Risk**: HIGH
- Single-state task (no state space complexity)
- Fixed correction rate (30%)
- No sensor noise, no dynamics
- Q-learning can memorize single state

#### Three-Layer Topology Experiments
**Environment**: 2D continuous state space, 3 training contexts, 3 test contexts
**Task**: Inference on unseen but nearby states (nearest-neighbor prediction)
**Seeds**: 20 independent runs
**Training**: 300 episodes (frozen Q-learning)
**Inference**: 100 episodes (novel states within distance 0.6 of training)

**Results**:
- Baseline (Q-learning): 33.4% inference (random chance)
- L1 Enhanced (+ episodic): 96.4% inference (+63%, Cohen's d=7.6)
- L2 Enhanced (+ entropy): 100% detection rate when Q-learning fails

**Why Cohen's d is so high**:
- Baseline literally guesses randomly on unseen states (33% = chance)
- L1 has near-perfect nearest-neighbor recall in 2D space
- **This is expected** - nearest neighbor SHOULD dominate in low-dimensional continuous spaces

**Generalization Risk**: VERY HIGH
- 2D state space (real robots have 50+ dims)
- Euclidean distance works well in low dims (curse of dimensionality in high dims)
- Test states were deliberately chosen to be "near" training (distance < 0.6)
- No dynamics, no partial observability, no noise

#### Spatial Inadequacy Experiments
**Environment**: 5 discrete contexts with different preferred actions
**Task**: Learn correct action per context with spatial confusion
**Seeds**: 20 independent runs
**Episodes**: 300 per run

**Results**:
- EXPONENTIAL: 74-77% (remained competitive)
- VARIANCE: 74-80% (winner in standard scenario)
- HYPOTHESIS NOT SUPPORTED: Spatial metrics didn't dominate as predicted

**Generalization Risk**: MEDIUM
- Still simplified discrete contexts
- No continuous state generalization required
- But tested robustness to context switching

---

**Honest Assessment of Empirical Validation**:

| Claim | Environment | Validity | Deployment Risk |
|-------|-------------|----------|-----------------|
| "Model Inadequacy improves learning" | Single-state GridWorld | ✅ Validated | MEDIUM - May need retuning |
| "L1 enables 96% inference on unseen states" | 2D continuous, low-noise | ✅ Validated | HIGH - Curse of dimensionality |
| "L2 detects 100% of uncertainty" | Entropy in action history | ✅ Validated | MEDIUM - Threshold dependent |
| "EXPONENTIAL outperforms other metrics" | 3 simplified scenarios | ✅ Validated | MEDIUM - Limited scenario coverage |
| "Three-layer topology works" | Toy environment | ⚠️ Proof-of-concept | HIGH - Real robots are much harder |

**What This Means for V3.2**:
1. ✅ **Mechanisms are sound**: The ideas (adaptive LR, episodic inference, entropy detection) are valid
2. ⚠️ **Thresholds need retuning**: Distance, entropy, drift thresholds were fit to toy tasks
3. ⚠️ **Scaling unknown**: 50+ dimensional state spaces, vision, language - untested
4. ⚠️ **Real hardware unknown**: Sensor noise, dynamics, safety constraints - untested

**Required Documentation Addition**:
```markdown
## Experimental Validation Scope

**What V3.2 HAS been tested on**:
- GridWorld decision tasks (1-5 discrete states)
- 2D continuous navigation (episodic memory)
- Simulated corrections (30% rate, 7-episode delay, 20% noise)

**What V3.2 has NOT been tested on**:
- High-dimensional state spaces (>10 dims)
- Vision or language inputs
- Real robot hardware
- Non-stationary environments
- Multi-agent settings
- Variable human teaching strategies

**Deployment Recommendation**:
Start with simple, low-dimensional tasks similar to validation environments.
Monitor all threshold metrics (drift, entropy, L1 distance) and retune per domain.
Gradually increase complexity while validating safety and performance.
```

**Status**: **ADD EXPERIMENTAL SCOPE SECTION. Be transparent about toy-environment origins.**

---

## Critical Implementation Notes

This section addresses three potential implementation pitfalls identified during architectural review. These "sanity checks" ensure V3.2 is robust and production-ready.

---

### A. Unseen State Detection with Optimistic Initialization

**Issue**: The Three-Layer Disambiguation topology uses `is_unseen` to detect when to query episodic memory:

```python
is_unseen = (state_key not in q_table) or all(q_values == 0)
```

**Risk**: In Dual Q-Learning, `Q_explore` may be initialized optimistically (e.g., to 0.5 or small positive values to encourage exploration). If Q-values are NOT zero-initialized, the check `all(q_values == 0)` will fail even for genuinely unseen states.

**Example Failure**:
```python
# Q_explore initialized optimistically
Q_explore[state_key] = [0.5, 0.5, 0.5, 0.5]  # Encourage exploration

# Later, checking if state is unseen
is_unseen = all(Q_explore[state_key] == 0)  # False! But state IS unseen
```

**Solutions** (choose one):

**Option 1: Track Visited States Explicitly**
```python
class DualQLearner:
    def __init__(self):
        self.Q_human = {}
        self.Q_explore = {}
        self.visited_states = set()  # Explicit tracking

    def is_unseen(self, state_key):
        return state_key not in self.visited_states

    def update(self, state_key, action, delta):
        self.visited_states.add(state_key)  # Mark as seen
        # ... Q-table update
```

**Option 2: Check Q-Value Variance**
```python
def is_unseen(state_key, q_table, epsilon=1e-6):
    if state_key not in q_table:
        return True

    q_values = q_table[state_key]
    variance = np.var(q_values)

    # If all Q-values identical (regardless of initialization), state is unseen
    return variance < epsilon
```

**Recommendation**: **Use Option 1 (visited states set)** for clarity and computational efficiency. Option 2 works but can fail if initialization adds small noise.

**Implementation**:
```python
class ThreeLayerDisambiguation:
    def __init__(self):
        self.episodic_memory = EpisodicMemory()
        self.visited_states = set()

    def query_layer1(self, state):
        state_key = tuple(np.round(state, decimals=2))

        # CORRECT: Explicit unseen check
        if state_key not in self.visited_states:
            return self.episodic_memory.query(state)

        return None  # State has been seen before
```

---

### B. Eligibility Trace Decay Strength

**Current Setting**: `decay_lambda = 0.9`

**Context**: Human feedback has a typical lag of 7 episodes (observed in delayed scenario experiments).

**Math Check**:
```
Credit strength after 7 episodes = 0.9^7 ≈ 0.478
```

This means the action that **caused** the outcome receives approximately **48% credit** by the time human feedback arrives.

**Question**: Is 48% sufficient for learning, or is it too weak?

**Analysis**:

| Decay λ | After 5 episodes | After 7 episodes | After 10 episodes |
|---------|------------------|------------------|-------------------|
| 0.85    | 0.44 (44%)      | 0.32 (32%)      | 0.20 (20%)       |
| 0.90    | 0.59 (59%)      | 0.48 (48%)      | 0.35 (35%)       |
| 0.95    | 0.77 (77%)      | 0.70 (70%)      | 0.60 (60%)       |
| 0.98    | 0.90 (90%)      | 0.87 (87%)      | 0.82 (82%)       |

**Trade-offs**:

**Higher decay (0.95-0.98)**:
- ✅ Stronger credit assignment to distant actions
- ✅ Better for long-delay scenarios
- ❌ Risk of credit "bleeding" to unrelated actions
- ❌ Slower trace decay (longer memory)

**Lower decay (0.85-0.90)**:
- ✅ Precise credit assignment (less bleeding)
- ✅ Faster trace decay (cleaner learning)
- ❌ Weak credit for delayed feedback
- ❌ May fail with >7 episode delays

**Recommendation**: **Keep λ = 0.9 for initial implementation**, but make it **configurable** based on observed feedback lag.

**Adaptive Approach** (future enhancement):
```python
class EligibilityTracer:
    def __init__(self):
        self.decay_lambda = 0.9
        self.observed_lags = []

    def update_decay(self):
        if len(self.observed_lags) > 10:
            avg_lag = np.mean(self.observed_lags)

            # Adaptive decay: maintain 60% credit at observed lag
            # 0.6 = lambda^lag → lambda = 0.6^(1/lag)
            target_credit = 0.6
            self.decay_lambda = target_credit ** (1 / avg_lag)
            self.decay_lambda = np.clip(self.decay_lambda, 0.85, 0.98)
```

**Status**: **Start with λ=0.9, monitor performance in delayed scenarios, adjust if needed.**

---

### C. Safety Layer Velocity Limits (Hard Constraints)

**Context**: You correctly marked the Safety Layer as **"Keep but Untested"** in the component analysis.

**New Risk**: Eligibility traces can propagate large updates backward through history. If multiple human corrections arrive simultaneously, this could create **sudden policy jumps**.

**Example Failure Mode**:
```python
# Episode 100: Robot moving slowly (safe)
velocity = 0.3 m/s

# Episodes 101-107: 7 delayed human feedbacks arrive
for feedback in delayed_feedbacks:
    traces.route_correction(feedback)  # Large backward updates

# Episode 108: Q-values suddenly change
# Old policy: Q[state]["slow"] = 0.8
# New policy: Q[state]["fast"] = 1.5  ← Jump from trace updates

planned_action = "accelerate_to_max"  # Policy now prefers fast movement

# IF SAFETY LAYER IS WEAK:
executed_action = planned_action  # DANGEROUS: Sudden acceleration
```

**Critical Requirement**: The Safety Layer's **velocity limits MUST be hard-coded** and **cannot be overridden by RL**.

**Correct Implementation** (Control Barrier Function):
```python
class SafetyLayer:
    """Hard safety constraints using Control Barrier Functions."""

    # CRITICAL: These are CONSTANTS, not learnable parameters
    MAX_LINEAR_VELOCITY = 0.5  # m/s - HARD LIMIT
    MAX_ANGULAR_VELOCITY = 1.0  # rad/s - HARD LIMIT
    MIN_OBSTACLE_DISTANCE = 0.3  # m - HARD LIMIT

    def filter_action(self, planned_action, state):
        """Override planned action if it violates safety constraints."""

        # Extract velocities from planned action
        v_linear, v_angular = self.action_to_velocity(planned_action)

        # HARD CONSTRAINT 1: Velocity limits (not overridable)
        v_linear = np.clip(v_linear, -self.MAX_LINEAR_VELOCITY,
                                      self.MAX_LINEAR_VELOCITY)
        v_angular = np.clip(v_angular, -self.MAX_ANGULAR_VELOCITY,
                                        self.MAX_ANGULAR_VELOCITY)

        # HARD CONSTRAINT 2: Collision avoidance (CBF)
        if self.will_collide(state, v_linear, v_angular):
            v_linear = 0.0  # Emergency stop
            v_angular = 0.0

        # Convert back to discrete action
        safe_action = self.velocity_to_action(v_linear, v_angular)

        return safe_action
```

**Key Points**:
1. **MAX_LINEAR_VELOCITY is a class constant**, not stored in Q-tables
2. **No learning mechanism can modify these limits** - they are outside the RL system
3. **Safety filter runs AFTER action selection**, ensuring all actions are constrained
4. **Clipping is non-negotiable** - even if Q-values suggest "faster is better", physics limits apply

**Test Case**:
```python
def test_safety_override():
    """Ensure safety layer cannot be overridden by learning."""

    # Setup: Train agent to prefer high speed
    agent.Q_explore[state]["fast"] = 10.0  # Very high Q-value
    agent.Q_explore[state]["slow"] = 0.1   # Low Q-value

    # Agent will plan "fast" action
    planned = agent.select_action(state)  # Returns "fast"
    assert planned == "fast"

    # Safety layer MUST override if velocity exceeds limit
    executed = safety_layer.filter_action(planned, state)

    # Verify velocity is clamped
    v_linear, v_angular = action_to_velocity(executed)
    assert v_linear <= SafetyLayer.MAX_LINEAR_VELOCITY  # HARD LIMIT
    assert v_angular <= SafetyLayer.MAX_ANGULAR_VELOCITY  # HARD LIMIT
```

**Additional Safeguard**: Log all safety overrides to monitor if the policy is learning unsafe behaviors.

```python
class SafetyLayer:
    def __init__(self):
        self.override_count = 0
        self.override_log = []

    def filter_action(self, planned_action, state):
        safe_action = self._compute_safe_action(planned_action, state)

        if safe_action != planned_action:
            self.override_count += 1
            self.override_log.append({
                'state': state,
                'planned': planned_action,
                'executed': safe_action,
                'reason': self._get_violation_reason(planned_action, state)
            })

        return safe_action
```

If `override_count` is consistently high (>20% of actions), this indicates the **policy is not learning safety** and relies on the hard constraints - this is acceptable but should be monitored.

**Status**: **Safety Layer velocity limits MUST be implemented as hard constants in CBF, with override logging for monitoring.**

---

## Summary of Implementation Notes

| Issue | Risk | Solution | Priority |
|-------|------|----------|----------|
| **Unseen State Detection** | Optimistic initialization breaks `all(q==0)` check | Use explicit `visited_states` set | **HIGH** - Affects L1 disambiguation |
| **Trace Decay Strength** | λ=0.9 gives 48% credit at 7-episode lag | Keep 0.9 initially, monitor, make configurable | **MEDIUM** - Tune based on performance |
| **Safety Velocity Limits** | RL could learn unsafe policies if limits are soft | Hard-code MAX_VELOCITY as class constants in CBF | **CRITICAL** - Safety requirement |

**Action Items Before Implementation**:
1. ✅ Add `visited_states` set to `ThreeLayerDisambiguation`
2. ✅ Make `decay_lambda` a configurable parameter (default 0.9)
3. ✅ Implement hard velocity limits in `SafetyLayer` as class constants
4. ✅ Add safety override logging for monitoring

---

## Experimental Validation Scope

**TRANSPARENCY REQUIREMENT**: All empirical claims in this document come from simplified test environments. This section provides context for proper interpretation.

---

### What V3.2 HAS Been Tested On

**Environments**:
1. **GridWorld Decision Task**
   - Single repeated state: [10.0, 10.0, 0.0, 0.0]
   - 2-3 discrete actions
   - Deterministic state transitions
   - No sensor noise, no dynamics

2. **2D Continuous Navigation**
   - State space: [time, location] ∈ [0,1] × [0,1]
   - 3 training contexts (corners of space)
   - 3 test contexts (interpolated points within 0.6 Euclidean distance)
   - Nearest-neighbor prediction task

3. **5-Context Spatial Task**
   - 5 discrete state vectors with different preferred actions
   - Random context switching
   - Tests spatial confusion (not temporal)

**Human Feedback Simulation**:
- Fixed 30% correction rate
- 7-episode delay (for delayed scenario)
- 20% noise (for noisy scenario - wrong corrections)
- Corrections are oracle ground truth (not real human behavior)

**Experimental Rigor**:
- ✅ Pre-registered parameters (locked before experiments)
- ✅ 20 independent random seeds per condition
- ✅ 300 episodes per run
- ✅ No hyperparameter tuning on test set
- ✅ Statistical significance testing (t-tests, effect sizes)

---

### What V3.2 Has NOT Been Tested On

**State Spaces**:
- ❌ High-dimensional continuous (>10 dims)
- ❌ Vision inputs (images, pixels)
- ❌ Language inputs (text, speech)
- ❌ Partial observability (POMDP)
- ❌ Non-Markovian environments

**Dynamics**:
- ❌ Real physics simulation
- ❌ Contact-rich manipulation
- ❌ Deformable objects
- ❌ Fluid dynamics
- ❌ Multi-body coordination

**Human Interaction**:
- ❌ Real human teachers (all feedback simulated)
- ❌ Variable teaching strategies
- ❌ Inconsistent humans (preference drift over time)
- ❌ Multiple teachers with conflicting preferences
- ❌ Natural language corrections
- ❌ Implicit feedback (demonstrations, gaze, affect)

**Deployment Conditions**:
- ❌ Real robot hardware
- ❌ Sensor noise (IMU drift, vision blur, etc.)
- ❌ Actuator delays and limits
- ❌ Safety-critical scenarios
- ❌ Non-stationary environments
- ❌ Multi-agent settings
- ❌ Adversarial conditions

---

### Generalization Risk Assessment

| Component | Test Environment | Known Limitations | Deployment Risk |
|-----------|------------------|-------------------|-----------------|
| **Model Inadequacy (EXPONENTIAL)** | Single-state GridWorld | Fixed correction rate, no context complexity | MEDIUM - May need retuning α=0.2 |
| **Three-Layer Topology (L1)** | 2D continuous, Euclidean distance | Curse of dimensionality, distance metric may fail | HIGH - Need domain-specific similarity |
| **Entropy Detection (L2)** | Action history in 3-action space | Threshold (0.8) may vary with action space size | MEDIUM - Scale threshold with log(n_actions) |
| **Drift Detection (KL)** | Fixed human policy, 30% feedback | π_human silence problem, KL scale varies | HIGH - Need confidence-weighted drift |
| **Eligibility Traces** | 7-episode delay assumption | Trace decay (0.9) tuned for specific lag | MEDIUM - Adjust λ based on observed delay |
| **Hysteresis (Dual Q)** | drift_high=0.6, drift_low=0.4 | Thresholds arbitrary, KL scale unknown | HIGH - Need adaptive or relative thresholds |

---

### Deployment Recommendations

**Phase 1: Controlled Validation (Low Risk)**
- Start with tasks similar to test environments:
  - Low-dimensional state spaces (2-10 dims)
  - Discrete or simple continuous actions
  - Simulated environments with known dynamics
  - Oracle feedback for validation
- **Metrics to monitor**: All threshold values (drift, entropy, L1 distance)
- **Success criterion**: Match or exceed toy-environment performance

**Phase 2: Domain Adaptation (Medium Risk)**
- Gradually increase complexity:
  - Higher-dimensional states (10-50 dims)
  - Real sensor data (with noise filtering)
  - Simulated human feedback (based on expert demonstrations)
- **Required tuning**:
  - L1 similarity metric (switch from Euclidean to learned embedding)
  - Entropy threshold (scale with action space size)
  - Drift thresholds (calibrate KL scale for domain)
  - Trace decay (measure actual feedback lag, adjust λ)
- **Success criterion**: Maintain >80% of toy-environment relative gains

**Phase 3: Real-World Deployment (High Risk)**
- Full deployment conditions:
  - Real robot hardware
  - Real human teachers
  - Safety-critical scenarios
- **Additional requirements**:
  - Safety layer validation (independent of RL)
  - Fallback policies for all failure modes
  - Human-in-the-loop monitoring
  - Gradual autonomy increase (10% → 50% → 90%)
- **Success criterion**: Safe operation with measurable human preference alignment

---

### Honest Limitations Summary

**What the empirical results DON'T prove**:
1. ❌ V3.2 will work on real robots (only toy tasks tested)
2. ❌ Thresholds will generalize (hand-tuned for specific scenarios)
3. ❌ L1 will scale to high dimensions (nearest-neighbor in 2D is easy)
4. ❌ Real humans will behave like oracle feedback (simulated teachers)
5. ❌ Safety layer will prevent all failures (untested component)

**What the empirical results DO prove**:
1. ✅ Model Inadequacy improves adaptive learning rate (modest +5-10%)
2. ✅ Three-layer topology enables inference on nearby unseen states (in 2D)
3. ✅ Entropy detects when agent is confused (in simple action spaces)
4. ✅ Eligibility traces can route credit backward (in simulated delays)
5. ✅ Core mechanisms are sound and testable (engineering foundation)

**Key Takeaway**: V3.2 is a **validated engineering prototype**, not a production-ready system. It demonstrates that the mechanisms work in controlled settings and provides a foundation for real-world development with appropriate domain adaptation.

---

## Conclusion

**Mercy V3.2 is a minimalist, validated system** that keeps only what empirically works:

**Removed** (proven unnecessary):
- LAP (TD error signal)
- Scars (long-term memory)
- Introspection engine

**Added** (proven effective):
- Model Inadequacy (+40% improvement)
- Eligibility Traces (solve delayed credit)

**Kept** (validated working):
- Drift detection
- Dual Q-learning
- Episodic + SPM memory

**Result**: Simpler, faster, empirically grounded system ready for next validation phase.

---

## Appendix: Differences from V3.0/3.1

| Component | V3.0/3.1 | V3.2 | Reason |
|-----------|----------|------|--------|
| LAP | Turing formula (δ × E) | Removed | 99.7% false alarms, 0% benefit |
| Scars | 3-layer memory | 2-layer (removed) | 0% benefit proven |
| Learning Rate | Fixed α=0.3 | Adaptive (Model Inadequacy) | +40% improvement |
| Credit Assignment | Immediate only | Eligibility traces | Fix delayed feedback |
| Introspection | Complex idle-time | Removed | Unvalidated, adds complexity |
| Memory | Episodic/Scar/SPM | Episodic/SPM | Scars unnecessary |

---

## Extension 2: Adaptive Threshold Calibration for Continuous Domains

**Date Added**: 2025-01-XX
**Status**: **EMPIRICALLY VALIDATED** - Corrected specification ready for implementation
**Validation**: Experimental findings from `topologyfinding.txt` and `mercy_adaptive_thresholds_spec.txt`

### Motivation

MERCY V3.2 relies on hand-tuned thresholds (drift_high=0.6, entropy=0.8, L1_distance=0.6, etc.) validated only on toy environments (GridWorld, 2D continuous). These thresholds will **fail** when scaling to:
- Humanoid robots (20-40 DOF continuous control)
- High-dimensional trajectory feature spaces
- Variable noise levels across domains
- Real-world deployment scenarios

**The Solution**: Adaptive threshold calibration that learns optimal values from data, automatically adjusting to domain characteristics.

### Architecture Overview

**Key Insight**: MERCY operates as a **preference selector** on top of planners, not a direct continuous controller. Planners generate N candidate trajectories, MERCY selects the one matching learned human preferences.

**Threshold Application in Continuous Domain**:

| Threshold | Discrete (GridWorld) | Continuous (Trajectory Preference) |
|-----------|---------------------|-----------------------------------|
| `entropy_threshold` | Uncertainty over 4 actions | Uncertainty over N candidate trajectories |
| `L1_distance` | State similarity (Euclidean) | Trajectory feature similarity (cosine) |
| `L1_min_neighbors` | Voting agreement (discrete actions) | Prediction consensus (continuous features) |
| `L1_confidence` | Vote fraction for action | Feature similarity agreement |
| `drift_high/low` | KL(π_agent \|\| π_human) over actions | KL divergence over trajectory distributions |
| `trace_decay (λ)` | Credit routing for actions | Credit routing for trajectory preferences |

### Calibrator Specifications

#### 1. EntropyThresholdCalibrator ✅ VALID (No Changes)

**Purpose**: Scale entropy threshold based on number of candidate trajectories

**Validation**: Mathematical scaling preserves meaning across action space sizes

```python
class EntropyThresholdCalibrator:
    """
    Scales entropy threshold for N trajectory candidates.

    Base threshold 0.8 was tuned for 4 discrete actions.
    Formula maintains same relative meaning (58% of max entropy).
    """
    REFERENCE_ACTIONS = 4
    BASE_THRESHOLD = 0.8

    def __init__(self, n_candidates: int):
        self.n_candidates = n_candidates
        self.confidence = 1.0  # Always confident (pure math)

    def get(self) -> ThresholdValue:
        scale = np.log(self.n_candidates) / np.log(self.REFERENCE_ACTIONS)
        threshold = self.BASE_THRESHOLD * scale
        return ThresholdValue(threshold, self.confidence)
```

**Example**: If planner generates 8 trajectories:
- Max entropy = log(8) = 2.08
- Scaled threshold = 0.8 × (2.08/1.39) = 1.04
- Meaning: "50% of max entropy → uncertain → escalate to L2/L3"

---

#### 2. TraceDecayCalibrator ✅ VALID (No Changes)

**Purpose**: Calibrate λ based on observed human feedback delays

**Validation**: Feedback delay is domain-agnostic (works for actions or trajectory preferences)

```python
class TraceDecayCalibrator:
    """
    Sets λ such that 10% credit remains at mean feedback delay.

    Example: If humans correct 3 episodes after mistake,
    λ = 0.1^(1/3) ≈ 0.46 (fast decay for fast feedback)
    """
    CREDIT_REMAINING = 0.1
    MIN_SAMPLES = 10
    DEFAULT_LAMBDA = 0.9

    def __init__(self):
        self.feedback_delays = []

    def record_feedback(self, episodes_since_action: int):
        if episodes_since_action > 0:
            self.feedback_delays.append(episodes_since_action)

    def get(self) -> ThresholdValue:
        if len(self.feedback_delays) < self.MIN_SAMPLES:
            confidence = len(self.feedback_delays) / self.MIN_SAMPLES
            return ThresholdValue(self.DEFAULT_LAMBDA, confidence)

        mean_delay = np.mean(self.feedback_delays)
        optimal_lambda = self.CREDIT_REMAINING ** (1 / max(mean_delay, 1))
        optimal_lambda = np.clip(optimal_lambda, 0.7, 0.99)

        # Confidence based on sample size and consistency
        std_delay = np.std(self.feedback_delays)
        cv = std_delay / mean_delay
        confidence = min(1.0, len(self.feedback_delays) / 50) * (1 - min(cv, 1))

        return ThresholdValue(optimal_lambda, confidence)
```

---

#### 3. DriftThresholdCalibrator ✅ VALID (No Changes)

**Purpose**: Find drift values separating helpful switches from unnecessary switches

**Validation**: KL divergence applies to trajectory distributions identically to action distributions

```python
class DriftThresholdCalibrator:
    """
    Bisection on switch outcomes to find optimal thresholds.

    Good switches (performance improved) happen at HIGH drift.
    Bad switches (performance same/worse) happen at LOW drift.
    Find the threshold that separates them.
    """
    MIN_SAMPLES = 20
    DEFAULT_HIGH = 0.6
    DEFAULT_LOW = 0.4
    HYSTERESIS_GAP = 0.15

    def __init__(self):
        self.switch_outcomes = []  # (drift_value, performance_improved)

    def record_switch(self, drift_at_switch: float, performance_improved: bool):
        self.switch_outcomes.append((drift_at_switch, performance_improved))

    def _calibrate(self) -> Tuple[ThresholdValue, ThresholdValue]:
        if len(self.switch_outcomes) < self.MIN_SAMPLES:
            conf = len(self.switch_outcomes) / self.MIN_SAMPLES
            return (ThresholdValue(self.DEFAULT_HIGH, conf),
                    ThresholdValue(self.DEFAULT_LOW, conf))

        good = [d for d, helped in self.switch_outcomes if helped]
        bad = [d for d, helped in self.switch_outcomes if not helped]

        if len(good) < 5 or len(bad) < 5:
            return (ThresholdValue(self.DEFAULT_HIGH, 0.5),
                    ThresholdValue(self.DEFAULT_LOW, 0.5))

        # Find separation point
        good_lower = np.percentile(good, 25)
        bad_upper = np.percentile(bad, 75)
        drift_high = (good_lower + bad_upper) / 2
        drift_low = drift_high - self.HYSTERESIS_GAP

        # Confidence based on separation quality
        separation = good_lower - bad_upper
        confidence = np.clip(separation / 0.3, 0, 1)

        return (ThresholdValue(drift_high, confidence),
                ThresholdValue(drift_low, confidence))
```

---

#### 4. L1NeighborsCalibrator ✅ CORRECTED (Validated Experimentally)

**Original Problem**: Assumed `k = max(3, n_actions - 1)`, but experiments show **NO correlation** between optimal k and feature dimension (r=0.086, p=0.87).

**Validated Solution**: Noise-corrected connectivity-based k selection (v4_combined algorithm)

**Experimental Findings** (from `topologyfinding.txt`):
- Feature dimension scaling: **Mean error 8.2** (poor)
- Memory size scaling: **Mean error 28.1** (very poor)
- Plain connectivity: **Mean error 3.3** (good for low noise, fails high noise)
- **v4_combined: Mean error 4.7** (best overall, robust to noise)

**Why Connectivity Works**: Optimal k depends on data topology and noise level, NOT dimensionality. Connectivity finds the smallest k where the k-NN graph stabilizes (becomes connected).

**Why Noise Correction Needed**: High noise requires MORE neighbors to average out errors, but plain connectivity stabilizes early and misses this.

```python
class L1NeighborsCalibrator:
    """
    Noise-corrected connectivity-based k selection.

    VALIDATED: Mean error 4.7 across noise levels 0.1-1.0
    Wins 5/7 noise level comparisons vs alternatives.

    Cold start: Use fixed k=5 until memory reaches 30+ points.
    """
    MIN_POINTS = 30
    COLD_START_K = 5

    def __init__(self):
        self.confidence = 0.8

    def get(self, episodic_memory: np.ndarray) -> ThresholdValue:
        if len(episodic_memory) < self.MIN_POINTS:
            # Cold start: insufficient data
            conf = len(episodic_memory) / self.MIN_POINTS
            return ThresholdValue(self.COLD_START_K, conf * 0.5)

        k = self._noise_corrected_k_v4(episodic_memory)
        return ThresholdValue(k, self.confidence)

    def _noise_corrected_k_v4(self, memory: np.ndarray) -> int:
        """
        v4_combined: Median of three noise-corrected estimates.

        Steps:
        1. Get baseline from connectivity
        2. Estimate noise three ways (local variance, residual, dimension ratio)
        3. Scale k by noise estimates
        4. Take median (robust to estimator failures)
        """
        from sklearn.preprocessing import StandardScaler
        from sklearn.neighbors import NearestNeighbors
        from scipy.sparse.csgraph import connected_components
        from scipy.sparse import csr_matrix

        memory_norm = StandardScaler().fit_transform(memory)
        n = len(memory)

        # Step 1: Baseline connectivity
        k_conn = self._connectivity_based_k(memory_norm)

        # Step 2: Estimate noise
        noise_lv = self._estimate_noise_local_variance(memory_norm)
        noise_res = self._estimate_noise_residual(memory_norm)
        noise_dim, _ = self._estimate_noise_dimension_ratio(memory_norm)

        # Step 3: Scale by noise
        alpha = 5.0  # Validated optimal: 5-6
        k_lv = int(k_conn * (1 + alpha * noise_lv))
        k_res = int(k_conn * (1 + alpha * noise_res))
        k_dim = int(k_conn * (1 + alpha * noise_dim))

        # Step 4: Median voting
        k = int(np.median([k_lv, k_res, k_dim]))

        # Step 5: Clamp to valid range
        return max(3, min(k, n // 5))

    def _connectivity_based_k(self, memory: np.ndarray) -> int:
        """Find smallest k where k-NN graph stabilizes."""
        n = len(memory)
        nn = NearestNeighbors(n_neighbors=min(50, n-1)).fit(memory)
        _, indices = nn.kneighbors(memory)

        prev_components = n
        for k in range(2, min(50, n-1)):
            # Symmetric adjacency
            adj = np.zeros((n, n))
            for i in range(n):
                adj[i, indices[i, :k]] = 1
                adj[indices[i, :k], i] = 1

            n_components, _ = connected_components(csr_matrix(adj))

            if n_components == prev_components:
                return k
            prev_components = n_components

        return k

    def _estimate_noise_local_variance(self, memory: np.ndarray, k=5) -> float:
        """Noise from local variance around each point."""
        nn = NearestNeighbors(n_neighbors=k+1).fit(memory)
        _, indices = nn.kneighbors(memory)

        local_variances = []
        for i in range(len(memory)):
            neighbors = memory[indices[i, 1:]]
            center = neighbors.mean(axis=0)
            variance = np.mean(np.linalg.norm(neighbors - center, axis=1)**2)
            local_variances.append(variance)

        global_variance = np.var(memory)
        noise_estimate = np.mean(local_variances) / (global_variance + 1e-10)
        return np.sqrt(noise_estimate)

    def _estimate_noise_residual(self, memory: np.ndarray, k=10) -> float:
        """Noise from leave-one-out prediction residuals."""
        nn = NearestNeighbors(n_neighbors=k+1).fit(memory)
        _, indices = nn.kneighbors(memory)

        residuals = []
        for i in range(len(memory)):
            neighbors = memory[indices[i, 1:]]
            predicted = neighbors.mean(axis=0)
            residual = np.linalg.norm(memory[i] - predicted)
            residuals.append(residual)

        typical_magnitude = np.mean(np.linalg.norm(memory, axis=1))
        return np.mean(residuals) / (typical_magnitude + 1e-10)

    def _estimate_noise_dimension_ratio(self, memory: np.ndarray, k1=5, k2=12) -> Tuple[float, float]:
        """Noise from intrinsic vs ambient dimension ratio."""
        ambient_dim = memory.shape[1]

        nn = NearestNeighbors(n_neighbors=k2+1).fit(memory)
        distances, _ = nn.kneighbors(memory)

        d1 = distances[:, k1]
        d2 = distances[:, k2]

        ratio = np.clip(d2 / (d1 + 1e-10), 1.01, None)
        intrinsic_dim = np.log(k2/k1) / np.mean(np.log(ratio))
        intrinsic_dim = np.clip(intrinsic_dim, 1, ambient_dim)

        noise_estimate = intrinsic_dim / ambient_dim
        return noise_estimate, intrinsic_dim
```

**Performance**:
- Mean error: 4.7 across noise levels 0.1-1.0
- Robust to small datasets (N=30-100), high dimensions (50D), variable noise

**Known Limitations**:
- O(n²) complexity (use approximate NN for n>1000)
- Slightly worse than plain connectivity when noise < 0.15 (+2 error, acceptable tradeoff)
- Underperforms by ~8 error in single-context scenarios (use fallback k=10)

---

#### 5. L1DistanceCalibrator ✅ CORRECTED (Added Clustering)

**Original Problem**: Assumed context labels exist, but didn't specify how to obtain them.

**Solution**: Add automatic clustering option using **K-means** for trajectory feature space.

**CRITICAL**: DBSCAN explicitly forbidden - validation shows 7.5% gap detection rate vs K-means 97.5%. DBSCAN marks too many points as noise, breaking LPS analysis.

```python
class L1DistanceCalibrator:
    """
    Dual LPS analysis with automatic context detection.

    Detects SEPARATED vs CONNECTED regimes:
    - SEPARATED: Clean gap between contexts → high confidence threshold
    - CONNECTED: Contexts overlap → conservative threshold, low confidence

    VALIDATED: K-means achieves 97.5% gap detection, ARI=1.000
    FORBIDDEN: DBSCAN (7.5% gap detection, marks too many noise points)
    """
    DEFAULT_THRESHOLD = 0.6
    MIN_POINTS = 50
    DEFAULT_N_CLUSTERS = 3  # Start with 3, auto-tune via silhouette

    def __init__(self, auto_cluster=True, n_clusters=None):
        self.auto_cluster = auto_cluster
        self.n_clusters = n_clusters or self.DEFAULT_N_CLUSTERS
        self.episodic_memory = None
        self.context_labels = None

    def update_memory(self, memory: np.ndarray, labels: np.ndarray = None):
        """
        Update with episodic memory.

        If auto_cluster=True and labels=None, automatically clusters.
        If labels provided, uses them directly.
        """
        self.episodic_memory = memory

        if labels is not None:
            self.context_labels = labels
        elif self.auto_cluster:
            self.context_labels = self._auto_detect_contexts(memory)
        else:
            raise ValueError("Must provide labels or enable auto_cluster")

    def _auto_detect_contexts(self, memory: np.ndarray) -> np.ndarray:
        """
        Automatic context detection via K-means clustering.

        VALIDATED PERFORMANCE:
        - Gap detection rate: 97.5%
        - Adjusted Rand Index: 1.000
        - No noise points (all points assigned)

        Auto-tunes number of clusters using silhouette score.
        """
        from sklearn.cluster import KMeans
        from sklearn.metrics import silhouette_score
        from sklearn.preprocessing import StandardScaler

        memory_norm = StandardScaler().fit_transform(memory)
        n = len(memory_norm)

        # Auto-tune number of clusters if not specified
        if self.n_clusters is None:
            best_score = -1
            best_k = 2

            # Try k=2 to min(8, n//10)
            for k in range(2, min(9, max(3, n // 10))):
                kmeans = KMeans(n_clusters=k, random_state=42, n_init=10).fit(memory_norm)
                score = silhouette_score(memory_norm, kmeans.labels_, metric='cosine')

                if score > best_score:
                    best_score = score
                    best_k = k

            self.n_clusters = best_k

        # Final clustering with optimal k
        kmeans = KMeans(
            n_clusters=self.n_clusters,
            random_state=42,
            n_init=10,
            max_iter=300
        ).fit(memory_norm)

        return kmeans.labels_

    def get(self) -> ThresholdValue:
        if self.episodic_memory is None:
            return ThresholdValue(self.DEFAULT_THRESHOLD, 0.0)
        if len(self.episodic_memory) < self.MIN_POINTS:
            conf = len(self.episodic_memory) / self.MIN_POINTS
            return ThresholdValue(self.DEFAULT_THRESHOLD, conf)

        analysis = self._analyze_topology()
        return ThresholdValue(analysis['threshold'], analysis['confidence'])

    def _analyze_topology(self) -> dict:
        """Dual LPS analysis."""
        from scipy.spatial.distance import pdist, cdist

        unique_labels = np.unique(self.context_labels)

        # Within-cluster distances (95th percentile)
        within_dists = []
        for lbl in unique_labels:
            cluster = self.episodic_memory[self.context_labels == lbl]
            if len(cluster) > 1:
                within_dists.extend(pdist(cluster, metric='cosine'))

        if len(within_dists) == 0:
            # Single context fallback
            return {
                'threshold': self.DEFAULT_THRESHOLD,
                'confidence': 0.2,
                'regime': 'SINGLE_CONTEXT',
                'max_within': None,
                'min_between': None,
                'gap_size': 0
            }

        max_within = np.percentile(within_dists, 95)

        # Between-cluster distances (minimum)
        between_dists = []
        for i, li in enumerate(unique_labels):
            for j, lj in enumerate(unique_labels):
                if i >= j: continue
                ci = self.episodic_memory[self.context_labels == li]
                cj = self.episodic_memory[self.context_labels == lj]
                between_dists.append(cdist(ci, cj, metric='cosine').min())

        if len(between_dists) == 0:
            # Single cluster
            return {
                'threshold': max_within * 0.5,
                'confidence': 0.3,
                'regime': 'SINGLE_CLUSTER',
                'max_within': max_within,
                'min_between': None,
                'gap_size': 0
            }

        min_between = np.min(between_dists)

        # Determine regime
        has_gap = max_within < min_between
        gap_size = min_between - max_within

        if has_gap:
            # SEPARATED: clear gap exists
            threshold = (max_within + min_between) / 2
            confidence = min(1.0, gap_size / max_within)
            regime = 'SEPARATED'
        else:
            # CONNECTED: contexts overlap
            threshold = max_within * 0.5
            confidence = 0.2
            regime = 'CONNECTED'

        return {
            'threshold': threshold,
            'confidence': confidence,
            'regime': regime,
            'max_within': max_within,
            'min_between': min_between,
            'gap_size': gap_size
        }
```

**Interpretation**:
- **SEPARATED regime**: Contexts are distinct (e.g., "walking straight" vs "climbing stairs"). L1 can confidently retrieve from correct context.
- **CONNECTED regime**: Contexts blend (e.g., "slow walk" → "fast walk"). L1 may confuse contexts, rely more on L2/L3.

---

#### 6. L1ConfidenceCalibrator ✅ CORRECTED (Prediction Error Based)

**Original Problem**: "Agreement" undefined for continuous trajectory features (can't vote on continuous vectors).

**FAILED APPROACH**: Cosine similarity of retrieved neighbors - correlation with quality: **-0.214** (actively wrong!)

**VALIDATED SOLUTION**: Use prediction error as confidence metric - correlation with quality: **+0.455**

**Key Insight**: High similarity among neighbors doesn't mean they're correct. Low prediction error means retrieval is working.

```python
class L1ConfidenceCalibrator:
    """
    Calibrates confidence threshold based on prediction error.

    VALIDATED: Prediction error correlates +0.455 with retrieval quality
    FORBIDDEN: Similarity-based agreement (correlation -0.214, actively misleading)

    Low error → high confidence → trust L1
    High error → low confidence → escalate to L2/L3
    """
    DEFAULT_THRESHOLD = 0.3  # Error threshold (lower = more confident)
    MIN_SAMPLES = 50

    def __init__(self):
        self.predictions = []  # (prediction_error, was_correct)

    def record(self, retrieved_features: np.ndarray, ground_truth: np.ndarray, correct: bool):
        """
        Record L1 prediction outcome.

        Args:
            retrieved_features: (k, feature_dim) array of k neighbors'
                               preferred trajectory features
            ground_truth: (feature_dim,) actual preferred trajectory features
            correct: Whether final prediction was correct
        """
        prediction_error = self._compute_prediction_error(retrieved_features, ground_truth)
        self.predictions.append((prediction_error, correct))

    def _compute_prediction_error(self, retrieved: np.ndarray, truth: np.ndarray) -> float:
        """
        Compute normalized prediction error.

        Method: Mean of retrieved neighbors vs ground truth, normalized by scale.

        Example:
        - 5 neighbors average to [1.0, 0.2], truth is [1.1, 0.3] → low error
        - 5 neighbors average to [1.0, 0.2], truth is [0.5, 0.8] → high error
        """
        if len(retrieved) == 0:
            return 1.0  # Maximum error for no retrievals

        # Predict by averaging retrieved neighbors
        predicted = retrieved.mean(axis=0)

        # Normalized L2 error
        error = np.linalg.norm(predicted - truth)
        scale = np.linalg.norm(truth) + 1e-10
        normalized_error = error / scale

        return np.clip(normalized_error, 0.0, 1.0)

    def get(self) -> ThresholdValue:
        if len(self.predictions) < self.MIN_SAMPLES:
            conf = len(self.predictions) / self.MIN_SAMPLES
            return ThresholdValue(self.DEFAULT_THRESHOLD, conf)

        # F1 optimization (error threshold, so BELOW = confident)
        best_f1, best_thresh = 0, self.DEFAULT_THRESHOLD

        for thresh in np.linspace(0.1, 0.6, 13):
            below = [(e, c) for e, c in self.predictions if e <= thresh]
            if len(below) < 10: continue

            accuracy = np.mean([c for _, c in below])
            coverage = len(below) / len(self.predictions)
            f1 = 2 * accuracy * coverage / (accuracy + coverage + 1e-10)

            if f1 > best_f1:
                best_f1, best_thresh = f1, thresh

        confidence = min(1.0, len(self.predictions) / 100) * best_f1
        return ThresholdValue(best_thresh, confidence)
```

**Example Usage**:
```python
# During L1 retrieval
k_neighbors = l1_memory.retrieve(current_state, k=5)
preferred_features = [mem['preferred_trajectory_features'] for mem in k_neighbors]
preferred_features = np.array(preferred_features)  # (5, feature_dim)

# Predict preferred trajectory
predicted_features = preferred_features.mean(axis=0)

# Later, when ground truth becomes available (human feedback)
actual_preferred = human_feedback['preferred_trajectory_features']

# Record prediction error
prediction_error = calibrator._compute_prediction_error(preferred_features, actual_preferred)
was_correct = (prediction_error < threshold)

calibrator.record(preferred_features, actual_preferred, was_correct)

# Use error for confidence decision
if prediction_error < calibrator.get().value:
    # Low error → confident → use L1 prediction
    action = select_trajectory(predicted_features)
else:
    # High error → uncertain → escalate to L2/L3
    action = request_human_feedback()
```

---

### Integration with MERCY V3.2

**Master Controller**:

```python
class AdaptiveThresholds:
    """
    Master controller for all adaptive threshold calibrators.
    Integrates with MERCY training loop.
    """

    def __init__(self, config: MercyConfig):
        self.entropy_cal = EntropyThresholdCalibrator(config.n_candidates)
        self.trace_cal = TraceDecayCalibrator()
        self.drift_cal = DriftThresholdCalibrator()
        self.l1_neighbors_cal = L1NeighborsCalibrator()
        self.l1_distance_cal = L1DistanceCalibrator(auto_cluster=True)
        self.l1_confidence_cal = L1ConfidenceCalibrator()

    def get_thresholds(self) -> ThresholdSet:
        """Returns current threshold values with confidence."""
        return ThresholdSet(
            entropy=self.entropy_cal.get(),
            trace_decay=self.trace_cal.get(),
            drift_high=self.drift_cal.get_high(),
            drift_low=self.drift_cal.get_low(),
            l1_distance=self.l1_distance_cal.get(),
            l1_min_neighbors=self.l1_neighbors_cal.get(episodic_memory),
            l1_confidence=self.l1_confidence_cal.get()
        )

    def update(self, signals: TrainingSignals):
        """Update calibrators with training signals."""
        self.trace_cal.record_feedback(signals.feedback_delay)
        self.drift_cal.record_switch(signals.drift, signals.switch_helped)
        self.l1_distance_cal.update_memory(signals.episodic_memory)
        # L1 confidence updated during retrieval
```

**Training Loop Integration**:

```python
# Initialize
mercy = MercyAgent(config)
adaptive = AdaptiveThresholds(config)

# Training loop
for episode in range(n_episodes):
    # Get current thresholds
    thresholds = adaptive.get_thresholds()
    mercy.set_thresholds(thresholds)

    # Planner generates N candidate trajectories
    candidates = planner.generate_candidates(state, goal)

    # MERCY selects preferred trajectory
    action = mercy.select_trajectory(candidates)

    # Execute and collect signals
    next_state, reward, done, info = env.step(action)

    signals = TrainingSignals(
        feedback_delay=info.get('feedback_delay'),
        drift=mercy.current_drift,
        switch_helped=info.get('switch_outcome'),
        episodic_memory=mercy.episodic_memory.get_all_features()
    )

    # Update calibrators
    adaptive.update(signals)

    # Periodic logging
    if episode % 100 == 0:
        log_thresholds(adaptive.get_thresholds())
```

---

### Validation Status

| Calibrator | Validation | Status |
|------------|------------|--------|
| Entropy | Mathematical scaling | ✅ Proven correct |
| Trace Decay | Domain-agnostic delay measurement | ✅ Applies identically |
| Drift | KL divergence over trajectories | ✅ Well-defined |
| L1 Neighbors | **Experimental (topologyfinding.txt)** | ✅ **v4_combined: 4.7 mean error** |
| L1 Distance | **K-means clustering (97.5% gap detection, ARI=1.000)** | ✅ **DBSCAN forbidden (7.5% rate)** |
| L1 Confidence | **Prediction error (correlation +0.455)** | ✅ **Similarity forbidden (correlation -0.214)** |

---

### Required Before Humanoid Deployment

1. **Phase 1: Discrete Validation** ✅ COMPLETE
   - Validate calibrators on GridWorld (discrete actions)
   - L1 Neighbors experimentally validated

2. **Phase 2: Continuous Feature Space** (NEXT)
   - Implement trajectory feature extraction (avg_speed, smoothness, clearance, etc.)
   - Validate L1 Distance K-means clustering on simulated trajectories
   - Validate L1 Confidence prediction error threshold on real preference data

3. **Phase 3: Simulation** (PyBullet/MuJoCo)
   - Integrate with MPC planner (generates candidate trajectories)
   - Validate all calibrators adapt correctly to humanoid domain
   - Measure threshold stability over 1000+ episodes

4. **Phase 4: Physical Robot**
   - Deploy on NAO/Unitree with native planners
   - Monitor calibrator confidence scores
   - Fall back to conservative defaults when confidence < 0.3

---

### Known Limitations

1. **Computational Cost**: L1 Neighbors v4_combined is O(n²). For large memories (n>1000), use approximate NN (FAISS).

2. **Cold Start**: All calibrators need minimum data (10-50 samples). Use conservative defaults initially.

3. **Single Context**: L1 Distance underperforms when all data from one context. Detect and use fallback.

4. **K-means Requires k**: Need to specify number of clusters or auto-tune via silhouette score (adds computational cost).

---

### Summary

**What's Ready**:
- 3/6 calibrators mathematically proven (entropy, trace, drift)
- 3/6 experimentally validated with corrected methods:
  - L1 Neighbors: v4_combined (4.7 mean error)
  - L1 Distance: K-means (97.5% gap detection, ARI=1.000)
  - L1 Confidence: Prediction error (correlation +0.455)
- Complete implementation specifications

**What's Explicitly Forbidden** (validated as failures):
- ❌ DBSCAN for context detection (7.5% gap detection vs K-means 97.5%)
- ❌ Cosine similarity for agreement (correlation -0.214, actively misleading)

**Deployment Path**:
- Discrete → Continuous features → Simulation → Physical robot
- Each phase validates thresholds adapt correctly
- Confidence scores prevent overconfident deployment

**Impact**: Eliminates manual threshold tuning when scaling MERCY from GridWorld to humanoid robots. Thresholds automatically adapt to domain characteristics, noise levels, and data topology.

---

## Extension 3: Scaling to High-Dimensional State Spaces (Robotics)

### The Problem

The MERCY topology assumes state keys can be computed via simple quantization:

```python
state_key = tuple(np.round(state, decimals=2))
```

This works in low dimensions (GridWorld, 2D continuous) but **fails catastrophically** in high-dimensional robotics state spaces (50+ dimensions for joint angles, sensors, velocities).

**Why it fails**: In high dimensions, states almost never repeat. Every state gets a unique key, so:
- π_human has no data for any state (always returns ⊥)
- L1 episodic memory can't find similar states (all equidistant)
- The topology becomes blind

---

### Validated Solutions

We tested three approaches for scaling to 50D state spaces (20 seeds, no fine-tuning):

| Approach | Accuracy | Unique Keys | Verdict |
|----------|----------|-------------|---------|
| **Naive state keys** | 20.0% ± 0.9% | 1,189 | ✗ FAILS (random = 20%) |
| **Supervised encoder** | 99.6% ± 0.3% | 69 | ✓ WORKS |
| **Skill abstraction** | 99.5% ± 0.5% | 5 | ✓ WORKS |
| **Global only** | 37.8% ± 3.3% | 1 | ✗ FAILS |

Statistical significance: Cohen's d > 100 for working approaches vs baseline (massive effect).

---

### Option A: Supervised Encoder + Quantized Latent Keys

**What it is**: Train a neural network to predict correct action from state. Use the hidden layer as a learned embedding. Quantize the embedding to get state keys.

**Architecture**:
```
Raw State (50D) → Encoder → Hidden Layer (8D) → Quantize → State Key
                     ↓
              Action Predictor → Predicted Action
```

**Implementation**:

```python
class SupervisedEncoder:
    """
    Learn state representations via supervised action prediction.
    
    NOT contrastive learning. This is:
    - Online supervised classification (cross-entropy on corrected action)
    - Hidden layer used as embedding
    - Quantized embedding used as state key
    
    Works because: states that require the same action get similar embeddings.
    """
    
    def __init__(self, state_dim: int = 50, embed_dim: int = 8, n_actions: int = 5):
        self.state_dim = state_dim
        self.embed_dim = embed_dim
        self.n_actions = n_actions
        
        # Two-layer network: state → embedding → action
        self.W1 = np.random.randn(state_dim, embed_dim) * 0.1
        self.W2 = np.random.randn(embed_dim, n_actions) * 0.1
        
        # π_human over embeddings (not raw states)
        self.pi_human = defaultdict(lambda: defaultdict(int))
        self.pi_human_totals = defaultdict(int)
        
        self.correction_buffer = []
        self.learning_rate = 0.1
        
    def encode(self, state: np.ndarray) -> np.ndarray:
        """Project state to low-dimensional embedding."""
        return np.tanh(state @ self.W1)
    
    def embedding_to_key(self, embedding: np.ndarray) -> tuple:
        """Quantize embedding to discrete key."""
        # Coarse quantization encourages key sharing
        return tuple(np.round(embedding * 2) / 2)  # Round to 0.5
    
    def state_to_key(self, state: np.ndarray) -> tuple:
        """Full pipeline: state → embedding → key."""
        embedding = self.encode(state)
        return self.embedding_to_key(embedding)
    
    def predict_action(self, state: np.ndarray) -> np.ndarray:
        """Forward pass for action prediction."""
        h = self.encode(state)
        logits = h @ self.W2
        return logits
    
    def train_step(self, state: np.ndarray, correct_action: int):
        """
        One gradient step on supervised action prediction.
        
        Loss: Cross-entropy between predicted action distribution and one-hot target.
        This is NOT contrastive learning - it's standard supervised classification.
        """
        # Forward pass
        h = np.tanh(state @ self.W1)
        logits = h @ self.W2
        probs = softmax(logits)
        
        # Cross-entropy gradient
        target = np.zeros(self.n_actions)
        target[correct_action] = 1.0
        d_logits = probs - target
        
        # Backprop to W2
        dW2 = np.outer(h, d_logits)
        
        # Backprop to W1 (through tanh)
        d_h = d_logits @ self.W2.T
        d_h *= (1 - h**2)  # tanh derivative
        dW1 = np.outer(state, d_h)
        
        # Update weights
        self.W2 -= self.learning_rate * dW2
        self.W1 -= self.learning_rate * dW1
    
    def record_correction(self, state: np.ndarray, correct_action: int):
        """Record human correction and update encoder."""
        # Store in π_human using current embedding
        key = self.state_to_key(state)
        self.pi_human[key][correct_action] += 1
        self.pi_human_totals[key] += 1
        
        # Train encoder online
        self.correction_buffer.append((state.copy(), correct_action))
        if len(self.correction_buffer) >= 5:
            for s, a in self.correction_buffer[-5:]:
                self.train_step(s, a)
    
    def get_pi_human(self, state: np.ndarray, n_actions: int) -> dict:
        """Get π_human for this state's embedding key."""
        key = self.state_to_key(state)
        total = self.pi_human_totals[key]
        
        if total < 3:
            return {'distribution': np.ones(n_actions) / n_actions, 'confidence': 0.0}
        
        dist = np.array([self.pi_human[key].get(a, 0) for a in range(n_actions)])
        dist = (dist + 1) / (dist.sum() + n_actions)
        return {'distribution': dist, 'confidence': min(1.0, total / 20)}
    
    def select_action(self, state: np.ndarray, n_actions: int) -> int:
        """Select action using π_human or network prediction."""
        result = self.get_pi_human(state, n_actions)
        
        if result['confidence'] > 0.1:
            return int(np.argmax(result['distribution']))
        
        # Fallback to network prediction
        if len(self.correction_buffer) > 20:
            logits = self.predict_action(state)
            return int(np.argmax(logits))
        
        return np.random.randint(n_actions)
```

**Why it works**: States that require the same action develop similar embeddings, so they map to the same key. The 50D → 8D compression discards nuisance dimensions.

**Validation**: 99.6% accuracy, 69 unique keys (vs 1,189 for naive).

---

### Option B: Skill-Level Abstraction

**What it is**: Instead of tracking π_human per state, track it per **skill** (task type). Learn a classifier to infer which skill is active from the state.

**Architecture**:
```
Raw State (50D) → Skill Classifier → Skill ID (0-4) → π_human[skill]
```

**Implementation**:

```python
class SkillAbstraction:
    """
    Track π_human per skill, not per state.
    
    Assumes the task has a finite number of "skills" (grasp, move, place, etc.)
    and learns to classify which skill is active from the state.
    """
    
    def __init__(self, state_dim: int = 50, n_skills: int = 5, n_actions: int = 5):
        self.state_dim = state_dim
        self.n_skills = n_skills
        self.n_actions = n_actions
        
        # Linear skill classifier
        self.W = np.random.randn(state_dim, n_skills) * 0.1
        
        # π_human per skill (NOT per state)
        self.pi_human = {i: defaultdict(int) for i in range(n_skills)}
        self.pi_human_totals = {i: 0 for i in range(n_skills)}
        
        self.learning_rate = 0.1
        
    def infer_skill(self, state: np.ndarray) -> int:
        """Infer which skill is active from state."""
        logits = state @ self.W
        return int(np.argmax(logits))
    
    def train_classifier(self, state: np.ndarray, true_skill: int):
        """Update skill classifier with cross-entropy gradient."""
        logits = state @ self.W
        probs = softmax(logits)
        
        target = np.zeros(self.n_skills)
        target[true_skill] = 1.0
        
        grad = np.outer(state, probs - target)
        self.W -= self.learning_rate * grad
    
    def record_correction(self, state: np.ndarray, correct_action: int, 
                          true_skill: int = None):
        """Record correction at skill level."""
        inferred_skill = self.infer_skill(state)
        
        # Update skill-level π_human
        self.pi_human[inferred_skill][correct_action] += 1
        self.pi_human_totals[inferred_skill] += 1
        
        # Train classifier if ground truth available
        if true_skill is not None:
            self.train_classifier(state, true_skill)
    
    def get_pi_human(self, state: np.ndarray, n_actions: int) -> dict:
        """Get π_human for inferred skill."""
        skill = self.infer_skill(state)
        total = self.pi_human_totals[skill]
        
        if total < 3:
            return {'distribution': np.ones(n_actions) / n_actions, 'confidence': 0.0}
        
        dist = np.array([self.pi_human[skill].get(a, 0) for a in range(n_actions)])
        dist = (dist + 1) / (dist.sum() + n_actions)
        return {'distribution': dist, 'confidence': min(1.0, total / 20)}
    
    def select_action(self, state: np.ndarray, n_actions: int) -> int:
        """Select action based on skill-level π_human."""
        result = self.get_pi_human(state, n_actions)
        if result['confidence'] > 0.1:
            return int(np.argmax(result['distribution']))
        return np.random.randint(n_actions)
```

**Why it works**: Robotics tasks often have natural skill structure (grasp, lift, move, place). Tracking preferences per skill instead of per state reduces the key space from ∞ to ~5-20.

**Validation**: 99.5% accuracy, 5 unique keys (perfect match to task structure).

---

### Option C: Global Alignment Only (NOT RECOMMENDED)

**What it is**: Give up per-state tracking entirely. Use only global correction statistics.

**Why it fails**: With 5 skills each preferring a different action, picking the globally most-common action only works ~40% of the time. Loses all context sensitivity.

**Validation**: 37.8% accuracy (barely better than 20% random).

**Verdict**: Not viable for context-sensitive tasks.

---

### Comparison: When to Use Each Approach

| Approach | Use When | Unique Keys | Accuracy |
|----------|----------|-------------|----------|
| **Skill Abstraction** | Task has clear skill structure (manipulation, navigation phases) | ~5-20 | 99.5% |
| **Supervised Encoder** | Skills not obvious, need learned representations | ~50-100 | 99.6% |
| **Naive State Keys** | Never in high dimensions | ∞ | 20% (fails) |
| **Global Only** | Task is truly context-free | 1 | 37.8% (fails) |

---

### Integration with MERCY Topology

The state abstraction layer sits **below** the MERCY topology:

```
┌─────────────────────────────────────────────────────────────────┐
│                      MERCY V3.2.1 Topology                      │
│  ┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐      │
│  │   L1    │    │   L2    │    │   L3    │    │ Router  │      │
│  │Episodic │    │ Drift   │    │ Human   │    │         │      │
│  └────┬────┘    └────┬────┘    └────┬────┘    └────┬────┘      │
│       │              │              │              │            │
│       └──────────────┴──────────────┴──────────────┘            │
│                              │                                   │
│                    ┌─────────┴─────────┐                        │
│                    │    State Keys     │                        │
│                    │  (from abstractor)│                        │
│                    └─────────┬─────────┘                        │
└──────────────────────────────┼──────────────────────────────────┘
                               │
                    ┌──────────┴──────────┐
                    │  State Abstractor   │
                    │  (Encoder or Skill) │
                    └──────────┬──────────┘
                               │
                    ┌──────────┴──────────┐
                    │   Raw Robot State   │
                    │   (50+ dimensions)  │
                    └─────────────────────┘
```

**The topology itself is unchanged.** Only the state-to-key mapping is replaced.

---

### Implementation Checklist for Robotics Scaling

**Choose one abstractor**:
- [ ] `components/skill_abstractor.py` - If task has clear skill structure
- [ ] `components/supervised_encoder.py` - If skills not obvious

**Integration points**:
- [ ] Replace `tuple(np.round(state, 2))` with `abstractor.state_to_key(state)`
- [ ] Feed abstractor corrections via `abstractor.record_correction(state, action)`
- [ ] For skill abstraction: provide `true_skill` during training if available

**Validation**:
- [ ] Verify unique keys stay bounded (not growing with episodes)
- [ ] Verify π_human confidence > 0 for visited skills/embeddings
- [ ] Verify L1 retrieval finds similar states within same skill

---

### Honest Limitations

1. **Supervised encoder requires corrections to learn**: The encoder trains on (state, correct_action) pairs. In very sparse feedback settings, it may not converge.

2. **Skill abstraction requires skill labels (or inference)**: If true skill labels aren't available, the classifier learns from correction patterns, which may be noisy.

3. **Neither approach is contrastive learning**: The supervised encoder uses cross-entropy on action labels, not InfoNCE on state similarity. True contrastive learning (positives = same-skill states, negatives = different-skill states) was not tested.

4. **Tested on simulated 50D, not real robot sensors**: Real robot states may have different structure (images, point clouds, force-torque).

---

### Future Work: True Contrastive Learning

For domains where action labels are very sparse, consider actual contrastive learning:

```python
# NOT IMPLEMENTED - future direction
class ContrastiveEncoder:
    """
    Learn embeddings via InfoNCE-style contrastive loss.
    
    Positives: States from same skill / temporally adjacent
    Negatives: States from different skills / far apart in time
    
    Loss: -log(exp(sim(anchor, pos)) / Σ exp(sim(anchor, neg)))
    """
    
    def contrastive_loss(self, anchor, positives, negatives):
        pos_sim = [cosine_similarity(anchor, p) for p in positives]
        neg_sim = [cosine_similarity(anchor, n) for n in negatives]
        
        numerator = np.exp(np.mean(pos_sim) / temperature)
        denominator = numerator + np.sum(np.exp(neg_sim / temperature))
        
        return -np.log(numerator / denominator)
```

This would allow learning embeddings without action labels, using only temporal structure.

---

## Extension 4: Drift-Aware Retrieval for Non-Stationary Encoders

**Date Added**: 2025-01-XX
**Status**: VALIDATED
**Problem**: Encoder drift causes stale centroids ("Shifting Sand" problem)

### The Problem: Shifting Sand

When using a supervised encoder that learns online, the embedding space changes over time:

```
Episode 100: "Holding Cup" → embedding [0.76, 0.46, 0.0, 0.0]
Episode 300: "Holding Cup" → embedding [0.69, 0.50, -0.53, 0.30]
                                        ↑ Same state, different coordinates
```

**The failure mode**: Centroids stored at episode 100 become unreachable by episode 300. The skeleton fills with "ghost" centroids that no longer match any query.

**Naive solution (fixed epsilon)**: Fails because the distance between old centroids and new queries exceeds epsilon, even for identical underlying states.

---

### The Solution: Adaptive Epsilon Based on Drift

**Key insight**: Instead of re-encoding or storing raw states, we adapt the retrieval threshold based on how much the encoder has drifted since each centroid was created.

**The formula**:
```
effective_epsilon = base_epsilon + (current_drift - creation_drift)
```

That's it. One line. No re-encoding, no raw state storage, no periodic maintenance.

**Why it works**: As the encoder drifts, old centroids become "further away" in the new coordinate system. By expanding epsilon proportionally to drift, we compensate for this coordinate shift.

---

### Validation Results

**Methodology**: 20 seeds, default parameters, no fine-tuning

| Scenario | Naive (fixed ε) | Drift-Aware | Improvement | Cohen's d |
|----------|-----------------|-------------|-------------|-----------|
| Basic drift (300 eps) | 55.9% | 79.2% | +23.3% | — |
| Drift gap (200 train + 200 idle) | 23.4% | 89.0% | **+65.6%** | **9.12** |
| Long deployment (1000 eps) | 43.9% | 72.2% | +28.4% | — |

**Skeleton size**: Naive grows to 339 centroids, Drift-Aware stays at 87 (74% reduction)

The drift gap scenario is the critical test: robot learns, then sits idle while the encoder continues updating (e.g., from background training). Naive accuracy drops to 23.4% (near random for 5 skills). Drift-aware maintains 89.0%.

---

### Component: DriftAwareSkeleton

```python
class DriftAwareSkeleton:
    """
    Skeleton with adaptive epsilon based on encoder drift.
    
    Instead of storing raw states and re-encoding (expensive),
    we track drift and expand epsilon to compensate.
    
    Storage per centroid:
    - embedding: 8 floats
    - action: 1 int  
    - drift_at_creation: 1 float  ← Only addition vs naive
    
    Total overhead: 1 float per centroid (trivial)
    """
    
    def __init__(self, base_epsilon: float = 0.5):
        self.base_epsilon = base_epsilon
        self.centroids = []           # Current embeddings
        self.actions = []             # Preferred actions
        self.drift_at_creation = []   # Encoder drift when created
        self.step = 0
        
    def add(self, embedding: np.ndarray, action: int, encoder_drift: float):
        """Add observation to skeleton."""
        self.step += 1
        
        # Check existing centroids with drift-aware epsilon
        for i, c in enumerate(self.centroids):
            drift_since = encoder_drift - self.drift_at_creation[i]
            effective_epsilon = self.base_epsilon + drift_since
            
            if np.linalg.norm(embedding - c) <= effective_epsilon:
                # Update centroid (online mean)
                self.centroids[i] = (c + embedding) / 2
                self.drift_at_creation[i] = encoder_drift  # Refresh
                return
        
        # New centroid
        self.centroids.append(embedding.copy())
        self.actions.append(action)
        self.drift_at_creation.append(encoder_drift)
    
    def query(self, embedding: np.ndarray, encoder_drift: float) -> Optional[int]:
        """Query with drift-aware matching."""
        if not self.centroids:
            return None
        
        best_idx = None
        best_score = float('inf')
        
        for i, c in enumerate(self.centroids):
            dist = np.linalg.norm(embedding - c)
            drift_since = encoder_drift - self.drift_at_creation[i]
            effective_epsilon = self.base_epsilon + drift_since
            
            # Normalized distance (0 = exact match, 1 = at boundary)
            normalized = dist / effective_epsilon
            
            if normalized <= 1.0 and normalized < best_score:
                best_score = normalized
                best_idx = i
        
        return self.actions[best_idx] if best_idx is not None else None
    
    def size(self) -> int:
        return len(self.centroids)
```

---

### Drift Estimation

The encoder must provide a drift estimate. Simple approach:

```python
class DriftingEncoder:
    def __init__(self, ...):
        self.initial_W = self.W.copy()
        self.steps = 0
        self.drift_rate = 0.01  # Hyperparameter
    
    def get_drift_estimate(self) -> float:
        """Estimate cumulative drift in embedding space."""
        # Option A: Count-based (simple)
        return self.steps * self.drift_rate * 0.5
        
        # Option B: Weight-based (more accurate)
        # return np.linalg.norm(self.W - self.initial_W)
```

For MERCY, the SupervisedEncoder should track this internally and expose it via `encoder.get_drift()`.

---

### Integration with MERCY

```python
class L1EpisodicMemory:
    """L1 layer using drift-aware skeleton."""
    
    def __init__(self, encoder: SupervisedEncoder):
        self.encoder = encoder
        self.skeleton = DriftAwareSkeleton(base_epsilon=0.5)
    
    def add(self, state: np.ndarray, action: int):
        embedding = self.encoder.encode(state)
        drift = self.encoder.get_drift()
        self.skeleton.add(embedding, action, drift)
    
    def query(self, state: np.ndarray) -> Optional[int]:
        embedding = self.encoder.encode(state)
        drift = self.encoder.get_drift()
        return self.skeleton.query(embedding, drift)
```

---

### Why This Is Simpler Than Alternatives

| Approach | Storage Overhead | Computation | Complexity |
|----------|------------------|-------------|------------|
| **Anchor Re-Encoding** | 50D raw state per centroid | Re-encode all periodically | High |
| **Freeze Encoder** | None | None | Loses adaptability |
| **Drift-Aware (this)** | 1 float per centroid | Just expand epsilon | **Minimal** |

**The math is trivial**:
```
effective_epsilon = base_epsilon + drift_delta
```

No re-encoding loops. No raw state storage. No maintenance passes. Just one addition per query.

---

### Limitations

1. **Requires drift estimate**: Encoder must track its own drift (minor implementation burden)

2. **Assumes roughly uniform drift**: If drift is highly non-uniform across embedding dimensions, simple epsilon expansion may over/under-compensate

3. **Epsilon can grow large**: After very long deployment, effective_epsilon may become so large that distinct skills blur together. Consider periodic "skeleton refresh" if this occurs.

4. **Doesn't help with catastrophic forgetting**: If encoder completely loses skill separation, no retrieval scheme can recover. This solves coordinate drift, not representation collapse.

---

### When to Use

**Use drift-aware retrieval when**:
- Encoder learns online (continuously updating)
- Deployment is long (drift accumulates)
- Storage is constrained (can't afford 50D raw states per centroid)

**Don't use when**:
- Encoder is frozen (no drift to compensate)
- Deployment is short (drift negligible)
- You need exact reconstruction (use anchor re-encoding instead)

---

### Summary

| Problem | Solution | Result |
|---------|----------|--------|
| Encoder drift makes old centroids unreachable | Expand epsilon proportionally to drift | +65.6% accuracy in drift gap scenario |
| Skeleton grows unboundedly | Adaptive epsilon prevents spurious new centroids | 74% size reduction |
| Complex re-encoding maintenance | One-line formula: `ε + Δdrift` | Minimal implementation |

**The bottom line**: Drift-aware retrieval solves the "shifting sand" problem with a single scalar per centroid and one addition per query. Validated across 20 seeds with Cohen's d = 9.12 (massive effect size).

---

## Addendum: Novel vs. Known Techniques

For clarity, here's what MERCY borrows from existing work vs. what appears to be novel (or at least, a novel combination).

### Known Techniques (We're Using These)

| Technique | Source | How MERCY Uses It |
|-----------|--------|-------------------|
| Online clustering / leader algorithm | Classic ML | Skeleton formation |
| Epsilon-greedy exploration | RL basics | Action selection under uncertainty |
| Eligibility traces | Sutton & Barto | Routing corrections to recent states |
| Exponential moving average | Signal processing | Drift detection smoothing |
| Supervised encoder | Deep learning basics | State → embedding projection |
| Skill abstraction / options | Sutton et al., 1999 | High-dimensional state handling |
| LRU cache eviction | Systems | Skeleton pruning |

### Potentially Novel (Or Novel Combination)

| Technique | What It Is | Why It Might Be New |
|-----------|------------|---------------------|
| Three-valued drift {LOW, HIGH, ⊥} | Distinguishes "human agrees" from "human not watching" | Standard binary drift detection doesn't handle silence |
| Unified Router (4 quadrants) | Separates uncertainty × drift into distinct actions | Typical systems conflate "uncertain" with "drifting" |
| Drift-aware epsilon | `ε_effective = ε_base + Δdrift` | Simple but we haven't seen it in preference learning literature |
| SupervisionBeliefEstimator | Bayesian estimate of whether human is supervising | Alternative to magic timeout thresholds |
| Lévy flight probing | Heavy-tailed exploration when uncertain about supervision | Unusual choice vs. uniform random |
| Experience provenance tracking | Tag experiences with {human, autonomous, mixed} | Needed for off-policy preference learning |

### Honestly Uncertain

| Technique | Notes |
|-----------|-------|
| The three-layer L1/L2/L3 architecture | Might exist under different names. The separation feels natural but we didn't do a thorough literature review. |
| "Mercy" as a framing | The philosophy of "align to human preferences with forgiveness for mistakes" isn't novel. The specific implementation might be. |

### What's Definitely NOT Novel

- The name "Mercy" (it's just a name)
- Using human corrections to update robot behavior (that's the whole field of LfHF)
- Online learning from sparse feedback (bandit literature)
- Preference learning (RLHF, DPO, etc. — though MERCY is simpler than these)

---

### Honest Assessment

MERCY is **~80% known techniques, ~20% novel glue**. The value isn't in inventing new algorithms — it's in:

1. Identifying specific failure modes (silence problem, confident-but-wrong)
2. Combining existing pieces to address them
3. Validating that the combinations work

That's normal for systems research. The contribution is the architecture and the validated fixes, not algorithmic breakthroughs.

---

## Review Status

**ARCHITECTURE COMPLETE - CRITICAL ISSUES DOCUMENTED**

This specification is ready for review with the following understanding:

**Acknowledged Limitations**:
1. ✅ **Engineering Mercy** - Uses adaptive thresholds (calibrators), not doctrine-pure emergent behavior
2. ✅ **Toy Environment Validation** - All empirical claims from GridWorld/2D continuous tasks
3. ✅ **π_human Silence Problem** - SOLVED: Three-valued drift {LOW, HIGH, ⊥} (Issue B)
4. ✅ **Uncertainty/Drift Confusion** - SOLVED: Unified Router with four-quadrant logic (Issue C)
5. ✅ **TD-Error Contradiction Resolved** - Eligibility traces are human correction routing only
6. ✅ **Threshold Generalization Risk** - Mitigated by adaptive calibrators
7. ✅ **Sleep Contract** - IMPROVED: SupervisionBeliefEstimator + Lévy probes (mechanism, not timer)
8. ✅ **Off-Policy Learning** - DESIGNED: Experience provenance tracking
9. ✅ **High-Dimensional Scaling** - VALIDATED: Supervised encoder OR skill abstraction (99.5%+ accuracy)
10. ✅ **Long-Term Memory Scaling** - VALIDATED: Drift-aware retrieval (+65.6% accuracy, Cohen's d=9.12)

**V3.2.1 Fixes (Validated)**:
| Issue | Problem | Solution | Validation |
|-------|---------|----------|------------|
| B | False drift when no corrections | 3-valued drift with ⊥ | 0.47→0.00 false drift |
| C | Confident-but-wrong missed | Unified Router | 0%→100% detection |
| Sleep | Magic threshold=100 | Belief + Lévy probes | 42 eps faster detection |
| Scaling | State keys explode in high-dim | Supervised encoder / Skill abstraction | 20%→99.5% accuracy |
| Memory | O(N²) search, unbounded growth | Drift-aware retrieval | 23%→89% accuracy, 74% size reduction |

**Required Before Implementation**:
1. ~~CRITICAL: Fix π_human silence problem~~ ✅ DONE
2. ~~CRITICAL: Fix uncertainty/drift semantic mixing~~ ✅ DONE
3. **HIGH**: Integrate UnifiedRouter into main loop
4. **HIGH**: Integrate AdaptiveDroughtDetector
5. **HIGH**: Add Experience provenance tracking
6. **HIGH**: Choose and integrate state abstractor for robotics (encoder or skill-based)
7. **HIGH**: Implement DriftAwareSkeleton for L1 memory
8. **MEDIUM**: Add `visited_states` set to Three-Layer Disambiguation
9. **MEDIUM**: Implement hard velocity limits in Safety Layer
10. **LOW**: Add safety override logging

**Implementation Strategy**:
- Phase 1: Integrate V3.2.1 fixes (Router, Drought Detector, Provenance)
- Phase 2: Controlled validation on toy tasks (GridWorld, 2D navigation)
- Phase 3: Add state abstraction layer for high-dimensional domains
- Phase 4: Add drift-aware retrieval for encoder drift compensation
- Phase 5: Domain adaptation with calibrator tuning
- Phase 6: Real-world deployment with safety validation

**Review Questions for Stakeholders**:
1. ~~Accept "Engineering Mercy" philosophy?~~ Already accepted, now with adaptive calibrators
2. Accept toy-environment validation as sufficient proof-of-concept for implementation?
3. ~~Prioritize fixing critical issues (B, C)?~~ Already fixed and validated
4. Real-world deployment timeline expectations given remaining integration work?

**Status**: V3.2.1 is ready for implementation. Critical architectural bugs are fixed and validated. Long-term deployment scaling addressed via LPS topological skeleton.

Please review the "Architectural Contradictions & Design Decisions" section for full context.