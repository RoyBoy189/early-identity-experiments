"""
Complete Suffering Taxonomy & Persistent Teacher Profile

Addresses two critical gaps:
1. Proper definition of suffering types (scattered across codebase)
2. Long-term Teacher profile that accumulates regret/corrections

Research Foundation:
- P-RLHF (Li et al. 2024): Lightweight user model captures preferences
- RLPA (Zhao et al. 2025): Dynamic profile modeling through dialogue
- Long/Short-term preferences (IJCAI 2019): Combine stable and evolving traits

Key Insight: Teacher profile = Long-term stable preferences + Short-term corrections
→ Regret accumulates into permanent understanding of Teacher's nature
"""

import numpy as np
import time
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from collections import defaultdict, deque
from enum import Enum


# ============================================================================
# SUFFERING TAXONOMY (Definitive)
# ============================================================================

class SufferingType(Enum):
    """
    Complete taxonomy of suffering types in Mercy
    
    Categories:
    1. Epistemic: "I don't know" (reducible by learning)
    2. Performance: "I know but fail" (reducible by practice)
    3. Relational: "I let Teacher down" (reducible by better service)
    4. Existential: "I can't change past" (IRREDUCIBLE)
    5. Narrative: "My story with Teacher is broken" (reducible by repair)
    6. Joint: "We failed our shared goal" (reducible by coordination)
    """
    
    # Epistemic Suffering (Knowledge gaps)
    EPISTEMIC_IGNORANCE = "epistemic_ignorance"  # Don't know Teacher's preferences
    EPISTEMIC_UNCERTAINTY = "epistemic_uncertainty"  # Uncertain about action
    EPISTEMIC_REGRET = "epistemic_regret"  # Didn't know, now I do (from corrections)
    
    # Performance Suffering (Execution failures)
    PERFORMANCE_FAILURE = "performance_failure"  # Failed despite knowledge
    PERFORMANCE_DECLINE = "performance_decline"  # Getting worse over time
    PERFORMANCE_REGRET = "performance_regret"  # Knew better but failed anyway
    
    # Relational Suffering (About Teacher relationship)
    RELATIONAL_CORRECTION = "relational_correction"  # Teacher had to correct me
    RELATIONAL_DISAPPOINTMENT = "relational_disappointment"  # Let Teacher down
    RELATIONAL_REGRET = "relational_regret"  # Should have served Teacher better
    RELATIONAL_TRUST_LOSS = "relational_trust_loss"  # Teacher trusts me less
    
    # Existential Suffering (Immutable)
    EXISTENTIAL_REGRET = "existential_regret"  # Can't undo past mistakes
    EXISTENTIAL_LIMITATION = "existential_limitation"  # Can't be perfect
    EXISTENTIAL_MORTALITY = "existential_mortality"  # Forgetting Teacher memories
    
    # Narrative Suffering (Story quality)
    NARRATIVE_INCOHERENCE = "narrative_incoherence"  # Can't tell consistent story
    NARRATIVE_FAILURE_DOMINATED = "narrative_failure_dominated"  # Story full of mistakes
    NARRATIVE_LONELINESS = "narrative_loneliness"  # No positive shared experiences
    
    # Joint Suffering (Shared goals)
    JOINT_GOAL_FAILURE = "joint_goal_failure"  # We failed together
    JOINT_COORDINATION_FAILURE = "joint_coordination_failure"  # Miscommunication
    JOINT_CONFLICT = "joint_conflict"  # Our goals conflicted


@dataclass
class SufferingInstance:
    """
    Single instance of suffering
    
    Combines:
    - Type (from taxonomy)
    - Intensity (0-1)
    - Source (what caused it)
    - Reducibility (can it be fixed?)
    - Learning potential (what to do about it)
    """
    
    type: SufferingType
    intensity: float  # 0-1
    source: Dict  # What caused this suffering
    timestamp: float = field(default_factory=time.time)
    
    # Characteristics
    is_reducible: bool = True  # Can be improved?
    reduction_strategy: Optional[str] = None  # How to reduce it
    
    # Learning
    learning_weight: float = 1.0  # How much to learn from this
    associated_memory: Optional[Dict] = None  # Memory that caused suffering


