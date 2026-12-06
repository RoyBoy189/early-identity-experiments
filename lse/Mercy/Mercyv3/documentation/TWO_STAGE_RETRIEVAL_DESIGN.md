# Two-Stage Retrieval Architecture for High-Dimensional Memory

**Version**: V3.2+
**Author**: Research extension to MERCY V3.2
**Status**: Design specification

---

## Overview

This document specifies a **two-stage retrieval architecture** for episodic memory in high-dimensional state spaces (20-40 dimensions for humanoid robots).

**Key Innovation**: Replaces simple Euclidean nearest-neighbor with:
1. **Stage 1**: Fast candidate retrieval (kNN in cosine space)
2. **Stage 2**: Precision filtering (quantile threshold + oracle checks)
3. **Promotion**: Recurrence-based consolidation to limit-point memory
4. **Override**: Salience-based immediate promotion for critical events

**Solves**:
- Curse of dimensionality in high-D state spaces
- L1 layer breakdown (Euclidean distance fails in 40D)
- Memory management (episodic → limit-point consolidation)
- Critical event capture (salience override for rare important states)

---

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                    INCOMING STATE                            │
│                    s = [40D joint state]                     │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│  STAGE 1: CANDIDATE RETRIEVAL (Fast, Broad)                 │
│                                                               │
│  • kNN in cosine similarity space (k = 20-50)                │
│  • Uses approximate NN (FAISS, Annoy)                        │
│  • O(log n) search in 3000-entry episodic memory             │
│  • Returns: candidates = [c1, c2, ..., c50]                  │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│  STAGE 2: PRECISION FILTERING (Slow, Narrow)                │
│                                                               │
│  • Quantile threshold: Accept top 10% (similarity > 0.9)     │
│  • Oracle checks:                                             │
│    - Joint limit compatibility                                │
│    - Task relevance (same goal?)                              │
│    - Temporal proximity (recent?)                             │
│  • Returns: matches = [m1, m2, ..., m3] (0-5 matches)        │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ├─── No matches? ───> L2 UNCERTAINTY
                         │                      (high entropy)
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│  L1 PREDICTION: Aggregate matched actions                    │
│                                                               │
│  • Weighted vote by similarity                                │
│  • Confidence = agreement among top matches                   │
│  • Return: (predicted_action, confidence)                     │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│  MEMORY PROMOTION (Background Process)                       │
│                                                               │
│  Recurrence-based:                                            │
│  • If retrieval_count > threshold (e.g., 5):                 │
│    → Promote to LIMIT-POINT MEMORY (100 entries)             │
│                                                               │
│  Salience override:                                           │
│  • If drift > 0.8 AND human_corrected AND novelty > 0.7:     │
│    → Immediate promotion (skip recurrence requirement)        │
│                                                               │
│  Eviction:                                                    │
│  • Episodic: FIFO or least-retrieved-first                   │
│  • Limit-point: Never evict (permanent)                       │
└─────────────────────────────────────────────────────────────┘
```

---

## Component Specifications

### 1. Stage 1: Candidate Retrieval

**Purpose**: Fast, broad search to narrow 3000 entries → 20-50 candidates

**Algorithm**: Approximate nearest neighbors in cosine similarity space

**Implementation Options**:

#### Option A: FAISS (Facebook AI Similarity Search)
```python
import faiss
import numpy as np

class CandidateRetriever:
    def __init__(self, dim=40, k=50):
        self.dim = dim
        self.k = k
        # IndexFlatIP = inner product (cosine similarity if normalized)
        self.index = faiss.IndexFlatIP(dim)
        self.memory_states = []  # Store original states for reference

    def add_to_index(self, state, memory_entry):
        """Add state to searchable index."""
        # Normalize for cosine similarity
        state_norm = state / np.linalg.norm(state)
        self.index.add(state_norm.reshape(1, -1))
        self.memory_states.append(memory_entry)

    def retrieve_candidates(self, query_state):
        """Fast kNN retrieval."""
        query_norm = query_state / np.linalg.norm(query_state)
        similarities, indices = self.index.search(query_norm.reshape(1, -1), self.k)

        candidates = []
        for sim, idx in zip(similarities[0], indices[0]):
            if idx == -1:  # No more neighbors
                break
            candidates.append({
                'memory_entry': self.memory_states[idx],
                'similarity': sim,
                'index': idx
            })

        return candidates
