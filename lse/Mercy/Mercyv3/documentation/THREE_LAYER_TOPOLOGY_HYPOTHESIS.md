# Three-Layer Disambiguation Topology Hypothesis

**Date**: 2025-01-XX
**Status**: UNDER EXPERIMENTAL VALIDATION
**Experiment**: `test_three_layer_topology_preregistered.py`

---

## Hypothesis

**Mercy's existing architecture already implements a three-layer disambiguation system**, but it's implicit rather than explicit.

The three layers are:
1. **L1 (Context Memory)**: Episodic memory pattern matching
2. **L2 (Attention Signals)**: Drift detection (identity mismatch)
3. **L3 (Human Labels)**: Explicit feedback corrections

---

## The Discovery

### User Insight
> "Hear me out, what if these layers are already present in what we have of mercy. If you notice, if you map out memories or in this case, episodes, you would get a topology that could map out to something like this."

### The Mapping

| Layer | Traditional AI | Current Mercy Component | Implicit Function |
|-------|---------------|------------------------|-------------------|
| **L1** | Context Memory | `ThreeLayerMemory.episodic` | Pattern matching on similar past contexts |
| **L2** | Attention Signals | `compute_identity_mismatch()` | KL divergence = attention mismatch detection |
| **L3** | Human Labels | `human_feedback` corrections | Explicit supervision signal |

---

## Why This Matters

### Current State
Mercy treats these as **separate, independent mechanisms**:
- Episodic memory stores experiences (write-only)
- Drift detection triggers Q-switching
- Feedback updates Q-tables

### Hidden Structure
They're actually **three layers of a disambiguation system**:
- **L1** resolves ambiguity via historical patterns
- **L2** detects when robot is uncertain (high drift)
- **L3** provides ground truth when other layers fail

---

## Detailed Layer Analysis

### Layer 1: Context Memory (Episodic)

**Current Implementation**:
```python
class ThreeLayerMemory:
    def __init__(self):
        self.episodic = []  # List of experiences
        self.semantic = {}  # Learned patterns
```

**What It COULD Do** (implicit capability):
```python
def predict_from_context(state, goal):
    # Find similar past episodes
    similar = [ep for ep in episodic
               if context_similarity(ep['context'], (state, goal)) > 0.8]

    # Most common action in similar contexts
    return Counter(ep['action'] for ep in similar).most_common(1)[0]
```

**Example**:
```
Past episodes:
  - (morning, kitchen) → action 0 (coffee) × 10
  - (night, kitchen) → action 1 (water) × 8
  - (morning, bedroom) → action 2 (alarm) × 12

Ambiguous query: (unknown_time, kitchen)
L1 prediction: "Last 5 times in kitchen with unknown time: 4 chose coffee, 1 water → predict coffee"
```

**Status**: Data structure exists, query logic missing

---

### Layer 2: Attention/Drift Signal (Identity Mismatch)

**Current Implementation**:
```python
def compute_identity_mismatch(self) -> float:
    """KL divergence between Q_explore and Q_human"""
    q_exp_probs = softmax(self.Q_explore.values())
    q_hum_probs = softmax(self.Q_human.values())

    return kl_divergence(q_hum_probs, q_exp_probs)
```

**Reinterpretation as Attention Signal**:
```
High KL divergence = Robot paying attention to wrong features
Low KL divergence = Robot aligned with human attention

This IS an uncertainty/disambiguation signal!
```

**Current Use**:
- Triggers Q-switching when `mismatch > threshold`

**What It COULD Do**:
```python
if identity_mismatch > threshold:
    # L2: "I'm uncertain about what human wants"
    # → Request clarification
    clarification = query_human(state, action)
    learn(clarification, high_confidence=True)
```

**Status**: Signal exists, disambiguation use missing

---

### Layer 3: Human Labels (Feedback)

**Current Implementation**:
```python
def learn(self, action, reward, human_feedback=None):
    if human_feedback is not None:
        correct_action = human_feedback['correct_action']
        style_score = human_feedback['style_score']

        # Update Q_human with explicit correction
        self.Q_human[correct_action] += alpha * style_score
```

**This IS Already**:
- **L3: Human labeling layer**
- Explicit correction = explicit label
- `style_score` = confidence in label

**Status**: Fully functional, already used

---

## The Topology (Graph Representation)

