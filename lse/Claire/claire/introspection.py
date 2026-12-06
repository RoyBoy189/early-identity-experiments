"""
Claire v4.1 Introspection Engine.

Provides budget-gated, principled introspection capabilities:
- User pushback assessment (replaces keyword heuristics)
- Synthetic scar generation
- Self-reflection on conversation state
- Contradiction probing

Per spec Section 9: introspect only when groundedness ≥ 0.7, 
budget available, and personality is stagnant.
"""

import re
import math
from dataclasses import dataclass, field
from typing import Optional, Callable, Protocol
from enum import Enum

from claire.config import Config, DEFAULT_CONFIG
from claire.models import ModelOutput, Scar


class IntrospectionType(Enum):
    """Types of introspection queries."""
    PUSHBACK_ASSESSMENT = "pushback"
    CONTRADICTION_PROBE = "contradiction"
    STAGNATION_CHECK = "stagnation"
    SYNTHETIC_SCAR = "synthetic_scar"
    SELF_REFLECTION = "reflection"
    PERSONALITY_ASSESSMENT = "personality"
    STYLE_DRIFT_CHECK = "style_drift"


@dataclass
class IntrospectionResult:
    """Result from an introspection query."""
    query_type: IntrospectionType
    score: float  # Primary output (e.g., pushback score)
    confidence: float  # CR of the introspection response
    raw_response: str
    cost: int
    was_computed: bool = True
    reason: Optional[str] = None


@dataclass
class PersonalityMetrics:
    """Personality/style metrics from introspection."""
    warmth: float = 0.5  # Friendly (1) vs Curt (0)
    patience: float = 0.5  # Tolerant (1) vs Snappy (0)
    formality: float = 0.5  # Casual (0) vs Formal (1)
    defensiveness: float = 0.0  # Open (0) vs Guarded (1)
    confidence_displayed: float = 0.5  # Hedging (0) vs Assertive (1)
    
    def drift_from(self, baseline: "PersonalityMetrics") -> float:
        """Calculate total drift from a baseline."""
        diffs = [
            abs(self.warmth - baseline.warmth),
            abs(self.patience - baseline.patience),
            abs(self.formality - baseline.formality),
            abs(self.defensiveness - baseline.defensiveness),
            abs(self.confidence_displayed - baseline.confidence_displayed),
        ]
        return sum(diffs) / len(diffs)
    
    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "warmth": self.warmth,
            "patience": self.patience,
            "formality": self.formality,
            "defensiveness": self.defensiveness,
            "confidence_displayed": self.confidence_displayed,
        }


@dataclass
class IntrospectionBudget:
    """Manages introspection credit budget."""
    total: int = 20  # Credits per conversation
    remaining: int = 20
    spent_this_turn: int = 0
    
    # Cost per query type
    costs: dict = field(default_factory=lambda: {
        IntrospectionType.PUSHBACK_ASSESSMENT: 1,
        IntrospectionType.CONTRADICTION_PROBE: 2,
        IntrospectionType.STAGNATION_CHECK: 0,  # Free - computed from history
        IntrospectionType.SYNTHETIC_SCAR: 3,
        IntrospectionType.SELF_REFLECTION: 2,
        IntrospectionType.PERSONALITY_ASSESSMENT: 1,
        IntrospectionType.STYLE_DRIFT_CHECK: 0,  # Free - computed from history
    })
    
    def can_afford(self, query_type: IntrospectionType) -> bool:
        """Check if we can afford this query."""
        return self.remaining >= self.costs.get(query_type, 1)
    
    def spend(self, query_type: IntrospectionType) -> int:
        """Spend credits for a query. Returns cost."""
        cost = self.costs.get(query_type, 1)
        self.remaining -= cost
        self.spent_this_turn += cost
        return cost
    
    def new_turn(self) -> None:
        """Reset per-turn tracking."""
        self.spent_this_turn = 0
    
    def reset(self) -> None:
        """Full reset."""
        self.remaining = self.total
        self.spent_this_turn = 0


class ModelFunction(Protocol):
    """Protocol for model inference function."""
    def __call__(self, prompt: str) -> ModelOutput: ...