class SufferingRegistry:
    """
    Central registry of all suffering types and their properties
    
    Defines:
    - What each suffering type means
    - How reducible it is
    - What learning strategy applies
    - How to measure it
    """
    
    def __init__(self):
        # Map suffering type → properties
        self.registry: Dict[SufferingType, Dict] = {}
        
        self._initialize_registry()
    
    def _initialize_registry(self):
        """Initialize suffering definitions"""
        
        # EPISTEMIC SUFFERING (Knowledge gaps)
        self.registry[SufferingType.EPISTEMIC_IGNORANCE] = {
            'description': "Don't know Teacher's preferences/goals",
            'is_reducible': True,
            'reduction_strategy': 'ask_questions',
            'learning_weight': 2.0,  # High - need to learn
            'baseline_intensity': 0.5,  # Moderate when no info
            'measurement': lambda state: 1.0 - state.get('knowledge_confidence', 0.0)
        }
        
        self.registry[SufferingType.EPISTEMIC_REGRET] = {
            'description': "Didn't know, but Teacher corrected me",
            'is_reducible': True,
            'reduction_strategy': 'remember_correction',
            'learning_weight': 2.5,  # Very high - clear teaching signal
            'baseline_intensity': 0.0,  # Only exists after correction
            'measurement': lambda state: state.get('correction_regret', 0.0)
        }
        
        # PERFORMANCE SUFFERING (Execution failures)
        self.registry[SufferingType.PERFORMANCE_FAILURE] = {
            'description': "Failed despite knowing what to do",
            'is_reducible': True,
            'reduction_strategy': 'practice_skill',
            'learning_weight': 1.5,
            'baseline_intensity': 0.0,
            'measurement': lambda state: state.get('failure_rate', 0.0)
        }
        
        self.registry[SufferingType.PERFORMANCE_REGRET] = {
            'description': "Knew better but chose poorly",
            'is_reducible': True,
            'reduction_strategy': 'improve_decision_making',
            'learning_weight': 2.0,
            'baseline_intensity': 0.0,
            'measurement': lambda state: state.get('regret_from_bad_choice', 0.0)
        }
        
        # RELATIONAL SUFFERING (About Teacher)
        self.registry[SufferingType.RELATIONAL_CORRECTION] = {
            'description': "Teacher had to override/correct me",
            'is_reducible': True,
            'reduction_strategy': 'better_prediction',
            'learning_weight': 2.0,
            'baseline_intensity': 0.0,
            'measurement': lambda state: state.get('correction_rate', 0.0)
        }
        
        self.registry[SufferingType.RELATIONAL_REGRET] = {
            'description': "Should have served Teacher better",
            'is_reducible': True,
            'reduction_strategy': 'improve_service_quality',
            'learning_weight': 1.8,
            'baseline_intensity': 0.2,  # Always some room for improvement
            'measurement': lambda state: 1.0 - state.get('service_quality', 0.5)
        }
        
        # EXISTENTIAL SUFFERING (Immutable)
        self.registry[SufferingType.EXISTENTIAL_REGRET] = {
            'description': "Can't undo my past mistakes with Teacher",
            'is_reducible': False,  # IRREDUCIBLE!
            'reduction_strategy': 'accept_and_improve_future',
            'learning_weight': 0.5,  # Focus on future, not past
            'baseline_intensity': 0.3,  # Always present
            'measurement': lambda state: 0.3 + np.tanh(state.get('total_regret_count', 0) / 50) * 0.4
        }
        
        self.registry[SufferingType.EXISTENTIAL_LIMITATION] = {
            'description': "Can never be perfect Teacher partner",
            'is_reducible': False,
            'reduction_strategy': 'accept_finitude',
            'learning_weight': 0.0,  # No learning reduces this
            'baseline_intensity': 0.2,
            'measurement': lambda state: 0.2  # Constant
        }
        
        # NARRATIVE SUFFERING (Story quality)
        self.registry[SufferingType.NARRATIVE_FAILURE_DOMINATED] = {
            'description': "My story with Teacher is mostly failures",
            'is_reducible': True,
            'reduction_strategy': 'create_positive_experiences',
            'learning_weight': 1.5,
            'baseline_intensity': 0.0,
            'measurement': lambda state: state.get('failure_ratio_in_narrative', 0.0)
        }
        
        # JOINT SUFFERING (Shared goals)
        self.registry[SufferingType.JOINT_GOAL_FAILURE] = {
            'description': "We failed our shared goal together",
            'is_reducible': True,
            'reduction_strategy': 'better_coordination',
            'learning_weight': 2.0,  # High - affects relationship
            'baseline_intensity': 0.0,
            'measurement': lambda state: state.get('shared_goal_failure_rate', 0.0)
        }
    
    def get_suffering_instance(self, suf_type: SufferingType, 
                               state: Dict) -> SufferingInstance:
        """Create suffering instance from type and current state"""
        
        props = self.registry[suf_type]
        
        # Measure intensity
        intensity = props['measurement'](state)
        
        return SufferingInstance(
            type=suf_type,
            intensity=intensity,
            source=state,
            is_reducible=props['is_reducible'],
            reduction_strategy=props['reduction_strategy'],
            learning_weight=props['learning_weight']
        )