```

**Complexity**:
- Add: O(1) for flat index, O(log n) for IVF index
- Search: O(k × d) for flat, O(log n) for approximate

**Pros**:
- Industry standard (used by Meta, Google)
- GPU support (fast on CUDA)
- Multiple index types (flat, IVF, HNSW)

**Cons**:
- Requires C++ library (installation overhead)
- Overkill for 3000 entries (flat index is fine)

---

#### Option B: Scikit-learn NearestNeighbors (Simpler)
```python
from sklearn.neighbors import NearestNeighbors
import numpy as np

class CandidateRetriever:
    def __init__(self, dim=40, k=50):
        self.k = k
        # metric='cosine' for cosine distance (1 - cosine similarity)
        self.nn = NearestNeighbors(n_neighbors=k, metric='cosine', algorithm='ball_tree')
        self.memory_states = []
        self.fitted = False

    def add_to_index(self, state, memory_entry):
        """Add state to memory."""
        self.memory_states.append({
            'state': state,
            'entry': memory_entry
        })
        self.fitted = False  # Need to refit

    def retrieve_candidates(self, query_state):
        """kNN retrieval with lazy refit."""
        if not self.fitted or len(self.memory_states) < self.k:
            # Rebuild index
            states = np.array([m['state'] for m in self.memory_states])
            self.nn.fit(states)
            self.fitted = True

        distances, indices = self.nn.kneighbors([query_state])

        candidates = []
        for dist, idx in zip(distances[0], indices[0]):
            similarity = 1 - dist  # Convert cosine distance to similarity
            candidates.append({
                'memory_entry': self.memory_states[idx]['entry'],
                'similarity': similarity,
                'index': idx
            })

        return candidates
```

**Complexity**:
- Add: O(1) append, O(n log n) when refit needed
- Search: O(log n) with ball_tree

**Pros**:
- Pure Python, no dependencies
- Good enough for 3000 entries
- Easy to understand and debug

**Cons**:
- Must refit entire index when adding entries
- Slower than FAISS for large datasets

**Recommendation**: **Use sklearn for prototype, migrate to FAISS if speed becomes issue**

---

### 2. Stage 2: Precision Filtering

**Purpose**: Filter 20-50 candidates → 0-5 high-quality matches

**Components**:
1. **Quantile threshold**: Accept only top X% similarity
2. **Oracle checks**: Domain-specific validation
3. **Recency bias**: Prefer recent experiences

```python
class PrecisionFilter:
    def __init__(self, quantile=0.9, min_similarity=0.7):
        self.quantile = quantile
        self.min_similarity = min_similarity

    def filter_candidates(self, candidates, query_state, query_goal):
        """Apply precision filtering to candidates."""

        # Step 1: Quantile threshold
        if len(candidates) == 0:
            return []

        similarities = [c['similarity'] for c in candidates]
        threshold = np.percentile(similarities, self.quantile * 100)
        threshold = max(threshold, self.min_similarity)  # Floor

        filtered = [c for c in candidates if c['similarity'] >= threshold]

        # Step 2: Oracle checks
        matches = []
        for candidate in filtered:
            entry = candidate['memory_entry']

            # Check 1: Joint limit compatibility
            if not self._check_joint_limits(entry['state']):
                continue

            # Check 2: Task relevance (same goal?)
            if entry['goal'] != query_goal:
                continue

            # Check 3: Temporal proximity (prefer recent)
            age_penalty = self._compute_age_penalty(entry['timestamp'])
            candidate['similarity'] *= age_penalty

            matches.append(candidate)

        # Sort by adjusted similarity
        matches.sort(key=lambda x: x['similarity'], reverse=True)

        return matches[:5]  # Return top 5 at most

    def _check_joint_limits(self, state):
        """Oracle check: Are joint angles physically valid?"""
        # Example for humanoid joints (customize per robot)
        joint_limits = [
            (-180, 180),  # Base yaw
            (-90, 90),    # Shoulder pitch
            (-180, 0),    # Shoulder roll
            (0, 140),     # Elbow
            # ... etc for all joints
        ]

        for angle, (min_lim, max_lim) in zip(state[:len(joint_limits)], joint_limits):
            if angle < min_lim or angle > max_lim:
                return False
        return True

    def _compute_age_penalty(self, timestamp, decay=0.95):
        """Exponential decay: prefer recent memories."""
        age = time.time() - timestamp
        return decay ** (age / 60)  # Decay per minute
