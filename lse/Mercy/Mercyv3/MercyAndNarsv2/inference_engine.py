"""
Inference Engine for MERCY V4.

Implements:
- Forward-chaining inference with fixpoint semantics (Section 2.3-2.4)
- Deductive closure operator (Section 2.3)
- Least fixpoint computation (Kleene's theorem, Section 2.4)
- MAX_INFERENCE_STEPS gating (Section 3.3.1)
- Termination guarantees (INV-TERM1)

Based on MERCY_V4_Complete.docx sections 2.3, 2.4, 3.3.1
"""

from typing import List, Set, Dict, Optional, Callable
from dataclasses import dataclass, field
import time

from belief_store import BeliefStore
from data_structures import Belief, BeliefSource, BeliefType


# ═══════════════════════════════════════════════════════════════════════════
# INFERENCE RULES
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class InferenceRule:
    """
    An inference rule: IF antecedent THEN consequent.

    Example:
        IF (user, prefers, async) AND (task, is, io_bound)
        THEN (suggestion, is, async_operation)
    """
    name: str
    antecedent: List[Belief]  # Premises that must match
    consequent: Belief  # Conclusion to add
    confidence_factor: float = 0.8  # Confidence multiplier for inferred beliefs


# ═══════════════════════════════════════════════════════════════════════════
# RULE MATCHING
# ═══════════════════════════════════════════════════════════════════════════


class RuleMatcher:
    """Matches rules against belief store."""

    @staticmethod
    def matches(rule: InferenceRule, belief_store: BeliefStore) -> bool:
        """
        Check if all antecedents of a rule match beliefs in store.

        Args:
            rule: Rule to check
            belief_store: BeliefStore to search

        Returns:
            True if all antecedents match
        """
        for antecedent in rule.antecedent:
            # Query for matching beliefs
            matches = belief_store.query(
                subject=antecedent.subject,
                predicate=antecedent.predicate,
                object=antecedent.object
            )

            if len(matches) == 0:
                return False

            # Check if any match has sufficient confidence
            if not any(b.confidence >= antecedent.confidence for b in matches):
                return False

        return True

    @staticmethod
    def fire(rule: InferenceRule, belief_store: BeliefStore) -> Optional[Belief]:
        """
        Fire a rule: add its consequent to the store.

        The consequent's confidence is computed from the minimum antecedent
        confidence, scaled by the rule's confidence factor.

        Args:
            rule: Rule to fire
            belief_store: BeliefStore to update

        Returns:
            The new belief if added, None if already exists
        """
        # Compute confidence for consequent
        min_confidence = 1.0
        for antecedent in rule.antecedent:
            matches = belief_store.query(
                subject=antecedent.subject,
                predicate=antecedent.predicate,
                object=antecedent.object
            )
            if matches:
                min_confidence = min(min_confidence, max(b.confidence for b in matches))

        # Create inferred belief
        inferred = Belief(
            subject=rule.consequent.subject,
            predicate=rule.consequent.predicate,
            object=rule.consequent.object,
            confidence=min_confidence * rule.confidence_factor,
            source=BeliefSource.INFERRED,
            belief_type=BeliefType.PREFERENCE,
            metadata={"inferred_by_rule": rule.name}
        )

        # Add to store (conflict resolution will handle duplicates)
        existing = belief_store.query(
            subject=inferred.subject,
            predicate=inferred.predicate,
            object=inferred.object
        )

        if existing:
            # Already exists - don't add duplicate
            return None

        belief_store.add(inferred)
        return inferred


# ═══════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class InferenceConfig:
    """Configuration for inference engine."""

    # Termination
    max_inference_steps: int = 1000  # MAX_INFERENCE_STEPS from spec (Section 3.3.1)

    # Performance
    max_beliefs_per_step: int = 100  # Limit beliefs added per step

    # Telemetry
    emit_events: bool = True


# ═══════════════════════════════════════════════════════════════════════════
# TELEMETRY
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class InferenceEvent:
    """Telemetry event for inference operations."""
    event_type: str  # "step", "fixpoint", "terminated"
    step: int
    beliefs_added: int
    timestamp: float = field(default_factory=time.time)
    data: Dict = field(default_factory=dict)


