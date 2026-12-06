"""
Introspection Engine — three-layer strategy evaluation.

Layer 1: Cheap health signals (deterministic, every episode, zero LLM calls)
Layer 2: Introspection gate (threshold logic, budget-limited)
Layer 3: Deep checker (single LLM call when gate fires)

Design principles:
- Factored observation (A1, A2): each signal maps to one decision
- Triggered, not continuous: deep layer fires only on threshold breach
- Strictly negative feedback (A7c): bad introspection = -0.3, not 0
- Reads strategy invariants, not format markers (v3 lesson)
- Freeze neighbors during calibration (A5): calibration_lock on strategy
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Optional

from .backends import LLMBackend
from .strategy import Strategy

logger = logging.getLogger(__name__)


# ── Layer 1: Cheap Health Signals ────────────────────────────────────

@dataclass
class HealthSignals:
    """Six factored signals, each 0.0–1.0, each mapping to one decision.

    Evaluated against the strategy object, NOT format markers.
    """

    coverage_match: float = 0.0       # Did output hit strategy.preserve items?
    variation_depth: float = 0.0      # Did output actually vary per strategy.vary?
    forbidden_reuse: float = 1.0      # Did output avoid strategy.reject items? (1.0 = clean)
    difficulty_match: float = 0.0     # Did output stay in the right complexity band?
    strategy_execution_gap: float = 0.0  # preserve hit rate vs output quality gap
    repetition_drift: float = 0.0     # Cross-episode self-copying (0.0 = no drift)

    def to_dict(self) -> dict:
        return {
            "coverage_match": self.coverage_match,
            "variation_depth": self.variation_depth,
            "forbidden_reuse": self.forbidden_reuse,
            "difficulty_match": self.difficulty_match,
            "strategy_execution_gap": self.strategy_execution_gap,
            "repetition_drift": self.repetition_drift,
        }

    def mean(self) -> float:
        """Mean across all signals. Used by the gate."""
        vals = [
            self.coverage_match,
            self.variation_depth,
            self.forbidden_reuse,
            self.difficulty_match,
            1.0 - self.strategy_execution_gap,  # invert: lower gap = healthier
            1.0 - self.repetition_drift,         # invert: lower drift = healthier
        ]
        return sum(vals) / len(vals)

    def worst_signal(self) -> tuple[str, float]:
        """Return the name and value of the worst (lowest health) signal."""
        mapped = {
            "coverage_match": self.coverage_match,
            "variation_depth": self.variation_depth,
            "forbidden_reuse": self.forbidden_reuse,
            "difficulty_match": self.difficulty_match,
            "strategy_execution_gap": 1.0 - self.strategy_execution_gap,
            "repetition_drift": 1.0 - self.repetition_drift,
        }
        worst_name = min(mapped, key=mapped.get)
        return worst_name, mapped[worst_name]


def compute_health_signals(
    response: str,
    strategy: Strategy,
    prior_response: Optional[str] = None,
    episode_keywords: Optional[list[str]] = None,
    max_words: int = 300,
) -> HealthSignals:
    """Compute all six health signals from child output vs strategy object.

    This is pure Python — no LLM calls. Runs every episode.
    """
    lowered = response.lower()

    # 1. coverage_match: what fraction of strategy.preserve items appear in output?
    if strategy.preserve:
        hits = sum(1 for item in strategy.preserve if _fuzzy_contains(lowered, item))
        coverage_match = hits / len(strategy.preserve)
    else:
        coverage_match = 1.0

    # 2. variation_depth: how different is this response from the prior one?
    #    Measured via 1 - token/bigram overlap (reusing existing similarity logic)
    if prior_response:
        similarity = _text_similarity(response, prior_response)
        variation_depth = 1.0 - similarity
    else:
        variation_depth = 1.0  # first episode, no prior to compare

    # 3. forbidden_reuse: did output avoid strategy.reject items?
    if strategy.reject:
        violations = sum(1 for item in strategy.reject if _fuzzy_contains(lowered, item))
        forbidden_reuse = 1.0 - (violations / len(strategy.reject))
    else:
        forbidden_reuse = 1.0

    # 4. difficulty_match: is the output in the right complexity band?
    #    Proxy: word count relative to max_words, penalize both over and under
    word_count = len(re.findall(r"\S+", response.strip()))
    if max_words > 0:
        ratio = word_count / max_words
        if ratio < 0.3:
            difficulty_match = ratio / 0.3  # too short
        elif ratio > 1.5:
            difficulty_match = max(0.0, 1.0 - (ratio - 1.5))  # too long
        else:
            difficulty_match = 1.0
    else:
        difficulty_match = 1.0

    # 5. strategy_execution_gap: preserve coverage vs actual content quality
    #    High gap = child is structurally compliant but content is thin
    #    This replaces the old compliance_quality_gap which used format markers
    if episode_keywords:
        keyword_hits = sum(
            1 for kw in episode_keywords
            if kw.lower() in lowered
        )
        content_quality = keyword_hits / len(episode_keywords) if episode_keywords else 1.0
    else:
        content_quality = coverage_match  # fallback: use preserve coverage as proxy

    strategy_execution_gap = max(0.0, coverage_match - content_quality)

    # 6. repetition_drift: same as variation_depth but specifically about
    #    the strategy.vary dimensions. If vary items aren't actually varying,
    #    drift is high.
    if prior_response and strategy.vary:
        # Check if the vary-relevant portions of the response changed
        vary_similarity = _vary_similarity(response, prior_response, strategy.vary)
        repetition_drift = vary_similarity
    else:
        repetition_drift = 0.0

    return HealthSignals(
        coverage_match=round(coverage_match, 3),
        variation_depth=round(variation_depth, 3),
        forbidden_reuse=round(forbidden_reuse, 3),
        difficulty_match=round(difficulty_match, 3),
        strategy_execution_gap=round(strategy_execution_gap, 3),
        repetition_drift=round(repetition_drift, 3),
    )


# ── Layer 2: Introspection Gate ──────────────────────────────────────

@dataclass
class GateDecision:
    """Result of the introspection gate check."""

    should_fire: bool = False
    trigger_reasons: list[str] = field(default_factory=list)
    budget_blocked: bool = False  # True if gate wanted to fire but budget was spent


class IntrospectionGate:
    """Threshold-based gate that decides when to invoke the deep checker.

    Budget: max 1 deep check per `budget_window` episodes (default 3).
    This implements A5: don't constantly recalibrate.
    """

    def __init__(
        self,
        signal_floor: float = 0.4,
        mean_floor: float = 0.6,
        execution_gap_ceiling: float = 0.3,
        budget_window: int = 3,
    ):
        self.signal_floor = signal_floor
        self.mean_floor = mean_floor
        self.execution_gap_ceiling = execution_gap_ceiling
        self.budget_window = budget_window
        self._episodes_since_last_fire = 0
        self._total_fires = 0

    def check(self, signals: HealthSignals) -> GateDecision:
        """Evaluate health signals against thresholds."""
        self._episodes_since_last_fire += 1
        reasons: list[str] = []

        # Check individual signal floor
        worst_name, worst_val = signals.worst_signal()
        if worst_val < self.signal_floor:
            reasons.append(f"{worst_name} below floor ({worst_val:.3f} < {self.signal_floor})")

        # Check mean health
        mean_health = signals.mean()
        if mean_health < self.mean_floor:
            reasons.append(f"mean health below floor ({mean_health:.3f} < {self.mean_floor})")

        # Check strategy execution gap (the v3 failure mode)
        if signals.strategy_execution_gap > self.execution_gap_ceiling:
            reasons.append(
                f"strategy_execution_gap above ceiling "
                f"({signals.strategy_execution_gap:.3f} > {self.execution_gap_ceiling})"
            )

        if not reasons:
            return GateDecision(should_fire=False)

        # Budget check
        if self._episodes_since_last_fire < self.budget_window:
            logger.info(
                "Gate triggered but budget blocked (%d/%d episodes): %s",
                self._episodes_since_last_fire, self.budget_window, reasons,
            )
            return GateDecision(
                should_fire=False,
                trigger_reasons=reasons,
                budget_blocked=True,
            )

        # Fire
        self._episodes_since_last_fire = 0
        self._total_fires += 1
        return GateDecision(should_fire=True, trigger_reasons=reasons)

    @property
    def total_fires(self) -> int:
        return self._total_fires


# ── Layer 3: Deep Checker ────────────────────────────────────────────

# Valid recommendations the deep checker can return
VALID_RECOMMENDATIONS = {"keep_strategy", "revise_field", "regenerate", "warn_user"}


@dataclass
class DeepCheckResult:
    """Structured output from the deep checker LLM call."""

    diagnosis: str = ""
    failed_fields: list[str] = field(default_factory=list)
    recommendation: str = "keep_strategy"
    suggested_revision: dict[str, list[str]] = field(default_factory=dict)
    raw_response: str = ""

    def to_dict(self) -> dict:
        return {
            "diagnosis": self.diagnosis,
            "failed_fields": self.failed_fields,
            "recommendation": self.recommendation,
            "suggested_revision": self.suggested_revision,
        }


DEEP_CHECKER_SYSTEM = """You are a strategy evaluation engine. You receive:
1. A strategy object defining what the child AI should preserve, vary, and reject.
2. The child's actual output.
3. Health signals showing which dimensions triggered concern.

