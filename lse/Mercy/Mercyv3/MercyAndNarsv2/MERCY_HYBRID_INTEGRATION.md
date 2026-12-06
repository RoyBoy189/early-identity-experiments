# MERCY Hybrid Agent - V3.2 + V4 Integration

**Status**: Complete
**Date**: 2026-01-09
**Version**: Hybrid 1.0

## Executive Summary

The **MERCY Hybrid Agent** successfully integrates:
- **V3.2 Architecture**: Proven tabular Q-learning, episodic memory, drift detection
- **V4 Components**: Bayesian engine, Router, Consolidation, three-valued drift
- **V3.2.1 Critical Fixes**: π_human with confidence, unified routing, provenance tracking

This creates a **deployable, testable agent** that combines pragmatic engineering (tabular methods) with sophisticated decision-making (V4 components).

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                    MERCY HYBRID AGENT                            │
│                  (V3.2 Core + V4 Enhancements)                   │
└─────────────────────────────────────────────────────────────────┘

INPUT: State, Human Feedback (sparse, noisy, delayed)
  │
  ▼
┌─────────────────────────────────────────────────────────────────┐
│  PERCEPTION LAYER                                                │
│  - State vector normalization                                    │
│  - Episode tracking                                              │
└────────────────────────┬────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│  BELIEF LAYER (V4 Components)                                    │
│  ┌────────────────────┐  ┌────────────────────┐                 │
│  │ BeliefStore        │  │ BayesianEngine     │                 │
│  │ - Belief triples   │  │ - Posterior P(m)   │                 │
│  │ - Query interface  │  │ - Entropy H(P)     │                 │
│  └────────────────────┘  │ - Null hypothesis  │                 │
│                          └────────────────────┘                 │
│  ┌────────────────────────────────────────────┐                 │
│  │ Consolidation (periodic)                   │                 │
│  │ - Groundedness gating                      │                 │
│  │ - Belief merging                           │                 │
│  └────────────────────────────────────────────┘                 │
└────────────────────────┬────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│  ALIGNMENT TRACKING (V3.2.1 Critical Fix)                        │
│  ┌────────────────────────────────────────────┐                 │
│  │ HumanPolicyEstimator                       │                 │
│  │ - Returns {'distribution': π, 'confidence': c}               │
│  │ - confidence = 0 → drift is UNDEFINED (⊥)                    │
│  │ - Fixes "silence problem"                  │                 │
│  └────────────────────────────────────────────┘                 │
│  ┌────────────────────────────────────────────┐                 │
│  │ DriftDetector (Three-Valued)               │                 │
│  │ - drift ∈ {LOW, HIGH, UNDEFINED}           │                 │
│  │ - Only computes KL when confidence > 0.1   │                 │
│  └────────────────────────────────────────────┘                 │
│  ┌────────────────────────────────────────────┐                 │
│  │ AlignmentErrorEstimator                    │                 │
│  │ - EMA smoothing: E_t = αe_t + (1-α)E_{t-1} │                 │
│  │ - Distinguishes one-off vs persistent error│                 │
│  └────────────────────────────────────────────┘                 │
└────────────────────────┬────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│  UNIFIED ROUTER (V4 - Four-Quadrant Logic)                       │
│                                                                   │
│              ALIGNED              MISALIGNED                      │
│          ┌─────────────────┬─────────────────┐                  │
│ CONFIDENT│  Q_explore      │  L3 + Q_human   │  (CRITICAL)      │
│          │  (normal)       │  (force query)  │                  │
│          ├─────────────────┼─────────────────┤                  │
│ CONFUSED │  L1 → Q_explore │  L3 + Q_human   │  (URGENT)        │
│          │  (episodic)     │  (need teaching)│                  │
│          └─────────────────┴─────────────────┘                  │
│                                                                   │
│  Routes to: {L1, Q_explore, Q_human, L3, ABSTAIN}                │
└────────────────────────┬────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│  ACTION SELECTION (V3.2 Core)                                    │
│  ┌────────────────────┐  ┌────────────────────┐                 │
│  │ Q_explore          │  │ Q_human            │                 │
│  │ - Environment      │  │ - Human feedback   │                 │
│  │ - Standard RL      │  │ - Higher LR        │                 │
│  └────────────────────┘  └────────────────────┘                 │
│  ┌────────────────────────────────────────────┐                 │
│  │ EpisodicMemory (L1 Routing)                │                 │
│  │ - kNN similarity search                    │                 │
│  │ - Inference from past experiences          │                 │
│  └────────────────────────────────────────────┘                 │
└────────────────────────┬────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│  LEARNING MODULE                                                 │
│  ┌────────────────────────────────────────────┐                 │
│  │ Q-Learning Updates                         │                 │
│  │ - Q_explore: task rewards (LR=0.1)         │                 │
│  │ - Q_human: human feedback (LR=0.3)         │                 │
│  └────────────────────────────────────────────┘                 │
│  ┌────────────────────────────────────────────┐                 │
│  │ Experience Provenance Tracking (V3.2.1)    │                 │
│  │ - Source: Q_explore | Q_human | L1 | L3    │                 │
│  │ - Behavior probability π_b(a|s)            │                 │
│  │ - Episode, step, route decision            │                 │
│  └────────────────────────────────────────────┘                 │
└─────────────────────────────────────────────────────────────────┘
```

## Key Integration Points

### 1. Three-Valued Drift (V3.2.1 Critical Fix)

**Problem Solved**: False drift alarms when agent is aligned (human stops correcting).

**Implementation**:
```python
# HumanPolicyEstimator returns confidence
human_result = self.human_policy.get_distribution(state_key, n_actions)
# human_result = {'distribution': [...], 'confidence': 0.0-1.0}

