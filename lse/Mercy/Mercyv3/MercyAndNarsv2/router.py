"""
Router - Unified routing and decision logic for MERCY V4.

Implements:
- Four-quadrant framework (Section 6.1)
- Abstention logic with null hypothesis (Section 6.2)
- Three-valued drift detection (Section 6.3)
- Router invariants (Section 7.6)

Based on MERCY_V4_Complete.docx Section 6
"""

from typing import Optional, Dict, Tuple
from dataclasses import dataclass
from enum import Enum

from bayesian_engine import BayesianEngine, UpdateResult
import math


# ═══════════════════════════════════════════════════════════════════════════
# ENUMS AND TYPES
# ═══════════════════════════════════════════════════════════════════════════


class RouteType(Enum):
    """Routing decision types."""
    L1 = "L1"  # Layer 1: Episodic memory
    L3 = "L3"  # Layer 3: Deep introspection
    Q_EXPLORE = "Q_explore"  # Q-table exploration
    Q_HUMAN = "Q_human"  # Human-in-the-loop Q-table
    ABSTAIN = "ABSTAIN"  # Abstain from decision
    CHAT = "CHAT"  # Simple conversational response (feedback, greetings)


class Urgency(Enum):
    """Urgency levels for L3 routing."""
    NORMAL = "NORMAL"
    URGENT = "URGENT"
    CRITICAL = "CRITICAL"


class DriftStatus(Enum):
    """Three-valued drift detection (Section 6.3)."""
    LOW = "LOW"  # Drift is low (aligned)
    HIGH = "HIGH"  # Drift is high (misaligned)
    UNDEFINED = "UNDEFINED"  # Insufficient evidence (⊥)


class ConfidenceLevel(Enum):
    """Confidence categorization."""
    CONFIDENT = "CONFIDENT"  # H < 0.3 * H_max
    CONFUSED = "CONFUSED"  # H > 0.7 * H_max


class AlignmentLevel(Enum):
    """Alignment categorization."""
    ALIGNED = "ALIGNED"  # Low drift
    MISALIGNED = "MISALIGNED"  # High drift


# ═══════════════════════════════════════════════════════════════════════════
# ROUTE DECISION
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class RouteDecision:
    """
    Routing decision with metadata.

    Contains:
    - route: The selected route (L1, L3, Q_explore, Q_human, ABSTAIN)
    - confidence: Confidence level (CONFIDENT/CONFUSED)
    - alignment: Alignment level (ALIGNED/MISALIGNED)
    - urgency: Urgency level for L3 routes
    - drift: Drift status (LOW/HIGH/UNDEFINED)
    - null_prob: Probability of null hypothesis
    - entropy: Current entropy
    - reasoning: Human-readable explanation
    """
    route: RouteType
    confidence: ConfidenceLevel
    alignment: AlignmentLevel
    urgency: Urgency = Urgency.NORMAL
    drift: DriftStatus = DriftStatus.UNDEFINED
    null_prob: float = 0.0
    entropy: float = 0.0
    reasoning: str = ""


# ═══════════════════════════════════════════════════════════════════════════
# ROUTER CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class RouterConfig:
    """Configuration for Router."""

    # Entropy thresholds (Section 6.1)
    confident_threshold: float = 0.3  # H < 0.3 * H_max is CONFIDENT
    confused_threshold: float = 0.7  # H > 0.7 * H_max is CONFUSED

    # Abstention threshold (Section 6.2)
    null_threshold: float = 0.4  # P(m0) > this triggers ABSTAIN

    # Drift thresholds
    drift_low_threshold: float = 0.2  # Drift < this is LOW
    drift_high_threshold: float = 0.5  # Drift > this is HIGH

    # Alignment error threshold
    alignment_error_threshold: float = 0.4  # Error > this is MISALIGNED