```

**Key Design Decisions**:

1. **Quantile vs. Fixed Threshold**:
   - Quantile: Adapts to distribution (if all similarities low, still returns top candidates)
   - Fixed: Absolute quality bar (can return 0 matches if all below threshold)
   - **Recommendation**: Use BOTH (quantile with floor: `max(percentile(0.9), 0.7)`)

2. **Oracle Checks**:
   - Joint limits: Prevents physically impossible states
   - Task relevance: Ensures context matches (reaching vs. walking)
   - Recency: Prefers recent experiences (environment may be non-stationary)

3. **Return Limit**:
   - Top 5 matches maximum
   - Prevents aggregation over too many diverse states
   - Forces high precision

---

### 3. L1 Prediction from Matches

**Purpose**: Aggregate matched actions into single prediction with confidence

```python
class L1Predictor:
    def __init__(self, min_confidence=0.6):
        self.min_confidence = min_confidence

    def predict(self, matches):
        """Aggregate matches into action prediction."""

        if len(matches) == 0:
            return None, 0.0  # No prediction, zero confidence

        # Weighted vote by similarity
        actions = [m['memory_entry']['action'] for m in matches]
        weights = [m['similarity'] for m in matches]

        # Count votes per action
        from collections import Counter
        weighted_votes = {}
        for action, weight in zip(actions, weights):
            weighted_votes[action] = weighted_votes.get(action, 0) + weight

        # Winner
        predicted_action = max(weighted_votes, key=weighted_votes.get)
        total_weight = sum(weights)
        confidence = weighted_votes[predicted_action] / total_weight

        # Confidence threshold
        if confidence < self.min_confidence:
            return None, confidence  # Prediction too uncertain

        return predicted_action, confidence
```

**Confidence Interpretation**:
- `confidence = 1.0`: All matches agree (unanimous)
- `confidence = 0.6`: 60% of similarity-weighted votes agree (bare majority)
- `confidence < 0.6`: No consensus → reject prediction

**Integration with L2 Uncertainty**:
```python
def plan_with_three_layers(state, goal):
    """Three-layer disambiguation logic."""

    # Stage 1: Retrieve candidates
    candidates = retriever.retrieve_candidates(state)

    # Stage 2: Filter to matches
    matches = filter.filter_candidates(candidates, state, goal)

    # L1: Episodic prediction
    predicted_action, confidence = predictor.predict(matches)

    if predicted_action is not None and confidence > 0.6:
        return predicted_action, 'L1'  # Use episodic memory

    # L2: Check uncertainty
    entropy = compute_entropy(q_values)
    if entropy > 0.8 or len(matches) == 0:
        # High uncertainty → request human feedback
        return None, 'L3_REQUEST'

    # L3: Q-learning fallback
    return argmax(q_values), 'Q_LEARNING'