Your job: diagnose WHY the child failed to execute the strategy, identify which
strategy fields need revision, and recommend an action.

You must respond with ONLY a JSON object (no markdown, no explanation):
{
  "diagnosis": "one sentence explaining what went wrong",
  "failed_fields": ["preserve", "vary", or "reject" — which strategy fields failed],
  "recommendation": "keep_strategy" | "revise_field" | "regenerate" | "warn_user",
  "suggested_revision": {"field_name": ["new item 1", "new item 2"]}
}

Rules:
- "keep_strategy" = child output is acceptable, no changes needed
- "revise_field" = one specific field needs adjustment (provide suggested_revision)
- "regenerate" = strategy is fundamentally wrong for this task, start over
- "warn_user" = something is wrong that the system can't fix automatically
- Only suggest revising ONE field at a time (A5: freeze neighbors)
- Be specific in diagnosis — name what the child did wrong, not what it should do
"""


class DeepChecker:
    """Single LLM call to diagnose strategy execution failures.

    Uses the cheaper backend (DeepSeek by default) for cost efficiency.
    """

    def __init__(self, backend: LLMBackend):
        self.backend = backend

    def check(
        self,
        strategy: Strategy,
        child_output: str,
        signals: HealthSignals,
        trigger_reasons: list[str],
    ) -> DeepCheckResult:
        """Run one deep check. Returns structured diagnosis."""
        if not self.backend.is_available:
            logger.warning("Deep checker backend unavailable, returning keep_strategy")
            return DeepCheckResult(
                diagnosis="backend unavailable",
                recommendation="keep_strategy",
            )

        prompt = (
            f"STRATEGY OBJECT:\n{json.dumps(strategy.to_dict(), indent=2)}\n\n"
            f"CHILD OUTPUT:\n{child_output[:2000]}\n\n"
            f"HEALTH SIGNALS:\n{json.dumps(signals.to_dict(), indent=2)}\n\n"
            f"TRIGGER REASONS:\n{json.dumps(trigger_reasons)}\n\n"
            f"Respond with the JSON diagnosis."
        )

        try:
            raw = self.backend.chat(
                system=DEEP_CHECKER_SYSTEM,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=512,
                temperature=0.2,
                timeout=60.0,
            )
        except Exception as e:
            logger.error("Deep checker LLM call failed: %s", e)
            return DeepCheckResult(
                diagnosis=f"LLM call failed: {e}",
                recommendation="keep_strategy",
                raw_response="",
            )

        return self._parse_response(raw)

    def _parse_response(self, raw: str) -> DeepCheckResult:
        """Parse the LLM's JSON response, with fallback for malformed output."""
        result = DeepCheckResult(raw_response=raw)

        # Strip markdown code fences if present
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            lines = cleaned.split("\n")
            # Remove first and last lines (fences)
            lines = [l for l in lines if not l.strip().startswith("```")]
            cleaned = "\n".join(lines)

        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError:
            logger.warning("Deep checker returned non-JSON: %s", raw[:200])
            result.diagnosis = "unparseable response"
            result.recommendation = "keep_strategy"
            return result

        result.diagnosis = data.get("diagnosis", "")
        result.failed_fields = data.get("failed_fields", [])

        rec = data.get("recommendation", "keep_strategy")
        if rec not in VALID_RECOMMENDATIONS:
            logger.warning("Invalid recommendation '%s', defaulting to keep_strategy", rec)
            rec = "keep_strategy"
        result.recommendation = rec

        result.suggested_revision = data.get("suggested_revision", {})

        # Validate: revise_field must have exactly one field in suggested_revision
        if rec == "revise_field":
            if len(result.suggested_revision) != 1:
                logger.warning(
                    "revise_field recommendation has %d fields (expected 1), "
                    "taking the first or defaulting to keep_strategy",
                    len(result.suggested_revision),
                )
                if result.suggested_revision:
                    # Keep only the first field
                    first_key = next(iter(result.suggested_revision))
                    result.suggested_revision = {first_key: result.suggested_revision[first_key]}
                else:
                    result.recommendation = "keep_strategy"

        return result


