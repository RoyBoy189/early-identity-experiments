"""
MERCY Claire Interface - Integration with Claire v4.2 Personality Engine.

Implements the Mercy side of the Claire-Mercy pairing:
- Intake: Extract task constraints and generate creative briefs
- Verification: Validate Claire candidates against beliefs
- Feedback: Generate feedback to shape Claire's personality

Based on CLAIRE_MERCY_PAIRING_PROPOSAL.md
"""

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, List, Dict, Set, Callable, Any

from data_structures import Belief, BeliefSource, BeliefType
from belief_store import BeliefStore
from residue_metrics import compute_candidate_utility, compute_residue, ResidueConfig


# =============================================================================
# Data Structures (Mirror Claire's mercy_interface.py)
# =============================================================================

class CandidateLabel(str, Enum):
    """Labels for candidate content type."""
    FACTUAL_TENTATIVE = "factual?"
    SPECULATIVE = "speculative"
    METAPHOR = "metaphor"
    IDEA = "idea"


class VerificationStatus(str, Enum):
    """Mercy's verification verdict for candidate content."""
    VERIFIED = "verified"
    NEEDS_CHECK = "needs_check"
    CREATIVE_ONLY = "creative_only"


class FeedbackVerdict(str, Enum):
    """Verdict types for Mercy feedback to Claire."""
    ACCEPTED = "accepted"
    FILTERED = "filtered"
    REJECTED = "rejected"
    OVER_SPECULATIVE = "over_speculative"
    TOO_CAUTIOUS = "too_cautious"
    WRONG_TONE = "wrong_tone"
    WRONG_LENGTH = "wrong_length"


@dataclass
class SignalBundle:
    """Signal bundle from Claire candidate."""
    cr: float
    cs: Optional[float]
    nov: float
    gap_log: Optional[float]
    dis: Optional[float] = None
    imp: Optional[float] = None
    od: Optional[float] = None
    cp_user: Optional[float] = None
    cp_self: Optional[float] = None
    scar_count: int = 0
    scar_relevance: float = 0.0
    sds_regime: Optional[str] = None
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
    personality_traits: Optional[Dict[str, float]] = None
    patterns_used: List[str] = field(default_factory=list)


@dataclass
class ClaireCandidate:
    """Single candidate output from Claire."""
    text: str
    labels: List[CandidateLabel]
    signal_bundle: SignalBundle
    provenance: CandidateProvenance
    sentences: Optional[List[Dict]] = None

    def is_speculative(self) -> bool:
        return CandidateLabel.SPECULATIVE in self.labels

    def is_factual_tentative(self) -> bool:
        return CandidateLabel.FACTUAL_TENTATIVE in self.labels

    def get_risk_level(self) -> str:
        sig = self.signal_bundle
        if sig.dis is not None and sig.dis > 0.5:
            return "high"
        if sig.od is not None and sig.od > 0.5:
            return "high"
        if sig.gap_log is not None and sig.gap_log > 0.3:
            return "high"
        if self.is_speculative() and sig.cr > 0.7:
            return "medium"
        if sig.scar_count > 0 and sig.scar_relevance > 0.5:
            return "medium"
        return "low"


@dataclass
class ClaireCandidateSet:
    """Set of candidates from Claire for a single query."""
    candidates: List[ClaireCandidate]
    context_tags: Set[str]
    creative_brief_id: str
    generation_time_ms: float = 0.0


@dataclass
class CreativeBrief:
    """Creative brief from Mercy to Claire."""
    brief_id: str
    query: str
    persona: Optional[str] = None
    tone: Optional[str] = None
    allowed_speculation: str = "moderate"
    max_candidates: int = 3
    context_tags: Set[str] = field(default_factory=set)
    relevant_beliefs: List[str] = field(default_factory=list)
    user_preferences: Dict[str, str] = field(default_factory=dict)
    avoid_topics: List[str] = field(default_factory=list)
    required_elements: List[str] = field(default_factory=list)


@dataclass
class MercyFeedback:
    """Feedback from Mercy to Claire for personality updates."""
    verdict: FeedbackVerdict
    style_hint: Optional[str] = None
    tone_hint: Optional[str] = None
    context_tags: Set[str] = field(default_factory=set)
    patterns_used: List[str] = field(default_factory=list)


