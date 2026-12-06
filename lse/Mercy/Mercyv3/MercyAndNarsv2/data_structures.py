"""
MERCY V4 Data Structures

Core type definitions for the MERCY V4 system, including:
- Belief system components
- Mathematical concept grounding
- Symbol lifecycle management
- Pattern recognition and compression

Based on MERCY_V4_Complete.txt sections 1.1-1.3
"""

import time
from dataclasses import dataclass, field
from typing import Optional, Set, Dict, Any, List
from enum import Enum, IntEnum


# ═══════════════════════════════════════════════════════════════════════════
# ENUMS AND TYPE DEFINITIONS
# ═══════════════════════════════════════════════════════════════════════════


class BeliefSource(IntEnum):
    """
    Source precedence for conflict resolution (lattice ordering).

    Higher values win conflicts. Forms a bounded lattice:
    - Top (⊤): USER_CORRECTION - always wins
    - Bottom (⊥): PROTO_SYMBOL - lowest confidence

    Lattice operations:
    - Join (∨): max(source_a, source_b) - winner in conflict
    - Meet (∧): min(source_a, source_b) - common lower bound
    """
    PROTO_SYMBOL = 10       # Unnamed patterns, not yet promoted
    INFERRED = 40           # Derived by inference rules
    CODE_ANALYSIS = 60      # Parsed from actual code (immutable predicates)
    OBSERVED = 80           # Direct observation, grounding results
    MERCY = 90              # Learned preferences from MERCY agent
    USER_CORRECTION = 100   # Explicit user corrections (highest authority)

    @classmethod
    def resolve_conflict(cls, source_a: 'BeliefSource', source_b: 'BeliefSource') -> 'BeliefSource':
        """Lattice join operation: return higher precedence source."""
        return max(source_a, source_b)


# Precedence dictionary for backward compatibility
BELIEF_SOURCE_PRECEDENCE = {
    BeliefSource.PROTO_SYMBOL: 10,
    BeliefSource.INFERRED: 40,
    BeliefSource.CODE_ANALYSIS: 60,
    BeliefSource.OBSERVED: 80,
    BeliefSource.MERCY: 90,
    BeliefSource.USER_CORRECTION: 100,
}


class BeliefType(Enum):
    """Classification of belief content."""
    FACT = "fact"                    # code structure, imports
    PREFERENCE = "preference"        # user likes/dislikes
    GOAL = "goal"                   # active objectives
    RULE = "rule"                   # inference rules
    GROUNDING = "grounding"         # math-to-code mappings
    PATTERN = "pattern"             # observed regularities


class ConceptRole(Enum):
    """Role of a mathematical concept in the specification."""
    STATE_VARIABLE = "state_variable"      # P_t, Tr_t, H_t
    PARAMETER = "parameter"                # λ, ε, α
    FUNCTION = "function"                  # BayesianUpdate(), ComputeLikelihoods()
    PROCEDURE = "procedure"                # Inference cycle algorithms
    DATA_STRUCTURE = "data_structure"      # BeliefStore, EpisodicMemory
    CONSTANT = "constant"                  # MAX_BELIEFS, ε_stability
    SET = "set"                           # 𝕊, 𝕄, ℂ, ℱ


class MismatchSeverity(Enum):
    """Severity of schema-code mismatches."""
    CRITICAL = "critical"    # System won't work correctly
    WARNING = "warning"      # Possible issue, needs review
    INFO = "info"           # Suggestion for improvement


class MismatchCategory(Enum):
    """Category of mismatch between spec and code."""
    MISSING_COMPONENT = "missing_component"      # Spec describes, code lacks
    INCORRECT_ALGORITHM = "incorrect_algorithm"  # Code differs from spec
    TYPE_MISMATCH = "type_mismatch"             # Wrong data types
    INVARIANT_VIOLATION = "invariant_violation" # System invariant not enforced
    MISSING_VALIDATION = "missing_validation"   # No checks for constraints