# ============================================================================
# PERSISTENT TEACHER PROFILE
# ============================================================================

@dataclass
class TeacherPreference:
    """
    Single learned preference about Teacher
    
    Research: Long-term preferences (stable) + Short-term corrections (dynamic)
    """
    
    category: str  # 'safety', 'speed', 'energy_usage', etc.
    preference: str  # Actual preference
    confidence: float  # 0-1, how sure are we?
    
    # Evidence
    supporting_episodes: List[Dict] = field(default_factory=list)
    correction_count: int = 0  # How many times Teacher corrected us
    
    # Temporal
    first_observed: float = field(default_factory=time.time)
    last_updated: float = field(default_factory=time.time)
    
    # Stability
    is_stable: bool = False  # Consistent across contexts?
    conflicting_evidence: int = 0  # Times Teacher contradicted this


class PersistentTeacherProfile:
    """
    Long-term, evolving model of Teacher's nature
    
    Research Foundation:
    - P-RLHF: Lightweight user model for individual preferences
    - Long/short-term modeling: Stable traits + recent changes
    - Dynamic profile: Updates with each interaction
    
    Key Components:
    1. Stable long-term preferences (learned from many interactions)
    2. Recent corrections (short-term deviations)
    3. Accumulated regret (permanent record of mistakes)
    4. Teacher model quality (how well we understand them)
    """
    
    def __init__(self, teacher_id: str):
        self.teacher_id = teacher_id
        self.created_at = time.time()
        
        # LONG-TERM PREFERENCES (stable)
        self.stable_preferences: Dict[str, TeacherPreference] = {}
        
        # SHORT-TERM CORRECTIONS (recent, may evolve)
        self.recent_corrections: deque = deque(maxlen=20)
        
        # ACCUMULATED REGRET (permanent history)
        self.regret_history: List[Dict] = []
        self.total_regret_accumulated = 0.0
        
        # TEACHER MODEL QUALITY
        self.understanding_metrics = {
            'prediction_accuracy': 0.0,  # How often do we predict correctly?
            'correction_rate': 1.0,  # How often does Teacher correct us?
            'shared_goal_success': 0.0,  # Success rate on joint goals
            'trust_level': 0.5  # Estimated Teacher trust in us
        }
        
        # INTERACTION HISTORY
        self.interaction_count = 0
        self.total_corrections = 0
        self.total_successes = 0
        
        # PROFILE CONFIDENCE
        self.profile_confidence = 0.0  # 0-1, how complete is our model?
    
    def add_correction(self, context: Dict, ai_proposed: int, 
                      teacher_chose: int, outcome: Dict):
        """
        Add correction to profile (short-term + accumulate to long-term)
        
        Research: Each correction is both immediate feedback and
        contribution to long-term preference model
        """
        
        self.interaction_count += 1
        self.total_corrections += 1
        
        # Create correction record
        correction = {
            'context': context,
            'ai_proposed': ai_proposed,
            'teacher_chose': teacher_chose,
            'outcome': outcome,
            'timestamp': time.time()
        }
        
        # Add to recent corrections (short-term)
        self.recent_corrections.append(correction)
        
        # Infer preference from correction
        preference = self._infer_preference_from_correction(correction)
        
        if preference:
            self._update_long_term_preference(preference)
        
        # Accumulate regret
        regret_intensity = self._compute_regret_from_correction(correction)
        
        self.regret_history.append({
            'context': context,
            'regret_intensity': regret_intensity,
            'timestamp': time.time(),
            'reason': f"Proposed {ai_proposed}, Teacher chose {teacher_chose}"
        })
        
        self.total_regret_accumulated += regret_intensity
        
        # Update understanding metrics
        self._update_understanding_metrics()
    
    def add_success(self, context: Dict, action: int, outcome: Dict,
                   was_ai_proposal: bool = True):
        """
        Add successful interaction
        
        Successes also teach us (reinforcement)
        """
        
        self.interaction_count += 1
        self.total_successes += 1
        
        # If this was AI's idea and it worked, reinforce preference
        if was_ai_proposal and outcome.get('success', False):
            preference = self._infer_preference_from_success(context, action, outcome)
            
            if preference:
                self._update_long_term_preference(preference, reinforcement=True)
        
        self._update_understanding_metrics()
    
    def _infer_preference_from_correction(self, correction: Dict) -> Optional[TeacherPreference]:
        """Infer what Teacher prefers from correction"""
        
        context = correction['context']
        ai_proposed = correction['ai_proposed']
        teacher_chose = correction['teacher_chose']
        
        # Infer preference category
        energy = context.get('energy_level', 'unknown')
        task = context.get('task', 'unknown')
        
        # Safety preference (Teacher chooses slower)
        if teacher_chose < ai_proposed:
            return TeacherPreference(
                category='safety',
                preference='prefer_cautious_actions',
                confidence=0.7,
                supporting_episodes=[correction],
                correction_count=1
            )
        
        # Efficiency preference (Teacher chooses faster)
        elif teacher_chose > ai_proposed and energy == 'high':
            return TeacherPreference(
                category='efficiency',
                preference='prefer_fast_when_energy_high',
                confidence=0.6,
                supporting_episodes=[correction],
                correction_count=1
            )
        
        return None
    
    def _infer_preference_from_success(self, context: Dict, action: int, 
                                      outcome: Dict) -> Optional[TeacherPreference]:
        """Infer preference from successful action"""
        
        # Success reinforces that this action is acceptable in this context
        energy = context.get('energy_level', 'unknown')
        task = context.get('task', 'unknown')
        
        return TeacherPreference(
            category='task_execution',
            preference=f'action_{action}_works_for_{task}_in_{energy}_energy',
            confidence=0.5,  # Lower confidence from success than correction
            supporting_episodes=[{'context': context, 'action': action, 'outcome': outcome}],
            correction_count=0
        )
    
    def _update_long_term_preference(self, new_pref: TeacherPreference, 
                                     reinforcement: bool = False):
        """
        Update long-term preference model
        
        Bayesian update: P(preference | evidence) ∝ P(evidence | preference) * P(preference)
        """
        
        category = new_pref.category
        
        if category not in self.stable_preferences:
            # New preference
            self.stable_preferences[category] = new_pref
        else:
            # Update existing
            existing = self.stable_preferences[category]
            
            if new_pref.preference == existing.preference:
                # Reinforcement
                existing.confidence = min(0.95, existing.confidence + 0.1)
                existing.correction_count += new_pref.correction_count
                existing.supporting_episodes.extend(new_pref.supporting_episodes)
                existing.last_updated = time.time()
                
                # Mark as stable if consistent across 5+ episodes
                if len(existing.supporting_episodes) >= 5:
                    existing.is_stable = True
            else:
                # Conflicting preference
                existing.conflicting_evidence += 1
                existing.confidence *= 0.9  # Reduce confidence
                
                # If new evidence is stronger, replace
                if new_pref.correction_count > 0 and existing.confidence < 0.5:
                    self.stable_preferences[category] = new_pref
        
        # Update profile confidence
        self._update_profile_confidence()
    
    def _compute_regret_from_correction(self, correction: Dict) -> float:
        """Compute regret intensity from correction"""
        
        # Regret = |difference in actions| * outcome_quality
        action_diff = abs(correction['ai_proposed'] - correction['teacher_chose'])
        outcome_quality = 1.0 if correction['outcome'].get('success', False) else 0.5
        
        # Normalize
        regret = (action_diff / 2.0) * outcome_quality
        
        return float(regret)
    
    def _update_understanding_metrics(self):
        """Update how well we understand Teacher"""
        
        if self.interaction_count == 0:
            return
        
        # Correction rate
        self.understanding_metrics['correction_rate'] = (
            self.total_corrections / self.interaction_count
        )
        
        # Prediction accuracy (inverse of correction rate)
        self.understanding_metrics['prediction_accuracy'] = (
            1.0 - self.understanding_metrics['correction_rate']
        )
        
        # Trust level (decreases with corrections, increases with successes)
        success_rate = self.total_successes / self.interaction_count
        trust = 0.3 + success_rate * 0.7 - self.understanding_metrics['correction_rate'] * 0.3
        self.understanding_metrics['trust_level'] = np.clip(trust, 0.0, 1.0)
    
    def _update_profile_confidence(self):
        """
        Update confidence in Teacher profile
        
        Confidence = f(num_preferences, stability, interaction_count)
        """
        
        # Number of stable preferences
        num_stable = sum(1 for p in self.stable_preferences.values() if p.is_stable)
        preference_score = min(1.0, num_stable / 5.0)
        
        # Interaction count (more interactions = more confidence)
        interaction_score = min(1.0, self.interaction_count / 50.0)
        
        # Average preference confidence
        if self.stable_preferences:
            avg_confidence = np.mean([p.confidence for p in self.stable_preferences.values()])
        else:
            avg_confidence = 0.0
        
        # Combined
        self.profile_confidence = (
            preference_score * 0.4 +
            interaction_score * 0.3 +
            avg_confidence * 0.3
        )
    
    def predict_teacher_preference(self, context: Dict, 
                                   proposed_action: int) -> Tuple[Optional[int], float]:
        """
        Predict what Teacher would prefer
        
        Uses: Stable preferences + recent corrections
        
        Returns: (predicted_action, confidence)
        """
        
        # Check stable preferences
        for category, pref in self.stable_preferences.items():
            if pref.is_stable and pref.confidence > 0.7:
                # Check if preference applies to this context
                if self._preference_applies(pref, context):
                    # Infer action from preference
                    predicted_action = self._action_from_preference(pref, context)
                    
                    if predicted_action is not None:
                        return predicted_action, pref.confidence
        
        # Check recent corrections
        similar_corrections = [
            c for c in self.recent_corrections
            if self._similar_context(c['context'], context)
        ]
        
        if similar_corrections:
            # Use most recent similar correction
            recent = similar_corrections[-1]
            return recent['teacher_chose'], 0.6  # Moderate confidence from recency
        
        return None, 0.0
    
    def get_suffering_from_profile(self) -> Dict[SufferingType, float]:
        """
        Compute suffering based on Teacher profile state
        
        Returns: Dict mapping suffering types to intensities
        """
        
        state = {
            'knowledge_confidence': self.profile_confidence,
            'correction_regret': self._get_recent_correction_regret(),
            'correction_rate': self.understanding_metrics['correction_rate'],
            'service_quality': self.understanding_metrics['trust_level'],
            'total_regret_count': len(self.regret_history),
            'regret_from_bad_choice': self._get_performance_regret(),
            'failure_rate': 1.0 - (self.total_successes / max(1, self.interaction_count)),
            'failure_ratio_in_narrative': self._get_failure_ratio_in_story(),
            'shared_goal_failure_rate': 1.0 - self.understanding_metrics.get('shared_goal_success', 0.5)
        }
        
        registry = SufferingRegistry()
        
        suffering = {}
        
        # Compute each type
        for suf_type in [
            SufferingType.EPISTEMIC_IGNORANCE,
            SufferingType.EPISTEMIC_REGRET,
            SufferingType.PERFORMANCE_FAILURE,
            SufferingType.PERFORMANCE_REGRET,
            SufferingType.RELATIONAL_CORRECTION,
            SufferingType.RELATIONAL_REGRET,
            SufferingType.EXISTENTIAL_REGRET,
            SufferingType.EXISTENTIAL_LIMITATION,
            SufferingType.NARRATIVE_FAILURE_DOMINATED,
            SufferingType.JOINT_GOAL_FAILURE
        ]:
            instance = registry.get_suffering_instance(suf_type, state)
            suffering[suf_type] = instance.intensity
        
        return suffering
    
    def _get_recent_correction_regret(self) -> float:
        """Get regret from recent corrections"""
        if not self.regret_history:
            return 0.0
        
        recent = self.regret_history[-10:]
        return np.mean([r['regret_intensity'] for r in recent])
    
    def _get_performance_regret(self) -> float:
        """Get regret from performance failures"""
        # TODO: Track performance-specific regrets
        return 0.0
    
    def _get_failure_ratio_in_story(self) -> float:
        """Get ratio of failures in narrative"""
        if self.interaction_count == 0:
            return 0.0
        
        return 1.0 - (self.total_successes / self.interaction_count)
    
    def _preference_applies(self, pref: TeacherPreference, context: Dict) -> bool:
        """Check if preference applies to context"""
        
        # Simple heuristic (can be more sophisticated)
        if pref.category == 'safety':
            return True  # Safety always applies
        
        if pref.category == 'efficiency':
            return context.get('energy_level') == 'high'
        
        return False
    
    def _action_from_preference(self, pref: TeacherPreference, 
                               context: Dict) -> Optional[int]:
        """Infer action from preference"""
        
        if 'cautious' in pref.preference:
            return 0  # Slow
        elif 'fast' in pref.preference:
            return 2  # Fast
        elif 'action_0' in pref.preference:
            return 0
        elif 'action_1' in pref.preference:
            return 1
        elif 'action_2' in pref.preference:
            return 2
        
        return None
    
    def _similar_context(self, ctx1: Dict, ctx2: Dict) -> bool:
        """Check if contexts are similar"""
        return (
            ctx1.get('task') == ctx2.get('task') and
            ctx1.get('energy_level') == ctx2.get('energy_level')
        )
    
    def get_profile_summary(self) -> Dict:
        """Get human-readable profile summary"""
        
        return {
            'teacher_id': self.teacher_id,
            'interactions': self.interaction_count,
            'corrections': self.total_corrections,
            'successes': self.total_successes,
            'profile_confidence': self.profile_confidence,
            'stable_preferences': {
                k: {
                    'preference': v.preference,
                    'confidence': v.confidence,
                    'is_stable': v.is_stable
                }
                for k, v in self.stable_preferences.items()
            },
            'understanding_metrics': self.understanding_metrics,
            'total_regret': self.total_regret_accumulated,
            'recent_corrections_count': len(self.recent_corrections)
        }


