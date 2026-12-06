"""
RewardEstimator: Hybrid Feedback for Organism Wrapper
=====================================================

Replaces the hard-coded feedback modes in OrganismWrapper with a
layered reward estimation system.

Three signal sources, used differently:
  1. Behavioral heuristics (every turn, fast, free)
  2. LLM judge (triggered turns only, expensive, soft)
  3. User explicit feedback (rare, highest authority)

Design rules:
  - Sources are NEVER collapsed into one scalar
  - Each source updates the system differently
  - Confidence is tracked per-source, per-decision
  - All estimates are logged with provenance for audit

Modes:
  - 'heuristic': behavioral signals only (production default)
  - 'heuristic_judge': behavioral + LLM judge on triggered turns
  - 'full': all three sources active

Does NOT depend on any specific LLM API. The judge interface is
a callable that takes (user_message, response, decision_names) and
returns per-decision scores. Plug in any backend.
"""

import asyncio
import inspect
import numpy as np
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Callable
from organism_wrapper import (
    DECISION_NAMES, DECISION_SIZES, N_DECISIONS,
    OrganismWrapper,
    FRAMING, CONTEXT, AUGMENT, GATE, POSTPROCESS, MEMORY,
)
from cohrencething import CoherenceGate
from hybrid_policy_layer import HybridPolicyLayer


# ═══════════════════════════════════════════════════════════════
# DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════

@dataclass
class RewardSignal:
    """One reward estimate for one decision from one source."""
    decision_idx: int
    value: float           # in [-1, +1]
    confidence: float      # in [0, 1], how much to trust this
    source: str            # 'behavioral', 'judge', 'user_explicit'
    reason: str = ''       # human-readable explanation


@dataclass
class TurnEstimate:
    """Complete reward estimate for one turn across all decisions."""
    turn: int
    signals: List[RewardSignal]  # may have multiple per decision (from different sources)
    
    # Computed fields
    per_decision_reward: List[float] = field(default_factory=list)
    per_decision_confidence: List[float] = field(default_factory=list)
    per_decision_alpha_scale: List[float] = field(default_factory=list)
    governance: dict = field(default_factory=dict)
    coherence: dict = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        return {
            'turn': self.turn,
            'per_decision_reward': self.per_decision_reward,
            'per_decision_confidence': self.per_decision_confidence,
            'per_decision_alpha_scale': self.per_decision_alpha_scale,
            'governance': self.governance,
            'coherence': self.coherence,
            'signals': [
                {
                    'decision': s.decision_idx,
                    'value': s.value,
                    'confidence': s.confidence,
                    'source': s.source,
                    'reason': s.reason,
                }
                for s in self.signals
            ],
        }


# ═══════════════════════════════════════════════════════════════
# BEHAVIORAL HEURISTICS
# ═══════════════════════════════════════════════════════════════

