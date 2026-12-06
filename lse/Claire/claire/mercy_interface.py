"""
Claire v4.2 Mercy Interface - Data contracts for Claire-Mercy communication.

Defines the structures passed between Claire (1B personality/creativity)
and Mercy (14B grounding/problem-solving).

Based on CLAIRE_MERCY_PAIRING_PROPOSAL.md
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
import time


# =============================================================================
# Enums
# =============================================================================

class CandidateLabel(str, Enum):
    """Labels for candidate content type."""
    FACTUAL_TENTATIVE = "factual?"      # Potentially factual, needs verification
    SPECULATIVE = "speculative"          # Explicitly speculative content
    METAPHOR = "metaphor"                # Figurative/analogical content
    IDEA = "idea"                        # Creative suggestion/proposal


class VerificationStatus(str, Enum):
    """Mercy's verification verdict for candidate content."""
    VERIFIED = "verified"               # Validated against beliefs/context
    NEEDS_CHECK = "needs_check"         # Requires external verification
    CREATIVE_ONLY = "creative_only"     # Not for factual use, labeled output


# =============================================================================
# Claire → Mercy: Candidate Output
# =============================================================================

@dataclass
class SignalBundle:
    """
    Signal bundle attached to each Claire candidate.

    These are for RANKING only, not truth claims.
    """
    cr: float                           # Commitment Reliability (logprob-based)
    cs: Optional[float]                 # Consistency Score (if computed)
    nov: float                          # Novelty score
    gap_log: Optional[float]            # Calibration gap (if CS computed)
    dis: Optional[float] = None         # Discovery Impact Score
    imp: Optional[float] = None         # Importance score
    od: Optional[float] = None          # Overlooked Discovery
    cp_user: Optional[float] = None     # User pushback pressure
    cp_self: Optional[float] = None     # Self-contradiction pressure

    # Scar-related signals
    scar_count: int = 0                 # Number of relevant scars retrieved
    scar_relevance: float = 0.0         # Max relevance of retrieved scars

    # SDS signals
    sds_regime: Optional[str] = None    # Current SDS regime
    sds_mean_entropy: Optional[float] = None
    sds_degeneration_index: Optional[float] = None


@dataclass
class CandidateProvenance:
    """Provenance tracking for Claire candidates."""
    source: str = "claire"
    timestamp: float = field(default_factory=time.time)
    model_id: str = "claire-1b"
    session_id: Optional[str] = None
    turn_number: Optional[int] = None

    # Personality state snapshot
    personality_traits: Optional[dict[str, float]] = None
    patterns_used: list[str] = field(default_factory=list)


@dataclass
class ClaireCandidate:
    """
    Single candidate output from Claire.

    Each candidate is a structured object with explicit labels,
    signals for ranking, and full provenance.
    """
    text: str
    labels: list[CandidateLabel]
    signal_bundle: SignalBundle
    provenance: CandidateProvenance

    # Optional structured breakdown
    sentences: Optional[list[dict]] = None  # [{text, label, confidence}, ...]

    def is_speculative(self) -> bool:
        """Check if candidate contains speculative content."""
        return CandidateLabel.SPECULATIVE in self.labels

    def is_factual_tentative(self) -> bool:
        """Check if candidate contains potentially factual content."""
        return CandidateLabel.FACTUAL_TENTATIVE in self.labels

    def get_risk_level(self) -> str:
        """
        Assess risk level based on signals.

        High risk = high speculation + high confidence (potential hallucination)
        """
        sig = self.signal_bundle

        # High DIS/OD suggests novelty or mismatch
        if sig.dis is not None and sig.dis > 0.5:
            return "high"
        if sig.od is not None and sig.od > 0.5:
            return "high"

        # High gap_log = overconfidence
        if sig.gap_log is not None and sig.gap_log > 0.3:
            return "high"

        # Speculative + high CR = risky
        if self.is_speculative() and sig.cr > 0.7:
            return "medium"

        # Relevant scars = caution warranted
        if sig.scar_count > 0 and sig.scar_relevance > 0.5:
            return "medium"

        return "low"