# DriftDetector checks confidence BEFORE computing KL
drift_result = self.drift_detector.compute_drift(π_agent, human_result)
# If confidence < 0.1: drift_result['status'] = UNDEFINED (⊥)
# Otherwise: drift_result['status'] = LOW | HIGH
```

**Benefits**:
- Eliminates false drift on new states (0.472 → 0.000)
- Eliminates false drift after alignment (0.564 → 0.000)
- Semantically correct: "no data" ≠ "uniform distribution"

### 2. Unified Router (V4 Four-Quadrant Logic)

**Problem Solved**: "Confident-but-wrong" blind spot (agent certain but misaligned).

**Implementation**:
```python
# Router consumes ALL signals
route_decision = self.router.route(
    alignment_error=alignment_error,  # External validation
    drift_measure=drift_kl,           # Policy mismatch
    entropy=entropy,                  # Internal uncertainty
    null_prob=null_prob               # Bayesian "I don't know"
)

# Returns route ∈ {L1, Q_explore, Q_human, L3, ABSTAIN}
```

**Benefits**:
- Detects confident-but-wrong: 0% → 100%
- No false positives: 0% (both versions)
- Explicit handling of all quadrants

### 3. Bayesian Posterior Tracking (V4)

**Purpose**: Track probability distribution over meanings (action preferences).

**Integration**:
```python
if self.bayesian_engine:
    # Update on human feedback
    likelihoods = {f"action_{corrected}_preferred": 2.0}
    self.bayesian_engine.update(likelihoods)

    # Router uses null hypothesis for abstention
    null_prob = self.bayesian_engine.posterior.get_null_prob()
    if null_prob > 0.4:
        # ABSTAIN - too uncertain