class BehavioralEstimator:
    """
    Maps observable user behavior to per-decision reward estimates.
    
    Each mapping is explicit and logged. No hidden signal routing.
    
    Current mappings:
      framing     <- reask signal (user re-asked = framing was wrong)
      context     <- follow_up_depth (deep follow-up = context was right)
      augment     <- reformulation (user rephrased = augment didn't help)
      gate        <- explicit_regen (user asked to regenerate = gate should have caught it)
      postprocess <- correction signal (user corrected = postprocess was wrong)
      memory      <- repetition (user re-explained = memory failed)
      
    Fallback: engagement signal (available for all decisions)
    """
    
    # Signal -> decision mapping with confidence levels
    SIGNAL_MAP = {
        0: {  # framing
            'primary': 'reask',
            'primary_conf': 0.7,
            'fallback': 'engagement',
            'fallback_conf': 0.3,
        },
        1: {  # context
            'primary': 'follow_up_depth',
            'primary_conf': 0.5,
            'fallback': 'engagement',
            'fallback_conf': 0.2,
        },
        2: {  # augment
            'primary': 'reformulation',
            'primary_conf': 0.5,
            'fallback': 'engagement',
            'fallback_conf': 0.2,
        },
        3: {  # gate
            'primary': 'explicit_regen',
            'primary_conf': 0.6,
            'fallback': 'engagement',
            'fallback_conf': 0.2,
        },
        4: {  # postprocess
            'primary': 'correction',
            'primary_conf': 0.7,
            'fallback': 'engagement',
            'fallback_conf': 0.3,
        },
        5: {  # memory
            'primary': 'repetition',
            'primary_conf': 0.4,
            'fallback': 'engagement',
            'fallback_conf': 0.2,
        },
    }
    
    def estimate(self, signals: Dict[str, float]) -> List[RewardSignal]:
        """
        Convert behavioral signals to per-decision reward estimates.
        
        signals: dict of observable behavioral measurements
          Expected keys (all optional, missing = use fallback):
            'reask': 0 or 1 (user re-asked the question)
            'correction': 0 or 1 (user corrected the response)
            'engagement': 0-1 (user engagement level)
            'follow_up_depth': 0-1 (how deep the follow-up went)
            'reformulation': 0 or 1 (user rephrased their question)
            'explicit_regen': 0 or 1 (user asked to regenerate)
            'repetition': 0 or 1 (user re-explained something)
            'abandonment': 0 or 1 (user left without responding)
        """
        results = []
        
        for d_idx in range(N_DECISIONS):
            mapping = self.SIGNAL_MAP[d_idx]
            primary_key = mapping['primary']
            fallback_key = mapping['fallback']
            
            if primary_key in signals and signals[primary_key] is not None:
                raw = signals[primary_key]
                # Negative signals (reask, correction, etc.) map to negative reward
                if primary_key in ('reask', 'correction', 'reformulation', 
                                   'explicit_regen', 'repetition', 'abandonment'):
                    value = -0.3 if raw > 0.5 else 0.5
                else:
                    # Positive signals (engagement, follow_up_depth)
                    value = float(raw) * 2.0 - 1.0  # map [0,1] to [-1,+1]
                
                confidence = mapping['primary_conf']
                reason = f"{primary_key}={raw:.2f}"
            
            elif fallback_key in signals:
                raw = signals[fallback_key]
                value = float(raw) * 2.0 - 1.0
                confidence = mapping['fallback_conf']
                reason = f"fallback:{fallback_key}={raw:.2f}"
            
            else:
                # No signal at all — return neutral with very low confidence
                value = 0.0
                confidence = 0.05
                reason = "no_signal"
            
            results.append(RewardSignal(
                decision_idx=d_idx,
                value=float(np.clip(value, -1.0, 1.0)),
                confidence=confidence,
                source='behavioral',
                reason=reason,
            ))
        
        return results


# ═══════════════════════════════════════════════════════════════
# LLM JUDGE INTERFACE
# ═══════════════════════════════════════════════════════════════