@dataclass
class ClaireCandidateSet:
    """
    Set of candidates from Claire for a single query.

    Claire generates multiple candidates; Mercy selects/verifies.
    """
    candidates: list[ClaireCandidate]
    context_tags: set[str]              # Tags describing the query context
    creative_brief_id: str              # Reference to the creative brief
    generation_time_ms: float = 0.0

    def get_best_by_signal(self, signal: str = "cr") -> Optional[ClaireCandidate]:
        """Get candidate with highest value for specified signal."""
        if not self.candidates:
            return None

        def get_signal_value(c: ClaireCandidate) -> float:
            bundle = c.signal_bundle
            val = getattr(bundle, signal, None)
            return val if val is not None else 0.0

        return max(self.candidates, key=get_signal_value)

    def get_lowest_risk(self) -> Optional[ClaireCandidate]:
        """Get candidate with lowest risk level."""
        risk_order = {"low": 0, "medium": 1, "high": 2}
        if not self.candidates:
            return None
        return min(self.candidates, key=lambda c: risk_order.get(c.get_risk_level(), 2))


# =============================================================================
# Mercy → Claire: Creative Brief
# =============================================================================

@dataclass
class CreativeBrief:
    """
    Creative brief from Mercy to Claire.

    Specifies what Claire should generate: persona, tone, constraints.
    """
    brief_id: str
    query: str                          # The user query/task

    # Generation constraints
    persona: Optional[str] = None       # Optional persona to adopt
    tone: Optional[str] = None          # Requested tone (formal, casual, etc.)
    allowed_speculation: str = "moderate"  # none, low, moderate, high
    max_candidates: int = 3             # How many candidates to generate

    # Context from Mercy
    context_tags: set[str] = field(default_factory=set)
    relevant_beliefs: list[str] = field(default_factory=list)  # Summary of relevant beliefs
    user_preferences: dict[str, str] = field(default_factory=dict)

    # Constraints
    avoid_topics: list[str] = field(default_factory=list)
    required_elements: list[str] = field(default_factory=list)

    def get_speculation_level(self) -> float:
        """Convert speculation setting to numeric value."""
        levels = {"none": 0.0, "low": 0.25, "moderate": 0.5, "high": 0.75}
        return levels.get(self.allowed_speculation, 0.5)


# =============================================================================
# Mercy → Claire: Feedback
# =============================================================================

# Note: MercyFeedback is defined in personality.py to avoid circular imports
# Re-export here for convenience
from claire.personality import MercyFeedback, FeedbackVerdict


# =============================================================================
# Mercy Verification Result
# =============================================================================

@dataclass
class SentenceVerification:
    """Verification result for a single sentence."""
    text: str
    original_label: CandidateLabel
    status: VerificationStatus
    confidence: float                   # Mercy's confidence in verification
    supporting_beliefs: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)


@dataclass
class MercyVerificationResult:
    """
    Mercy's verification result for a Claire candidate.

    Mercy validates candidates against beliefs, memory, and external context.
    """
    candidate_index: int                # Which candidate this verifies
    overall_status: VerificationStatus
    sentences: list[SentenceVerification]

    # What Mercy did with the candidate
    accepted: bool                      # Was the candidate used?
    modifications: list[str]            # What was changed
    rejection_reason: Optional[str] = None

    # For feedback to Claire
    feedback: Optional[MercyFeedback] = None

    def get_verified_text(self) -> str:
        """Get only the verified portions of the candidate."""
        verified = [s.text for s in self.sentences if s.status == VerificationStatus.VERIFIED]
        return " ".join(verified)

    def get_labeled_output(self) -> list[tuple[str, str]]:
        """Get (text, label) pairs for user presentation."""
        return [(s.text, s.status.value) for s in self.sentences]


# =============================================================================
# Full Exchange Record
# =============================================================================

@dataclass
class ClaireMercyExchange:
    """
    Complete record of a Claire-Mercy exchange.

    Useful for debugging, logging, and analysis.
    """
    timestamp: float
    creative_brief: CreativeBrief
    candidate_set: ClaireCandidateSet
    verification_results: list[MercyVerificationResult]
    selected_candidate_index: Optional[int]
    final_output: str

    # Feedback sent to Claire
    feedback_sent: Optional[MercyFeedback] = None

    def to_summary(self) -> dict:
        """Get summary for logging."""
        return {
            "timestamp": self.timestamp,
            "query": self.creative_brief.query[:100],
            "num_candidates": len(self.candidate_set.candidates),
            "selected": self.selected_candidate_index,
            "feedback_verdict": self.feedback_sent.verdict.value if self.feedback_sent else None,
        }