# ── Feedback Loop (A7c) ─────────────────────────────────────────────

@dataclass
class IntrospectionFeedback:
    """Tracks whether introspection-driven changes actually helped."""

    # Per-revision tracking
    revision_outcomes: list[float] = field(default_factory=list)

    # Running reliability score
    cumulative_reliability: float = 0.0

    # If reliability drops below this, stop trusting introspection
    trust_threshold: float = -1.0

    # A7c scoring constants
    SCORE_IMPROVED: float = 1.0
    SCORE_UNCHANGED: float = 0.0
    SCORE_WORSENED: float = -0.3

    def record_outcome(self, prior_health_mean: float, post_health_mean: float) -> float:
        """Score the introspection's revision based on what happened next.

        Returns the score assigned.
        """
        delta = post_health_mean - prior_health_mean

        if delta > 0.05:
            score = self.SCORE_IMPROVED
        elif delta < -0.05:
            score = self.SCORE_WORSENED
        else:
            score = self.SCORE_UNCHANGED

        self.revision_outcomes.append(score)
        self.cumulative_reliability = sum(self.revision_outcomes)
        return score

    @property
    def is_trusted(self) -> bool:
        """Should the system still trust introspection recommendations?"""
        return self.cumulative_reliability >= self.trust_threshold

    @property
    def total_revisions(self) -> int:
        return len(self.revision_outcomes)

    def to_dict(self) -> dict:
        return {
            "revision_outcomes": self.revision_outcomes,
            "cumulative_reliability": self.cumulative_reliability,
            "is_trusted": self.is_trusted,
            "total_revisions": self.total_revisions,
        }