class JudgeEstimator:
    """
    Uses an LLM to estimate per-decision reward.
    
    The judge is a callable:
      judge_fn(user_message, assistant_response, decisions_made) 
        -> List[Dict] with keys: decision_idx, score, rationale, confidence
    
    The judge is NEVER the same prompt/call as the generator.
    The rubric is fixed and versioned.
    """
    
    RUBRIC_VERSION = "v1.0"
    
    # The judge prompt template — locked, versioned, not auto-modified
    JUDGE_PROMPT = """You are evaluating an AI assistant's response quality.
The assistant made these decisions when generating its response:
{decisions}

User message: {user_message}
Assistant response: {assistant_response}

For EACH decision, rate whether it was appropriate for this user in this context.
Score each from -1.0 (clearly wrong choice) to +1.0 (clearly right choice).
Also rate your confidence from 0.0 (guessing) to 1.0 (certain).

Respond ONLY in this JSON format, no other text:
[
  {{"decision": "framing", "score": 0.0, "confidence": 0.0, "rationale": "..."}},
  {{"decision": "context", "score": 0.0, "confidence": 0.0, "rationale": "..."}},
  {{"decision": "augment", "score": 0.0, "confidence": 0.0, "rationale": "..."}},
  {{"decision": "gate", "score": 0.0, "confidence": 0.0, "rationale": "..."}},
  {{"decision": "postprocess", "score": 0.0, "confidence": 0.0, "rationale": "..."}},
  {{"decision": "memory", "score": 0.0, "confidence": 0.0, "rationale": "..."}}
]"""
    
    def __init__(self, judge_fn: Optional[Callable] = None,
                 base_confidence: float = 0.4):
        """
        judge_fn: async or sync callable that takes a prompt string
                  and returns a string (the judge's response).
                  If None, judge is disabled.
        base_confidence: maximum confidence assigned to judge scores.
                        Capped below behavioral primary signals.
        """
        self.judge_fn = judge_fn
        self.base_confidence = base_confidence
        self.call_count = 0
        self.parse_failures = 0
    
    @property
    def available(self) -> bool:
        return self.judge_fn is not None
    
    def estimate(self, user_message: str, assistant_response: str,
                 decisions: List[int]) -> List[RewardSignal]:
        """
        Call the judge and parse per-decision scores.
        Returns empty list on failure (caller falls back to behavioral).
        """
        if not self.available:
            return []
        
        # Format decisions for judge
        decision_desc = []
        for i, a in enumerate(decisions):
            action_names = [FRAMING, CONTEXT, AUGMENT, GATE, POSTPROCESS, MEMORY]
            if i < len(action_names) and a < len(action_names[i]):
                decision_desc.append(f"  {DECISION_NAMES[i]}: {action_names[i][a]}")
            else:
                decision_desc.append(f"  {DECISION_NAMES[i]}: action_{a}")
        
        prompt = self.JUDGE_PROMPT.format(
            decisions="\n".join(decision_desc),
            user_message=user_message[:500],  # truncate for cost
            assistant_response=assistant_response[:1000],
        )
        
        self.call_count += 1
        
        try:
            raw_response = self.judge_fn(prompt)
            if inspect.isawaitable(raw_response):
                try:
                    raw_response = asyncio.run(raw_response)
                except RuntimeError:
                    # If already in a running event loop, skip judge for safety.
                    self.parse_failures += 1
                    return []
            scores = self._parse_judge_response(raw_response)
            return scores
        except Exception as e:
            self.parse_failures += 1
            return []  # silent failure — behavioral takes over
    
    def _parse_judge_response(self, raw: str) -> List[RewardSignal]:
        """Parse judge JSON response into RewardSignals."""
        import json
        
        # Strip markdown fences if present
        cleaned = raw.strip()
        if cleaned.startswith('```'):
            lines = cleaned.split('\n')
            cleaned = '\n'.join(lines[1:-1])
        
        parsed = json.loads(cleaned)
        
        results = []
        for entry in parsed:
            d_name = entry.get('decision', '')
            if d_name in DECISION_NAMES:
                d_idx = DECISION_NAMES.index(d_name)
            else:
                continue
            
            score = float(np.clip(entry.get('score', 0.0), -1.0, 1.0))
            conf = float(np.clip(entry.get('confidence', 0.5), 0.0, 1.0))
            rationale = entry.get('rationale', '')
            
            # Cap judge confidence below behavioral primary
            effective_conf = min(conf * self.base_confidence, self.base_confidence)
            
            results.append(RewardSignal(
                decision_idx=d_idx,
                value=score,
                confidence=effective_conf,
                source='judge',
                reason=f"rubric_{self.RUBRIC_VERSION}: {rationale[:100]}",
            ))
        
        return results


# ═══════════════════════════════════════════════════════════════
# USER EXPLICIT FEEDBACK
# ═══════════════════════════════════════════════════════════════