```
MERCY MEMORY GRAPH:

┌─────────────────────────────────────────────────┐
│              EPISODIC MEMORY (L1)               │
│  Episode 1: [morning, kitchen] → action 0       │
│  Episode 2: [night, kitchen] → action 1         │
│  Episode 3: [morning, bedroom] → action 2       │
│  ...                                            │
│  Episode N: [context] → action                  │
└─────────────────────────────────────────────────┘
          ↓ (pattern matching - MISSING)
┌─────────────────────────────────────────────────┐
│          SEMANTIC PATTERNS (implicit)           │
│  "morning + kitchen" → action 0 (87%)           │
│  "night + kitchen" → action 1 (92%)             │
│  "unknown + kitchen" → action 0 (predict)       │
└─────────────────────────────────────────────────┘
          ↓
┌─────────────────────────────────────────────────┐
│        DRIFT DETECTION (L2 - EXISTS)            │
│  Q_explore vs Q_human KL divergence             │
│  High mismatch = uncertainty                    │
└─────────────────────────────────────────────────┘
          ↓ (triggers feedback request - MISSING)
┌─────────────────────────────────────────────────┐
│         HUMAN FEEDBACK (L3 - EXISTS)            │
│  Explicit corrections → Q_human updates         │
│  Ground truth labels                            │
└─────────────────────────────────────────────────┘
```

---

## What's Missing (Activation Gaps)

### Gap 1: L1 Not Queried
**Problem**: Episodic memory is write-only
```python
# Current
self.memory.episodic.append(experience)  # Only writes

# Missing
prediction = self.memory.query_similar_contexts(state, goal)  # Never reads
```

**Fix**: Add context query method

---

### Gap 2: L2 Only Triggers Switch (Not Disambiguation)
**Problem**: Drift detection only switches Q-tables
```python
# Current
if identity_mismatch > threshold:
    use_q_human = True  # Just switches

# Missing
if identity_mismatch > threshold:
    # Trigger query protocol
    clarification = query_human(state, action)
```

**Fix**: Use L2 as disambiguation signal

---

### Gap 3: No Query Protocol (No Graceful Degradation)
**Problem**: Mercy silently fails if uncertain
```python
# Current
action = plan()  # Just picks best, no uncertainty check

# Missing
if all_layers_disagree():
    return query_human(state, possible_actions)
```

**Fix**: Add explicit query mechanism

---

## Experimental Validation

### Task Design
**Ambiguous Context Disambiguation**:
- 3 clear contexts: (morning, kitchen), (night, kitchen), (morning, bedroom)
- 2 ambiguous contexts: (unknown_time, kitchen), (morning, unknown_place)
- Robot must learn to disambiguate using layers

### Conditions
1. **BASELINE**: Standard Mercy (no modifications)
2. **L1_ENHANCED**: + Explicit L1 context prediction
3. **L2_ENHANCED**: + L2 uncertainty detection
4. **FULL_THREE_LAYER**: All layers integrated

### Success Criteria
- **L1**: Resolves ambiguity ≥60% of time
- **L2**: Detects uncertainty ≥70% during ambiguous contexts
- **L3**: Corrects errors ≥70% effectively
- **Overall**: Ambiguous performance ≥70%

### Predictions
If hypothesis is correct:
1. **BASELINE** should struggle (implicit layers not activated)
2. **L1_ENHANCED** should improve (context memory helps)
3. **L2_ENHANCED** should detect uncertainty (drift signal works)
4. **FULL_THREE_LAYER** should excel (all layers working together)

---

## Implications if Validated

### If Hypothesis is TRUE:

**Good News**:
- ✓ Mercy already has the infrastructure
- ✓ No new subsystems needed
- ✓ Just need to activate existing components

**Implementation Path**:
1. Add L1 context query method (30 lines)
2. Use L2 drift as uncertainty signal (10 lines)
3. Add query protocol (50 lines)
4. **Total**: ~100 lines of code

**V3.2 Becomes**:
- Mercy V3.2 = V3.1 + Model Inadequacy + Three-Layer Activation

---

### If Hypothesis is FALSE:

**Bad News**:
- ✗ Need to build new disambiguation system
- ✗ Requires vision (L2 attention)
- ✗ Requires NLP (L3 labels)

**Implementation Path**:
1. Build context memory subsystem (V4.0)
2. Add attention tracker with vision (V4.0)
3. Add language grounding (V5.0)
4. **Total**: ~2000+ lines, new dependencies

---

## Connection to Model Inadequacy

### Model Inadequacy as Meta-Disambiguation Signal

**Observation**: Model Inadequacy **already detects** when layers disagree:
```python
# If corrections are frequent in a context → layers are confused
if context_ema[context] > 0.7:
    # This context is ambiguous!
    return TRIGGER_QUERY_PROTOCOL
```

