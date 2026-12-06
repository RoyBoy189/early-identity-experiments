"""
Long-Term Memory System for Mercy + Claire.

Memory Layers:
1. Working Memory: Last N turns (session-local, already in conversation history)
2. Episodic Memory: Important events with timestamps (what happened)
3. Semantic Memory: Distilled facts/preferences (what we know)
4. Personality Memory: Claire's traits/identity (already in personality_state.json)

Design Principles:
- Mercy is the gatekeeper: only verified items get persisted
- No raw private data stored
- No unverified speculation stored as fact
- Provenance tracked for all items
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any, Set
from enum import Enum
from pathlib import Path
import json
import time
import uuid
from datetime import datetime


# =============================================================================
# Memory Types and Status
# =============================================================================

class MemoryType(Enum):
    """Type of memory item."""
    # Episodic - events that happened
    EVENT = "event"                    # Something that occurred
    CORRECTION = "correction"          # User corrected the system
    SUCCESS = "success"                # Solution that worked
    FAILURE = "failure"                # Approach that failed
    SESSION_SUMMARY = "session_summary"  # High-level session summary

    # Semantic - facts and knowledge
    FACT = "fact"                      # Verified factual information
    PREFERENCE = "preference"          # User preference
    GOAL = "goal"                      # User's recurring goal
    DEFINITION = "definition"          # Term/concept definition
    RELATIONSHIP = "relationship"      # Entity relationship


class VerificationStatus(Enum):
    """How this memory item was verified."""
    USER_CONFIRMED = "user_confirmed"    # User explicitly confirmed
    MERCY_VERIFIED = "mercy_verified"    # Mercy verified against beliefs
    INFERRED = "inferred"                # Inferred from patterns (lower confidence)
    UNVERIFIED = "unverified"            # Not yet verified


VERIFICATION_RANK = {
    VerificationStatus.UNVERIFIED: 0,
    VerificationStatus.INFERRED: 1,
    VerificationStatus.MERCY_VERIFIED: 2,
    VerificationStatus.USER_CONFIRMED: 3,
}


class ConflictStatus(Enum):
    """Status when memory conflicts with current beliefs."""
    NO_CONFLICT = "no_conflict"
    NEEDS_CHECK = "needs_check"          # Conflict detected, needs verification
    SUPERSEDED = "superseded"            # Replaced by newer information
    RETRACTED = "retracted"              # Explicitly marked as wrong


# =============================================================================
# Memory Schema
# =============================================================================

@dataclass
class MemoryItem:
    """
    Core memory item schema.

    Fields:
        id: Unique identifier
        type: MemoryType (episodic vs semantic)
        content: The actual memory content
        tags: Context tags for retrieval
        confidence: 0.0-1.0, reflects verification status
        source: Where this came from
        timestamp: When created
        session_id: Which session created this
        verification: How it was verified
        conflict_status: Current conflict status
        last_accessed: When last retrieved
        access_count: How many times retrieved
        last_confirmed: When last confirmed still valid
        provenance: Chain of evidence
        metadata: Additional type-specific data
    """
    # Core identity
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    type: MemoryType = MemoryType.FACT

    # Content
    content: str = ""
    tags: Set[str] = field(default_factory=set)

    # Confidence and verification
    confidence: float = 0.5
    source: str = "system"              # "user", "mercy", "claire", "system"
    verification: VerificationStatus = VerificationStatus.UNVERIFIED
    conflict_status: ConflictStatus = ConflictStatus.NO_CONFLICT

    # Timestamps
    timestamp: float = field(default_factory=time.time)
    last_accessed: float = field(default_factory=time.time)
    last_confirmed: Optional[float] = None

    # Session tracking
    session_id: Optional[str] = None
    turn_number: Optional[int] = None

    # Usage stats
    access_count: int = 0
    usefulness_score: float = 0.5       # Was this memory helpful when retrieved?

    # Provenance chain
    provenance: List[Dict] = field(default_factory=list)

    # Type-specific metadata
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "type": self.type.value,
            "content": self.content,
            "tags": list(self.tags),
            "confidence": self.confidence,
            "source": self.source,
            "verification": self.verification.value,
            "conflict_status": self.conflict_status.value,
            "timestamp": self.timestamp,
            "last_accessed": self.last_accessed,
            "last_confirmed": self.last_confirmed,
            "session_id": self.session_id,
            "turn_number": self.turn_number,
            "access_count": self.access_count,
            "usefulness_score": self.usefulness_score,
            "provenance": self.provenance,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "MemoryItem":
        return cls(
            id=data.get("id", str(uuid.uuid4())[:12]),
            type=MemoryType(data.get("type", "fact")),
            content=data.get("content", ""),
            tags=set(data.get("tags", [])),
            confidence=data.get("confidence", 0.5),
            source=data.get("source", "system"),
            verification=VerificationStatus(data.get("verification", "unverified")),
            conflict_status=ConflictStatus(data.get("conflict_status", "no_conflict")),
            timestamp=data.get("timestamp", time.time()),
            last_accessed=data.get("last_accessed", time.time()),
            last_confirmed=data.get("last_confirmed"),
            session_id=data.get("session_id"),
            turn_number=data.get("turn_number"),
            access_count=data.get("access_count", 0),
            usefulness_score=data.get("usefulness_score", 0.5),
            provenance=data.get("provenance", []),
            metadata=data.get("metadata", {}),
        )


# =============================================================================
# Memory Store Configuration
# =============================================================================

@dataclass
class MemoryConfig:
    """Configuration for the memory system."""
    # Storage
    storage_path: Path = Path("./memory_store.json")

    # Capacity limits per layer
    max_episodic: int = 500
    max_semantic: int = 200
    max_working_turns: int = 20

    # Retrieval settings
    retrieval_top_k: int = 5
    min_confidence_for_retrieval: float = 0.3

    # Decay settings
    confidence_decay_rate: float = 0.01      # Per day
    access_decay_rate: float = 0.005         # Per day since last access

    # Verification thresholds
    auto_verify_confidence: float = 0.8      # Auto-verify if above this
    needs_check_threshold: float = 0.4       # Mark needs_check if below

    # Summarization
    summarize_every_n_turns: int = 15

    # Write policies
    store_corrections: bool = True
    store_preferences: bool = True
    store_successes: bool = True
    store_goals: bool = True


DEFAULT_MEMORY_CONFIG = MemoryConfig()


# =============================================================================
# Memory Store
# =============================================================================

class LongTermMemory:
    """
    Long-term memory store for Mercy + Claire.

    Manages episodic and semantic memories with:
    - Write policies (what to store)
    - Retrieval gating (conflict detection)
    - Decay and pruning
    - Summarization
    """

    def __init__(self, config: MemoryConfig = DEFAULT_MEMORY_CONFIG):
        self.config = config

        # Separate stores for each type
        self._episodic: List[MemoryItem] = []
        self._semantic: List[MemoryItem] = []

        # Index by tags for fast retrieval
        self._tag_index: Dict[str, Set[str]] = {}  # tag -> set of memory IDs

        # Stats
        self._stats = {
            "total_writes": 0,
            "total_retrievals": 0,
            "useful_retrievals": 0,
            "conflicts_detected": 0,
        }

        # Load if exists
        if config.storage_path.exists():
            self.load()

    # =========================================================================
    # Write Operations
    # =========================================================================

    def store(
        self,
        content: str,
        memory_type: MemoryType,
        tags: Set[str],
        source: str = "system",
        confidence: float = 0.5,
        verification: VerificationStatus = VerificationStatus.UNVERIFIED,
        session_id: Optional[str] = None,
        turn_number: Optional[int] = None,
        metadata: Optional[Dict] = None,
    ) -> Optional[MemoryItem]:
        """
        Store a new memory item.

        Returns the stored item, or None if rejected by write policy.
        """
        # Apply write policies
        if not self._should_store(content, memory_type, confidence):
            return None

        # Check for duplicates
        existing = self._find_similar(content, tags)
        if existing:
            # Update existing rather than duplicate
            existing.confidence = max(existing.confidence, confidence)
            existing.last_confirmed = time.time()
            existing.access_count += 1
            if VERIFICATION_RANK.get(verification, 0) > VERIFICATION_RANK.get(existing.verification, 0):
                existing.verification = verification
            return existing

        # Create new item
        item = MemoryItem(
            type=memory_type,
            content=content,
            tags=tags,
            confidence=confidence,
            source=source,
            verification=verification,
            session_id=session_id,
            turn_number=turn_number,
            metadata=metadata or {},
            provenance=[{
                "action": "created",
                "timestamp": time.time(),
                "source": source,
                "session_id": session_id,
            }],
        )

        # Add to appropriate store
        if memory_type in (MemoryType.EVENT, MemoryType.CORRECTION,
                          MemoryType.SUCCESS, MemoryType.FAILURE,
                          MemoryType.SESSION_SUMMARY):
            self._episodic.append(item)
            self._prune_episodic()
        else:
            self._semantic.append(item)
            self._prune_semantic()

        # Update index
        for tag in tags:
            if tag not in self._tag_index:
                self._tag_index[tag] = set()
            self._tag_index[tag].add(item.id)

        self._stats["total_writes"] += 1
        return item

    def _should_store(
        self,
        content: str,
        memory_type: MemoryType,
        confidence: float,
    ) -> bool:
        """Apply write policies to decide if we should store this."""
        # Never store empty content
        if not content or not content.strip():
            return False

        # Never store very low confidence items
        if confidence < 0.2:
            return False

        # Type-specific policies
        if memory_type == MemoryType.CORRECTION:
            return self.config.store_corrections
        if memory_type == MemoryType.PREFERENCE:
            return self.config.store_preferences
        if memory_type == MemoryType.SUCCESS:
            return self.config.store_successes
        if memory_type == MemoryType.GOAL:
            return self.config.store_goals

        return True

    def _find_similar(
        self,
        content: str,
        tags: Set[str],
    ) -> Optional[MemoryItem]:
        """Find existing similar memory item."""
        content_lower = content.lower().strip()

        # Check both stores
        for item in self._episodic + self._semantic:
            # Exact match
            if item.content.lower().strip() == content_lower:
                return item

            # High tag overlap + similar length = likely duplicate
            if tags and item.tags:
                tag_overlap = len(tags & item.tags) / max(len(tags), len(item.tags))
                len_ratio = min(len(content), len(item.content)) / max(len(content), len(item.content))
                if tag_overlap > 0.7 and len_ratio > 0.8:
                    # Check content similarity (simple)
                    if content_lower[:50] == item.content.lower()[:50]:
                        return item

        return None

    # =========================================================================
    # Retrieval Operations
    # =========================================================================

    def retrieve(
        self,
        query: Optional[str] = None,
        tags: Optional[Set[str]] = None,
        memory_types: Optional[List[MemoryType]] = None,
        min_confidence: Optional[float] = None,
        limit: Optional[int] = None,
        check_conflicts: bool = True,
        belief_store: Optional[Any] = None,
    ) -> List[MemoryItem]:
        """
        Retrieve relevant memory items.

        Args:
            query: Text query for relevance matching
            tags: Filter by tags
            memory_types: Filter by memory type
            min_confidence: Minimum confidence threshold
            limit: Max items to return
            check_conflicts: If True, check against belief store
            belief_store: BeliefStore for conflict checking

        Returns:
            List of MemoryItems, scored by relevance * confidence
        """
        min_conf = min_confidence or self.config.min_confidence_for_retrieval
        max_items = limit or self.config.retrieval_top_k

        candidates = []

        # Gather candidates from both stores
        for item in self._episodic + self._semantic:
            # Filter by type
            if memory_types and item.type not in memory_types:
                continue

            # Filter by confidence
            if item.confidence < min_conf:
                continue

            # Filter by tags
            if tags and not (tags & item.tags):
                continue

            # Score by relevance
            score = self._compute_relevance(item, query, tags)
            score *= self._verification_weight(item.verification)
            candidates.append((score, item))

        # Sort by score descending
        candidates.sort(key=lambda x: x[0], reverse=True)

        # Take top-k
        results = []
        for score, item in candidates[:max_items]:
            # Check for conflicts with belief store
            if check_conflicts and belief_store:
                conflict = self._check_conflict(item, belief_store)
                if conflict:
                    item.conflict_status = ConflictStatus.NEEDS_CHECK
                    self._stats["conflicts_detected"] += 1

            # Update access stats
            item.last_accessed = time.time()
            item.access_count += 1

            results.append(item)

        self._stats["total_retrievals"] += 1
        return results

    def _compute_relevance(
        self,
        item: MemoryItem,
        query: Optional[str],
        tags: Optional[Set[str]],
    ) -> float:
        """Compute relevance score for an item."""
        score = item.confidence

        # Tag overlap boost
        if tags and item.tags:
            tag_overlap = len(tags & item.tags) / len(tags)
            score *= (1.0 + tag_overlap * 0.5)

        # Recency boost (items from last 24h get boost)
        age_hours = (time.time() - item.timestamp) / 3600
        if age_hours < 24:
            score *= (1.0 + (24 - age_hours) / 48)

        # Usefulness history boost
        if item.access_count > 0:
            score *= (1.0 + item.usefulness_score * 0.3)

        # Query relevance (simple keyword match)
        if query:
            query_words = set(query.lower().split())
            content_words = set(item.content.lower().split())
            word_overlap = len(query_words & content_words)
            if word_overlap > 0:
                score *= (1.0 + word_overlap * 0.2)

        return score

    def _verification_weight(self, status: VerificationStatus) -> float:
        """Weight retrieval by verification strength."""
        weights = {
            VerificationStatus.USER_CONFIRMED: 1.2,
            VerificationStatus.MERCY_VERIFIED: 1.1,
            VerificationStatus.INFERRED: 1.0,
            VerificationStatus.UNVERIFIED: 0.9,
        }
        return weights.get(status, 1.0)

    def _check_conflict(
        self,
        item: MemoryItem,
        belief_store: Any,
    ) -> bool:
        """Check if memory item conflicts with current beliefs."""
        if hasattr(belief_store, "check_conflict"):
            try:
                return bool(belief_store.check_conflict(item.content, item.tags))
            except Exception:
                return False

        if hasattr(belief_store, "find_conflicts"):
            try:
                conflicts = belief_store.find_conflicts(item.content, item.tags)
                return bool(conflicts)
            except Exception:
                return False

        return False

    # =========================================================================
    # Maintenance Operations
    # =========================================================================

    def decay_confidence(self) -> None:
        """Apply time-based confidence decay to all items."""
        now = time.time()
        day_in_seconds = 86400

        for item in self._episodic + self._semantic:
            # Days since creation
            age_days = (now - item.timestamp) / day_in_seconds

            # Days since last access
            access_age_days = (now - item.last_accessed) / day_in_seconds

            # Apply decay
            decay = (age_days * self.config.confidence_decay_rate +
                    access_age_days * self.config.access_decay_rate)

            item.confidence = max(0.1, item.confidence - decay)

    def _prune_episodic(self) -> None:
        """Prune episodic memory if over capacity."""
        if len(self._episodic) <= self.config.max_episodic:
            return

        # Sort by confidence * recency, keep top N
        self._episodic.sort(
            key=lambda x: x.confidence * (1.0 / max(1, time.time() - x.timestamp)),
            reverse=True
        )

        # Remove items from index
        for item in self._episodic[self.config.max_episodic:]:
            for tag in item.tags:
                if tag in self._tag_index:
                    self._tag_index[tag].discard(item.id)

        self._episodic = self._episodic[:self.config.max_episodic]

    def _prune_semantic(self) -> None:
        """Prune semantic memory if over capacity."""
        if len(self._semantic) <= self.config.max_semantic:
            return

        # Sort by confidence * usefulness, keep top N
        self._semantic.sort(
            key=lambda x: x.confidence * x.usefulness_score,
            reverse=True
        )

        for item in self._semantic[self.config.max_semantic:]:
            for tag in item.tags:
                if tag in self._tag_index:
                    self._tag_index[tag].discard(item.id)

        self._semantic = self._semantic[:self.config.max_semantic]

    def mark_useful(self, memory_id: str, useful: bool = True) -> None:
        """Mark a retrieved memory as useful or not."""
        for item in self._episodic + self._semantic:
            if item.id == memory_id:
                # EMA update of usefulness
                delta = 1.0 if useful else 0.0
                item.usefulness_score = 0.9 * item.usefulness_score + 0.1 * delta

                if useful:
                    self._stats["useful_retrievals"] += 1
                return

    # =========================================================================
    # Summarization
    # =========================================================================

    def generate_session_summary(
        self,
        session_id: str,
        llm_fn: Optional[callable] = None,
    ) -> Optional[MemoryItem]:
        """
        Generate a summary of the current session.

        Args:
            session_id: Session to summarize
            llm_fn: Optional LLM function for generating summary

        Returns:
            MemoryItem containing the session summary
        """
        # Gather session memories
        session_items = [
            item for item in self._episodic
            if item.session_id == session_id
        ]

        if not session_items:
            return None

        # Build summary (simple version without LLM)
        corrections = [i for i in session_items if i.type == MemoryType.CORRECTION]
        successes = [i for i in session_items if i.type == MemoryType.SUCCESS]

        summary_parts = []
        if corrections:
            summary_parts.append(f"Corrections: {len(corrections)}")
        if successes:
            summary_parts.append(f"Successful solutions: {len(successes)}")

        # Extract key topics from tags
        all_tags = set()
        for item in session_items:
            all_tags.update(item.tags)
        if all_tags:
            summary_parts.append(f"Topics: {', '.join(list(all_tags)[:5])}")

        summary_content = "; ".join(summary_parts) if summary_parts else "Session with no notable events"

        # Store as session summary
        return self.store(
            content=summary_content,
            memory_type=MemoryType.SESSION_SUMMARY,
            tags=all_tags,
            source="system",
            confidence=0.7,
            verification=VerificationStatus.INFERRED,
            session_id=session_id,
            metadata={
                "item_count": len(session_items),
                "correction_count": len(corrections),
                "success_count": len(successes),
            },
        )

    # =========================================================================
    # Persistence
    # =========================================================================

    def save(self) -> None:
        """Save memory to disk."""
        data = {
            "episodic": [item.to_dict() for item in self._episodic],
            "semantic": [item.to_dict() for item in self._semantic],
            "stats": self._stats,
            "saved_at": time.time(),
        }

        self.config.storage_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.config.storage_path, "w") as f:
            json.dump(data, f, indent=2)

    def load(self) -> None:
        """Load memory from disk."""
        if not self.config.storage_path.exists():
            return

        with open(self.config.storage_path) as f:
            data = json.load(f)

        self._episodic = [MemoryItem.from_dict(d) for d in data.get("episodic", [])]
        self._semantic = [MemoryItem.from_dict(d) for d in data.get("semantic", [])]
        self._stats = data.get("stats", self._stats)

        # Rebuild tag index
        self._tag_index = {}
        for item in self._episodic + self._semantic:
            for tag in item.tags:
                if tag not in self._tag_index:
                    self._tag_index[tag] = set()
                self._tag_index[tag].add(item.id)

    def get_stats(self) -> Dict:
        """Get memory statistics."""
        return {
            **self._stats,
            "episodic_count": len(self._episodic),
            "semantic_count": len(self._semantic),
            "total_tags": len(self._tag_index),
            "usefulness_rate": (
                self._stats["useful_retrievals"] / max(1, self._stats["total_retrievals"])
            ),
        }


# =============================================================================
# Memory Extractor (Mercy Integration Point)
# =============================================================================

class MemoryExtractor:
    """
    Extracts memory candidates from conversations.

    This is the integration point where Mercy decides what to store.
    """

    def __init__(self, belief_store: Optional[Any] = None):
        self.belief_store = belief_store

    def extract_from_turn(
        self,
        query: str,
        response: str,
        context_tags: Set[str],
        session_id: str,
        turn_number: int,
        user_feedback: Optional[str] = None,
        was_corrected: bool = False,
        was_successful: bool = False,
    ) -> List[Dict]:
        """
        Extract memory candidates from a conversation turn.

        Returns list of dicts with:
        - content: str
        - type: MemoryType
        - tags: Set[str]
        - confidence: float
        - verification: VerificationStatus
        """
        candidates = []

        # Extract user correction
        if was_corrected and user_feedback:
            candidates.append({
                "content": f"User correction: {user_feedback}",
                "type": MemoryType.CORRECTION,
                "tags": context_tags | {"correction"},
                "confidence": 0.9,  # High confidence - user said it
                "verification": VerificationStatus.USER_CONFIRMED,
            })

        # Extract successful solution
        if was_successful:
            candidates.append({
                "content": f"Successful approach for: {query[:100]}",
                "type": MemoryType.SUCCESS,
                "tags": context_tags | {"success"},
                "confidence": 0.7,
                "verification": VerificationStatus.INFERRED,
            })

        # Extract preferences from query patterns
        preference = self._detect_preference(query)
        if preference:
            candidates.append({
                "content": preference,
                "type": MemoryType.PREFERENCE,
                "tags": {"preference"} | context_tags,
                "confidence": 0.6,
                "verification": VerificationStatus.INFERRED,
            })

        # Extract recurring goals
        goal = self._detect_goal(query)
        if goal:
            candidates.append({
                "content": goal,
                "type": MemoryType.GOAL,
                "tags": {"goal"} | context_tags,
                "confidence": 0.5,
                "verification": VerificationStatus.INFERRED,
            })

        return candidates

    def _detect_preference(self, query: str) -> Optional[str]:
        """Detect user preference from query."""
        query_lower = query.lower()

        # Style preferences
        if "prefer" in query_lower or "like it when" in query_lower:
            return f"User preference detected: {query[:100]}"

        # Format preferences
        if any(p in query_lower for p in ["shorter", "longer", "more detail", "less detail"]):
            return f"Format preference: {query[:50]}"

        return None

    def _detect_goal(self, query: str) -> Optional[str]:
        """Detect recurring goal from query."""
        query_lower = query.lower()

        # Goal indicators
        if any(g in query_lower for g in ["i want to", "i need to", "help me", "trying to"]):
            return f"User goal: {query[:100]}"

        return None

    def verify_candidates(
        self,
        candidates: List[Dict],
    ) -> List[Dict]:
        """
        Verify memory candidates against belief store.

        Returns candidates that pass verification.
        """
        verified = []

        for candidate in candidates:
            # Already user-confirmed = pass
            if candidate["verification"] == VerificationStatus.USER_CONFIRMED:
                verified.append(candidate)
                continue

            # Check against belief store if available
            if self.belief_store:
                # Simplified check - real implementation would query beliefs
                conflicts = False  # self._check_belief_conflict(candidate)
                if not conflicts:
                    verified.append(candidate)
            else:
                # No belief store = pass through
                verified.append(candidate)

        return verified


# =============================================================================
# Integration with Unified Agent
# =============================================================================

def create_memory_enhanced_brief(
    query: str,
    context_tags: Set[str],
    memory: LongTermMemory,
    belief_store: Optional[Any] = None,
) -> Dict:
    """
    Create a brief with memory context for generation.

    This is the read path: retrieve relevant memories and
    include them in the brief for the LLM.
    """
    # Retrieve relevant memories
    memories = memory.retrieve(
        query=query,
        tags=context_tags,
        limit=5,
        check_conflicts=True,
        belief_store=belief_store,
    )

    # Build memory summary
    memory_context = []

    for item in memories:
        prefix = ""
        if item.conflict_status == ConflictStatus.NEEDS_CHECK:
            prefix = "[NEEDS VERIFICATION] "

        memory_context.append({
            "id": item.id,
            "content": prefix + item.content,
            "type": item.type.value,
            "confidence": item.confidence,
            "source": item.source,
        })

    return {
        "query": query,
        "context_tags": list(context_tags),
        "memory_context": memory_context,
        "memory_count": len(memories),
    }


# =============================================================================
# Factory
# =============================================================================

def create_long_term_memory(
    storage_path: str = "./memory_store.json",
    **config_kwargs,
) -> LongTermMemory:
    """Create a long-term memory instance."""
    config = MemoryConfig(
        storage_path=Path(storage_path),
        **config_kwargs,
    )
    return LongTermMemory(config)