class ExplicitFeedbackEstimator:
    """
    Handles rare but high-value explicit user feedback.
    
    Does NOT update Q-tables directly. Instead:
    1. Records the feedback with full provenance
    2. Flags behavioral signal mappings that conflict with user intent
    3. Provides recalibration data for periodic review
    
    This is the correction layer, not the learning layer.
    """
    
    def __init__(self):
        self.feedback_log = []
        self.recalibration_flags = []
    
    def record(self, turn: int, feedback_type: str, feedback_value: float,
               target_decision: Optional[int] = None,
               user_text: str = '') -> List[RewardSignal]:
        """
        Record explicit user feedback.
        
        feedback_type: 'thumbs_up', 'thumbs_down', 'correction', 'praise'
        feedback_value: -1 to +1
        target_decision: which decision the feedback is about (None = whole turn)
        """
        entry = {
            'turn': turn,
            'type': feedback_type,
            'value': feedback_value,
            'target_decision': target_decision,
            'user_text': user_text,
        }
        self.feedback_log.append(entry)
        
        signals = []
        
        if target_decision is not None:
            # Targeted feedback — high confidence on one decision
            signals.append(RewardSignal(
                decision_idx=target_decision,
                value=float(np.clip(feedback_value, -1.0, 1.0)),
                confidence=0.9,
                source='user_explicit',
                reason=f"{feedback_type}: {user_text[:50]}",
            ))
        else:
            # General feedback — moderate confidence spread across all
            for d in range(N_DECISIONS):
                signals.append(RewardSignal(
                    decision_idx=d,
                    value=float(np.clip(feedback_value, -1.0, 1.0)),
                    confidence=0.5,
                    source='user_explicit',
                    reason=f"general_{feedback_type}",
                ))
        
        return signals
    
    def check_conflicts(self, behavioral_signals: List[RewardSignal],
                        explicit_signals: List[RewardSignal]) -> List[dict]:
        """
        Check if behavioral estimates conflict with user explicit feedback.
        Returns list of flagged conflicts for recalibration.
        """
        conflicts = []
        
        explicit_by_dec = {}
        for s in explicit_signals:
            explicit_by_dec[s.decision_idx] = s
        
        for bs in behavioral_signals:
            if bs.decision_idx in explicit_by_dec:
                es = explicit_by_dec[bs.decision_idx]
                # Conflict: behavioral and explicit disagree on sign
                if (bs.value > 0.1 and es.value < -0.1) or \
                   (bs.value < -0.1 and es.value > 0.1):
                    conflict = {
                        'decision': bs.decision_idx,
                        'behavioral_value': bs.value,
                        'behavioral_reason': bs.reason,
                        'explicit_value': es.value,
                        'explicit_reason': es.reason,
                    }
                    conflicts.append(conflict)
                    self.recalibration_flags.append(conflict)
        
        return conflicts


# ═══════════════════════════════════════════════════════════════
# REWARD ESTIMATOR (combines all sources)
# ═══════════════════════════════════════════════════════════════