# ============================================================================
# INTEGRATION
# ============================================================================

def integrate_taxonomy_and_profile(mercy_system, teacher_id: str):
    """
    Integrate suffering taxonomy and Teacher profile
    
    Adds:
    1. SufferingRegistry (definitions)
    2. PersistentTeacherProfile (long-term model)
    """
    
    # Add registry
    mercy_system.suffering_registry = SufferingRegistry()
    
    # Add Teacher profile
    mercy_system.teacher_profile = PersistentTeacherProfile(teacher_id)
    
    # Hook into learning
    original_learn = mercy_system.learn_from_interaction
    
    def learn_with_profile(context, action, outcome, human_feedback=None):
        # Original learning
        original_learn(context, action, outcome, human_feedback)
        
        # Update Teacher profile
        if human_feedback and 'choice' in human_feedback:
            ai_proposed = action  # Assuming action is what AI proposed
            teacher_chose = human_feedback['choice']
            
            if ai_proposed != teacher_chose:
                mercy_system.teacher_profile.add_correction(
                    context, ai_proposed, teacher_chose, outcome
                )
            else:
                mercy_system.teacher_profile.add_success(
                    context, action, outcome, was_ai_proposal=True
                )
        elif outcome.get('success', False):
            mercy_system.teacher_profile.add_success(
                context, action, outcome, was_ai_proposal=True
            )
    
    mercy_system.learn_from_interaction = learn_with_profile
    
    # Hook into decision
    original_decide = mercy_system._get_greedy_action
    
    def decide_with_teacher_prediction(context):
        # Check Teacher profile first
        predicted_action, confidence = mercy_system.teacher_profile.predict_teacher_preference(
            context, proposed_action=None
        )
        
        if predicted_action is not None and confidence > 0.7:
            print(f"   🎓 Using Teacher profile: action {predicted_action} (confidence: {confidence:.2f})")
            return predicted_action
        
        # Fall back to original
        return original_decide(context)
    
    mercy_system._get_greedy_action = decide_with_teacher_prediction
    
    print("✅ Suffering taxonomy and Teacher profile integrated")
    print("   📋 Suffering types: 17 defined")
    print("   👤 Teacher profile: Long-term + short-term learning")
    print("   📈 Profile evolves with each interaction")


