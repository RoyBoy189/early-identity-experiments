"""
Core data structures for MERCY-NarsLite integration.

Based on NarsLite v0.5 spec with MERCY-specific adaptations.
"""

from dataclasses import dataclass, field
from typing import Optional, Tuple, List, Dict, Set
from enum import Enum
import time


# ═══════════════════════════════════════════════════════════════════════════════
# BELIEF TYPES AND SOURCES
# ═══════════════════════════════════════════════════════════════════════════════

class BeliefType(Enum):
    """
    Distinguish between different kinds of beliefs.

    FACT: Binary truth about current state (includes code-derived facts)
    GOAL: Desired state, drives action selection
    PREFERENCE: Soft preference, influences suggestions
    INFERRED: Derived by rules, lower priority
    """
    FACT = "fact"
    GOAL = "goal"
    PREFERENCE = "preference"
    INFERRED = "inferred"


class GoalStatus(Enum):
    """Status tracking for goal-type beliefs."""
    ACTIVE = "active"
    ACHIEVED = "achieved"
    ABANDONED = "abandoned"


class BeliefSource(Enum):
    """
    Source hierarchy for conflict resolution.
    Higher value = higher authority.

    CRITICAL: Reality (measurements) must beat guesses (inference).
    But for mutable predicates, preferences beat patterns.
    """
    INFERRED = 10           # Guess from inference rules
    CODE_ANALYSIS = 20      # Measurement of reality (AST parsing)
    OBSERVED = 30           # Explicit user input
    MERCY = 40              # Learned preferences (long-term memory)
    USER_CORRECTION = 50    # God mode - user is always right


# ═══════════════════════════════════════════════════════════════════════════════
# BELIEF - Core unit of knowledge
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class Belief:
    """
    A single belief/statement in the system.

    Represents: subject-predicate-object triple with metadata.
    """
    # === CONTENT ===
    subject: str          # "user", "project", "file:app.py"
    predicate: str        # "prefers", "needs", "imports", "has_error"
    object: str           # "async", "flask", "error:NameError"

    # === TYPE ===
    belief_type: BeliefType = BeliefType.FACT
    goal_status: Optional[GoalStatus] = None

    # === TRUTH VALUE ===
    confidence: float = 1.0  # [0, 1] - calibrated, not raw Q-values

    # === SOURCE ===
    source: BeliefSource = BeliefSource.OBSERVED

    # === TEMPORAL ===
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    # === BUDGET (for attention) ===
    use_count: int = 0
    last_used: float = 0.0

    # === PROVENANCE ===
    file_path: Optional[str] = None     # Source file for CODE beliefs
    line_number: Optional[int] = None   # Line number in source

    def key(self) -> str:
        """Unique identifier for this belief."""
        return f"{self.subject}:{self.predicate}:{self.object}"

    def as_tuple(self) -> Tuple[str, str, str]:
        return (self.subject, self.predicate, self.object)

    def is_goal(self) -> bool:
        return self.belief_type == BeliefType.GOAL

    def is_active_goal(self) -> bool:
        return self.is_goal() and self.goal_status == GoalStatus.ACTIVE

    def is_from_code(self) -> bool:
        """Check if this belief came from code analysis."""
        return self.source == BeliefSource.CODE_ANALYSIS

    def __hash__(self):
        return hash(self.key())

    def __eq__(self, other):
        if not isinstance(other, Belief):
            return False
        return self.key() == other.key()

    def __repr__(self):
        return f"Belief({self.subject} {self.predicate} {self.object}, conf={self.confidence:.2f}, src={self.source.name})"


# ═══════════════════════════════════════════════════════════════════════════════
# PREFERENCE - Extracted from MERCY
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class Preference:
    """
    A preference extracted from MERCY with calibrated confidence.
    """
    name: str                    # Semantic label (e.g., "async", "smooth_motion")
    confidence: float            # [0, 1] - calibrated via rank/gap
    evidence: str = ""           # Why we think this (e.g., "+15/-3 feedback")
    context: Dict = field(default_factory=dict)  # Additional context


# ═══════════════════════════════════════════════════════════════════════════════
# FEEDBACK EVENT - User reactions
# ═══════════════════════════════════════════════════════════════════════════════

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


# ═══════════════════════════════════════════════════════════════════════════════
# SESSION STATE - Per-session rule inhibition
# ═══════════════════════════════════════════════════════════════════════════════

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

    def should_suppress_suggestion(self, rule_name: str) -> bool:
        """Check if rule is currently inhibited."""
        return rule_name in self.inhibited_rules

    def force_rehabilitate(self, rule_name: str):
        """User explicitly re-enables a rule."""
        self.rule_rejections[rule_name] = 0
        self.inhibited_rules.discard(rule_name)

    def get_inhibited_rules(self) -> List[str]:
        """Get list of currently inhibited rules."""
        return list(self.inhibited_rules)

    def get_stats(self) -> Dict:
        """Get session statistics."""
        return {
            "session_id": self.session_id,
            "session_duration": time.time() - self.session_start,
            "total_rules_tracked": len(set(self.rule_rejections.keys()) | set(self.rule_acceptances.keys())),
            "inhibited_rules": len(self.inhibited_rules),
            "total_acceptances": sum(self.rule_acceptances.values()),
            "total_rejections": sum(self.rule_rejections.values()),
        }


# ═══════════════════════════════════════════════════════════════════════════════
# RULE - Inference rule
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class Antecedent:
    """
    Single antecedent (premise) in a rule.
    """
    subject: str
    predicate: str
    object: str
    negated: bool = False
    belief_type: Optional[BeliefType] = None

    def as_pattern(self) -> Tuple[str, str, str]:
        return (self.subject, self.predicate, self.object)

    def has_variables(self) -> bool:
        return any(s.startswith("?") for s in self.as_pattern())


@dataclass
class ActionHint:
    """
    Suggested action from inference.
    """
    action_type: str
    description: str
    command: Optional[str] = None
    confidence: float = 0.5
    requires_confirmation: bool = True
    source_rule: str = ""


@dataclass
class Rule:
    """
    A forward-chaining inference rule.

    Feedback tracking is for analytics only.
    Session-scope inhibition is handled by SessionState.
    """
    name: str
    antecedents: List[Antecedent]
    consequent: Optional[Tuple[str, str, str]] = None
    action_hint: Optional[ActionHint] = None
    confidence_modifier: float = 0.9
    consequent_type: BeliefType = BeliefType.INFERRED

    # Feedback tracking (for analytics, NOT inhibition)
    times_accepted: int = 0
    times_rejected: int = 0

    @property
    def feedback_adjusted_confidence(self) -> float:
        """
        Adjust confidence based on user feedback history.

        Uses Beta distribution mean: (accepted + 1) / (accepted + rejected + 2)
        """
        total = self.times_accepted + self.times_rejected
        if total == 0:
            return self.confidence_modifier

        beta_mean = (self.times_accepted + 1) / (total + 2)
        # Blend with base confidence
        return 0.5 * self.confidence_modifier + 0.5 * beta_mean

    def __post_init__(self):
        if self.consequent is None and self.action_hint is None:
            raise ValueError(f"Rule {self.name} must have consequent or action_hint")
        if self.consequent is not None and self.action_hint is not None:
            raise ValueError(f"Rule {self.name} cannot have both consequent and action_hint")
        for ant in self.antecedents:
            if ant.negated and ant.has_variables():
                raise ValueError(f"Rule {self.name}: Negated antecedent cannot have variables")