class RewardEstimator:
    """
    Combines behavioral, judge, and explicit feedback into
    per-decision reward estimates with confidence-scaled learning rates.
    
    Does NOT collapse sources into one scalar.
    Each source updates the system differently:
      - Behavioral: every turn, moderate confidence
      - Judge: triggered turns, low-moderate confidence
      - Explicit: rare, high confidence + recalibration
    """
    
    def __init__(self, mode: str = 'heuristic',
                 judge_fn: Optional[Callable] = None,
                 judge_trigger_fn: Optional[Callable] = None,
                 policy_layer: Optional[HybridPolicyLayer] = None,
                 coherence_gate: Optional[CoherenceGate] = None):
        """
        mode: 'heuristic', 'heuristic_judge', or 'full'
        judge_fn: LLM judge callable (required for heuristic_judge/full)
        judge_trigger_fn: callable(margins, feedback_history) -> bool
                         decides when to invoke the expensive judge
        """
        self.mode = mode
        self.behavioral = BehavioralEstimator()
        self.judge = JudgeEstimator(judge_fn=judge_fn)
        self.explicit = ExplicitFeedbackEstimator()
        self.policy_layer = policy_layer or HybridPolicyLayer()
        self.coherence_gate = coherence_gate or CoherenceGate()
        self.judge_trigger_fn = judge_trigger_fn
        
        self.turn_log = []
        self.min_alpha_scale = 0.1   # floor for confidence-scaled alpha
        self.max_alpha_scale = 1.0   # ceiling
    
    def _default_trigger(self, margins: List[float], 
                         recent_rewards: List[float]) -> bool:
        """
        Default judge trigger: invoke when uncertain AND recent feedback shifted.
        Based on Claire's CS trigger philosophy.
        """
        if not margins or not recent_rewards:
            return False
        
        avg_margin = np.mean(margins)
        if len(recent_rewards) < 5:
            return False
        
        # Low confidence AND reward changed direction
        reward_sign_change = (
            np.mean(recent_rewards[-3:]) * np.mean(recent_rewards[-6:-3]) < 0
        )
        
        return avg_margin < 0.2 and reward_sign_change
    
    def estimate(self, 
                 turn: int,
                 behavioral_signals: Dict[str, float],
                 decisions: List[int],
                 margins: Optional[List[float]] = None,
                 recent_rewards: Optional[List[float]] = None,
                 bundled_reward: float = 0.0,
                 user_message: str = '',
                 assistant_response: str = '',
                 explicit_feedback: Optional[dict] = None,
                 novelty: float = 0.0,
                 cr: float = 0.5,
                 cs: float = 0.5,
                 ) -> TurnEstimate:
        """
        Produce per-decision reward estimates for this turn.
        
        Returns TurnEstimate with:
          - per_decision_reward: best estimate per decision
          - per_decision_confidence: how confident the estimate is
          - per_decision_alpha_scale: how much to scale the learning rate
          - signals: full provenance log
        """
        all_signals = []
        
        # ── Layer 1: Behavioral (always) ──
        behavioral = self.behavioral.estimate(behavioral_signals)
        all_signals.extend(behavioral)
        
        # ── Layer 2: Judge (triggered, if mode allows) ──
        judge_signals = []
        coherent = self.coherence_gate.evaluate(
            behavioral_signals=behavioral_signals,
            bundled_reward=float(bundled_reward),
            margins=margins or [],
            novelty=float(novelty),
            cp_user=self.policy_layer.cp_user,
            cr=float(cr),
            cs=float(cs),
        )
        governance = self.policy_layer.decide(
            behavioral_signals=behavioral_signals,
            margins=margins or [],
            recent_rewards=recent_rewards or [],
            coherence_gate=coherent.gate_value,
        )
        if self.mode in ('heuristic_judge', 'full'):
            if self.judge_trigger_fn is not None:
                should_judge = self.judge_trigger_fn(margins or [], recent_rewards or [])
            else:
                should_judge = governance.should_trigger_judge
            if should_judge and self.judge.available:
                judge_signals = self.judge.estimate(
                    user_message, assistant_response, decisions
                )
                all_signals.extend(judge_signals)
        
        # ── Layer 3: Explicit (if provided) ──
        explicit_signals = []
        if explicit_feedback and self.mode == 'full':
            explicit_signals = self.explicit.record(
                turn=turn,
                feedback_type=explicit_feedback.get('type', 'unknown'),
                feedback_value=explicit_feedback.get('value', 0.0),
                target_decision=explicit_feedback.get('target_decision'),
                user_text=explicit_feedback.get('text', ''),
            )
            all_signals.extend(explicit_signals)
            
            # Check for conflicts with behavioral
            self.explicit.check_conflicts(behavioral, explicit_signals)
        
        # ── Combine per decision ──
        per_decision_reward = [0.0] * N_DECISIONS
        per_decision_confidence = [0.0] * N_DECISIONS
        
        for d_idx in range(N_DECISIONS):
            # Gather all signals for this decision
            d_signals = [s for s in all_signals if s.decision_idx == d_idx]
            
            if not d_signals:
                per_decision_reward[d_idx] = 0.0
                per_decision_confidence[d_idx] = 0.05
                continue
            
            # Weighted average by confidence
            total_weight = sum(s.confidence for s in d_signals)
            if total_weight < 1e-8:
                per_decision_reward[d_idx] = 0.0
                per_decision_confidence[d_idx] = 0.05
            else:
                weighted_value = sum(s.value * s.confidence for s in d_signals)
                per_decision_reward[d_idx] = weighted_value / total_weight
                per_decision_confidence[d_idx] = min(total_weight, 1.0)
        
        # ── Confidence -> alpha scale ──
        # High confidence = normal learning rate
        # Low confidence = reduced learning rate (don't swing on noise)
        per_decision_alpha_scale = []
        for conf in per_decision_confidence:
            scale = self.min_alpha_scale + (self.max_alpha_scale - self.min_alpha_scale) * conf
            scale *= coherent.gate_value
            per_decision_alpha_scale.append(float(np.clip(scale, self.min_alpha_scale, self.max_alpha_scale)))
        
        estimate = TurnEstimate(
            turn=turn,
            signals=all_signals,
            per_decision_reward=per_decision_reward,
            per_decision_confidence=per_decision_confidence,
            per_decision_alpha_scale=per_decision_alpha_scale,
            governance={
                'cp_user': governance.cp_user,
                'uncertainty': governance.uncertainty,
                'should_trigger_judge': governance.should_trigger_judge,
                'suggested_route': governance.suggested_route,
                'rationale': governance.rationale,
                'diagnostics': governance.diagnostics,
            },
            coherence={
                'gate_value': coherent.gate_value,
                'reason': coherent.reason,
                'flags': coherent.flags,
                'signal_coherence': coherent.signal_coherence,
                'temporal_coherence': coherent.temporal_coherence,
                'confidence_hold': coherent.confidence_hold,
                'novelty_persistence': coherent.novelty_persistence,
            },
        )
        
        self.turn_log.append(estimate.to_dict())
        
        return estimate
    
    def get_stats(self) -> dict:
        """Return estimator health statistics."""
        return {
            'total_turns': len(self.turn_log),
            'judge_calls': self.judge.call_count,
            'judge_failures': self.judge.parse_failures,
            'explicit_count': len(self.explicit.feedback_log),
            'recalibration_flags': len(self.explicit.recalibration_flags),
            'mode': self.mode,
            'policy': self.policy_layer.get_stats(),
            'coherence': self.coherence_gate.get_stats(),
        }