```

---

### 4. Memory Promotion System

**Purpose**: Consolidate important memories from episodic → limit-point

#### 4.1 Recurrence-Based Promotion

**Concept**: States that are **repeatedly retrieved** are important

```python
class MemoryPromotion:
    def __init__(self, retrieval_threshold=5):
        self.retrieval_counts = {}  # memory_id -> count
        self.retrieval_threshold = retrieval_threshold
        self.limit_point_memory = []  # Permanent storage (max 100)

    def record_retrieval(self, memory_id):
        """Increment retrieval count."""
        self.retrieval_counts[memory_id] = self.retrieval_counts.get(memory_id, 0) + 1

        if self.retrieval_counts[memory_id] >= self.retrieval_threshold:
            self._promote_to_limit_point(memory_id)

    def _promote_to_limit_point(self, memory_id):
        """Move episodic entry to permanent limit-point memory."""
        entry = episodic_memory.get(memory_id)

        if len(self.limit_point_memory) < 100:
            self.limit_point_memory.append(entry)
            print(f"Promoted memory {memory_id} (retrieved {self.retrieval_counts[memory_id]} times)")
        else:
            # Limit-point full: Replace least-important entry
            # (Could use LRU, or keep all - design choice)
            pass
```

**Why Retrieval Count Measures Importance**:
1. **Frequent states**: High-traffic areas (e.g., home position, common waypoints)
2. **Generalizable states**: Similar to many queries (useful for inference)
3. **Stable policies**: Repeatedly retrieved → action is consistent

**Threshold tuning**:
- `threshold = 3`: Aggressive promotion (many limit-points)
- `threshold = 10`: Conservative (only truly important states)
- **Recommendation**: Start with 5, monitor promotion rate

---

#### 4.2 Salience Override

**Concept**: Critical events bypass recurrence requirement

```python
def should_promote_immediately(entry):
    """Salience check: bypass recurrence for critical events."""

    # Criterion 1: High drift (misalignment)
    high_drift = entry['drift'] > 0.8

    # Criterion 2: Human intervened
    human_corrected = entry['human_feedback'] is not None

    # Criterion 3: Novelty (rare state)
    novelty = compute_novelty(entry['state'])  # How different from all memories?
    high_novelty = novelty > 0.7

    # Criterion 4: Safety event (near-fall, collision)
    safety_critical = entry.get('safety_override', False)

    # Promote if ANY critical condition
    return (high_drift and human_corrected) or safety_critical or high_novelty
```

**Use Cases for Immediate Promotion**:
1. **Near-miss**: Robot almost fell, human corrected → remember forever
2. **Rare context**: Novel situation unlikely to recur naturally
3. **High-stakes correction**: Human intervened with strong signal (drift > 0.8)

**Why This Beats V3.0 Scars**:
- V3.0: Promoted based on LAP (TD error) → 99.7% false alarms
- V3.2: Removed scars entirely → loses critical events
- **This approach**: Explicit salience criteria → captures real exceptions

---

### 5. Eviction Policies

**Episodic Memory** (3000 entries, temporary):
- **Default**: FIFO (first in, first out)
- **Better**: LRU (least recently used)
- **Best**: Least-retrieved-first (keep high-retrieval entries longer)

```python
def evict_from_episodic(episodic_memory, retrieval_counts):
    """Remove least-important entry when capacity reached."""

    # Sort by retrieval count (ascending)
    entries_by_importance = sorted(
        episodic_memory.items(),
        key=lambda x: retrieval_counts.get(x[0], 0)
    )

    # Evict least-retrieved
    victim_id, victim_entry = entries_by_importance[0]
    del episodic_memory[victim_id]
    print(f"Evicted memory {victim_id} (retrieved {retrieval_counts.get(victim_id, 0)} times)")