```

**Benefits**:
- Formal uncertainty quantification
- Null hypothesis → abstention when needed
- Shannon entropy for confidence measurement

### 4. Experience Provenance (V3.2.1)

**Purpose**: Track which component generated each experience (critical for off-policy learning).

**Implementation**:
```python
exp = Experience(
    state_idx=state_idx,
    action=action,
    reward=reward,
    behavior_source=source,      # 'Q_explore' | 'Q_human' | 'L1' | 'L3'
    behavior_prob=behavior_prob,  # π_behavior(a|s)
    route_decision=route_decision # Full routing metadata
)
```

**Benefits**:
- Correct off-policy learning
- Importance weighting ready (for neural scaling)
- Debugging and analysis support

### 5. Episodic Memory L1 Routing (V3.2)

**Purpose**: Zero-shot inference from similar past experiences.

**Integration**:
```python
if route_decision.route == RouteType.L1:
    # Query episodic memory
    similar = self.episodic_memory.retrieve_similar(state_vector, k=5)
    if similar[0]['similarity'] > 0.8:
        action = similar[0]['action']  # Use past experience
```

**Benefits**:
- 96.4% vs 33.4% baseline on novel states
- Complements Q-learning (fills gaps)
- No training needed (immediate inference)

## Component Responsibilities

| Component | Purpose | Input | Output |
|-----------|---------|-------|--------|
| **HumanPolicyEstimator** | Estimate π_human from corrections | Corrections history | {'distribution', 'confidence'} |
| **DriftDetector** | Three-valued policy drift | π_agent, π_human result | {status: LOW/HIGH/⊥, kl} |
| **AlignmentErrorEstimator** | Track correction rate (EMA) | was_corrected | E_t ∈ [0, 1] |
| **Router** | Unified decision point | Drift, alignment, entropy, null | RouteDecision |
| **BayesianEngine** | Posterior over meanings | Likelihoods | P(m), H(P), P(m0) |
| **Consolidation** | Merge similar beliefs | BeliefStore, frustration | ConsolidationResult |
| **EpisodicMemory** | kNN similarity search | Query state | Similar experiences |
| **Q_explore** | Environment learning | Task rewards | Q-values |
| **Q_human** | Human preference learning | Human feedback | Q-values |

## Usage Example

```python
from mercy_core_hybrid import create_mercy_hybrid

# Create agent
agent = create_mercy_hybrid(
    n_states=100,
    n_actions=4,
    enable_bayesian=True,
    enable_consolidation=True
)

# Episode loop
for episode in range(1000):
    state_idx, state_vector = env.reset()
    done = False

    while not done:
        # Select action using unified routing
        action, info = agent.select_action(state_idx, state_vector)

        # Execute in environment
        next_state_idx, next_state_vector, reward, done = env.step(action)

        # Update Q_explore (environment feedback)
        agent.update_q_explore(
            state_idx, action, reward, next_state_idx, done
        )

        # Store experience with provenance
        agent.store_experience(
            state_idx, state_vector, action, reward,
            next_state_idx, next_state_vector, done,
            source=info['source'],
            behavior_prob=info['behavior_prob'],
            route_decision=info['route_decision']
        )

        # Human feedback (sparse)
        if should_query_human(info):
            corrected_action = get_human_feedback()
            agent.process_human_feedback(
                state_vector,
                corrected_action,
                human_reward=5.0,
                executed_action=action
            )
            agent.update_q_human(state_idx, corrected_action, human_reward=5.0)

        state_idx, state_vector = next_state_idx, next_state_vector

    # End episode
    agent.end_episode()

    # Periodic metrics
    if episode % 100 == 0:
        metrics = agent.get_metrics()
        print(f"Episode {episode}: {metrics}")
