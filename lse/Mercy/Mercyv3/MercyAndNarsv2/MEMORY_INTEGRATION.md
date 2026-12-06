# Long-Term Memory Integration Points

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                        User Query                                │
└─────────────────────────┬───────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│                    MEMORY READ PATH                              │
│  1. Retrieve relevant episodic + semantic memories               │
│  2. Check for conflicts with current beliefs                     │
│  3. Mark "needs_check" items                                     │
│  4. Include memory summary in brief                              │
└─────────────────────────┬───────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│               MERCY (Generate Brief + Verify)                    │
│  - CreativeBrief now includes memory_context                     │
│  - Verification considers memory conflicts                       │
└─────────────────────────┬───────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│               CLAIRE (Generate Candidates)                       │
│  - Prompt includes relevant memories                             │
│  - Avoids contradicting verified facts                           │
└─────────────────────────┬───────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│                    Final Response                                │
└─────────────────────────┬───────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│                   MEMORY WRITE PATH                              │
│  1. MemoryExtractor identifies candidates                        │
│  2. Mercy verifies against belief store                          │
│  3. Only verified items get persisted                            │
│  4. Every N turns: generate session summary                      │
└─────────────────────────────────────────────────────────────────┘
```

## Integration Points

### 1. UnifiedAgent Integration

```python
# unified_claire_mercy.py changes

class UnifiedAgent:
    def __init__(self, ...):
        # ADD: Long-term memory
        self.memory = LongTermMemory(config.memory_config)
        self.memory_extractor = MemoryExtractor(self.belief_store)
        self._turn_since_summary = 0

    def respond(self, query, ...):
        # READ PATH: Retrieve memories before generation
        memory_brief = create_memory_enhanced_brief(
            query=query,
            context_tags=context_tags,
            memory=self.memory,
            belief_store=self.belief_store,
        )

        # Include in Claire's generation prompt
        # ... existing generation code ...

        # WRITE PATH: Extract and store after response
        self._process_memory_write(query, response, context_tags)

        return response

    def _process_memory_write(self, query, response, context_tags):
        # Extract candidates
        candidates = self.memory_extractor.extract_from_turn(
            query=query,
            response=response.text,
            context_tags=context_tags,
            session_id=self.session_id,
            turn_number=self.turn_count,
        )

        # Verify and store
        verified = self.memory_extractor.verify_candidates(candidates)
        for item in verified:
            self.memory.store(
                content=item["content"],
                memory_type=item["type"],
                tags=item["tags"],
                confidence=item["confidence"],
                verification=item["verification"],
                session_id=self.session_id,
                turn_number=self.turn_count,
            )

        # Periodic summarization
        self._turn_since_summary += 1
        if self._turn_since_summary >= self.config.summarize_every_n_turns:
            self.memory.generate_session_summary(self.session_id)
            self._turn_since_summary = 0

        # Save
        self.memory.save()
```

### 2. CreativeBrief Extension

```python
# claire_interface.py changes

@dataclass
class CreativeBrief:
    # ... existing fields ...

    # ADD: Memory context
    memory_context: List[Dict] = field(default_factory=list)
    memory_warnings: List[str] = field(default_factory=list)  # needs_check items
```

### 3. Prompt Builder Extension

```python
# In Claire's _build_generation_prompt

def _build_generation_prompt(self, brief, hints):
    parts = []

    # ADD: Memory context section
    if brief.memory_context:
        memory_parts = []
        for mem in brief.memory_context[:3]:  # Top 3 most relevant
            if mem.get("type") == "preference":
                memory_parts.append(f"User preference: {mem['content']}")
            elif mem.get("type") == "fact":
                memory_parts.append(f"Known fact: {mem['content']}")
            elif mem.get("type") == "correction":
                memory_parts.append(f"Previous correction: {mem['content']}")

        if memory_parts:
            parts.append("Relevant context from memory:")
            parts.extend(memory_parts)

    # ADD: Warnings for needs_check items
    if brief.memory_warnings:
        parts.append("Note: Some related information needs verification")

    # ... rest of existing prompt building ...