class PatternStatus(Enum):
    """Lifecycle status of a pattern."""
    OBSERVED = "observed"         # Just discovered, collecting evidence
    STABLE = "stable"            # High frequency, consistent
    PROMOTED = "promoted"        # Became a named symbol
    DECAYING = "decaying"        # Usage declining
    ARCHIVED = "archived"        # Removed from active use


# ═══════════════════════════════════════════════════════════════════════════
# CORE BELIEF SYSTEM
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class Belief:
    """
    Atomic unit of knowledge in MERCY.

    Represents a (subject, predicate, object) triple with metadata.
    Forms a set with functional dependency:
    (subject, predicate, object) → (source, confidence, timestamp)

    Invariants:
    - confidence ∈ (0, 1]
    - Each (s, p, o) triple is unique in the belief store
    """
    subject: str                           # e.g., "file:main.py", "user"
    predicate: str                         # e.g., "imports", "prefers"
    object: str                            # e.g., "flask", "async"
    confidence: float = 1.0                # ∈ (0, 1]
    source: BeliefSource = BeliefSource.INFERRED
    belief_type: BeliefType = BeliefType.FACT
    file_path: str = ""                    # For code beliefs
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    use_count: int = 0                     # For eviction policy
    metadata: Dict[str, Any] = field(default_factory=dict)

    def key(self) -> str:
        """Unique key for functional dependency constraint."""
        return f"{self.subject}:{self.predicate}:{self.object}"

    def is_active_goal(self) -> bool:
        """Check if this is an active goal (protected from eviction)."""
        return self.belief_type == BeliefType.GOAL and self.confidence > 0.5

    def is_force_override(self) -> bool:
        """
        Check if this is an explicit force override (Strategy 5).

        Returns True if user said "force", "override", "ignore error", etc.
        """
        return self.metadata.get("force", False)

    def get_force_age_hours(self) -> float:
        """
        Get age of force override in hours.

        Returns 0.0 if not a force override.
        """
        if not self.is_force_override():
            return 0.0

        import time
        force_timestamp = self.metadata.get("force_timestamp", time.time())
        age_seconds = time.time() - force_timestamp
        return age_seconds / 3600


# ═══════════════════════════════════════════════════════════════════════════
# MATHEMATICAL CONCEPT GROUNDING (V4)
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class MathConcept:
    """
    Represents a mathematical symbol or concept from the specification.

    Examples:
    - symbol="Tr_t", role=STATE_VARIABLE, description="Eligibility trace at time t"
    - symbol="λ", role=PARAMETER, description="Trace decay rate"
    """
    symbol: str                            # Mathematical notation: Tr_t, λ, P_t
    role: ConceptRole                      # Classification of the concept
    description: str = ""                  # What it represents
    domain: str = ""                       # e.g., "ℝ₊" for positive reals
    properties: Dict[str, Any] = field(default_factory=dict)  # Constraints, bounds

    def __hash__(self):
        return hash(self.symbol)


@dataclass
class Mapping:
    """
    Maps a mathematical concept to a code variable/class/function.

    Example:
    - math_concept: MathConcept(symbol="Tr_t", role=STATE_VARIABLE)
    - code_variable: "CorrectionTracer.traces"
    - confidence: 0.95
    - reasoning: "Exact match: eligibility trace implementation"
    """
    math_concept: MathConcept              # From spec
    code_variable: str                     # In codebase: "class.attribute" or "function_name"
    confidence: float                      # ∈ [0, 1]
    reasoning: str = ""                    # Why this mapping was made
    verified: bool = False                 # User-confirmed or test-validated
    created_at: float = field(default_factory=time.time)


@dataclass
class Mismatch:
    """
    Detected discrepancy between specification and code.

    Example:
    - severity: CRITICAL
    - category: MISSING_COMPONENT
    - schematic_part: "Section 3.2: Inference termination with MAX_INFERENCE_STEPS"
    - code_part: "inference_engine.py:infer_cycle()"
    - explanation: "No hard cap on inference steps, could infinite loop"
    - suggested_fix: "Add counter and break when steps >= MAX_INFERENCE_STEPS"
    """
    severity: MismatchSeverity
    category: MismatchCategory
    schematic_part: str                    # Where in spec
    code_part: str                         # Where in code (file:line or "missing")
    explanation: str                       # What's wrong
    suggested_fix: str = ""                # How to fix
    detected_at: float = field(default_factory=time.time)