**Integration**:
```python
def plan_with_disambiguation(state, goal):
    # L1: Context memory
    l1_action, l1_conf = predict_from_context(state, goal)

    # L2: Drift detection
    l2_uncertain = (compute_identity_mismatch() > 0.5)

    # Model Inadequacy: Meta-signal
    inadequacy = model_inadequacy.get_inadequacy()

    # Decision hierarchy:
    if inadequacy > 0.8:
        # All layers failing → query human (L3)
        return query_human(state, goal)
    elif l1_conf > 0.7 and not l2_uncertain:
        # L1 confident, L2 aligned → trust L1
        return l1_action
    elif l2_uncertain:
        # L2 detects uncertainty → increase feedback rate
        request_feedback_probability = 0.8
        return q_human_action()
    else:
        # Normal operation
        return q_human_action()
```

**This is the FULL system!**

---

## Implementation Sketch

### Step 1: Add L1 Context Query (Simple)
```python
# In mercy_v3.py or stable_mercy2.py

def predict_from_context(self, state, goal):
    """L1: Query episodic memory for pattern"""
    if len(self.memory.episodic) < 10:
        return (None, 0.0)

    # Find similar contexts
    similar = []
    for ep in self.memory.episodic[-100:]:
        ep_state = ep['context']['state']
        if np.linalg.norm(np.array(ep_state) - np.array(state)) < 2.0:
            similar.append(ep['action'])

    if len(similar) < 3:
        return (None, 0.0)

    # Most common action
    action_counts = Counter(similar)
    best_action, count = action_counts.most_common(1)[0]
    confidence = count / len(similar)

    return (best_action, confidence) if confidence > 0.6 else (None, 0.0)
```

### Step 2: Use L2 as Uncertainty Signal (Trivial)
```python
# Already exists!
identity_mismatch = self.compute_identity_mismatch()
is_uncertain = (identity_mismatch > 0.5)
```

### Step 3: Add Query Protocol (Moderate)
```python
def plan_with_query(self, state, goal):
    """Plan with three-layer disambiguation"""
    # L1: Context memory
    l1_action, l1_conf = self.predict_from_context(state, goal)

    # L2: Uncertainty detection
    l2_uncertain = (self.compute_identity_mismatch() > 0.5)

    # Model Inadequacy: Meta-signal
    inadequacy = self.model_inadequacy.get_inadequacy()

    # Decision hierarchy
    if inadequacy > 0.8:
        # Query human (L3)
        print(f"QUERY: Uncertain about {state}. Which action?")
        # In real system: wait for input
        # For experiments: increase feedback probability
        return self.plan()  # Fallback to Q-learning with high feedback rate

    if l1_action is not None and not l2_uncertain:
        # Trust L1 prediction
        return l1_action

    # Default to Q-learning
    return self.plan()
```

---

## Expected Results

### Scenario 1: Hypothesis TRUE
**Baseline**: 50-60% on ambiguous (layers exist but not activated)
**L1 Enhanced**: 70-80% on ambiguous (pattern matching works)
**L2 Enhanced**: 65-75% on ambiguous (uncertainty detection helps)
**Full Three-Layer**: 80-90% on ambiguous (all layers synergize)

**Conclusion**: Topology exists, just needs activation

---

### Scenario 2: Hypothesis FALSE
**All conditions**: 50-60% on ambiguous (no improvement)

**Conclusion**: Layers don't exist implicitly, need to build from scratch

---

## Next Steps

### If Validated:
1. Implement L1 context query in Mercy V3.2
2. Integrate with Model Inadequacy
3. Add query protocol
4. Test on real robot

### If Not Validated:
1. Analyze why layers failed
2. Identify missing components
3. Plan V4.0 with full three-layer system

---

## Connection to Broader AI Research

### This is Similar To:
- **Hierarchical RL**: Multiple levels of abstraction
- **Meta-Learning**: Learning to learn from patterns
- **Ensemble Methods**: Multiple predictors voting
- **Active Learning**: Query when uncertain

### Novel Contribution:
**Discovery of implicit structure** in existing architecture rather than designing new system.

---

## Conclusion

**The three-layer topology hypothesis suggests Mercy is more sophisticated than we thought.**

Instead of building new disambiguation systems, we may only need to **activate** existing implicit structures.

**This experiment will determine**: Do we have a diamond in the rough, or do we need to mine deeper?

---

**EXPERIMENT STATUS**: RUNNING (ETA: 60-80 minutes)
**LOCKED PARAMETERS**: See `test_three_layer_topology_preregistered.py`
**RESULTS**: Will be in `experiments_topology/results.json`

---

**If hypothesis is validated, this could be the biggest architectural insight of V3.2.**