@dataclass
class SentenceVerification:
    """Verification result for a single sentence."""
    text: str
    original_label: CandidateLabel
    status: VerificationStatus
    confidence: float
    supporting_beliefs: List[str] = field(default_factory=list)
    conflicts: List[str] = field(default_factory=list)


@dataclass
class VerificationResult:
    """Mercy's verification result for a Claire candidate."""
    candidate_index: int
    overall_status: VerificationStatus
    sentences: List[SentenceVerification]
    accepted: bool
    modifications: List[str]
    rejection_reason: Optional[str] = None
    feedback: Optional[MercyFeedback] = None


# =============================================================================
# Claire Interface Configuration
# =============================================================================

@dataclass
class ClaireInterfaceConfig:
    """Configuration for Claire interface."""

    # Speculation control
    default_speculation_level: str = "moderate"  # none, low, moderate, high
    max_speculation_for_factual: str = "low"     # Max speculation when factual content expected

    # Verification thresholds
    cr_trust_threshold: float = 0.6              # Trust factual claims above this CR
    gap_log_reject_threshold: float = 0.4        # Reject if overconfidence too high
    scar_warning_threshold: float = 0.5          # Warn if scar relevance above this

    # Candidate selection
    prefer_low_risk: bool = True                 # Prefer low-risk candidates
    require_factual_verification: bool = True   # Must verify factual? labels

    # Feedback generation
    feedback_on_filter: bool = True              # Send feedback when filtering
    feedback_on_reject: bool = True              # Send feedback when rejecting

    # Residue (optional)
    enable_residue: bool = True
    enable_trace: Optional[bool] = None  # deprecated alias

    # Style preferences (learned from user)
    preferred_verbosity: Optional[str] = None    # "concise", "detailed", None
    preferred_formality: Optional[str] = None    # "formal", "casual", None
    preferred_tone: Optional[str] = None         # "warm", "neutral", None

    def __post_init__(self) -> None:
        if self.enable_trace is not None:
            self.enable_residue = self.enable_trace


DEFAULT_CLAIRE_CONFIG = ClaireInterfaceConfig()


# =============================================================================
# Main Claire Interface Class
# =============================================================================