class InferenceEventEmitter:
    """Event emitter for inference telemetry."""

    def __init__(self):
        self.listeners: Dict[str, List[Callable]] = {}

    def on(self, event_type: str, callback: Callable):
        """Register event listener."""
        if event_type not in self.listeners:
            self.listeners[event_type] = []
        self.listeners[event_type].append(callback)

    def emit(self, event: InferenceEvent):
        """Emit event to listeners."""
        if event.event_type in self.listeners:
            for callback in self.listeners[event.event_type]:
                try:
                    callback(event)
                except Exception as e:
                    print(f"[ERROR] Inference event listener failed: {e}")


# ═══════════════════════════════════════════════════════════════════════════
# INFERENCE ENGINE - MAIN COMPONENT
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class InferenceResult:
    """Result of an inference cycle."""
    fixpoint_reached: bool
    steps_taken: int
    beliefs_added: int
    terminated_early: bool  # Hit MAX_INFERENCE_STEPS
    rules_fired: List[str]


class InferenceEngine:
    """
    Forward-chaining inference engine with fixpoint semantics.

    Computes the deductive closure of a belief store:
    Cl(B) = B ∪ {consequent(r) : r ∈ Rules, antecedent(r) ⊆ B}

    Properties (Section 2.3):
    - Extensive: B ⊆ Cl(B)
    - Monotonic: B1 ⊆ B2 ⇒ Cl(B1) ⊆ Cl(B2)
    - Idempotent: Cl(Cl(B)) = Cl(B)

    Termination (Section 3.3.1):
    - Belief space is finite: |B| ≤ MAX_BELIEFS
    - Each rule fires at most once per belief combination
    - Hard cap: MAX_INFERENCE_STEPS

    Usage:
        engine = InferenceEngine(belief_store)
        engine.add_rule(rule)
        result = engine.infer_cycle()

        if result.fixpoint_reached:
            print("Reached fixpoint")
    """

    def __init__(
        self,
        belief_store: BeliefStore,
        config: Optional[InferenceConfig] = None
    ):
        self.belief_store = belief_store
        self.config = config or InferenceConfig()

        self.rules: List[InferenceRule] = []
        self.events = InferenceEventEmitter()

        # Statistics
        self.total_inferences = 0
        self.total_beliefs_added = 0
        self.last_result: Optional[InferenceResult] = None

    # ───────────────────────────────────────────────────────────────────────
    # RULE MANAGEMENT
    # ───────────────────────────────────────────────────────────────────────

    def add_rule(self, rule: InferenceRule):
        """Add an inference rule to the engine."""
        self.rules.append(rule)

    def add_rules(self, rules: List[InferenceRule]):
        """Add multiple inference rules."""
        self.rules.extend(rules)

    def clear_rules(self):
        """Remove all rules."""
        self.rules.clear()

    # ───────────────────────────────────────────────────────────────────────
    # INFERENCE CYCLE
    # ───────────────────────────────────────────────────────────────────────

    def infer_cycle(self) -> InferenceResult:
        """
        Run forward-chaining inference to fixpoint.

        Computes: B* = lfp(F) where F(X) = B ∪ {c(r) : a(r) ⊆ X}

        By Kleene's theorem (Section 2.4):
        B* = ⋃ᵢ F^i(∅) = F⁰(∅) ∪ F¹(∅) ∪ F²(∅) ∪ ...

        Returns:
            InferenceResult with fixpoint status
        """
        self.total_inferences += 1

        steps = 0
        total_added = 0
        rules_fired = []
        terminated_early = False

        while steps < self.config.max_inference_steps:
            # One step of forward chaining
            new_beliefs = self._forward_chain_once()

            # Emit step event
            if self.config.emit_events:
                self.events.emit(InferenceEvent(
                    event_type="step",
                    step=steps,
                    beliefs_added=len(new_beliefs),
                    data={"rules_fired": [b.metadata.get("inferred_by_rule") for b in new_beliefs if b]}
                ))

            # Track what fired
            for belief in new_beliefs:
                if belief and "inferred_by_rule" in belief.metadata:
                    rule_name = belief.metadata["inferred_by_rule"]
                    if rule_name not in rules_fired:
                        rules_fired.append(rule_name)

            total_added += len([b for b in new_beliefs if b is not None])

            # Check for fixpoint
            if len(new_beliefs) == 0:
                # Fixpoint reached!
                if self.config.emit_events:
                    self.events.emit(InferenceEvent(
                        event_type="fixpoint",
                        step=steps,
                        beliefs_added=total_added,
                        data={"rules_fired": rules_fired}
                    ))

                self.last_result = InferenceResult(
                    fixpoint_reached=True,
                    steps_taken=steps,
                    beliefs_added=total_added,
                    terminated_early=False,
                    rules_fired=rules_fired
                )
                return self.last_result

            steps += 1

        # Hit MAX_INFERENCE_STEPS
        terminated_early = True

        if self.config.emit_events:
            self.events.emit(InferenceEvent(
                event_type="terminated",
                step=steps,
                beliefs_added=total_added,
                data={"reason": "MAX_INFERENCE_STEPS", "rules_fired": rules_fired}
            ))

        self.last_result = InferenceResult(
            fixpoint_reached=False,
            steps_taken=steps,
            beliefs_added=total_added,
            terminated_early=True,
            rules_fired=rules_fired
        )
        return self.last_result

    def _forward_chain_once(self) -> List[Optional[Belief]]:
        """
        Run one step of forward chaining.

        Returns:
            List of newly added beliefs (None if rule didn't add new belief)
        """
        new_beliefs = []

        for rule in self.rules:
            # Check if rule matches
            if RuleMatcher.matches(rule, self.belief_store):
                # Fire rule
                new_belief = RuleMatcher.fire(rule, self.belief_store)
                new_beliefs.append(new_belief)

                # Limit beliefs per step
                if len([b for b in new_beliefs if b is not None]) >= self.config.max_beliefs_per_step:
                    break

        self.total_beliefs_added += len([b for b in new_beliefs if b is not None])
        return new_beliefs

    # ───────────────────────────────────────────────────────────────────────
    # FIXPOINT VERIFICATION (for testing)
    # ───────────────────────────────────────────────────────────────────────

    def is_at_fixpoint(self) -> bool:
        """
        Check if belief store is at fixpoint.

        A fixpoint means: running inference again adds no new beliefs.

        Returns:
            True if at fixpoint
        """
        initial_count = len(self.belief_store.beliefs)

        # Try one forward chaining step
        new_beliefs = self._forward_chain_once()

        # Remove the beliefs we just added
        for belief in new_beliefs:
            if belief:
                key = belief.key()
                if key in self.belief_store.beliefs:
                    del self.belief_store.beliefs[key]

        return len([b for b in new_beliefs if b is not None]) == 0

    # ───────────────────────────────────────────────────────────────────────
    # EVENT LISTENERS
    # ───────────────────────────────────────────────────────────────────────

    def on(self, event_type: str, callback: Callable):
        """Register event listener."""
        self.events.on(event_type, callback)

    # ───────────────────────────────────────────────────────────────────────
    # STATISTICS
    # ───────────────────────────────────────────────────────────────────────

    def get_stats(self) -> Dict:
        """Get inference statistics."""
        return {
            "total_inferences": self.total_inferences,
            "total_beliefs_added": self.total_beliefs_added,
            "num_rules": len(self.rules),
            "last_result": {
                "fixpoint_reached": self.last_result.fixpoint_reached if self.last_result else None,
                "steps_taken": self.last_result.steps_taken if self.last_result else None,
                "beliefs_added": self.last_result.beliefs_added if self.last_result else None,
            } if self.last_result else None
        }