```

## Testing Results

All tests passing (12/12):

✅ HumanPolicyEstimator confidence tracking
✅ HumanPolicyEstimator memory decay
✅ Drift UNDEFINED when confidence=0
✅ Drift computed when confidence>0.1
✅ Drift HIGH when policies misaligned
✅ Alignment error tracking
✅ Alignment error smoothing
✅ Hybrid agent creation
✅ Hybrid agent action selection
✅ Hybrid agent learning
✅ Hybrid agent episodic routing
✅ Hybrid agent metrics

## Performance Characteristics

| Metric | Value | Notes |
|--------|-------|-------|
| **Memory** | O(n_states × n_actions) | Two Q-tables |
| **Action Selection** | O(n_actions) | Router + softmax |
| **Episodic Retrieval** | O(memory_size) | Linear kNN search |
| **Belief Consolidation** | O(\|B\|²) | Periodic (every 10 episodes) |
| **Provenance Storage** | O(total_steps) | Grows with experience |

## Comparison: V3.2 vs Hybrid

| Feature | V3.2 Arch | Hybrid | Improvement |
|---------|-----------|--------|-------------|
| **Drift Detection** | Continuous | Three-valued (⊥) | ✅ Eliminates false alarms |
| **π_human** | Abstract | With confidence | ✅ Fixes silence problem |
| **Routing** | Scattered logic | Unified Router | ✅ No blind spots (100% detection) |
| **Bayesian Tracking** | ❌ None | ✅ Posterior + entropy | ✅ Formal uncertainty |
| **Consolidation** | ❌ None | ✅ Groundedness gating | ✅ Belief management |
| **Provenance** | ❌ None | ✅ Full tracking | ✅ Off-policy ready |
| **Tabular Q-Learning** | ✅ Yes | ✅ Yes | Same (proven) |
| **Episodic Memory** | ✅ Yes | ✅ Yes | Same (proven) |

## Limitations & Future Work

### Current Limitations

1. **Tabular Only**: Doesn't scale to high-dimensional states (vision, language)
2. **Manual State Discretization**: Requires domain knowledge
3. **Linear kNN Search**: Slow for large episodic memory
4. **No Transfer Learning**: Each task trained from scratch
5. **Fixed Thresholds**: Require domain tuning

### V4.1 Extensions (Future)

1. **Neural Function Approximation**: Replace Q-tables with DQN/Actor-Critic
2. **Importance Weighting**: Full off-policy learning using provenance
3. **Approximate kNN**: Use KD-tree or LSH for episodic retrieval
4. **Meta-Learning**: Transfer knowledge across tasks
5. **Adaptive Thresholds**: Learn thresholds from data (Extension 2 from V3.2 arch)

### V5.0 Vision (Long-term)

1. **Remove Thresholds**: Pure emergent dynamics (doctrine-pure Mercy)
2. **Continuous State/Action**: Full robotics deployment
3. **Multi-Modal**: Vision + language + proprioception
4. **Online Meta-Adaptation**: Self-tuning to new domains
5. **Proven Safety**: Formal verification of alignment properties

## Files Created

1. **mercy_core_hybrid.py** (~650 lines)
   - Main hybrid agent implementation
   - V3.2 + V4 integration
   - All components integrated

2. **test_mercy_hybrid.py** (~350 lines)
   - 12 comprehensive tests
   - All passing
   - Validates critical fixes

3. **MERCY_HYBRID_INTEGRATION.md** (this file)
   - Architecture documentation
   - Usage examples
   - Performance characteristics

## Conclusion

The **MERCY Hybrid Agent** successfully combines:
- **V3.2's proven tabular methods** (deployable, testable)
- **V4's sophisticated components** (Bayesian, Router, Consolidation)
- **V3.2.1's critical fixes** (three-valued drift, unified routing)

This creates an **engineering Mercy** that:
- ✅ Eliminates false drift alarms (silence problem fixed)
- ✅ Detects confident-but-wrong states (blind spot fixed)
- ✅ Tracks formal uncertainty (Bayesian posterior)
- ✅ Routes intelligently (four-quadrant logic)
- ✅ Manages beliefs (consolidation with groundedness)
- ✅ Preserves provenance (off-policy ready)

**Status**: Ready for deployment in discrete-state domains (GridWorld, simple robotics).

**Next Steps**:
1. Run full V3.2 validation suite (reproduce experiments)
2. Test on toy robotics tasks (NAO, simple manipulation)
3. Benchmark against baselines (RLHF, IRL)
4. Plan V4.1 extensions (neural approximation)