class ClaireInterface:
    """
    Interface between Mercy and Claire.

    Responsibilities:
    1. Generate creative briefs based on user query and Mercy state
    2. Verify Claire candidates against belief store
    3. Select best candidate for response
    4. Generate feedback to shape Claire's personality

    Based on CLAIRE_MERCY_PAIRING_PROPOSAL.md
    """

    def __init__(
        self,
        belief_store: BeliefStore,
        config: ClaireInterfaceConfig = DEFAULT_CLAIRE_CONFIG,
    ):
        self._belief_store = belief_store
        self._config = config

        # Session tracking
        self._session_id = f"mercy_session_{int(time.time())}"
        self._turn_number = 0

        # Feedback history for analysis
        self._feedback_history: List[MercyFeedback] = []

        # User preference learning
        self._learned_preferences: Dict[str, Any] = {}

        # Statistics
        self._stats = {
            "briefs_generated": 0,
            "candidates_verified": 0,
            "candidates_accepted": 0,
            "candidates_filtered": 0,
            "candidates_rejected": 0,
            "feedback_sent": 0,
        }

    # =========================================================================
    # Phase 1: Intake - Generate Creative Brief
    # =========================================================================

    def generate_brief(
        self,
        query: str,
        context_tags: Optional[Set[str]] = None,
        user_preferences: Optional[Dict[str, str]] = None,
        require_factual: bool = False,
    ) -> CreativeBrief:
        """
        Generate a creative brief for Claire.

        Extracts task constraints, user intent, and forms a brief
        specifying persona, tone, and allowed speculation.

        Args:
            query: The user's query/task
            context_tags: Optional context tags (e.g., {"technical", "code"})
            user_preferences: Optional explicit user preferences
            require_factual: If True, restrict speculation

        Returns:
            CreativeBrief for Claire to process
        """
        self._turn_number += 1
        brief_id = f"brief_{self._session_id}_{self._turn_number}"

        # Determine context tags from query if not provided
        if context_tags is None:
            context_tags = self._extract_context_tags(query)

        # Determine speculation level
        if require_factual:
            speculation = self._config.max_speculation_for_factual
        else:
            speculation = self._determine_speculation_level(query, context_tags)

        # Get relevant beliefs for context
        relevant_beliefs = self._get_relevant_beliefs(query, context_tags)

        # Determine tone from learned preferences or user preferences
        tone = None
        if user_preferences and "tone" in user_preferences:
            tone = user_preferences["tone"]
        elif self._config.preferred_tone:
            tone = self._config.preferred_tone

        # Build user preference dict
        prefs = user_preferences or {}
        if self._config.preferred_verbosity:
            prefs.setdefault("verbosity", self._config.preferred_verbosity)
        if self._config.preferred_formality:
            prefs.setdefault("formality", self._config.preferred_formality)

        brief = CreativeBrief(
            brief_id=brief_id,
            query=query,
            tone=tone,
            allowed_speculation=speculation,
            max_candidates=3,
            context_tags=context_tags,
            relevant_beliefs=[b.to_string() for b in relevant_beliefs[:5]],
            user_preferences=prefs,
        )

        self._stats["briefs_generated"] += 1
        return brief

    def _extract_context_tags(self, query: str) -> Set[str]:
        """Extract context tags from query text."""
        tags: Set[str] = set()
        query_lower = query.lower()

        # Technical indicators
        if any(w in query_lower for w in ["code", "program", "function", "class", "debug"]):
            tags.add("code")
            tags.add("technical")
        if any(w in query_lower for w in ["explain", "how does", "what is", "describe"]):
            tags.add("explanation")
        if any(w in query_lower for w in ["math", "calculate", "formula", "equation"]):
            tags.add("math")
            tags.add("technical")
        if any(w in query_lower for w in ["write", "create", "generate", "make"]):
            tags.add("creative")
        if any(w in query_lower for w in ["fix", "error", "bug", "issue", "problem"]):
            tags.add("debugging")
            tags.add("technical")

        return tags

    def _determine_speculation_level(
        self,
        query: str,
        context_tags: Set[str],
    ) -> str:
        """Determine appropriate speculation level."""
        query_lower = query.lower()

        # Factual queries need low speculation
        if any(w in query_lower for w in ["fact", "exactly", "precisely", "accurate"]):
            return "low"

        # Creative queries allow more speculation
        if "creative" in context_tags:
            return "high"

        # Brainstorming/exploration allows high speculation
        if any(w in query_lower for w in ["brainstorm", "ideas", "possibilities", "what if"]):
            return "high"

        # Technical queries need moderate speculation
        if "technical" in context_tags:
            return "moderate"

        return self._config.default_speculation_level

    def _get_relevant_beliefs(
        self,
        query: str,
        context_tags: Set[str],
    ) -> List[Belief]:
        """Get beliefs relevant to the query."""
        beliefs: List[Belief] = []

        # Query by context-related subjects
        keywords = query.lower().split()[:5]  # First 5 words as potential subjects

        for keyword in keywords:
            if len(keyword) > 3:  # Skip short words
                found = self._belief_store.query(subject=keyword)
                beliefs.extend(found)

        # Also check for user preferences
        user_prefs = self._belief_store.query(subject="user")
        beliefs.extend(user_prefs)

        # Deduplicate and limit
        seen = set()
        unique = []
        for b in beliefs:
            key = (b.subject, b.predicate, b.object)
            if key not in seen:
                seen.add(key)
                unique.append(b)

        return unique[:10]

    # =========================================================================
    # Phase 2: Verification - Validate Claire Candidates
    # =========================================================================

    def verify_candidates(
        self,
        candidate_set: ClaireCandidateSet,
    ) -> List[VerificationResult]:
        """
        Verify all candidates from Claire against beliefs and constraints.

        Args:
            candidate_set: Set of candidates from Claire

        Returns:
            List of VerificationResult for each candidate
        """
        results = []

        for i, candidate in enumerate(candidate_set.candidates):
            result = self._verify_single_candidate(
                candidate,
                candidate_set.context_tags,
                i,
            )
            results.append(result)
            self._stats["candidates_verified"] += 1

        return results

    def _verify_single_candidate(
        self,
        candidate: ClaireCandidate,
        context_tags: Set[str],
        index: int,
    ) -> VerificationResult:
        """Verify a single candidate."""
        sentences: List[SentenceVerification] = []
        modifications: List[str] = []
        rejection_reason: Optional[str] = None

        # Check signal-based rejection first
        sig = candidate.signal_bundle

        # Reject if severe overconfidence
        if sig.gap_log is not None and sig.gap_log > self._config.gap_log_reject_threshold:
            rejection_reason = f"Overconfidence detected (gap_log={sig.gap_log:.2f})"
            self._stats["candidates_rejected"] += 1
            return VerificationResult(
                candidate_index=index,
                overall_status=VerificationStatus.CREATIVE_ONLY,
                sentences=[],
                accepted=False,
                modifications=[],
                rejection_reason=rejection_reason,
                feedback=self._generate_feedback(
                    FeedbackVerdict.OVER_SPECULATIVE,
                    context_tags,
                    candidate.provenance.patterns_used,
                ),
            )

        # Verify each sentence/claim
        text_sentences = self._split_sentences(candidate.text)
        for sent_text in text_sentences:
            sent_result = self._verify_sentence(
                sent_text,
                candidate.labels[0] if candidate.labels else CandidateLabel.FACTUAL_TENTATIVE,
            )
            sentences.append(sent_result)

        # Determine overall status
        if all(s.status == VerificationStatus.VERIFIED for s in sentences):
            overall = VerificationStatus.VERIFIED
            accepted = True
            self._stats["candidates_accepted"] += 1
        elif any(s.status == VerificationStatus.CREATIVE_ONLY for s in sentences):
            # Has speculative content - mark but may still accept
            if candidate.get_risk_level() == "high":
                overall = VerificationStatus.CREATIVE_ONLY
                accepted = False
                modifications.append("High-risk speculative content filtered")
                self._stats["candidates_filtered"] += 1
            else:
                overall = VerificationStatus.NEEDS_CHECK
                accepted = True
                modifications.append("Contains speculative content (labeled)")
                self._stats["candidates_accepted"] += 1
        else:
            overall = VerificationStatus.NEEDS_CHECK
            accepted = True
            self._stats["candidates_accepted"] += 1

        # Generate feedback
        if accepted:
            feedback = self._generate_feedback(
                FeedbackVerdict.ACCEPTED,
                context_tags,
                candidate.provenance.patterns_used,
            )
        elif modifications:
            feedback = self._generate_feedback(
                FeedbackVerdict.FILTERED,
                context_tags,
                candidate.provenance.patterns_used,
            )
        else:
            feedback = self._generate_feedback(
                FeedbackVerdict.REJECTED,
                context_tags,
                candidate.provenance.patterns_used,
            )

        return VerificationResult(
            candidate_index=index,
            overall_status=overall,
            sentences=sentences,
            accepted=accepted,
            modifications=modifications,
            rejection_reason=rejection_reason,
            feedback=feedback,
        )

    def _verify_sentence(
        self,
        text: str,
        label: CandidateLabel,
    ) -> SentenceVerification:
        """Verify a single sentence against beliefs."""
        supporting: List[str] = []
        conflicts: List[str] = []
        confidence = 0.5

        # For factual claims, check against beliefs
        if label == CandidateLabel.FACTUAL_TENTATIVE:
            # Try to find supporting or conflicting beliefs
            # This is a simplified check - could be enhanced with semantic matching

            words = text.lower().split()
            for word in words:
                if len(word) > 4:
                    beliefs = self._belief_store.query(subject=word)
                    for b in beliefs[:3]:
                        # Simple heuristic: if belief exists, adds support
                        supporting.append(b.to_string())
                        confidence += 0.1

            confidence = min(1.0, confidence)

            if supporting:
                status = VerificationStatus.VERIFIED
            else:
                status = VerificationStatus.NEEDS_CHECK

        elif label == CandidateLabel.SPECULATIVE:
            # Speculative content is creative-only
            status = VerificationStatus.CREATIVE_ONLY
            confidence = 0.8  # Confident it's speculative

        elif label == CandidateLabel.METAPHOR:
            # Metaphors are creative-only but acceptable
            status = VerificationStatus.CREATIVE_ONLY
            confidence = 0.9

        elif label == CandidateLabel.IDEA:
            # Ideas need checking but are acceptable
            status = VerificationStatus.NEEDS_CHECK
            confidence = 0.6

        else:
            status = VerificationStatus.NEEDS_CHECK
            confidence = 0.5

        return SentenceVerification(
            text=text,
            original_label=label,
            status=status,
            confidence=confidence,
            supporting_beliefs=supporting,
            conflicts=conflicts,
        )

    def _split_sentences(self, text: str) -> List[str]:
        """Split text into sentences."""
        import re
        sentences = re.split(r'(?<=[.!?])\s+', text)
        return [s.strip() for s in sentences if s.strip()]

    # =========================================================================
    # Phase 3: Selection - Choose Best Candidate
    # =========================================================================

    def select_best_candidate(
        self,
        candidate_set: ClaireCandidateSet,
        verification_results: List[VerificationResult],
    ) -> Optional[int]:
        """
        Select the best candidate from verified results.

        Args:
            candidate_set: Original candidates
            verification_results: Verification results

        Returns:
            Index of selected candidate, or None if all rejected
        """
        # First, filter to accepted candidates
        accepted = [
            (i, v) for i, v in enumerate(verification_results) if v.accepted
        ]

        if not accepted:
            return None

        # Score candidates
        scores = []
        for idx, result in accepted:
            candidate = candidate_set.candidates[idx]
            score = self._score_candidate(candidate, result)
            scores.append((idx, score))

        # Return highest scoring
        scores.sort(key=lambda x: x[1], reverse=True)
        return scores[0][0]

    def _score_candidate(
        self,
        candidate: ClaireCandidate,
        result: VerificationResult,
    ) -> float:
        """Score a candidate for selection."""
        score = 0.0

        # Risk level
        risk = candidate.get_risk_level()
        if self._config.prefer_low_risk:
            if risk == "low":
                score += 2.0
            elif risk == "medium":
                score += 1.0
            # high risk = 0

        # Verification status
        if result.overall_status == VerificationStatus.VERIFIED:
            score += 2.0
        elif result.overall_status == VerificationStatus.NEEDS_CHECK:
            score += 1.0
        # creative_only = 0

        # Signal quality
        sig = candidate.signal_bundle
        score += sig.cr  # Higher CR is better

        if sig.cs is not None:
            score += sig.cs  # Higher consistency is better

        # Novelty (moderate is good)
        if 0.2 < sig.nov < 0.6:
            score += 0.5

        # Penalize overconfidence
        if sig.gap_log is not None and sig.gap_log > 0.2:
            score -= sig.gap_log

        return score

    # =========================================================================
    # Phase 4: Feedback Generation
    # =========================================================================

    def _generate_feedback(
        self,
        verdict: FeedbackVerdict,
        context_tags: Set[str],
        patterns_used: List[str],
        style_hint: Optional[str] = None,
        tone_hint: Optional[str] = None,
    ) -> MercyFeedback:
        """Generate feedback for Claire based on verification outcome."""
        feedback = MercyFeedback(
            verdict=verdict,
            style_hint=style_hint,
            tone_hint=tone_hint,
            context_tags=context_tags,
            patterns_used=patterns_used,
        )

        self._feedback_history.append(feedback)
        self._stats["feedback_sent"] += 1

        return feedback

    def generate_style_feedback(
        self,
        candidate: ClaireCandidate,
        user_reaction: str,
    ) -> MercyFeedback:
        """
        Generate style feedback based on user reaction.

        Args:
            candidate: The candidate that was shown to user
            user_reaction: User's reaction ("too_long", "too_short", "too_formal", etc.)

        Returns:
            MercyFeedback to send to Claire
        """
        style_hint = None
        tone_hint = None
        verdict = FeedbackVerdict.WRONG_TONE

        reaction_lower = user_reaction.lower()

        if "long" in reaction_lower or "verbose" in reaction_lower:
            style_hint = "shorter"
            verdict = FeedbackVerdict.WRONG_LENGTH
        elif "short" in reaction_lower or "brief" in reaction_lower:
            style_hint = "more detailed"
            verdict = FeedbackVerdict.WRONG_LENGTH
        elif "formal" in reaction_lower:
            tone_hint = "more casual"
        elif "casual" in reaction_lower or "informal" in reaction_lower:
            tone_hint = "more formal"
        elif "cold" in reaction_lower or "robotic" in reaction_lower:
            tone_hint = "warmer"
        elif "confident" in reaction_lower:
            tone_hint = "more cautious"
            verdict = FeedbackVerdict.OVER_SPECULATIVE

        return self._generate_feedback(
            verdict=verdict,
            context_tags=set(),
            patterns_used=candidate.provenance.patterns_used,
            style_hint=style_hint,
            tone_hint=tone_hint,
        )

    # =========================================================================
    # Preference Learning
    # =========================================================================

    def learn_preference(self, key: str, value: str) -> None:
        """
        Learn a user preference for future briefs.

        Args:
            key: Preference key (e.g., "verbosity", "formality", "tone")
            value: Preference value (e.g., "concise", "formal", "warm")
        """
        self._learned_preferences[key] = value

        # Update config if standard preference
        if key == "verbosity":
            self._config.preferred_verbosity = value
        elif key == "formality":
            self._config.preferred_formality = value
        elif key == "tone":
            self._config.preferred_tone = value

        # Store as belief for persistence
        belief = Belief(
            subject="user",
            predicate="prefers",
            object=f"{key}:{value}",
            belief_type=BeliefType.PREFERENCE,
            source=BeliefSource.USER_CORRECTION,
            confidence=0.9,
        )
        self._belief_store.add(belief)

    # =========================================================================
    # Statistics and State
    # =========================================================================

    def get_stats(self) -> Dict:
        """Get interface statistics."""
        return {
            **self._stats,
            "session_id": self._session_id,
            "turn_number": self._turn_number,
            "feedback_history_size": len(self._feedback_history),
            "learned_preferences": self._learned_preferences.copy(),
        }

    def reset_session(self) -> None:
        """Reset for a new session."""
        self._session_id = f"mercy_session_{int(time.time())}"
        self._turn_number = 0


