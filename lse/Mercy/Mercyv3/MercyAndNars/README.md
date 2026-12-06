# MERCY-NarsLite Integration

Bidirectional feedback loop between reinforcement learning (MERCY) and symbolic reasoning (NarsLite).

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     NarsLite Belief Store                    │
│  ┌────────────┐  ┌────────────┐  ┌────────────┐             │
│  │   Facts    │  │   Goals    │  │Preferences │             │
│  │  (code)    │  │  (user)    │  │  (MERCY)   │ ← Sync      │
│  └────────────┘  └────────────┘  └────────────┘             │
└───────────────────────────┬─────────────────────────────────┘
                            │
                            ▼ Query
┌─────────────────────────────────────────────────────────────┐
│                   Inference Engine                           │
│  Generates suggestions using rules + beliefs                 │
└───────────────────────────┬─────────────────────────────────┘
                            │
                            ▼ Suggestion
┌─────────────────────────────────────────────────────────────┐
│                     User Interaction                         │
│  User: accept / reject / edit                                │
└───────────────────────────┬─────────────────────────────────┘
                            │
                            ▼ FeedbackEvent
┌─────────────────────────────────────────────────────────────┐
│                   MERCY Connector                            │
│  • Session inhibition (UX throttling)                        │
│  • Feedback routing to MERCY                                 │
└───────────────────────────┬─────────────────────────────────┘
                            │
                            ▼ update_q_human()
┌─────────────────────────────────────────────────────────────┐
│                    MERCY Agent                               │
│  • Q-learning with eligibility traces                        │
│  • Episodic memory aggregation                               │
│  • Calibrated preference extraction                          │
└─────────────────────────────────────────────────────────────┘
```

## Key Design Decisions

### 1. Calibrated Confidence (Not Raw Q-values)

**Problem**: Q_human values are in arbitrary reward scale.

**Solution**: Use rank-based or gap-based calibration:
- **Rank-based**: Top preference gets 0.9, bottom gets 0.1, linear interpolation
- **Gap-based**: Confidence reflects preference strength gaps (recommended)

```python
calibrator = ConfidenceCalibrator(method="gap_based")
preferences = calibrator.calibrate_from_episodic(
    episodic_outcomes=mercy.episodic_memory.outcomes,
    semantic_mapper=robot_arm_semantic_mapper,
    threshold=0.6
)
```

### 2. Episodic Aggregation (Not State-Action Iteration)

**Problem**: Iterating all state-action pairs (100 × 10 = 1000 lookups) is slow and most are zero.

**Solution**: Aggregate from episodic memory with semantic labels:

```python
# BAD: O(n_states × n_actions)
for state_idx in range(n_states):
    for action in range(n_actions):
        # ... most are zero anyway

# GOOD: O(episodic_memory_size)
for outcome in episodic_memory.outcomes:
    semantic = semantic_mapper(action, state_vector)
    # ... aggregate by semantic label
```

### 3. Session-Scope Inhibition (UX Layer, Not Learning)

**Critical separation**:
- **Session inhibition** = UX feature (don't annoy user)
- **MERCY learning** = background process (always active)

```python
# Record feedback updates BOTH session state AND MERCY
connector.record_feedback(event)

# Session state: throttle suggestions (3 strikes)
if connector.should_show_suggestion(rule_name):
    show_to_user()

# MERCY: always learns, even when suppressed
# Q_human is updated regardless of inhibition
```

### 4. Predicate-Aware Conflict Resolution

**Problem**: Numeric priority alone doesn't handle reality vs preferences.

**Solution**: ConflictMatrix with predicate policies:

```python
# IMMUTABLE predicates: CODE_ANALYSIS wins
"imports", "defines_function", "has_error"  # Reality

# MUTABLE predicates: MERCY/USER_CORRECTION wins
"prefers", "wants", "avoids", "style"  # Preferences
```

**Example**:
```python
# Code says: file:app.py imports flask (CODE_ANALYSIS)
# MERCY says: user avoids flask (MERCY)
# Resolution: BOTH coexist (different predicates)

# Code says: file:app.py imports flask (CODE_ANALYSIS)
# User says: file:app.py imports flask (USER_CORRECTION, conf=0)
# Resolution: USER wins (explicit removal)
```

## Components

### Data Structures ([data_structures.py](data_structures.py))
- `Belief`: Core knowledge unit (subject-predicate-object)
- `BeliefType`: FACT, GOAL, PREFERENCE, INFERRED
- `BeliefSource`: Priority hierarchy (INFERRED < CODE < MERCY < USER)
- `SessionState`: Per-session rule inhibition tracking
- `FeedbackEvent`: User reactions (accept/reject/edit)

### ConfidenceCalibrator ([confidence_calibrator.py](confidence_calibrator.py))
- Converts Q_human values to [0, 1] confidence
- `rank_based`: Linear interpolation by rank
- `gap_based`: Confidence reflects preference strength (recommended)

### ConflictMatrix ([conflict_matrix.py](conflict_matrix.py))
- Predicate-aware conflict resolution
- IMMUTABLE predicates: CODE beats preferences
- MUTABLE predicates: Preferences beat code patterns
- Numeric priority as fallback

### BeliefStore ([belief_store.py](belief_store.py))
- Fast queries via inverted indices
- Conflict resolution via ConflictMatrix
- Eviction with priority preservation
- File-based invalidation for code beliefs

### MercyConnector ([mercy_connector.py](mercy_connector.py))
- Bidirectional bridge: MERCY ↔ NarsLite
- Preference sync (MERCY → BeliefStore)
- Feedback routing (User → MERCY)
- Session-scope inhibition (UX throttling)

### MercyExtensions ([mercy_extensions.py](mercy_extensions.py))
- `MercyWithPreferences`: Wrapper adding preference extraction
- `create_mercy_with_preferences()`: Factory function
- Semantic mappers: Domain-specific action → label mapping

## Usage Example

```python
from MercyAndNars import (
    create_mercy_with_preferences,
    BeliefStore,
    MercyConnector,
    SessionState,
    robot_arm_semantic_mapper,
    FeedbackEvent,
)

