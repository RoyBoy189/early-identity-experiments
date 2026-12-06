"""
Inference Engine for NarsLite.

Forward-chaining rule-based inference with:
- Generator-based matching (lazy evaluation)
- Variable binding (?VAR syntax)
- Negation support
- Novelty check (avoid redundant derivations)
- Action hint generation
- Session-scope inhibition integration

Based on NarsLite v0.5 spec.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Generator, Tuple, Set
import time
import re

from data_structures import (
    Belief, BeliefType, BeliefSource,
    Rule, Antecedent, ActionHint,
    SessionState
)
from belief_store import BeliefStore


# ═══════════════════════════════════════════════════════════════════════════════
# VARIABLE BINDING
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class Bindings:
    """
    Variable bindings for rule matching.
    
    Variables start with "?" (e.g., ?FILE, ?ERROR)
    """
    values: Dict[str, str] = field(default_factory=dict)
    
    def bind(self, var: str, value: str) -> 'Bindings':
        """Create new Bindings with additional binding."""
        if not var.startswith("?"):
            raise ValueError(f"Not a variable: {var}")
        
        new_bindings = Bindings(values=dict(self.values))
        new_bindings.values[var] = value
        return new_bindings
    
    def get(self, var_or_literal: str) -> str:
        """Get value for variable, or return literal."""
        if var_or_literal.startswith("?"):
            return self.values.get(var_or_literal, var_or_literal)
        return var_or_literal
    
    def substitute(self, pattern: Tuple[str, str, str]) -> Tuple[str, str, str]:
        """Substitute variables in pattern."""
        return (
            self.get(pattern[0]),
            self.get(pattern[1]),
            self.get(pattern[2])
        )
    
    def is_bound(self, var: str) -> bool:
        """Check if variable is bound."""
        return var in self.values
    
    def copy(self) -> 'Bindings':
        """Create a copy of bindings."""
        return Bindings(values=dict(self.values))


# ═══════════════════════════════════════════════════════════════════════════════
# INFERENCE RESULT
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class InferenceResult:
    """Result of a single inference step."""
    rule: Rule
    bindings: Bindings
    derived_belief: Optional[Belief] = None
    action_hint: Optional[ActionHint] = None
    supporting_beliefs: List[Belief] = field(default_factory=list)
    confidence: float = 1.0
    
    @property
    def is_belief(self) -> bool:
        return self.derived_belief is not None
    
    @property
    def is_action(self) -> bool:
        return self.action_hint is not None


# ═══════════════════════════════════════════════════════════════════════════════
# INFERENCE ENGINE
# ═══════════════════════════════════════════════════════════════════════════════

class InferenceEngine:
    """
    Forward-chaining inference engine.
    
    Features:
    - Generator-based lazy matching
    - Variable binding with ?VAR syntax
    - Negation support (antecedent.negated)
    - Novelty check (don't re-derive existing beliefs)
    - Session-scope inhibition
    - Peek mechanism for multi-part rules
    """
    
    def __init__(
        self,
        belief_store: BeliefStore,
        session_state: Optional[SessionState] = None,
        max_inferences_per_cycle: int = 50,
        min_confidence: float = 0.1,
        novelty_threshold: float = 0.05
    ):
        self.store = belief_store
        self.session = session_state or SessionState()
        self.max_inferences = max_inferences_per_cycle
        self.min_confidence = min_confidence
        self.novelty_threshold = novelty_threshold
        
        # Rule registry
        self.rules: List[Rule] = []
        
        # Track what we've derived to avoid redundancy
        self._derived_this_cycle: Set[str] = set()
        
        # Stats
        self.total_inferences = 0
        self.total_cycles = 0
    
    def add_rule(self, rule: Rule):
        """Add a rule to the engine."""
        self.rules.append(rule)
    
    def add_rules(self, rules: List[Rule]):
        """Add multiple rules."""
        self.rules.extend(rules)
    
    def clear_rules(self):
        """Clear all rules."""
        self.rules.clear()
    
    # ═══════════════════════════════════════════════════════════════════════
    # INFERENCE CYCLE
    # ═══════════════════════════════════════════════════════════════════════
    
    def infer_cycle(self) -> List[InferenceResult]:
        """
        Run one inference cycle.
        
        Fires all matching rules up to max_inferences limit.
        Returns list of inference results.
        """
        self._derived_this_cycle.clear()
        results = []
        inferences_this_cycle = 0
        
        for rule in self.rules:
            # Skip inhibited rules
            if self.session.should_suppress_suggestion(rule.name):
                continue
            
            # Match rule against beliefs
            for result in self._match_rule(rule):
                # Novelty check
                if result.is_belief and not self._is_novel(result.derived_belief):
                    continue
                
                # Confidence check
                if result.confidence < self.min_confidence:
                    continue
                
                # Process result
                if result.is_belief:
                    # Add to store
                    self.store.add(result.derived_belief)
                    self._derived_this_cycle.add(result.derived_belief.key())
                
                results.append(result)
                inferences_this_cycle += 1
                self.total_inferences += 1
                
                if inferences_this_cycle >= self.max_inferences:
                    break
            
            if inferences_this_cycle >= self.max_inferences:
                break
        
        self.total_cycles += 1
        return results
    
    def infer_until_stable(self, max_cycles: int = 5) -> List[InferenceResult]:
        """
        Run inference cycles until no new inferences.
        
        Returns all results across cycles.
        """
        all_results = []
        
        for _ in range(max_cycles):
            results = self.infer_cycle()
            if not results:
                break
            all_results.extend(results)
        
        return all_results
    
    # ═══════════════════════════════════════════════════════════════════════
    # RULE MATCHING (Generator Pattern)
    # ═══════════════════════════════════════════════════════════════════════
    
    def _match_rule(self, rule: Rule) -> Generator[InferenceResult, None, None]:
        """
        Generator that yields all matches for a rule.
        
        Uses generator pattern for lazy evaluation - doesn't compute all
        matches upfront, generates them on demand.
        """
        # Start with empty bindings
        initial_bindings = Bindings()
        
        # Match antecedents recursively
        for bindings, supporting in self._match_antecedents(
            rule.antecedents, initial_bindings, []
        ):
            # Compute confidence
            min_supporting_conf = min(
                (b.confidence for b in supporting), 
                default=1.0
            )
            final_conf = min_supporting_conf * rule.feedback_adjusted_confidence
            
            # Create result based on consequent type
            if rule.consequent:
                # Derive new belief
                subst = bindings.substitute(rule.consequent)
                derived = Belief(
                    subject=subst[0],
                    predicate=subst[1],
                    object=subst[2],
                    belief_type=rule.consequent_type,
                    source=BeliefSource.INFERRED,
                    confidence=final_conf
                )
                
                yield InferenceResult(
                    rule=rule,
                    bindings=bindings,
                    derived_belief=derived,
                    supporting_beliefs=supporting,
                    confidence=final_conf
                )
            
            elif rule.action_hint:
                # Generate action hint
                hint = ActionHint(
                    action_type=rule.action_hint.action_type,
                    description=self._substitute_description(
                        rule.action_hint.description, bindings
                    ),
                    command=rule.action_hint.command,
                    confidence=final_conf,
                    requires_confirmation=rule.action_hint.requires_confirmation,
                    source_rule=rule.name
                )
                
                yield InferenceResult(
                    rule=rule,
                    bindings=bindings,
                    action_hint=hint,
                    supporting_beliefs=supporting,
                    confidence=final_conf
                )
    
    def _match_antecedents(
        self,
        antecedents: List[Antecedent],
        bindings: Bindings,
        matched_beliefs: List[Belief]
    ) -> Generator[Tuple[Bindings, List[Belief]], None, None]:
        """
        Recursively match antecedents with variable propagation.
        
        Uses "peek" mechanism: variables bound in earlier antecedents
        constrain later ones.
        """
        if not antecedents:
            # All antecedents matched
            yield bindings, matched_beliefs
            return
        
        ant = antecedents[0]
        remaining = antecedents[1:]
        
        if ant.negated:
            # Negation: check that NO matching belief exists
            pattern = bindings.substitute(ant.as_pattern())
            matching = self.store.query(
                subject=pattern[0] if not pattern[0].startswith("?") else None,
                predicate=pattern[1] if not pattern[1].startswith("?") else None,
                object=pattern[2] if not pattern[2].startswith("?") else None,
                belief_type=ant.belief_type
            )
            
            if not matching:
                # Negation satisfied - continue with remaining
                yield from self._match_antecedents(
                    remaining, bindings, matched_beliefs
                )
        else:
            # Positive antecedent: find matching beliefs
            for belief, new_bindings in self._match_antecedent(ant, bindings):
                yield from self._match_antecedents(
                    remaining,
                    new_bindings,
                    matched_beliefs + [belief]
                )
    
    def _match_antecedent(
        self,
        ant: Antecedent,
        bindings: Bindings
    ) -> Generator[Tuple[Belief, Bindings], None, None]:
        """
        Match a single antecedent against beliefs in store.
        
        Yields (belief, updated_bindings) for each match.
        """
        pattern = ant.as_pattern()
        
        # Substitute already-bound variables
        query_subject = bindings.get(pattern[0])
        query_predicate = bindings.get(pattern[1])
        query_object = bindings.get(pattern[2])
        
        # Query store (only use concrete values, not unbound vars)
        candidates = self.store.query(
            subject=query_subject if not query_subject.startswith("?") else None,
            predicate=query_predicate if not query_predicate.startswith("?") else None,
            object=query_object if not query_object.startswith("?") else None,
            belief_type=ant.belief_type
        )
        
        for belief in candidates:
            # Try to bind remaining variables
            new_bindings = self._try_bind(
                pattern, 
                belief.as_tuple(),
                bindings
            )
            
            if new_bindings is not None:
                yield belief, new_bindings
    
    def _try_bind(
        self,
        pattern: Tuple[str, str, str],
        values: Tuple[str, str, str],
        bindings: Bindings
    ) -> Optional[Bindings]:
        """
        Try to bind pattern variables to values.
        
        Returns new bindings if successful, None if conflict.
        """
        new_bindings = bindings.copy()
        
        for pat, val in zip(pattern, values):
            if pat.startswith("?"):
                # Variable
                if pat in new_bindings.values:
                    # Already bound - must match
                    if new_bindings.values[pat] != val:
                        return None  # Conflict
                else:
                    # Bind it
                    new_bindings.values[pat] = val
            else:
                # Literal - must match exactly
                if pat != val:
                    return None
        
        return new_bindings
    
    # ═══════════════════════════════════════════════════════════════════════
    # NOVELTY CHECK
    # ═══════════════════════════════════════════════════════════════════════
    
    def _is_novel(self, belief: Belief) -> bool:
        """
        Check if a belief is novel enough to derive.
        
        Novel if:
        1. Not already in store, OR
        2. Significantly higher confidence than existing
        """
        key = belief.key()
        
        # Already derived this cycle
        if key in self._derived_this_cycle:
            return False
        
        existing = self.store.get(key)
        if existing is None:
            return True
        
        # Check if new confidence is significantly higher
        conf_delta = belief.confidence - existing.confidence
        return conf_delta > self.novelty_threshold
    
    # ═══════════════════════════════════════════════════════════════════════
    # UTILITIES
    # ═══════════════════════════════════════════════════════════════════════
    
    def _substitute_description(self, template: str, bindings: Bindings) -> str:
        """Substitute ?VAR in description template."""
        result = template
        for var, value in bindings.values.items():
            result = result.replace(var, value)
        return result
    
    def get_stats(self) -> Dict:
        """Get engine statistics."""
        return {
            "total_rules": len(self.rules),
            "active_rules": len([
                r for r in self.rules 
                if not self.session.should_suppress_suggestion(r.name)
            ]),
            "inhibited_rules": len(self.session.get_inhibited_rules()),
            "total_inferences": self.total_inferences,
            "total_cycles": self.total_cycles,
        }
    
    def explain_rule(self, rule_name: str) -> Optional[Dict]:
        """Get info about a specific rule."""
        for rule in self.rules:
            if rule.name == rule_name:
                return {
                    "name": rule.name,
                    "antecedents": [
                        f"{'NOT ' if a.negated else ''}{a.subject} {a.predicate} {a.object}"
                        for a in rule.antecedents
                    ],
                    "consequent": f"{rule.consequent[0]} {rule.consequent[1]} {rule.consequent[2]}"
                        if rule.consequent else None,
                    "action_hint": rule.action_hint.description if rule.action_hint else None,
                    "confidence": rule.feedback_adjusted_confidence,
                    "times_accepted": rule.times_accepted,
                    "times_rejected": rule.times_rejected,
                    "inhibited": self.session.should_suppress_suggestion(rule.name)
                }
        return None


# ═══════════════════════════════════════════════════════════════════════════════
# DEFAULT RULES FOR CODING
# ═══════════════════════════════════════════════════════════════════════════════

def get_default_coding_rules() -> List[Rule]:
    """
    Get default inference rules for coding assistant.
    
    Based on NarsLite v0.5 spec Section 12.
    """
    return [
        # === PREFERENCE PROPAGATION ===
        
        Rule(
            name="async_implies_aiohttp",
            antecedents=[
                Antecedent("user", "prefers", "async")
            ],
            consequent=("user", "might_want", "aiohttp"),
            confidence_modifier=0.7,
            consequent_type=BeliefType.INFERRED
        ),
        
        Rule(
            name="async_implies_asyncio",
            antecedents=[
                Antecedent("user", "prefers", "async")
            ],
            consequent=("user", "might_want", "asyncio"),
            confidence_modifier=0.8,
            consequent_type=BeliefType.INFERRED
        ),
        
        # === CODE-AWARE RULES ===
        
        Rule(
            name="code_uses_async_implies_preference",
            antecedents=[
                Antecedent("?FILE", "has_pattern", "async")
            ],
            consequent=("user", "likely_prefers", "async"),
            confidence_modifier=0.6,
            consequent_type=BeliefType.INFERRED
        ),
        
        Rule(
            name="code_uses_types_implies_preference",
            antecedents=[
                Antecedent("?FILE", "has_pattern", "type_hints")
            ],
            consequent=("user", "likely_prefers", "type_hints"),
            confidence_modifier=0.7,
            consequent_type=BeliefType.INFERRED
        ),
        
        Rule(
            name="flask_project_patterns",
            antecedents=[
                Antecedent("project", "uses", "flask")
            ],
            consequent=("project", "style", "flask_patterns"),
            confidence_modifier=0.8,
            consequent_type=BeliefType.INFERRED
        ),
        
        Rule(
            name="fastapi_project_patterns",
            antecedents=[
                Antecedent("project", "uses", "fastapi")
            ],
            consequent=("project", "style", "fastapi_patterns"),
            confidence_modifier=0.8,
            consequent_type=BeliefType.INFERRED
        ),
        
        Rule(
            name="fastapi_implies_async",
            antecedents=[
                Antecedent("project", "uses", "fastapi")
            ],
            consequent=("user", "likely_prefers", "async"),
            confidence_modifier=0.85,
            consequent_type=BeliefType.INFERRED
        ),
        
        Rule(
            name="pytest_project_has_tests",
            antecedents=[
                Antecedent("project", "uses", "pytest")
            ],
            consequent=("project", "has_feature", "testing"),
            confidence_modifier=0.9,
            consequent_type=BeliefType.INFERRED
        ),
        
        # === ACTION HINTS ===
        
        Rule(
            name="syntax_error_urgent",
            antecedents=[
                Antecedent("?FILE", "has_error", "?ERROR")
            ],
            action_hint=ActionHint(
                action_type="fix_error",
                description="Syntax error in ?FILE: ?ERROR",
                confidence=0.95,
                requires_confirmation=False
            )
        ),
        
        Rule(
            name="todo_reminder",
            antecedents=[
                Antecedent("?FILE", "has_todo", "?TEXT")
            ],
            action_hint=ActionHint(
                action_type="reminder",
                description="TODO in ?FILE: ?TEXT",
                confidence=0.5,
                requires_confirmation=True
            )
        ),
        
        Rule(
            name="fixme_urgent",
            antecedents=[
                Antecedent("?FILE", "has_fixme", "?TEXT")
            ],
            action_hint=ActionHint(
                action_type="fix_urgent",
                description="FIXME in ?FILE: ?TEXT",
                confidence=0.75,
                requires_confirmation=True
            )
        ),
        
        # === GOAL-DRIVEN INFERENCE ===
        
        Rule(
            name="wants_tests_suggests_pytest",
            antecedents=[
                Antecedent("user", "wants", "tests"),
                Antecedent("project", "uses", "python", negated=False),
            ],
            consequent=("user", "might_want", "pytest"),
            confidence_modifier=0.8,
            consequent_type=BeliefType.INFERRED
        ),
        
        Rule(
            name="wants_docs_suggests_docstrings",
            antecedents=[
                Antecedent("user", "wants", "documentation")
            ],
            action_hint=ActionHint(
                action_type="suggest",
                description="Add docstrings to undocumented functions",
                confidence=0.7,
                requires_confirmation=True
            )
        ),
        
        # === NEGATIVE RULES (avoid conflicts) ===
        
        Rule(
            name="avoid_requests_in_async",
            antecedents=[
                Antecedent("user", "prefers", "async"),
                Antecedent("project", "uses", "requests")
            ],
            action_hint=ActionHint(
                action_type="warning",
                description="Project uses sync 'requests' library in async context. Consider aiohttp or httpx.",
                confidence=0.7,
                requires_confirmation=True
            )
        ),
    ]


# ═══════════════════════════════════════════════════════════════════════════════
# CONVENIENCE FACTORY
# ═══════════════════════════════════════════════════════════════════════════════

def create_inference_engine(
    belief_store: BeliefStore,
    session_state: Optional[SessionState] = None,
    include_default_rules: bool = True
) -> InferenceEngine:
    """
    Create an inference engine with optional default rules.
    """
    engine = InferenceEngine(
        belief_store=belief_store,
        session_state=session_state
    )
    
    if include_default_rules:
        engine.add_rules(get_default_coding_rules())
    
    return engine