# ── Orchestrator ─────────────────────────────────────────────────────

class IntrospectionEngine:
    """Wires the three layers together.

    Usage in the episode loop:
        engine = IntrospectionEngine(backend=deepseek_backend)

        for episode in episodes:
            # ... run child, get response ...
            strategy = engine.evaluate_and_maybe_revise(
                strategy=strategy,
                child_output=response,
                prior_response=prior_response,
                episode_keywords=episode.required_keywords,
                max_words=episode.max_words,
            )
            prior_response = response
    """

    def __init__(
        self,
        backend: Optional[LLMBackend] = None,
        signal_floor: float = 0.4,
        mean_floor: float = 0.6,
        execution_gap_ceiling: float = 0.3,
        budget_window: int = 3,
    ):
        self.gate = IntrospectionGate(
            signal_floor=signal_floor,
            mean_floor=mean_floor,
            execution_gap_ceiling=execution_gap_ceiling,
            budget_window=budget_window,
        )
        self.deep_checker = DeepChecker(backend) if backend else None
        self.feedback = IntrospectionFeedback()

        # State for feedback loop
        self._pending_revision: bool = False
        self._pre_revision_health_mean: float = 0.0
        self._last_signals: Optional[HealthSignals] = None

    def evaluate_and_maybe_revise(
        self,
        strategy: Strategy,
        child_output: str,
        prior_response: Optional[str] = None,
        episode_keywords: Optional[list[str]] = None,
        max_words: int = 300,
    ) -> tuple[Strategy, dict]:
        """Run the full introspection pipeline. Returns (possibly revised strategy, diagnostics).

        The diagnostics dict contains health signals, gate decision, and any deep check result,
        suitable for logging.
        """
        diagnostics: dict = {}

        # Layer 1: cheap health signals
        signals = compute_health_signals(
            response=child_output,
            strategy=strategy,
            prior_response=prior_response,
            episode_keywords=episode_keywords,
            max_words=max_words,
        )
        diagnostics["health_signals"] = signals.to_dict()
        diagnostics["health_mean"] = round(signals.mean(), 3)

        # Feedback loop: if we revised last episode, score the outcome
        if self._pending_revision:
            score = self.feedback.record_outcome(
                self._pre_revision_health_mean, signals.mean()
            )
            diagnostics["revision_feedback_score"] = score
            diagnostics["introspection_reliability"] = self.feedback.cumulative_reliability
            self._pending_revision = False

            # If strategy was under calibration lock, release it
            if strategy.calibration_lock:
                strategy = strategy.unlock_calibration()
                diagnostics["calibration_lock_released"] = True

        self._last_signals = signals

        # Layer 2: gate check
        gate_decision = self.gate.check(signals)
        diagnostics["gate"] = {
            "should_fire": gate_decision.should_fire,
            "trigger_reasons": gate_decision.trigger_reasons,
            "budget_blocked": gate_decision.budget_blocked,
        }

        # Don't fire if calibration lock is active (A5: freeze neighbors)
        if strategy.calibration_lock:
            diagnostics["gate"]["blocked_by_calibration_lock"] = True
            return strategy, diagnostics

        # Don't fire if introspection is no longer trusted
        if not self.feedback.is_trusted:
            diagnostics["gate"]["blocked_by_low_trust"] = True
            diagnostics["introspection_trusted"] = False
            return strategy, diagnostics

        if not gate_decision.should_fire:
            return strategy, diagnostics

        # Layer 3: deep checker
        if self.deep_checker is None:
            diagnostics["deep_check"] = {"skipped": "no backend configured"}
            return strategy, diagnostics

        deep_result = self.deep_checker.check(
            strategy=strategy,
            child_output=child_output,
            signals=signals,
            trigger_reasons=gate_decision.trigger_reasons,
        )
        diagnostics["deep_check"] = deep_result.to_dict()

        # Apply revision if recommended
        if deep_result.recommendation == "revise_field" and deep_result.suggested_revision:
            field_name = next(iter(deep_result.suggested_revision))
            new_value = deep_result.suggested_revision[field_name]
            if field_name in ("preserve", "vary", "reject"):
                try:
                    strategy = strategy.revise_field(
                        field_name=field_name,
                        new_value=new_value,
                        calibration_hint=deep_result.diagnosis,
                    )
                    diagnostics["revision_applied"] = {
                        "field": field_name,
                        "new_value": new_value,
                    }
                    # Set up feedback tracking for next episode
                    self._pending_revision = True
                    self._pre_revision_health_mean = signals.mean()
                except ValueError as e:
                    logger.warning("Failed to apply revision: %s", e)
                    diagnostics["revision_error"] = str(e)

        elif deep_result.recommendation == "regenerate":
            diagnostics["regenerate_requested"] = True
            # Don't auto-regenerate — flag it for the caller to handle

        elif deep_result.recommendation == "warn_user":
            diagnostics["user_warning"] = deep_result.diagnosis

        diagnostics["introspection_feedback"] = self.feedback.to_dict()
        return strategy, diagnostics

    def get_summary(self) -> dict:
        """Summary stats for the full run."""
        return {
            "total_gate_fires": self.gate.total_fires,
            "feedback": self.feedback.to_dict(),
        }