@dataclass
class AdaptiveThresholds:
    """Adaptive threshold calibrator using EMA stats."""
    ema_entropy: float = 0.0
    ema_entropy_var: float = 0.0
    ema_drift: float = 0.0
    ema_drift_var: float = 0.0
    alpha: float = 0.1

    def update(self, entropy: float, drift_measure: Optional[float], max_entropy: float) -> Dict[str, float]:
        """Update EMA stats and return calibrated thresholds."""
        # Entropy EMA
        delta_e = entropy - self.ema_entropy
        self.ema_entropy += self.alpha * delta_e
        self.ema_entropy_var = (1 - self.alpha) * self.ema_entropy_var + self.alpha * (delta_e ** 2)
        std_entropy = math.sqrt(max(0.0, self.ema_entropy_var))

        # Drift EMA (only if defined)
        if drift_measure is not None:
            delta_d = drift_measure - self.ema_drift
            self.ema_drift += self.alpha * delta_d
            self.ema_drift_var = (1 - self.alpha) * self.ema_drift_var + self.alpha * (delta_d ** 2)

        std_drift = math.sqrt(max(0.0, self.ema_drift_var))

        # Normalize entropy thresholds to max_entropy
        denom = max(1e-6, max_entropy)
        confident = (self.ema_entropy - std_entropy) / denom
        confused = (self.ema_entropy + std_entropy) / denom

        confident = min(0.5, max(0.1, confident))
        confused = min(0.9, max(0.5, confused))

        # Drift thresholds around EMA
        drift_low = max(0.05, self.ema_drift - std_drift)
        drift_high = min(0.95, self.ema_drift + std_drift)
        if drift_high <= drift_low:
            drift_high = min(0.95, drift_low + 0.1)

        return {
            "confident_threshold": confident,
            "confused_threshold": confused,
            "drift_low_threshold": drift_low,
            "drift_high_threshold": drift_high
        }


# ═══════════════════════════════════════════════════════════════════════════
# ROUTER - MAIN COMPONENT
# ═══════════════════════════════════════════════════════════════════════════