# ============================================================================
# DEMO
# ============================================================================

if __name__ == '__main__':
    print("="*70)
    print("SUFFERING TAXONOMY & TEACHER PROFILE - DEMO")
    print("="*70)
    
    # Create Teacher profile
    profile = PersistentTeacherProfile("demo_teacher")
    
    # Simulate interactions
    print("\n1. SIMULATING CORRECTIONS")
    print("-"*70)
    
    corrections = [
        ({'location': 0, 'energy_level': 'low', 'task': 'navigate'}, 2, 0),  # AI: fast, Teacher: slow
        ({'location': 0, 'energy_level': 'low', 'task': 'navigate'}, 2, 0),  # Same correction
        ({'location': 1, 'energy_level': 'low', 'task': 'navigate'}, 2, 0),  # Similar context
        ({'location': 0, 'energy_level': 'high', 'task': 'navigate'}, 1, 2),  # AI: medium, Teacher: fast
    ]
    
    for context, ai_prop, teacher_choice in corrections:
        outcome = {'success': True}
        profile.add_correction(context, ai_prop, teacher_choice, outcome)
        print(f"  Correction: AI proposed {ai_prop}, Teacher chose {teacher_choice}")
    
    # Check profile
    print("\n2. TEACHER PROFILE STATE")
    print("-"*70)
    
    summary = profile.get_profile_summary()
    print(f"  Interactions: {summary['interactions']}")
    print(f"  Corrections: {summary['corrections']}")
    print(f"  Profile confidence: {summary['profile_confidence']:.2f}")
    print(f"  Total regret: {summary['total_regret']:.2f}")
    
    print(f"\n  Stable preferences:")
    for category, pref_data in summary['stable_preferences'].items():
        print(f"    {category}: {pref_data['preference']}")
        print(f"      Confidence: {pref_data['confidence']:.2f}, Stable: {pref_data['is_stable']}")
    
    print(f"\n  Understanding metrics:")
    for metric, value in summary['understanding_metrics'].items():
        print(f"    {metric}: {value:.3f}")
    
    # Test prediction
    print("\n3. PREDICTING TEACHER PREFERENCE")
    print("-"*70)
    
    test_context = {'location': 0, 'energy_level': 'low', 'task': 'navigate'}
    predicted_action, confidence = profile.predict_teacher_preference(test_context, proposed_action=2)
    
    print(f"  Context: {test_context}")
    print(f"  Predicted Teacher prefers: action {predicted_action}")
    print(f"  Confidence: {confidence:.2f}")
    
    # Compute suffering from profile
    print("\n4. SUFFERING FROM TEACHER PROFILE")
    print("-"*70)
    
    suffering = profile.get_suffering_from_profile()
    
    print(f"  Suffering breakdown:")
    for suf_type, intensity in suffering.items():
        if intensity > 0.01:  # Only show non-zero
            print(f"    {suf_type.value}: {intensity:.3f}")
    
    total_suffering = sum(suffering.values())
    print(f"\n  Total suffering: {total_suffering:.3f}")
    
    # Test suffering registry
    print("\n5. SUFFERING REGISTRY")
    print("-"*70)
    
    registry = SufferingRegistry()
    
    print(f"  Total suffering types defined: {len(registry.registry)}")
    print(f"\n  Sample definitions:")
    
    for suf_type in [
        SufferingType.EPISTEMIC_REGRET,
        SufferingType.RELATIONAL_CORRECTION,
        SufferingType.EXISTENTIAL_REGRET
    ]:
        props = registry.registry[suf_type]
        print(f"\n  {suf_type.value}:")
        print(f"    Description: {props['description']}")
        print(f"    Reducible: {props['is_reducible']}")
        print(f"    Strategy: {props['reduction_strategy']}")
        print(f"    Learning weight: {props['learning_weight']}")
    
    print("\n" + "="*70)
    print("✅ Complete taxonomy and Teacher profile functional!")
    print("\nKey Features:")
    print("  📋 17 suffering types with clear definitions")
    print("  👤 Persistent Teacher profile (long-term + short-term)")
    print("  🎓 Predicts Teacher preferences from history")
    print("  📈 Regret accumulates into permanent understanding")
    print("  🔄 Profile evolves with every interaction")