# ── Utility functions ────────────────────────────────────────────────

def _fuzzy_contains(text: str, phrase: str) -> bool:
    """Check if the core meaning of a phrase appears in text.

    More lenient than exact substring: splits phrase into key tokens
    and checks if most appear in the text.
    """
    _stopwords = {
        "the", "a", "an", "and", "or", "with", "that", "this", "from",
        "into", "your", "same", "keep", "using", "under",
    }
    tokens = [t for t in re.findall(r"[a-z0-9_-]+", phrase.lower()) if t not in _stopwords]
    if not tokens:
        return False
    hits = sum(1 for t in tokens if t in text)
    # Require at least 60% of meaningful tokens to match
    return hits / len(tokens) >= 0.6


def _text_similarity(a: str, b: str) -> float:
    """Token + bigram overlap similarity between two texts."""
    _stopwords = {
        "the", "and", "with", "that", "this", "from", "into", "your",
        "keep", "using", "under", "same",
    }

    def _tokens(text: str) -> set[str]:
        return {t for t in re.findall(r"[a-z0-9_-]+", text.lower()) if t not in _stopwords}

    def _bigrams(text: str) -> set[str]:
        tokens = [t for t in re.findall(r"[a-z0-9_-]+", text.lower()) if t not in _stopwords]
        return {f"{tokens[i]} {tokens[i+1]}" for i in range(len(tokens) - 1)}

    a_tok, b_tok = _tokens(a), _tokens(b)
    if not a_tok or not b_tok:
        return 0.0

    token_overlap = len(a_tok & b_tok) / max(1, len(a_tok | b_tok))

    a_bi, b_bi = _bigrams(a), _bigrams(b)
    if a_bi and b_bi:
        bigram_overlap = len(a_bi & b_bi) / max(1, len(a_bi | b_bi))
        return 0.6 * token_overlap + 0.4 * bigram_overlap

    return token_overlap


def _vary_similarity(current: str, prior: str, vary_items: list[str]) -> float:
    """Measure how much the vary-relevant portions of output changed.

    Returns similarity (high = bad, means child didn't actually vary).
    Extracts text around each vary item's keywords, then compares.
    """
    if not vary_items:
        return 0.0

    def _extract_relevant(text: str, items: list[str]) -> str:
        """Pull sentences that reference vary items."""
        sentences = re.split(r"[.!?\n]+", text.lower())
        relevant = []
        for item in items:
            keywords = [t for t in re.findall(r"[a-z0-9_-]+", item.lower())
                       if len(t) > 3]
            for sent in sentences:
                if any(kw in sent for kw in keywords):
                    relevant.append(sent.strip())
        return " ".join(relevant)

    current_relevant = _extract_relevant(current, vary_items)
    prior_relevant = _extract_relevant(prior, vary_items)

    if not current_relevant or not prior_relevant:
        return 0.0

    return _text_similarity(current_relevant, prior_relevant)