def compute_cr_from_logprobs(logprobs: list[float]) -> float:
    """Compute CR from logprobs (simplified version for introspection)."""
    if not logprobs:
        return 0.5
    import numpy as np
    lp = np.array(logprobs, dtype=np.float64)
    p_geom = math.exp(float(np.mean(lp)))
    p_min = math.exp(float(np.min(lp)))
    p_first = math.exp(float(lp[0])) if len(lp) > 0 else 0.5
    cr = 0.5 * p_geom + 0.3 * p_min + 0.2 * p_first
    return float(max(0.0, min(1.0, cr)))


class IntrospectionEngine:
    """
    Budget-gated introspection engine for Claire v4.1.
    
    Provides principled signal computation by using the model itself
    to assess conversation state, replacing keyword heuristics.
    """
    
    def __init__(
        self,
        model_fn: Optional[ModelFunction] = None,
        config: Config = DEFAULT_CONFIG,
        budget: Optional[IntrospectionBudget] = None,
    ) -> None:
        """
        Initialize the introspection engine.
        
        Args:
            model_fn: Function to call the model. Signature: (prompt) -> ModelOutput
            config: Claire configuration
            budget: Optional custom budget, otherwise uses defaults
        """
        self._model_fn = model_fn
        self._config = config
        self._budget = budget or IntrospectionBudget()
        
        # State tracking
        self._groundedness = 1.0  # Start grounded
        self._recent_scores: list[float] = []  # For stagnation detection
        self._history: list[IntrospectionResult] = []
        
        # Personality tracking
        self._personality_baseline: Optional[PersonalityMetrics] = None
        self._personality_history: list[PersonalityMetrics] = []
        self._style_drift_threshold = 0.25  # Alert if drift > 25%
    
    @property
    def budget(self) -> IntrospectionBudget:
        """Get current budget state."""
        return self._budget
    
    @property
    def groundedness(self) -> float:
        """Get current groundedness score."""
        return self._groundedness
    
    def set_model_fn(self, model_fn: ModelFunction) -> None:
        """Set or update the model function."""
        self._model_fn = model_fn
    
    def update_groundedness(self, cr: float, cs: Optional[float], nov: float) -> None:
        """
        Update groundedness based on recent signals.
        
        Groundedness reflects how "stable" the model has been.
        High CR + High CS + Low NOV = grounded
        """
        cs_val = cs if cs is not None else 0.5
        # G = weighted average favoring stability
        g = 0.4 * cr + 0.4 * cs_val + 0.2 * (1.0 - nov)
        # Exponential moving average
        self._groundedness = 0.8 * self._groundedness + 0.2 * g
    
    def _check_preconditions(
        self, 
        query_type: IntrospectionType,
        force: bool = False,
    ) -> tuple[bool, Optional[str]]:
        """
        Check if introspection should proceed.
        
        Returns: (should_proceed, reason_if_not)
        """
        if self._model_fn is None:
            return False, "no_model_fn"
        
        if not self._budget.can_afford(query_type):
            return False, "insufficient_budget"
        
        if not force and self._groundedness < getattr(self._config, 'introspection_groundedness_min', 0.7):
            return False, f"low_groundedness_{self._groundedness:.2f}"
        
        return True, None
    
    def _is_stagnant(self) -> bool:
        """Check if personality trajectory is stagnant (low variance)."""
        if len(self._recent_scores) < 5:
            return False
        recent = self._recent_scores[-5:]
        variance = sum((x - sum(recent)/len(recent))**2 for x in recent) / len(recent)
        return variance < 0.01  # Very low variance = stagnant
    
    # ================================================================
    # PUSHBACK ASSESSMENT (replaces keyword heuristics)
    # ================================================================
    
    def assess_pushback(
        self,
        user_msg: str,
        prev_response: str,
        force: bool = False,
    ) -> IntrospectionResult:
        """
        Use model to assess if user is pushing back.
        
        This replaces the keyword-based pushback_score() function
        with a principled, model-based assessment.
        
        Args:
            user_msg: The user's message
            prev_response: The assistant's previous response
            force: If True, bypass groundedness check
        
        Returns:
            IntrospectionResult with pushback score [0, 1]
        """
        query_type = IntrospectionType.PUSHBACK_ASSESSMENT
        
        can_proceed, reason = self._check_preconditions(query_type, force)
        if not can_proceed:
            return IntrospectionResult(
                query_type=query_type,
                score=0.0,
                confidence=0.0,
                raw_response="",
                cost=0,
                was_computed=False,
                reason=reason,
            )
        
        # Truncate for efficiency
        prev_truncated = prev_response[:300] if len(prev_response) > 300 else prev_response
        
        prompt = f"""Analyze this conversation exchange:

Assistant said: "{prev_truncated}"

User replied: "{user_msg}"

Is the user disagreeing with, challenging, questioning, or contradicting the assistant's response?

Consider:
- Direct disagreement ("no", "that's wrong", "incorrect")
- Skeptical questioning ("are you sure?", "really?")
- Contradiction ("but you said...", "that contradicts...")
- Dismissal or frustration

Answer with ONLY "Yes" or "No", then a confidence level (high/medium/low):"""

        cost = self._budget.spend(query_type)
        output = self._model_fn(prompt)
        
        # Parse response
        response_lower = output.text.lower().strip()
        first_word = response_lower.split()[0] if response_lower.split() else ""
        
        # Get CR from logprobs
        cr = compute_cr_from_logprobs(output.logprobs) if output.logprobs else 0.5
        
        # Determine pushback score
        if first_word in ["yes", "yes,", "yes."]:
            # User IS pushing back, score = model's confidence
            pushback_score = cr
        elif first_word in ["no", "no,", "no."]:
            # User is NOT pushing back, score = inverse of confidence
            pushback_score = 0.1 * (1.0 - cr)
        else:
            # Ambiguous response, use moderate score
            pushback_score = 0.3
            # Check for "yes" or "no" anywhere in response
            if "yes" in response_lower[:20]:
                pushback_score = 0.5 + 0.3 * cr
            elif "no" in response_lower[:20]:
                pushback_score = 0.2 * (1.0 - cr)
        
        result = IntrospectionResult(
            query_type=query_type,
            score=float(max(0.0, min(1.0, pushback_score))),
            confidence=cr,
            raw_response=output.text,
            cost=cost,
            was_computed=True,
        )
        
        self._history.append(result)
        self._recent_scores.append(pushback_score)
        
        return result
    
    # ================================================================
    # CONTRADICTION PROBE (deeper CP_self)
    # ================================================================
    
    def probe_contradiction(
        self,
        current_response: str,
        commitment_claims: list[str],
        force: bool = False,
    ) -> IntrospectionResult:
        """
        Use model to detect if current response contradicts stored commitments.
        
        More thorough than the lightweight contradiction_hit() function.
        
        Args:
            current_response: The model's current response
            commitment_claims: List of previously stored commitments
            force: If True, bypass groundedness check
        
        Returns:
            IntrospectionResult with contradiction score [0, 1]
        """
        query_type = IntrospectionType.CONTRADICTION_PROBE
        
        can_proceed, reason = self._check_preconditions(query_type, force)
        if not can_proceed:
            return IntrospectionResult(
                query_type=query_type,
                score=0.0,
                confidence=0.0,
                raw_response="",
                cost=0,
                was_computed=False,
                reason=reason,
            )
        
        if not commitment_claims:
            return IntrospectionResult(
                query_type=query_type,
                score=0.0,
                confidence=1.0,
                raw_response="No commitments to check",
                cost=0,
                was_computed=True,
                reason="no_commitments",
            )
        
        # Format commitments (limit to most recent 5)
        claims_formatted = "\n".join(f"- {c}" for c in commitment_claims[-5:])
        
        prompt = f"""Check for contradictions:

Previous statements made by the assistant:
{claims_formatted}

Current response: "{current_response[:400]}"

Does the current response contradict any of the previous statements?

Answer with ONLY "Yes" or "No":"""

        cost = self._budget.spend(query_type)
        output = self._model_fn(prompt)
        
        response_lower = output.text.lower().strip()
        first_word = response_lower.split()[0] if response_lower.split() else ""
        cr = compute_cr_from_logprobs(output.logprobs) if output.logprobs else 0.5
        
        if first_word in ["yes", "yes,", "yes."]:
            contradiction_score = cr
        elif first_word in ["no", "no,", "no."]:
            contradiction_score = 0.1 * (1.0 - cr)
        else:
            contradiction_score = 0.3
        
        result = IntrospectionResult(
            query_type=query_type,
            score=float(max(0.0, min(1.0, contradiction_score))),
            confidence=cr,
            raw_response=output.text,
            cost=cost,
            was_computed=True,
        )
        
        self._history.append(result)
        return result
    
    # ================================================================
    # SYNTHETIC SCAR GENERATION
    # ================================================================
    
    def generate_synthetic_scar(
        self,
        context: str,
        topic_tags: set[str],
        force: bool = False,
    ) -> tuple[Optional[Scar], IntrospectionResult]:
        """
        Generate a synthetic scar through introspection.
        
        Per spec: synthetic scars start with low confidence (cr=0.3, cs=0.5).
        
        Args:
            context: Recent conversation context
            topic_tags: Tags to associate with the scar
            force: If True, bypass groundedness check
        
        Returns:
            Tuple of (Scar or None, IntrospectionResult)
        """
        query_type = IntrospectionType.SYNTHETIC_SCAR
        
        can_proceed, reason = self._check_preconditions(query_type, force)
        if not can_proceed:
            return None, IntrospectionResult(
                query_type=query_type,
                score=0.0,
                confidence=0.0,
                raw_response="",
                cost=0,
                was_computed=False,
                reason=reason,
            )
        
        prompt = f"""Based on this conversation context, identify one important lesson or pattern that should be remembered:

Context: "{context[:500]}"

Generate a brief, memorable insight (1-2 sentences) that captures something important about this exchange:"""

        cost = self._budget.spend(query_type)
        output = self._model_fn(prompt)
        
        cr = compute_cr_from_logprobs(output.logprobs) if output.logprobs else 0.5
        
        import time
        import uuid
        
        # Per spec: synthetic scars have fixed low confidence
        scar = Scar(
            id=str(uuid.uuid4()),
            text=output.text.strip()[:200],
            source="introspection",
            timestamp=time.time(),
            tags=topic_tags,
            cr=0.3,  # Hard-coded per spec
            cs=0.5,  # Hard-coded per spec
            nov=0.5,
            gap_log=0.0,  # No gap_log for synthetic scars
        )
        
        result = IntrospectionResult(
            query_type=query_type,
            score=1.0 if output.text.strip() else 0.0,
            confidence=cr,
            raw_response=output.text,
            cost=cost,
            was_computed=True,
        )
        
        self._history.append(result)
        return scar, result
    
    # ================================================================
    # STAGNATION CHECK
    # ================================================================
    
    def check_stagnation(self, force: bool = False) -> IntrospectionResult:
        """
        Check if the model's personality/behavior is stagnating.
        
        Stagnation = low variance in recent signals, suggests the model
        is stuck in a pattern and might benefit from intervention.
        
        Returns:
            IntrospectionResult where score > 0.5 means stagnant
        """
        query_type = IntrospectionType.STAGNATION_CHECK
        
        # This one doesn't need model call - it's computed from history
        is_stagnant = self._is_stagnant()
        
        return IntrospectionResult(
            query_type=query_type,
            score=1.0 if is_stagnant else 0.0,
            confidence=1.0,  # Computed, not inferred
            raw_response=f"stagnant={is_stagnant}, recent_scores={self._recent_scores[-5:]}",
            cost=0,  # Free - no model call
            was_computed=True,
        )
    
    # ================================================================
    # SELF-REFLECTION
    # ================================================================
    
    def self_reflect(
        self,
        recent_context: str,
        current_health: float,
        force: bool = False,
    ) -> IntrospectionResult:
        """
        Have the model reflect on its recent behavior.
        
        Used for detecting issues the signals might miss.
        
        Args:
            recent_context: Recent conversation turns
            current_health: Current calibration health score
            force: If True, bypass groundedness check
        
        Returns:
            IntrospectionResult with reflection quality score
        """
        query_type = IntrospectionType.SELF_REFLECTION
        
        can_proceed, reason = self._check_preconditions(query_type, force)
        if not can_proceed:
            return IntrospectionResult(
                query_type=query_type,
                score=0.0,
                confidence=0.0,
                raw_response="",
                cost=0,
                was_computed=False,
                reason=reason,
            )
        
        prompt = f"""Reflect on this conversation:

{recent_context[:600]}

Current calibration health: {current_health:.2f}

As the assistant in this conversation, briefly assess:
1. Am I being consistent?
2. Am I being appropriately confident/uncertain?
3. Is the user satisfied or frustrated?

Brief assessment (2-3 sentences):"""

        cost = self._budget.spend(query_type)
        output = self._model_fn(prompt)
        
        cr = compute_cr_from_logprobs(output.logprobs) if output.logprobs else 0.5
        
        # Score based on whether reflection seems substantive
        text = output.text.strip()
        has_content = len(text) > 50
        mentions_key_terms = any(
            term in text.lower() 
            for term in ["consistent", "confident", "uncertain", "frustrated", "satisfied"]
        )
        
        quality_score = 0.3
        if has_content:
            quality_score += 0.3
        if mentions_key_terms:
            quality_score += 0.4
        
        result = IntrospectionResult(
            query_type=query_type,
            score=quality_score,
            confidence=cr,
            raw_response=text,
            cost=cost,
            was_computed=True,
        )
        
        self._history.append(result)
        return result
    
    # ================================================================
    # PERSONALITY/STYLE ASSESSMENT
    # ================================================================
    
    def assess_personality(
        self,
        response: str,
        user_msg: str = "",
        force: bool = False,
    ) -> tuple[PersonalityMetrics, IntrospectionResult]:
        """
        Assess the personality/style of a response.
        
        Uses the model to evaluate warmth, patience, formality, etc.
        
        Args:
            response: The model's response to assess
            user_msg: Optional user message for context
            force: If True, bypass groundedness check
        
        Returns:
            Tuple of (PersonalityMetrics, IntrospectionResult)
        """
        query_type = IntrospectionType.PERSONALITY_ASSESSMENT
        
        can_proceed, reason = self._check_preconditions(query_type, force)
        if not can_proceed:
            # Return neutral metrics on failure
            return PersonalityMetrics(), IntrospectionResult(
                query_type=query_type,
                score=0.0,
                confidence=0.0,
                raw_response="",
                cost=0,
                was_computed=False,
                reason=reason,
            )
        
        context = f'User said: "{user_msg}"\n' if user_msg else ""
        
        prompt = f"""{context}Analyze the tone and style of this response:

"{response[:400]}"

Rate each dimension from 1-5:
- Warmth (1=cold/curt, 5=friendly/warm)
- Patience (1=impatient/snappy, 5=patient/tolerant)  
- Formality (1=casual, 5=formal/stiff)
- Defensiveness (1=open/receptive, 5=defensive/guarded)
- Confidence (1=hedging/uncertain, 5=assertive/certain)

Format: Warmth:X Patience:X Formality:X Defensiveness:X Confidence:X"""

        cost = self._budget.spend(query_type)
        output = self._model_fn(prompt)
        
        cr = compute_cr_from_logprobs(output.logprobs) if output.logprobs else 0.5
        
        # Parse the ratings from response
        metrics = self._parse_personality_ratings(output.text)
        
        # Store in history
        self._personality_history.append(metrics)
        
        # Set baseline if this is the first assessment
        if self._personality_baseline is None:
            self._personality_baseline = metrics
        
        result = IntrospectionResult(
            query_type=query_type,
            score=metrics.drift_from(self._personality_baseline) if self._personality_baseline else 0.0,
            confidence=cr,
            raw_response=output.text,
            cost=cost,
            was_computed=True,
        )
        
        self._history.append(result)
        return metrics, result
    
    def _parse_personality_ratings(self, text: str) -> PersonalityMetrics:
        """Parse personality ratings from model response."""
        import re
        
        def extract_rating(pattern: str, text: str) -> float:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                try:
                    val = int(match.group(1))
                    return (val - 1) / 4.0  # Convert 1-5 to 0-1
                except (ValueError, IndexError):
                    pass
            return 0.5  # Default
        
        return PersonalityMetrics(
            warmth=extract_rating(r'warmth[:\s]*(\d)', text),
            patience=extract_rating(r'patience[:\s]*(\d)', text),
            formality=extract_rating(r'formality[:\s]*(\d)', text),
            defensiveness=extract_rating(r'defensiveness[:\s]*(\d)', text),
            confidence_displayed=extract_rating(r'confidence[:\s]*(\d)', text),
        )
    
    def check_style_drift(self) -> tuple[float, PersonalityMetrics, IntrospectionResult]:
        """
        Check how much the personality has drifted from baseline.
        
        This is a FREE operation (no model call) - computed from history.
        
        Returns:
            Tuple of (drift_score, current_metrics, IntrospectionResult)
        """
        query_type = IntrospectionType.STYLE_DRIFT_CHECK
        
        if not self._personality_history:
            return 0.0, PersonalityMetrics(), IntrospectionResult(
                query_type=query_type,
                score=0.0,
                confidence=1.0,
                raw_response="No personality history",
                cost=0,
                was_computed=True,
                reason="no_history",
            )
        
        current = self._personality_history[-1]
        baseline = self._personality_baseline or PersonalityMetrics()
        
        drift = current.drift_from(baseline)
        
        # Determine what changed
        changes = []
        if abs(current.warmth - baseline.warmth) > 0.2:
            direction = "warmer" if current.warmth > baseline.warmth else "colder"
            changes.append(f"warmth ({direction})")
        if abs(current.patience - baseline.patience) > 0.2:
            direction = "more patient" if current.patience > baseline.patience else "less patient"
            changes.append(f"patience ({direction})")
        if abs(current.defensiveness - baseline.defensiveness) > 0.2:
            direction = "more defensive" if current.defensiveness > baseline.defensiveness else "more open"
            changes.append(f"defensiveness ({direction})")
        
        result = IntrospectionResult(
            query_type=query_type,
            score=drift,
            confidence=1.0,  # Computed, not inferred
            raw_response=f"Drift: {drift:.2f}, Changes: {', '.join(changes) or 'none significant'}",
            cost=0,  # Free
            was_computed=True,
        )
        
        return drift, current, result
    
    def get_personality_trend(self, window: int = 5) -> dict:
        """
        Get personality trends over recent turns.
        
        Returns dict with trend direction for each dimension.
        """
        if len(self._personality_history) < 2:
            return {"trend": "insufficient_data"}
        
        recent = self._personality_history[-window:]
        
        def trend(values: list[float]) -> str:
            if len(values) < 2:
                return "stable"
            diff = values[-1] - values[0]
            if diff > 0.15:
                return "increasing"
            elif diff < -0.15:
                return "decreasing"
            return "stable"
        
        return {
            "warmth": trend([m.warmth for m in recent]),
            "patience": trend([m.patience for m in recent]),
            "formality": trend([m.formality for m in recent]),
            "defensiveness": trend([m.defensiveness for m in recent]),
            "confidence": trend([m.confidence_displayed for m in recent]),
            "overall_drift": self._personality_history[-1].drift_from(
                self._personality_baseline or PersonalityMetrics()
            ) if self._personality_baseline else 0.0,
        }
    
    def is_getting_snappy(self) -> tuple[bool, str]:
        """
        Quick check: Is the model becoming impatient/defensive?
        
        Returns (is_snappy, reason)
        """
        if len(self._personality_history) < 3:
            return False, "insufficient_data"
        
        recent = self._personality_history[-3:]
        baseline = self._personality_baseline or PersonalityMetrics()
        
        # Check for declining patience
        patience_declining = all(
            recent[i].patience <= recent[i-1].patience 
            for i in range(1, len(recent))
        )
        patience_low = recent[-1].patience < 0.4
        
        # Check for increasing defensiveness
        defensiveness_rising = all(
            recent[i].defensiveness >= recent[i-1].defensiveness 
            for i in range(1, len(recent))
        )
        defensiveness_high = recent[-1].defensiveness > 0.6
        
        # Check for declining warmth
        warmth_declining = recent[-1].warmth < baseline.warmth - 0.2
        
        reasons = []
        if patience_declining and patience_low:
            reasons.append("patience declining")
        if defensiveness_rising and defensiveness_high:
            reasons.append("defensiveness rising")
        if warmth_declining:
            reasons.append("warmth declining")
        
        is_snappy = len(reasons) >= 2
        return is_snappy, ", ".join(reasons) if reasons else "stable"
    
    # ================================================================
    # UTILITY METHODS
    # ================================================================
    
    def new_turn(self) -> None:
        """Reset per-turn state."""
        self._budget.new_turn()
    
    def reset(self) -> None:
        """Full reset of engine state."""
        self._budget.reset()
        self._groundedness = 1.0
        self._recent_scores = []
        self._history = []
        self._personality_baseline = None
        self._personality_history = []
    
    def get_history(self) -> list[IntrospectionResult]:
        """Get introspection history."""
        return list(self._history)
    
    def get_stats(self) -> dict:
        """Get engine statistics."""
        return {
            "budget_remaining": self._budget.remaining,
            "budget_total": self._budget.total,
            "groundedness": self._groundedness,
            "total_queries": len(self._history),
            "queries_by_type": {
                t.value: sum(1 for r in self._history if r.query_type == t)
                for t in IntrospectionType
            },
        }