# ═══════════════════════════════════════════════════════════════════════════
# SYMBOL LIFECYCLE AND PATTERN RECOGNITION (V4)
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class SymbolAlias:
    """
    Tracks alternative names for the same concept.

    Example:
    - canonical: "eligibility_trace"
    - aliases: {"Tr_t", "correction_trace", "e_trace"}
    - source: OBSERVED
    - confidence: 0.85
    """
    canonical: str                         # Primary name
    aliases: Set[str] = field(default_factory=set)
    source: BeliefSource = BeliefSource.OBSERVED
    confidence: float = 0.8


@dataclass
class UnnamedPattern:
    """
    Recurring pattern not yet assigned a symbol.

    Example:
    - structure_hash: "hash_of_ast_pattern"
    - occurrences: ["file1.py:42", "file2.py:103", "file3.py:27"]
    - frequency: 3
    - entropy: 1.2 (lower = more consistent)
    - promoted: False

    When frequency >= threshold and entropy < threshold, promote to ProtoSymbol.
    """
    structure_hash: str                    # AST or pattern fingerprint
    occurrences: List[str] = field(default_factory=list)
    frequency: int = 0
    entropy: float = 0.0                   # Variability measure
    promoted: bool = False                 # Graduated to ProtoSymbol?
    first_seen: float = field(default_factory=time.time)


@dataclass
class CompressionToken:
    """
    Symbol for compressing repeated patterns.

    Example:
    - token: "PT_async_reject"
    - expansion: "user rejected async operation in context X"
    - usage_count: 47
    - is_first_class: True (promoted to permanent vocabulary)
    """
    token: str                             # Compressed symbol name
    expansion: str                         # What it stands for
    created_at: float = field(default_factory=time.time)
    usage_count: int = 0
    is_first_class: bool = False           # Promoted to permanent status?


@dataclass
class PatternCluster:
    """
    Group of similar patterns with shared structure.

    Example:
    - pattern_template: "user rejects {operation} in {context}"
    - members: [UnnamedPattern1, UnnamedPattern2, ...]
    - cohesion: 0.87 (how similar members are)
    - status: STABLE
    """
    pattern_template: str                  # Abstract pattern
    members: List[UnnamedPattern] = field(default_factory=list)
    cohesion: float = 0.0                  # ∈ [0, 1], higher = tighter cluster
    status: PatternStatus = PatternStatus.OBSERVED


@dataclass
class ProtoSymbol:
    """
    Named pattern candidate with decay mechanism.

    A proto-symbol is an unnamed pattern that has been promoted to a trial symbol.
    If not reinforced (used) within decay_window, it decays back.

    Decay rule: should_decay() returns True after 30 days with <3 reinforcements

    Example:
    - symbol: "async_rejection_pattern"
    - pattern: UnnamedPattern(...)
    - reinforcement_count: 2
    - last_used: 35 days ago
    - should_decay() → True
    """
    symbol: str                            # Assigned name
    pattern: UnnamedPattern
    reinforcement_count: int = 0
    last_used: float = field(default_factory=time.time)
    created_at: float = field(default_factory=time.time)

    def should_decay(self, decay_window_days: int = 30, min_reinforcements: int = 3) -> bool:
        """
        Check if proto-symbol should decay back to unnamed pattern.

        Returns True if:
        - More than decay_window_days have passed since last use
        - AND reinforcement_count < min_reinforcements
        """
        days_since_use = (time.time() - self.last_used) / 86400  # Convert seconds to days
        return days_since_use > decay_window_days and self.reinforcement_count < min_reinforcements


# ═══════════════════════════════════════════════════════════════════════════
# HELPER FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════