# 1. Create MERCY with preference extraction
mercy = create_mercy_with_preferences(
    n_states=100,
    n_actions=10,
    semantic_mapper=robot_arm_semantic_mapper,
    calibration_method="gap_based"
)

# 2. Setup integration
store = BeliefStore()
session = SessionState()
connector = MercyConnector(
    belief_store=store,
    mercy_agent=mercy,
    session_state=session
)

# 3. Training loop
for episode in range(1000):
    state_vector = env.reset()
    state_idx = discretize(state_vector)

    # MERCY selects action
    action, info = mercy.select_action(state_idx, state_vector)

    # Execute
    next_state, task_reward, done, step_info = env.step(action)

    # Update MERCY
    mercy.update_q_explore(state_idx, action, task_reward, next_state_idx, done)

    # Human feedback
    if human.should_give_feedback():
        preference_reward = human.evaluate(step_info)

        # Route through connector
        event = FeedbackEvent(
            event_type="accept" if preference_reward > 0 else "reject",
            suggestion_id=f"action_{episode}_{action}",
            context={
                "state_idx": state_idx,
                "action": action,
                "source_rule": "default_policy"
            }
        )
        connector.record_feedback(event)

    # Store experience
    mercy.store_experience(
        state_vector=state_vector,
        action=action,
        task_reward=task_reward,
        preference_reward=preference_reward,
        success=done
    )

# 4. Sync preferences periodically
if connector.should_sync():
    imported = connector.sync_preferences(threshold=0.6)
    print(f"Imported {imported} preferences")

# 5. Query beliefs
preferences = store.query(subject="user", predicate="prefers")
for pref in preferences:
    print(f"user prefers {pref.object} (confidence={pref.confidence:.2f})")
```

## Testing

Run integration tests:

```bash
cd MercyAndNars
python test_integration.py
```

Tests cover:
1. Basic preference extraction with calibration
2. ConflictMatrix resolution scenarios
3. Full integration loop (MERCY → Connector → BeliefStore)
4. Session inhibition (3 strikes rule)
5. MERCY learning despite inhibition

## Performance Characteristics

| Operation | Complexity | Notes |
|-----------|-----------|-------|
| Preference extraction | O(E) | E = episodic memory size (~1000) |
| Belief query | O(1) | Inverted indices |
| Conflict resolution | O(1) | Simple predicate check + priority |
| Feedback routing | O(1) | Buffered, batch flush |
| Preference sync | O(P) | P = number of preferences (~10) |

## Extension Points

### Custom Semantic Mappers

Define domain-specific action → label mappings:

```python
def my_semantic_mapper(action: int, state_vector) -> str:
    if action == 0:
        return "conservative"
    elif action == 1:
        return "aggressive"
    else:
        return f"strategy_{action}"

mercy = create_mercy_with_preferences(
    n_states=100,
    n_actions=10,
    semantic_mapper=my_semantic_mapper
)
```

### Custom Conflict Policies

Register new predicates:

```python
from MercyAndNars import ConflictMatrix

# Add immutable predicate
ConflictMatrix.add_immutable_predicate("uses_library")

# Add mutable predicate
ConflictMatrix.add_mutable_predicate("coding_style")
```

## Design Principles

1. **Reality > Guesses**: Code analysis (CODE_ANALYSIS) beats inference (INFERRED) for immutable predicates
2. **Preferences > Patterns**: MERCY/USER_CORRECTION beats code patterns for mutable predicates
3. **Calibration Required**: Never use raw Q-values as confidence
4. **Semantic Aggregation**: Group by meaning, not state-action indices
5. **Separation of Concerns**: UX throttling ≠ learning updates

## Differences from NarsLite v0.5 Spec

This implementation focuses on the MERCY integration layer. Missing components (implemented separately):
- CodeGraph Adapter (AST parsing)
- LLM Bridge (prompt enrichment)
- Inference Engine (rule matching)
- CLI/IDE Plugin (user interface)

These are intentionally separate to maintain modularity.

## License

MIT

## Contributors

- MERCY: Dual Q-learning with eligibility traces
- NarsLite: Symbolic reasoning with beliefs
- Integration: Calibrated confidence + predicate-aware conflicts