```

**Limit-Point Memory** (100 entries, permanent):
- **Default**: Never evict
- **If full**: Replace lowest-salience entry (but prioritize recurrence > salience)

---

## Performance Analysis

### Computational Complexity

| Operation | Stage 1 (FAISS) | Stage 2 (Filter) | Total |
|-----------|-----------------|------------------|-------|
| **Query** | O(log n) | O(k) | O(log n + k) |
| **Add** | O(1) | O(1) | O(1) |
| **Memory** | O(n × d) | O(k) | O(n × d) |

**Comparison to Euclidean kNN**:
- Old: O(n × d) per query (linear scan)
- New: O(log n + k) per query
- **Speedup**: ~100x for n=3000, d=40

---

### Memory Footprint

**Episodic Memory** (3000 entries × 40D states):
- State vectors: 3000 × 40 × 8 bytes = 960 KB
- FAISS index: ~1 MB
- Metadata: ~500 KB
- **Total**: ~2.5 MB (negligible)

**Limit-Point Memory** (100 entries):
- ~100 KB (negligible)

**Retrieval Counts** (dict):
- ~50 KB (negligible)

**Total Memory**: <3 MB (easily fits in RAM)

---

## Integration with Existing V3.2 Architecture

### Modified Three-Layer Topology

**Before (V3.2)**:
```python
# L1: Episodic nearest neighbor (Euclidean)
similar = episodic_memory.find_nearest(state, threshold=0.6)  # Fails in 40D
```

**After (V3.2+)**:
```python
# L1: Two-stage retrieval (cosine + filtering)
candidates = retriever.retrieve_candidates(state)  # Stage 1: Fast kNN
matches = filter.filter_candidates(candidates, state, goal)  # Stage 2: Precision
action, confidence = predictor.predict(matches)  # L1 prediction
```

---

### Changes to Memory Storage

**Current V3.2**:
- Episodic memory (3000 soft, 5000 hard)
- SPM (self-pattern model)
- ~~Scars~~ (removed)

**Proposed V3.2+**:
- **Episodic memory** (3000 soft, 5000 hard) - unchanged capacity
  - Now indexed with FAISS for fast cosine search
  - Track retrieval counts for promotion

- **Limit-point memory** (100 entries) - NEW
  - Promoted from episodic via recurrence OR salience
  - Permanent storage, never evicted
  - Searched first (before episodic)

- **SPM** (self-pattern model) - unchanged

---

### Search Order

```python
def query_memory(state, goal):
    """Search limit-point first, then episodic."""

    # 1. Check limit-point memory (100 entries, fast)
    lp_matches = search_limit_point(state, goal)
    if len(lp_matches) > 0:
        return lp_matches, 'limit-point'

    # 2. Two-stage retrieval from episodic (3000 entries)
    candidates = retriever.retrieve_candidates(state)
    matches = filter.filter_candidates(candidates, state, goal)

    # 3. Record retrievals for promotion
    for match in matches:
        promotion.record_retrieval(match['memory_id'])

    return matches, 'episodic'