# ═══════════════════════════════════════════════════════════════════════════
# FACTORY FUNCTION
# ═══════════════════════════════════════════════════════════════════════════


def create_inference_engine(
    belief_store: BeliefStore,
    max_inference_steps: int = 1000
) -> InferenceEngine:
    """
    Create an InferenceEngine with custom configuration.

    Args:
        belief_store: BeliefStore to operate on
        max_inference_steps: Maximum steps before termination

    Returns:
        Configured InferenceEngine
    """
    config = InferenceConfig(max_inference_steps=max_inference_steps)
    return InferenceEngine(belief_store, config)


# ═══════════════════════════════════════════════════════════════════════════
# STANDARD RULES LIBRARY
# ═══════════════════════════════════════════════════════════════════════════


def get_standard_rules() -> List[InferenceRule]:
    """
    Get a library of standard inference rules for MERCY.

    Returns:
        List of common inference rules
    """
    rules = []

    # Rule: User preference propagation
    # IF user prefers X in context A, AND context B is similar to A
    # THEN user probably prefers X in context B
    rules.append(InferenceRule(
        name="preference_propagation",
        antecedent=[
            Belief("user", "prefers", "*", confidence=0.7),
        ],
        consequent=Belief("suggestion", "should_use", "*", confidence=0.6),
        confidence_factor=0.8
    ))

    return rules