```

### 4. User Feedback Integration

```python
# UnifiedAgent.user_feedback extension

def user_feedback(self, reaction: str):
    # Existing personality feedback...
    deltas = self.personality.apply_feedback(feedback)

    # ADD: Store correction in memory
    if self._last_response:
        self.memory.store(
            content=f"User feedback on response: {reaction}",
            memory_type=MemoryType.CORRECTION,
            tags=self._last_context_tags | {"user_feedback"},
            confidence=0.9,
            verification=VerificationStatus.USER_CONFIRMED,
            session_id=self.session_id,
        )

    return deltas
```

### 5. Belief Store Sync

```python
# Periodic sync between memory and belief store

def sync_memory_to_beliefs(memory: LongTermMemory, belief_store: BeliefStore):
    """Promote high-confidence semantic memories to beliefs."""
    for item in memory._semantic:
        if (item.confidence > 0.8 and
            item.verification == VerificationStatus.USER_CONFIRMED):
            # Create belief from memory
            belief_store.add(
                subject=extract_subject(item.content),
                predicate="is",
                object=extract_object(item.content),
                source=BeliefSource.USER,
                confidence=item.confidence,
            )
```

## Memory Write Policies

| Event Type | Store? | Memory Type | Confidence | Verification |
|------------|--------|-------------|------------|--------------|
| User correction | Yes | CORRECTION | 0.9 | USER_CONFIRMED |
| Solution worked | Yes | SUCCESS | 0.7 | INFERRED |
| User states preference | Yes | PREFERENCE | 0.8 | USER_CONFIRMED |
| Detected preference | Maybe | PREFERENCE | 0.5 | INFERRED |
| User states goal | Yes | GOAL | 0.8 | USER_CONFIRMED |
| Detected goal | Maybe | GOAL | 0.4 | INFERRED |
| Verified fact | Yes | FACT | 0.7+ | MERCY_VERIFIED |
| Speculation | **No** | - | - | - |
| Private data | **No** | - | - | - |
| Transient chat | **No** | - | - | - |

## Retrieval Gating

```
When retrieving memory:

1. Score by: relevance × confidence × recency_boost × usefulness_history

2. For each retrieved item:
   - Query belief store for related beliefs
   - If conflict detected → mark "needs_check"
   - If "needs_check" → include warning in prompt, don't assert as fact

3. In prompt:
   - VERIFIED items: "Known: {content}"
   - NEEDS_CHECK items: "Previously noted (verify): {content}"
   - Never present unverified as fact
```

## Evaluation Metrics

Track these to verify memory is helping:

1. **Repeated Question Rate**: Does user ask same thing twice?
   - Before memory: baseline
   - After memory: should decrease

2. **Speculation-as-Fact Rate**: How often does speculation get stored?
   - Target: 0%
   - Check: All stored items have verification != UNVERIFIED

3. **Memory Usefulness Rate**: Retrieved memories that were actually helpful
   - Track via `mark_useful()` calls
   - Target: >50%

4. **Conflict Detection Rate**: How often retrieved memories conflict
   - High rate might indicate stale data
   - Trigger more aggressive decay

## File Changes Summary

| File | Changes |
|------|---------|
| `long_term_memory.py` | NEW - Core memory system |
| `unified_claire_mercy.py` | Add memory integration |
| `claire_interface.py` | Add memory_context to CreativeBrief |
| `mercy_core_hybrid.py` | Add memory to MercyWithClaire |

## Implementation Order

1. **Phase 1**: Schema + persistence (done in `long_term_memory.py`)
2. **Phase 2**: Write flow (MemoryExtractor → verify → store)
3. **Phase 3**: Read flow (retrieve → inject into brief)
4. **Phase 4**: Summarization (can defer to post-MVP)
5. **Phase 5**: Evaluation dashboard