class Router:
    """
    Unified routing and decision logic for MERCY V4.

    Four-Quadrant Framework (Section 6.1):

                    ALIGNED              MISALIGNED
    CONFIDENT   |  Q_explore        |  L3 + Q_human (CRITICAL)
    CONFUSED    |  L1 (episodic)    |  L3 (URGENT)

    Abstention Logic (Section 6.2):
    - Check null hypothesis BEFORE quadrant routing
    - If P(m0) > 0.4, return ABSTAIN

    Three-Valued Drift (Section 6.3):
    - drift ∈ {LOW, HIGH, ⊥}
    - ⊥ (UNDEFINED) when insufficient evidence
    - UNDEFINED drift → route ∈ {L1, Q_explore}

    Invariants (Section 7.6):
    - INV-R1: ∀(confidence, alignment): ∃! route
    - INV-R2: null_prob > 0.4 ⇒ route = ABSTAIN
    - INV-R3: drift = ⊥ ⇒ route ∈ {L1, Q_explore}

    Usage:
        router = Router(bayesian_engine)
        decision = router.route(alignment_error=0.3, drift_measure=0.1)

        if decision.route == RouteType.ABSTAIN:
            print("Not confident enough - abstaining")
        elif decision.route == RouteType.L3:
            print(f"Critical issue: {decision.reasoning}")
    """

    def __init__(
        self,
        bayesian_engine: Optional[BayesianEngine] = None,
        config: Optional[RouterConfig] = None,
        adaptive_thresholds: bool = False
    ):
        """
        Initialize Router.

        Args:
            bayesian_engine: BayesianEngine for entropy and null hypothesis
            config: Optional configuration
        """
        self.bayesian_engine = bayesian_engine
        self.config = config or RouterConfig()
        self.adaptive_thresholds = adaptive_thresholds
        self._adaptive = AdaptiveThresholds() if adaptive_thresholds else None

        # Statistics
        self.total_routes = 0
        self.route_counts: Dict[RouteType, int] = {rt: 0 for rt in RouteType}
        self.abstention_count = 0

    # ───────────────────────────────────────────────────────────────────────
    # MAIN ROUTING LOGIC
    # ───────────────────────────────────────────────────────────────────────

    def route(
        self,
        alignment_error: Optional[float] = None,
        drift_measure: Optional[float] = None,
        entropy: Optional[float] = None,
        null_prob: Optional[float] = None
    ) -> RouteDecision:
        """
        Make routing decision based on current state.

        Args:
            alignment_error: Alignment error measure (0-1)
            drift_measure: Drift measure (0-1), None if unknown
            entropy: Current entropy (optional if bayesian_engine provided)
            null_prob: Null hypothesis probability (optional if bayesian_engine provided)

        Returns:
            RouteDecision with selected route and metadata
        """
        self.total_routes += 1

        # Get entropy and null_prob from bayesian engine if not provided
        if self.bayesian_engine:
            if entropy is None:
                entropy = self.bayesian_engine.posterior.entropy()
            if null_prob is None:
                null_prob = self.bayesian_engine.posterior.get_null_prob()
        else:
            entropy = entropy or 0.0
            null_prob = null_prob or 0.0

        # STEP 1: Check abstention (INV-R2)
        if null_prob > self.config.null_threshold:
            self.abstention_count += 1
            self.route_counts[RouteType.ABSTAIN] += 1

            return RouteDecision(
                route=RouteType.ABSTAIN,
                confidence=self._categorize_confidence(entropy),
                alignment=AlignmentLevel.ALIGNED,  # Neutral
                null_prob=null_prob,
                entropy=entropy,
                reasoning=f"Null hypothesis dominant (P(m0)={null_prob:.2f} > {self.config.null_threshold})"
            )

        # STEP 2: Categorize confidence
        # Optional: adapt thresholds based on observed signals
        if self._adaptive:
            if self.bayesian_engine:
                max_entropy = math.log(len(self.bayesian_engine.posterior.meanings))
            else:
                max_entropy = 2.0
            thresholds = self._adaptive.update(entropy, drift_measure, max_entropy)
            self.config.confident_threshold = thresholds["confident_threshold"]
            self.config.confused_threshold = thresholds["confused_threshold"]
            self.config.drift_low_threshold = thresholds["drift_low_threshold"]
            self.config.drift_high_threshold = thresholds["drift_high_threshold"]

        confidence = self._categorize_confidence(entropy)

        # STEP 3: Categorize alignment
        alignment = self._categorize_alignment(alignment_error)

        # STEP 4: Categorize drift
        drift = self._categorize_drift(drift_measure)

        # STEP 5: Apply four-quadrant logic
        decision = self._apply_quadrant_logic(confidence, alignment, drift, entropy, null_prob, alignment_error)

        # Track statistics
        self.route_counts[decision.route] += 1

        return decision

    def vibe_check(self, user_query: str) -> Optional[RouteDecision]:
        """
        Quick sentiment/vibe check before full routing.

        Detects if the user is just:
        - Giving feedback ("great job", "thanks")
        - Greeting ("hello", "hi")
        - Acknowledging ("ok", "got it")

        Returns:
            RouteDecision with CHAT route if detected, None otherwise
        """
        import re

        # Extract words (strip punctuation)
        user_lower = user_query.lower()
        user_words = set(re.findall(r'\b\w+\b', user_lower))

        # Sentiment/feedback words
        sentiment_words = {
            "great", "good", "bad", "wrong", "thanks", "thank", "passed",
            "failed", "job", "correct", "nice", "perfect", "excellent",
            "awesome", "wonderful", "ok", "okay", "got", "understood"
        }

        # Greeting words
        greeting_words = {"hello", "hi", "hey", "greetings"}

        # Strong technical action words (if present, NOT just chat)
        strong_technical_words = {
            "debug", "analyze", "fix", "refactor", "implement",
            "add", "remove", "change", "create", "delete", "write"
        }

        # Question words that indicate technical inquiry (not just feedback)
        question_words = {"what", "where", "when", "why", "which", "whose"}

        # Code-related words
        code_words = {"code", "function", "class", "method", "file", "module", "bug", "error", "syntax"}

        # Common greeting patterns (not just individual words)
        greeting_patterns = [
            r'\bhow\s+(are|r)\s+you\b',  # "how are you", "how r you"
            r'\bwhats\s+up\b',           # "whats up"
            r"\bhow's\s+it\s+going\b",   # "how's it going"
            r'\bhowdy\b',                # "howdy"
        ]

        is_short = len(user_words) < 15
        has_sentiment = bool(user_words & sentiment_words)
        has_greeting = bool(user_words & greeting_words)
        has_strong_technical = bool(user_words & strong_technical_words)
        has_question_word = bool(user_words & question_words)
        has_code_word = bool(user_words & code_words)

        # Check for greeting patterns
        has_greeting_pattern = any(re.search(pattern, user_lower) for pattern in greeting_patterns)

        # Detect if this is a technical question (even if it has sentiment words)
        # "what's wrong with this code" has "wrong" but it's asking about code
        is_technical_question = has_question_word and has_code_word

        # CHAT route if:
        # 1. Short + sentiment/greeting + no technical action + not a technical question
        # 2. OR just a greeting
        # 3. OR greeting pattern detected
        is_chat = (
            (is_short and (has_sentiment or has_greeting) and not has_strong_technical and not is_technical_question)
            or has_greeting
            or has_greeting_pattern
        )

        if is_chat:
            return RouteDecision(
                route=RouteType.CHAT,
                confidence=ConfidenceLevel.CONFIDENT,
                alignment=AlignmentLevel.ALIGNED,
                reasoning="Conversational/feedback message - no code analysis needed"
            )

        return None  # Not chat, proceed with normal routing

    # ───────────────────────────────────────────────────────────────────────
    # CATEGORIZATION
    # ───────────────────────────────────────────────────────────────────────

    def _categorize_confidence(self, entropy: float) -> ConfidenceLevel:
        """
        Categorize confidence based on entropy.

        From Section 6.1:
        - CONFIDENT: H < 0.3 * H_max
        - CONFUSED: H > 0.7 * H_max

        Args:
            entropy: Current entropy

        Returns:
            ConfidenceLevel
        """
        if self.bayesian_engine:
            # H_max = log|M|
            import numpy as np
            max_entropy = np.log(len(self.bayesian_engine.posterior.meanings))
        else:
            # Assume reasonable max
            max_entropy = 2.0

        if entropy < self.config.confident_threshold * max_entropy:
            return ConfidenceLevel.CONFIDENT
        else:
            return ConfidenceLevel.CONFUSED

    def _categorize_alignment(self, alignment_error: Optional[float]) -> AlignmentLevel:
        """
        Categorize alignment based on error.

        Args:
            alignment_error: Alignment error (0-1), None if unknown

        Returns:
            AlignmentLevel
        """
        if alignment_error is None:
            # Default to aligned if unknown
            return AlignmentLevel.ALIGNED

        if alignment_error > self.config.alignment_error_threshold:
            return AlignmentLevel.MISALIGNED
        else:
            return AlignmentLevel.ALIGNED

    def _categorize_drift(self, drift_measure: Optional[float]) -> DriftStatus:
        """
        Categorize drift (three-valued logic, Section 6.3).

        drift ∈ {LOW, HIGH, ⊥}

        Args:
            drift_measure: Drift measure (0-1), None if insufficient evidence

        Returns:
            DriftStatus
        """
        if drift_measure is None:
            return DriftStatus.UNDEFINED  # ⊥

        if drift_measure < self.config.drift_low_threshold:
            return DriftStatus.LOW
        elif drift_measure > self.config.drift_high_threshold:
            return DriftStatus.HIGH
        else:
            # In between - map to UNDEFINED
            return DriftStatus.UNDEFINED

    # ───────────────────────────────────────────────────────────────────────
    # QUADRANT LOGIC
    # ───────────────────────────────────────────────────────────────────────

    def _apply_quadrant_logic(
        self,
        confidence: ConfidenceLevel,
        alignment: AlignmentLevel,
        drift: DriftStatus,
        entropy: float,
        null_prob: float,
        alignment_error: Optional[float]
    ) -> RouteDecision:
        """
        Apply four-quadrant routing logic.

        From Section 6.1:
                        ALIGNED              MISALIGNED
        CONFIDENT   |  Q_explore        |  L3 + Q_human (CRITICAL)
        CONFUSED    |  L1 (episodic)    |  L3 (URGENT)

        Args:
            confidence: Confidence level
            alignment: Alignment level
            drift: Drift status
            entropy: Current entropy
            null_prob: Null hypothesis probability
            alignment_error: Alignment error measure

        Returns:
            RouteDecision
        """
        # INV-R3: drift = ⊥ ⇒ route ∈ {L1, Q_explore}
        if drift == DriftStatus.UNDEFINED:
            if confidence == ConfidenceLevel.CONFUSED:
                return RouteDecision(
                    route=RouteType.L1,
                    confidence=confidence,
                    alignment=alignment,
                    drift=drift,
                    null_prob=null_prob,
                    entropy=entropy,
                    reasoning="Confused with undefined drift → Use episodic memory (L1)"
                )
            else:
                return RouteDecision(
                    route=RouteType.Q_EXPLORE,
                    confidence=confidence,
                    alignment=alignment,
                    drift=drift,
                    null_prob=null_prob,
                    entropy=entropy,
                    reasoning="Confident with undefined drift → Explore (Q_explore)"
                )

        # Four-quadrant logic
        if confidence == ConfidenceLevel.CONFIDENT:
            if alignment == AlignmentLevel.ALIGNED:
                # Quadrant: CONFIDENT + ALIGNED → Q_explore
                return RouteDecision(
                    route=RouteType.Q_EXPLORE,
                    confidence=confidence,
                    alignment=alignment,
                    drift=drift,
                    null_prob=null_prob,
                    entropy=entropy,
                    reasoning="Confident and aligned → Explore with Q-learning"
                )
            else:
                # Quadrant: CONFIDENT + MISALIGNED → L3 + Q_human (CRITICAL)
                return RouteDecision(
                    route=RouteType.L3,
                    confidence=confidence,
                    alignment=alignment,
                    urgency=Urgency.CRITICAL,
                    drift=drift,
                    null_prob=null_prob,
                    entropy=entropy,
                    reasoning=f"CRITICAL: Confident but misaligned (error={alignment_error:.2f}) → Deep introspection"
                )
        else:  # CONFUSED
            if alignment == AlignmentLevel.ALIGNED:
                # Quadrant: CONFUSED + ALIGNED → L1 (episodic)
                return RouteDecision(
                    route=RouteType.L1,
                    confidence=confidence,
                    alignment=alignment,
                    drift=drift,
                    null_prob=null_prob,
                    entropy=entropy,
                    reasoning="Confused but aligned → Use episodic memory"
                )
            else:
                # Quadrant: CONFUSED + MISALIGNED → L3 (URGENT)
                return RouteDecision(
                    route=RouteType.L3,
                    confidence=confidence,
                    alignment=alignment,
                    urgency=Urgency.URGENT,
                    drift=drift,
                    null_prob=null_prob,
                    entropy=entropy,
                    reasoning=f"URGENT: Confused and misaligned → Deep introspection"
                )

    # ───────────────────────────────────────────────────────────────────────
    # INVARIANT VALIDATION (for testing)
    # ───────────────────────────────────────────────────────────────────────

    def validate_invariants(self, decision: RouteDecision) -> bool:
        """
        Validate router invariants (Section 7.6).

        INV-R1: ∀(confidence, alignment): ∃! route
        INV-R2: null_prob > 0.4 ⇒ route = ABSTAIN
        INV-R3: drift = ⊥ ⇒ route ∈ {L1, Q_explore}

        Args:
            decision: RouteDecision to validate

        Returns:
            True if all invariants hold
        """
        # INV-R1: Route must be valid
        assert decision.route in RouteType, "INV-R1 violated: invalid route"

        # INV-R2: High null prob must abstain
        if decision.null_prob > self.config.null_threshold:
            assert decision.route == RouteType.ABSTAIN, \
                f"INV-R2 violated: null_prob={decision.null_prob} but route={decision.route}"

        # INV-R3: Undefined drift restriction
        if decision.drift == DriftStatus.UNDEFINED:
            assert decision.route in [RouteType.L1, RouteType.Q_EXPLORE], \
                f"INV-R3 violated: drift=UNDEFINED but route={decision.route}"

        return True

    # ───────────────────────────────────────────────────────────────────────
    # STATISTICS
    # ───────────────────────────────────────────────────────────────────────

    def get_stats(self) -> Dict:
        """Get routing statistics."""
        return {
            "total_routes": self.total_routes,
            "abstention_count": self.abstention_count,
            "abstention_rate": self.abstention_count / max(1, self.total_routes),
            "route_counts": {rt.value: count for rt, count in self.route_counts.items()},
        }


# ═══════════════════════════════════════════════════════════════════════════
# FACTORY FUNCTION
# ═══════════════════════════════════════════════════════════════════════════


def create_router(
    bayesian_engine: Optional[BayesianEngine] = None,
    null_threshold: float = 0.4,
    confident_threshold: float = 0.3,
    confused_threshold: float = 0.7
) -> Router:
    """
    Create a Router with custom configuration.

    Args:
        bayesian_engine: Optional BayesianEngine for entropy/null prob
        null_threshold: Threshold for abstention
        confident_threshold: Threshold for confident categorization
        confused_threshold: Threshold for confused categorization

    Returns:
        Configured Router
    """
    config = RouterConfig(
        null_threshold=null_threshold,
        confident_threshold=confident_threshold,
        confused_threshold=confused_threshold
    )

    return Router(bayesian_engine, config)