```

---

## Experimental Validation Plan

### Hypothesis 1: Cosine > Euclidean in High Dims

**Test**: Compare retrieval quality in 40D humanoid state space

**Metrics**:
- Precision@5: Of top 5 matches, how many lead to same action?
- Recall: What fraction of truly similar states are retrieved?
- Distance concentration: Ratio of max/min distances (lower = better discrimination)

**Expected**:
- Euclidean: Distance concentration > 1.5 (poor discrimination)
- Cosine: Distance concentration < 1.2 (good discrimination)

---

### Hypothesis 2: Two-Stage > Single-Stage

**Test**: Compare two-stage filtering vs. direct kNN

**Metrics**:
- False positive rate: Matches that lead to wrong action
- False negative rate: Missed matches that would have been correct
- Inference accuracy: L1 prediction correctness

**Expected**:
- Single-stage kNN: 40-50% accuracy (noise from bad neighbors)
- Two-stage: 80-90% accuracy (filtering removes noise)

---

### Hypothesis 3: Recurrence Captures Importance

**Test**: Compare recurrence-based promotion vs. random

**Metrics**:
- Limit-point hit rate: How often is query answered by limit-point?
- Memory efficiency: Limit-point accuracy vs. episodic accuracy
- Coverage: What fraction of state space is covered by 100 limit-points?

**Expected**:
- Recurrence-based: 60-70% hit rate (high-traffic states promoted)
- Random: 10-20% hit rate (luck-based)

---

### Hypothesis 4: Salience Override Catches Critical Events

**Test**: Inject rare safety-critical events (near-fall, collision)

**Metrics**:
- Capture rate: Fraction of critical events promoted to limit-point
- False alarm rate: Fraction of non-critical events promoted

**Expected**:
- Salience override: 90%+ capture, <5% false alarms
- Recurrence-only: <20% capture (rare events not retrieved often)

---

## Implementation Checklist

### Phase 1: Core Retrieval (Week 1)
- [ ] Implement `CandidateRetriever` with sklearn NearestNeighbors
- [ ] Test cosine similarity on 40D states
- [ ] Benchmark query speed (should be <5ms for 3000 entries)

### Phase 2: Precision Filtering (Week 1)
- [ ] Implement `PrecisionFilter` with quantile threshold
- [ ] Add oracle checks (joint limits, task relevance)
- [ ] Validate filter quality on toy dataset

### Phase 3: Promotion System (Week 2)
- [ ] Implement `MemoryPromotion` with retrieval counting
- [ ] Add salience override logic
- [ ] Test promotion on simulated episodic memory

### Phase 4: Integration (Week 2)
- [ ] Replace Euclidean L1 with two-stage retrieval
- [ ] Add limit-point memory to architecture
- [ ] Update search order (limit-point → episodic)

### Phase 5: Validation (Week 3-4)
- [ ] Run Hypothesis 1-4 experiments
- [ ] Compare to V3.2 baseline (Euclidean)
- [ ] Document performance improvements

---

## Open Questions

### Q1: How to tune quantile threshold?

**Options**:
1. Fixed (e.g., 90th percentile)
2. Adaptive (increase threshold when many candidates, decrease when few)
3. Learned (meta-learning to optimize retrieval quality)

**Recommendation**: Start fixed (90%), make adaptive if needed

---

### Q2: Should limit-points be searched with same two-stage process?

**Current design**: Search limit-points separately (before episodic)

**Alternative**: Merge limit-point + episodic into single index

**Trade-off**:
- Separate: Faster (100 entries easy to scan), but complicates code
- Merged: Cleaner code, but slightly slower

**Recommendation**: Keep separate for now (simpler logic)

---

### Q3: What if recurrence and salience disagree?

**Example**:
- High-retrieval state (recurrence → promote)
- But low drift, no human feedback (salience → don't promote)

**Options**:
1. OR logic: Promote if EITHER recurrence OR salience (current design)
2. AND logic: Promote ONLY if BOTH
3. Weighted score: `score = w1 * recurrence + w2 * salience`

**Recommendation**: Use OR (current design) - catches both frequent AND critical

---

### Q4: How to handle limit-point overflow?

**Scenario**: Limit-point memory full (100 entries), new promotion needed

**Options**:
1. **Reject new**: Keep original 100 (conservative)
2. **Replace lowest-salience**: Evict entry with lowest drift+correction score
3. **Replace lowest-recurrence**: Evict entry retrieved least often
4. **Expand capacity**: Increase to 200 entries

**Recommendation**: Option 2 (replace lowest-salience) - salience overrides are rarer/more important

---

## Conclusion

This two-stage retrieval architecture is a **significant improvement** over V3.2's Euclidean nearest-neighbor:

1. ✅ **Solves curse of dimensionality**: Cosine similarity discriminates better in 40D
2. ✅ **Adaptive memory management**: Recurrence-based promotion is elegant
3. ✅ **Captures critical events**: Salience override fixes V3.2's scar removal
4. ✅ **Research contribution**: Novel combination of cosine kNN + promotion + salience

**Effort**: 2-4 weeks to implement and validate

**Impact**: Makes L1 layer work in high-dimensional spaces (humanoid state)

**Next steps**:
1. Implement Phase 1-2 (retrieval + filtering)
2. Validate on PyBullet humanoid reaching task
3. Compare to V3.2 baseline in ablation study