# =============================================================================
# Integration Helper for MercyHybridAgent
# =============================================================================

class ClaireEnabledMixin:
    """
    Mixin to add Claire integration to MercyHybridAgent.

    Usage:
        class MercyWithClaire(ClaireEnabledMixin, MercyHybridAgent):
            pass
    """

    def init_claire_interface(
        self,
        config: ClaireInterfaceConfig = DEFAULT_CLAIRE_CONFIG,
    ) -> None:
        """Initialize Claire interface."""
        if not hasattr(self, 'belief_store'):
            raise RuntimeError("MercyHybridAgent must have belief_store")
        self.claire_interface = ClaireInterface(
            belief_store=self.belief_store,
            config=config,
        )

    def generate_claire_brief(
        self,
        query: str,
        context_tags: Optional[Set[str]] = None,
    ) -> CreativeBrief:
        """Generate a brief for Claire."""
        return self.claire_interface.generate_brief(
            query=query,
            context_tags=context_tags,
        )

    def verify_claire_candidates(
        self,
        candidate_set: ClaireCandidateSet,
    ) -> List[VerificationResult]:
        """Verify candidates from Claire."""
        return self.claire_interface.verify_candidates(candidate_set)

    def select_claire_candidate(
        self,
        candidate_set: ClaireCandidateSet,
        verification_results: List[VerificationResult],
    ) -> Optional[int]:
        """Select best candidate."""
        return self.claire_interface.select_best_candidate(
            candidate_set,
            verification_results,
        )

    def process_claire_response(
        self,
        query: str,
        candidate_set: ClaireCandidateSet,
    ) -> Dict:
        """
        Full pipeline: verify candidates, select best, generate feedback.

        Returns:
            Dict with selected_index, selected_text, feedback, verification_results
        """
        # Verify all candidates
        results = self.verify_claire_candidates(candidate_set)

        # Select best
        selected_idx = self.select_claire_candidate(candidate_set, results)

        if selected_idx is not None:
            selected = candidate_set.candidates[selected_idx]
            feedback = results[selected_idx].feedback
            return {
                "selected_index": selected_idx,
                "selected_text": selected.text,
                "feedback": feedback,
                "verification_results": results,
                "success": True,
            }
        else:
            # All rejected - need to handle gracefully
            return {
                "selected_index": None,
                "selected_text": None,
                "feedback": MercyFeedback(
                    verdict=FeedbackVerdict.REJECTED,
                    context_tags=candidate_set.context_tags,
                ),
                "verification_results": results,
                "success": False,
            }


# =============================================================================
# Factory Function
# =============================================================================

def create_claire_interface(
    belief_store: BeliefStore,
    config: Optional[ClaireInterfaceConfig] = None,
) -> ClaireInterface:
    """
    Create a ClaireInterface instance.

    Args:
        belief_store: Mercy's belief store
        config: Optional configuration

    Returns:
        Configured ClaireInterface
    """
    return ClaireInterface(
        belief_store=belief_store,
        config=config or DEFAULT_CLAIRE_CONFIG,
    )