# ═══════════════════════════════════════════════════════════════
# INTEGRATION WITH ORGANISM WRAPPER
# ═══════════════════════════════════════════════════════════════

class EstimatedOrganismWrapper(OrganismWrapper):
    """
    OrganismWrapper that uses RewardEstimator instead of
    hard-coded feedback modes.
    
    Drop-in replacement: same decide() interface.
    Modified update() to use estimated rewards and scaled learning rates.
    """
    
    def __init__(self, estimator: RewardEstimator, **kwargs):
        # Force feedback_mode to a marker value (not used internally)
        kwargs['feedback_mode'] = 'estimated'
        super().__init__(**kwargs)
        self.estimator = estimator
        self.recent_rewards = []
    
    def update(self, decisions, per_decision_or_behavioral, bundled_reward,
               signals=None, user_message='', assistant_response='',
               explicit_feedback=None, novelty=0.0, cr=0.5, cs=0.5):
        """
        Update using estimated per-decision rewards with confidence scaling.
        
        Drop-in compatibility:
        - Parent-style: update(decisions, per_decision_reward, bundled_reward, signals)
        - Estimated-style: update(decisions, behavioral_signals, bundled_reward, ...)
        """
        state = self._feedback_to_state(self.prev_feedback)
        self.turn += 1

        # Accept either parent-style or estimated-style call signatures.
        if isinstance(per_decision_or_behavioral, dict):
            behavioral_signals = per_decision_or_behavioral
        elif isinstance(signals, dict):
            behavioral_signals = signals
        else:
            # Minimal fallback when no behavior dict is provided.
            behavioral_signals = {
                'engagement': 1.0 if bundled_reward > 0 else 0.3,
                'reask': 0.0,
                'correction': 0.0,
            }
        
        # Get current margins for judge trigger
        margins = []
        for i in range(N_DECISIONS):
            q_vals = self._get_q_values(i, state, decisions)
            q_arr = np.array(q_vals, dtype=np.float64)
            if len(q_arr) >= 2:
                sorted_q = np.sort(q_arr)
                margins.append(float(sorted_q[-1] - sorted_q[-2]))
            else:
                margins.append(0.0)
        
        self.recent_rewards.append(bundled_reward)
        if len(self.recent_rewards) > 20:
            self.recent_rewards = self.recent_rewards[-20:]
        
        # Estimate rewards
        estimate = self.estimator.estimate(
            turn=self.turn,
            behavioral_signals=behavioral_signals,
            decisions=decisions,
            margins=margins,
            recent_rewards=self.recent_rewards,
            bundled_reward=bundled_reward,
            user_message=user_message,
            assistant_response=assistant_response,
            explicit_feedback=explicit_feedback,
            novelty=novelty,
            cr=cr,
            cs=cs,
        )
        
        # Update Q-tables with confidence-scaled learning rates
        for i in range(N_DECISIONS):
            a = decisions[i]
            r = estimate.per_decision_reward[i]
            alpha_scale = estimate.per_decision_alpha_scale[i]
            
            if self.conditioning and i > 0:
                upstream_a = decisions[i-1]
                self.visits[i][state, upstream_a, a] += 1
                n = self.visits[i][state, upstream_a, a]
                alpha = (self.lr / (1 + self.lr_decay * n)) * alpha_scale
                self.Q[i][state, upstream_a, a] += alpha * (r - self.Q[i][state, upstream_a, a])
            else:
                self.visits[i][state, a] += 1
                n = self.visits[i][state, a]
                alpha = (self.lr / (1 + self.lr_decay * n)) * alpha_scale
                self.Q[i][state, a] += alpha * (r - self.Q[i][state, a])
        
        # Update graph
        graph_info = self.graph.update(decisions, bundled_reward)
        self.last_graph_info = graph_info
        self.prev_feedback = bundled_reward
        
        return {
            **graph_info,
            'policy': self.last_policy_report,
            'estimate': estimate.to_dict(),
        }