def create_grounding_belief(mapping: Mapping) -> Belief:
    """
    Create a Belief from a Mapping for storage in BeliefStore.

    subject: f"concept:{math_concept.symbol}"
    predicate: "implements"
    object: code_variable
    """
    return Belief(
        subject=f"concept:{mapping.math_concept.symbol}",
        predicate="implements",
        object=mapping.code_variable,
        confidence=mapping.confidence,
        source=BeliefSource.OBSERVED if mapping.verified else BeliefSource.INFERRED,
        belief_type=BeliefType.GROUNDING,
        metadata={
            "role": mapping.math_concept.role.value,
            "reasoning": mapping.reasoning,
            "verified": mapping.verified
        }
    )


def belief_from_proto_symbol(proto: ProtoSymbol) -> Belief:
    """
    Convert a ProtoSymbol to a Belief for tracking in BeliefStore.
    """
    return Belief(
        subject=f"pattern:{proto.symbol}",
        predicate="has_structure",
        object=proto.pattern.structure_hash,
        confidence=min(1.0, proto.reinforcement_count / 10.0),
        source=BeliefSource.PROTO_SYMBOL,
        belief_type=BeliefType.PATTERN,
        metadata={
            "frequency": proto.pattern.frequency,
            "entropy": proto.pattern.entropy,
            "reinforcements": proto.reinforcement_count,
            "last_used": proto.last_used
        }
    )


# ═══════════════════════════════════════════════════════════════════════════
# SESSION STATE AND FEEDBACK (V4)
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class FeedbackEvent:
    """
    User feedback on a suggestion or completion.
    Used by MERCY Connector to adjust confidences.
    """
    event_type: str         # "accept", "reject", "edit", "ignore"
    suggestion_id: str      # What was suggested
    context: Dict = field(default_factory=dict)  # Additional context
    timestamp: float = field(default_factory=time.time)

    # For "edit" events
    original: Optional[str] = None
    edited: Optional[str] = None


@dataclass
class SessionState:
    """
    Tracks per-session rule inhibition for UX throttling.

    Lives in the Connector, NOT in MERCY core.
    MERCY always learns; session state controls what user sees.
    """
    session_id: str = field(default_factory=lambda: f"session_{int(time.time())}")
    session_start: float = field(default_factory=time.time)

    # Rule feedback tracking
    rule_rejections: Dict[str, int] = field(default_factory=dict)  # rule_name -> consecutive rejections
    rule_acceptances: Dict[str, int] = field(default_factory=dict)  # rule_name -> total acceptances
    inhibited_rules: Set[str] = field(default_factory=set)

    # Thresholds
    inhibition_threshold: int = 3  # 3 strikes

    def record_feedback(self, rule_name: str, accepted: bool) -> bool:
        """
        Track feedback for UX throttling.

        Returns True if rule was newly inhibited.
        """
        if accepted:
            # Any acceptance resets the rejection counter
            self.rule_rejections[rule_name] = 0
            self.rule_acceptances[rule_name] = self.rule_acceptances.get(rule_name, 0) + 1
            self.inhibited_rules.discard(rule_name)
            return False
        else:
            # Increment consecutive rejections
            self.rule_rejections[rule_name] = self.rule_rejections.get(rule_name, 0) + 1

            if self.rule_rejections[rule_name] >= self.inhibition_threshold:
                if rule_name not in self.inhibited_rules:
                    self.inhibited_rules.add(rule_name)
                    return True  # Newly inhibited

        return False

    def is_inhibited(self, rule_name: str) -> bool:
        """Check if a rule is currently inhibited."""
        return rule_name in self.inhibited_rules

    def get_stats(self) -> Dict:
        """Get session statistics."""
        return {
            "session_id": self.session_id,
            "duration_minutes": (time.time() - self.session_start) / 60,
            "total_acceptances": sum(self.rule_acceptances.values()),
            "inhibited_count": len(self.inhibited_rules),
            "inhibited_rules": list(self.inhibited_rules)
        }