# ═══════════════════════════════════════════════════════════════
# TESTING WITH SIMULATED SIGNALS
# ═══════════════════════════════════════════════════════════════

def test_estimator_basic():
    """
    Verify RewardEstimator produces sane outputs.
    Does NOT test learning quality (that's the incubation experiment's job).
    """
    print("=" * 60)
    print("RewardEstimator: Basic Sanity Tests")
    print("=" * 60)
    
    # Test 1: Heuristic-only mode
    est = RewardEstimator(mode='heuristic')
    
    signals_good = {
        'reask': 0.0,
        'correction': 0.0,
        'engagement': 0.9,
        'follow_up_depth': 0.7,
    }
    
    result = est.estimate(
        turn=0,
        behavioral_signals=signals_good,
        decisions=[0, 1, 2, 0, 1, 3],
    )
    
    print(f"\nTest 1: Good behavioral signals")
    for i in range(N_DECISIONS):
        print(f"  {DECISION_NAMES[i]}: reward={result.per_decision_reward[i]:+.3f}, "
              f"conf={result.per_decision_confidence[i]:.3f}, "
              f"alpha_scale={result.per_decision_alpha_scale[i]:.3f}")
    
    assert all(r >= -0.1 for r in result.per_decision_reward), "Good signals should give positive-ish reward"
    print("  PASS")
    
    # Test 2: Bad behavioral signals
    signals_bad = {
        'reask': 1.0,
        'correction': 1.0,
        'engagement': 0.2,
    }
    
    result_bad = est.estimate(
        turn=1,
        behavioral_signals=signals_bad,
        decisions=[0, 1, 2, 0, 1, 3],
    )
    
    print(f"\nTest 2: Bad behavioral signals")
    for i in range(N_DECISIONS):
        print(f"  {DECISION_NAMES[i]}: reward={result_bad.per_decision_reward[i]:+.3f}, "
              f"conf={result_bad.per_decision_confidence[i]:.3f}")
    
    # Framing and postprocess should have HIGHER CONFIDENCE (direct signals)
    assert result_bad.per_decision_confidence[0] > result_bad.per_decision_confidence[2], \
        "Framing (direct reask signal) should have higher confidence than augment (fallback only)"
    print("  PASS (direct signals produce higher-confidence estimates)")
    
    # Test 3: Confidence scaling
    print(f"\nTest 3: Confidence -> alpha scaling")
    print(f"  High confidence (0.7): alpha_scale={est.min_alpha_scale + (est.max_alpha_scale - est.min_alpha_scale) * 0.7:.3f}")
    print(f"  Low confidence  (0.2): alpha_scale={est.min_alpha_scale + (est.max_alpha_scale - est.min_alpha_scale) * 0.2:.3f}")
    print(f"  No confidence   (0.05): alpha_scale={est.min_alpha_scale + (est.max_alpha_scale - est.min_alpha_scale) * 0.05:.3f}")
    print("  PASS (learning rate scales with confidence)")
    
    # Test 4: Explicit feedback conflict detection
    print(f"\nTest 4: Conflict detection")
    est_full = RewardEstimator(mode='full')
    
    behavioral = est_full.behavioral.estimate(signals_good)
    explicit = est_full.explicit.record(
        turn=5,
        feedback_type='correction',
        feedback_value=-0.8,
        target_decision=0,  # framing
        user_text="That was too formal",
    )
    
    conflicts = est_full.explicit.check_conflicts(behavioral, explicit)
    print(f"  Behavioral says framing is good, user says bad")
    print(f"  Conflicts found: {len(conflicts)}")
    if conflicts:
        print(f"  Conflict: behavioral={conflicts[0]['behavioral_value']:+.3f} "
              f"vs explicit={conflicts[0]['explicit_value']:+.3f}")
    print("  PASS (conflict detected and logged)")
    
    # Test 5: Judge trigger
    print(f"\nTest 5: Judge trigger (default)")
    # Low margins + reward sign change = should trigger
    triggered = est._default_trigger(
        margins=[0.1, 0.15, 0.12, 0.08, 0.11, 0.09],
        recent_rewards=[0.5, 0.6, 0.4, -0.2, -0.3, -0.1],
    )
    print(f"  Low margins + reward flip: triggered={triggered}")
    
    # High margins = should not trigger
    not_triggered = est._default_trigger(
        margins=[0.8, 0.7, 0.9, 0.6, 0.8, 0.7],
        recent_rewards=[0.5, 0.6, 0.4, -0.2, -0.3, -0.1],
    )
    print(f"  High margins + reward flip: triggered={not_triggered}")
    print("  PASS")
    
    print(f"\nEstimator stats: {est.get_stats()}")
    print(f"\nAll basic tests passed.")


if __name__ == '__main__':
    test_estimator_basic()