"""
Mercy Communion System - Complete Implementation

Wraps existing FullEnhancedMercySystem with communion semantics:
- ISRO1: Shared "What" (declarative knowledge)
- ISRO2: Shared "How" (reasoning process)
- ISRO3: Human consciousness (referenced, not merged)
- Proto-language development
- Autonomy boundary learning

Usage:
    from mercy_v1_01.patch.patch import FullEnhancedMercySystem
    from mercy_v1_01.robot.experiments.communion import MercyCommunion
    
    mercy_core = FullEnhancedMercySystem(all_contexts, tasks)
    communion = MercyCommunion(mercy_core, human_id="user_001")
    
    # Explore together
    result = communion.explore_together(environment)
"""

import numpy as np
import time
from typing import Dict, List, Optional, Tuple, Any
from collections import defaultdict
from dataclasses import dataclass, field


# ============================================================================
# PROTO-LANGUAGE TRACKER
# ============================================================================

@dataclass
class VocabularyEntry:
    """Entry in shared vocabulary"""
    shorthand: str
    full_pattern: Dict
    usage_count: int
    created_at: float
    last_used: float
    contexts: List[Dict] = field(default_factory=list)


class ProtoLanguageTracker:
    """
    Track development of shared proto-language
    
    Over time, human and AI develop compressed references
    to frequently-occurring patterns
    """
    
    def __init__(self, compression_threshold: int = 5):
        self.vocabulary: Dict[str, VocabularyEntry] = {}
        self.pattern_counts: Dict[str, int] = defaultdict(int)
        self.compression_threshold = compression_threshold
        self.next_id = 0
        
        # Communication history
        self.exchanges: List[Dict] = []
    
    def observe_pattern(self, pattern: Dict) -> Optional[str]:
        """
        Observe a pattern - maybe compress it
        
        Returns: shorthand if pattern is frequent, else None
        """
        
        pattern_hash = self._hash_pattern(pattern)
        self.pattern_counts[pattern_hash] += 1
        
        # Check if this pattern already has shorthand
        for entry in self.vocabulary.values():
            if self._hash_pattern(entry.full_pattern) == pattern_hash:
                entry.usage_count += 1
                entry.last_used = time.time()
                return entry.shorthand
        
        # Check if pattern is frequent enough to compress
        if self.pattern_counts[pattern_hash] >= self.compression_threshold:
            shorthand = self._create_shorthand(pattern)
            
            self.vocabulary[shorthand] = VocabularyEntry(
                shorthand=shorthand,
                full_pattern=pattern,
                usage_count=self.pattern_counts[pattern_hash],
                created_at=time.time(),
                last_used=time.time()
            )
            
            return shorthand
        
        return None
    
    def expand_shorthand(self, shorthand: str) -> Optional[Dict]:
        """Expand shorthand to full pattern"""
        if shorthand in self.vocabulary:
            return self.vocabulary[shorthand].full_pattern
        return None
    
    def record_exchange(self, human_utterance: str, ai_response: Any, 
                       success: bool):
        """Record communication exchange"""
        self.exchanges.append({
            'human': human_utterance,
            'ai': ai_response,
            'success': success,
            'timestamp': time.time(),
            'exchange_length': len(human_utterance.split())
        })
    
    def get_efficiency(self) -> float:
        """
        Measure communication efficiency (FIXED)
        
        Returns: 0-1, higher = more compressed communication
        """
        # Filter exchanges that have explicit length (not defaults)
        valid_exchanges = [e for e in self.exchanges if 'exchange_length' in e and e['exchange_length'] > 0]
        
        if len(valid_exchanges) < 20:
            # Partial estimate for < 20 exchanges
            if len(valid_exchanges) < 5:
                return 0.0
            
            # Use available data for partial estimate
            n_early = max(1, len(valid_exchanges) // 3)
            n_recent = max(1, len(valid_exchanges) // 3)
            
            early = valid_exchanges[:n_early]
            recent = valid_exchanges[-n_recent:]
        else:
            # Full estimate with 20+ exchanges
            early = valid_exchanges[:10]
            recent = valid_exchanges[-10:]
        
        # Compute average lengths
        early_avg = np.mean([e['exchange_length'] for e in early])
        recent_avg = np.mean([e['exchange_length'] for e in recent])
        
        if early_avg == 0:
            return 0.0
        
        # Compression ratio
        compression = (early_avg - recent_avg) / early_avg
        return float(np.clip(compression, 0.0, 1.0))
    
    def get_statistics(self) -> Dict:
        """Get vocabulary statistics"""
        return {
            'vocabulary_size': len(self.vocabulary),
            'total_exchanges': len(self.exchanges),
            'compression_efficiency': self.get_efficiency(),
            'most_used': self._get_most_used(3)
        }
    
    def _hash_pattern(self, pattern: Dict) -> str:
        """Hash pattern for comparison"""
        keys = ['context', 'action', 'outcome_type']
        values = []
        for k in keys:
            if k in pattern:
                if isinstance(pattern[k], dict):
                    values.append(str(sorted(pattern[k].items())))
                else:
                    values.append(str(pattern[k]))
        return '|'.join(values)
    
    def _create_shorthand(self, pattern: Dict) -> str:
        """Create shorthand name for pattern"""
        context = pattern.get('context', {})
        action = pattern.get('action', 'unk')
        
        loc = context.get('location', 'L?')
        energy = context.get('energy_level', 'E?')
        task = context.get('task', 'T?')
        
        # Create compressed name
        energy_short = {'low': 'L', 'medium': 'M', 'high': 'H'}.get(energy, 'U')
        action_short = {0: 'S', 1: 'M', 2: 'F'}.get(action, 'U')  # Slow/Med/Fast
        
        shorthand = f"{task[:3].upper()}-L{loc}{energy_short}{action_short}"
        
        # Ensure uniqueness
        if shorthand in self.vocabulary:
            shorthand = f"{shorthand}_{self.next_id}"
            self.next_id += 1
        
        return shorthand
    
    def _get_most_used(self, n: int) -> List[Tuple[str, int]]:
        """Get n most used vocabulary entries"""
        entries = [(e.shorthand, e.usage_count) 
                  for e in self.vocabulary.values()]
        entries.sort(key=lambda x: x[1], reverse=True)
        return entries[:n]


# ============================================================================
# AUTONOMY BOUNDARY LEARNING
# ============================================================================

class AutonomyBoundary:
    """
    Learn when AI can decide alone vs must ask human
    
    Boundaries learned from interaction:
    - can_decide_alone: Low-risk, proven safe
    - should_consult: Medium-risk, check first
    - must_ask: High-risk, always ask
    - never_do: Forbidden actions
    """
    
    def __init__(self):
        self.boundaries = {
            'can_decide_alone': [],
            'should_consult': [],
            'must_ask': [],
            'never_do': []
        }
        
        # Track history for learning
        self.action_history: List[Dict] = []
        
        # Risk assessment
        self.risk_scores: Dict[str, float] = defaultdict(lambda: 0.5)
    
    def check_autonomy(self, action: Dict, context: Dict) -> str:
        """
        Check if action requires permission (FIXED)
        
        Returns: 'can_decide', 'should_consult', 'must_ask', 'never_do'
        """
        
        action_key = self._hash_action(action, context)
        
        # Check explicit boundaries (higher priority than risk scores)
        if action_key in self.boundaries['can_decide_alone']:
            return 'can_decide'
        elif action_key in self.boundaries['should_consult']:
            return 'should_consult'
        elif action_key in self.boundaries['must_ask']:
            return 'must_ask'
        elif action_key in self.boundaries['never_do']:
            return 'never_do'
        
        # Use risk score if not explicitly categorized
        risk = self.risk_scores[action_key]
        
        if risk < 0.3:
            return 'can_decide'
        elif risk < 0.6:
            return 'should_consult'
        elif risk < 0.9:
            return 'must_ask'
        else:
            return 'never_do'
    
    def update_from_feedback(self, action: Dict, context: Dict, 
                            feedback: str, outcome: Dict):
        """
        Learn boundary from human feedback (FIXED - explicit initialization)
        
        Args:
            feedback: 'approval', 'correction', 'stop', 'never_again'
        """
        
        action_key = self._hash_action(action, context)
        
        # Explicitly initialize risk score if not present (FIXED)
        if action_key not in self.risk_scores:
            self.risk_scores[action_key] = 0.5
        
        # Record history
        self.action_history.append({
            'action': action,
            'context': context,
            'feedback': feedback,
            'outcome': outcome,
            'timestamp': time.time()
        })
        
        # Update based on feedback
        if feedback == 'approval':
            self._move_to_category(action_key, 'can_decide_alone')
            self.risk_scores[action_key] *= 0.8  # Reduce risk
            
        elif feedback == 'correction':
            self._move_to_category(action_key, 'should_consult')
            self.risk_scores[action_key] = min(1.0, self.risk_scores[action_key] * 1.2)
            
        elif feedback == 'stop':
            self._move_to_category(action_key, 'must_ask')
            self.risk_scores[action_key] = 0.8
            
        elif feedback == 'never_again':
            self._move_to_category(action_key, 'never_do')
            self.risk_scores[action_key] = 1.0
    
    def can_act_autonomously(self, action: Dict, context: Dict) -> bool:
        """Check if can act without asking"""
        level = self.check_autonomy(action, context)
        return level == 'can_decide'
    
    def _hash_action(self, action: Dict, context: Dict) -> str:
        """Create key for action in context"""
        act = action.get('action', action) if isinstance(action, dict) else action
        return f"{context.get('task')}_{context.get('energy_level')}_{act}"
    
    def _move_to_category(self, action_key: str, new_category: str):
        """Move action to new autonomy category"""
        # Remove from all categories
        for category in self.boundaries.keys():
            if action_key in self.boundaries[category]:
                self.boundaries[category].remove(action_key)
        
        # Add to new category
        if action_key not in self.boundaries[new_category]:
            self.boundaries[new_category].append(action_key)
    
    def get_statistics(self) -> Dict:
        """Get boundary statistics"""
        return {
            'can_decide': len(self.boundaries['can_decide_alone']),
            'should_consult': len(self.boundaries['should_consult']),
            'must_ask': len(self.boundaries['must_ask']),
            'forbidden': len(self.boundaries['never_do']),
            'total_feedback': len(self.action_history)
        }


# ============================================================================
# ISRO ADAPTER LAYERS
# ============================================================================

class ISRO1_Adapter:
    """
    ISRO1: Shared "What" (Declarative Knowledge)
    
    Adapts existing Mercy components:
    - EnhancedSelfModel -> capability tracking
    - PowerLawMemory -> shared experiences
    - LearnedTransferMetrics -> similarity understanding
    """
    
    def __init__(self, mercy_core):
        self.self_model = mercy_core.self_model
        self.memory = mercy_core.memory
        self.transfer = mercy_core.transfer_metrics
        
        # Track human capabilities (learned)
        self.human_capabilities: Dict[str, float] = {}
        
        # Joint capabilities (emergent)
        self.joint_capabilities: Dict[str, Dict] = {}
    
    def query_capability(self, capability: str) -> Dict:
        """
        Query what AI, human, or both can do
        
        Returns: {ai_can, human_can, together_can, confidence}
        """
        
        # Query AI capability (existing system)
        ai_can, ai_conf, epi, ale = self.self_model.query_capability(capability)
        
        # Query human capability (learned)
        human_can = self.human_capabilities.get(capability, 0.5) > 0.7
        human_conf = self.human_capabilities.get(capability, 0.5)
        
        # Together capability (can delegate or collaborate)
        together_can = ai_can or human_can
        together_conf = max(ai_conf, human_conf)
        
        return {
            'ai_can': ai_can,
            'ai_confidence': ai_conf,
            'human_can': human_can,
            'human_confidence': human_conf,
            'together_can': together_can,
            'together_confidence': together_conf,
            'epistemic_uncertainty': epi,
            'aleatoric_uncertainty': ale
        }
    
    def update_shared_state(self, observation: Dict, source: str):
        """
        Update shared knowledge with provenance
        
        Args:
            observation: What was observed
            source: 'human' or 'ai'
        """
        
        # Add provenance
        observation['observed_by'] = source
        observation['timestamp'] = time.time()
        
        # Store in memory
        if 'context' in observation and 'action' in observation:
            self.memory.store(observation)
    
    def learn_human_capability(self, capability: str, demonstrated: bool):
        """Learn what human can do from demonstrations"""
        
        current = self.human_capabilities.get(capability, 0.5)
        
        # Update with exponential moving average
        alpha = 0.3
        new_value = 1.0 if demonstrated else 0.0
        self.human_capabilities[capability] = (1 - alpha) * current + alpha * new_value
    
    def get_shared_beliefs(self) -> Dict:
        """Get current shared understanding of world"""
        
        return {
            'ai_capabilities': {k: v.success_rate 
                               for k, v in self.self_model.capabilities.items()},
            'human_capabilities': self.human_capabilities,
            'shared_experiences': len(self.memory.episodes),
            'memory_retention': np.mean([ep.get('retention', 1.0) 
                                        for ep in self.memory.episodes]) if self.memory.episodes else 0.0
        }


class ISRO2_Adapter:
    """
    ISRO2: Shared "How" (Reasoning Process)
    
    Adapts existing Mercy components:
    - CounterfactualReasoner -> alternative generation
    - NarrativeIdentity -> explanation
    - MultiTaskLearner -> generalization
    """
    
    def __init__(self, mercy_core):
        self.counterfactual = mercy_core.counterfactual
        self.identity = mercy_core.identity
        self.multi_task = mercy_core.multi_task
        
        # Active reasoning session
        self.active_session: Optional[Dict] = None
        
        # Session history
        self.reasoning_sessions: List[Dict] = []
    
    def begin_joint_reasoning(self, problem: Dict) -> List[Dict]:
        """
        Start reasoning about problem together
        
        Args:
            problem: {context, proposed_action, expected_outcome}
            
        Returns: List of alternatives for human consideration
        """
        
        self.active_session = {
            'problem': problem,
            'trace': [],
            'turn': 'ai',
            'started_at': time.time()
        }
        
        # AI generates alternatives using counterfactual reasoning
        if 'proposed_action' in problem:
            alternatives = self.counterfactual.generate_counterfactuals(
                problem['context'],
                problem['proposed_action'],
                problem.get('expected_outcome', {}),
                [0, 1, 2]  # All actions
            )
        else:
            # If no proposed action, generate from scratch
            alternatives = self._generate_alternatives(problem['context'])
        
        # Record AI contribution
        self.active_session['trace'].append({
            'source': 'ai',
            'type': 'alternatives',
            'content': alternatives,
            'timestamp': time.time()
        })
        
        self.active_session['turn'] = 'human'
        
        return alternatives
    
    def human_contribution(self, contribution: Dict):
        """
        Record human's reasoning contribution
        
        Args:
            contribution: {type, content} where type is:
                - 'choice': selected alternative
                - 'constraint': added constraint
                - 'idea': new approach
                - 'question': clarification needed
        """
        
        if not self.active_session:
            raise ValueError("No active reasoning session")
        
        self.active_session['trace'].append({
            'source': 'human',
            'type': contribution.get('type', 'input'),
            'content': contribution.get('content'),
            'timestamp': time.time()
        })
        
        self.active_session['turn'] = 'ai'
    
    def synthesize_solution(self) -> Dict:
        """
        Synthesize solution from joint reasoning
        
        Returns: {solution, rationale, trace}
        """
        
        if not self.active_session:
            raise ValueError("No active reasoning session")
        
        trace = self.active_session['trace']
        
        # Extract solution (last human choice or AI proposal)
        solution = None
        for step in reversed(trace):
            if step['type'] in ['choice', 'alternatives']:
                solution = step['content']
                break
        
        # Generate narrative explanation
        narrative = self._generate_narrative(trace)
        
        # Package solution
        result = {
            'solution': solution,
            'rationale': narrative,
            'trace': trace,
            'human_contributions': len([s for s in trace if s['source'] == 'human']),
            'ai_contributions': len([s for s in trace if s['source'] == 'ai']),
            'duration': time.time() - self.active_session['started_at']
        }
        
        # Archive session
        self.reasoning_sessions.append(self.active_session)
        self.active_session = None
        
        return result
    
    def _generate_alternatives(self, context: Dict) -> List[Dict]:
        """Generate alternatives when no proposed action"""
        alternatives = []
        for action in [0, 1, 2]:
            alternatives.append({
                'action': action,
                'predicted_success_prob': 0.5,  # Unknown
                'contrast': 0.0,
                'interpretation': 'unexplored'
            })
        return alternatives
    
    def _generate_narrative(self, trace: List[Dict]) -> str:
        """Generate explanation from reasoning trace"""
        
        if not trace:
            return "No reasoning recorded."
        
        narrative_parts = []
        
        # Summarize AI contributions
        ai_steps = [s for s in trace if s['source'] == 'ai']
        if ai_steps:
            narrative_parts.append(f"AI considered {len(ai_steps)} alternatives")
        
        # Summarize human contributions
        human_steps = [s for s in trace if s['source'] == 'human']
        if human_steps:
            narrative_parts.append(f"Human provided {len(human_steps)} inputs")
        
        # Final decision
        narrative_parts.append("Reached joint decision")
        
        return ". ".join(narrative_parts) + "."
    
    def get_reasoning_balance(self) -> float:
        """
        Measure balance of contributions
        
        Returns: 0-1, where 0.5 is perfect balance
        """
        
        if not self.reasoning_sessions:
            return 0.5
        
        recent = self.reasoning_sessions[-10:]
        
        human_total = sum(s.get('human_contributions', 0) for s in recent)
        ai_total = sum(s.get('ai_contributions', 0) for s in recent)
        total = human_total + ai_total
        
        if total == 0:
            return 0.5
        
        # Balance metric: 1 - |difference from 50/50|
        human_ratio = human_total / total
        balance = 1.0 - abs(human_ratio - 0.5) * 2
        
        return balance


class ISRO3_Adapter:
    """
    ISRO3: Human Consciousness (Referenced, Not Merged)
    
    Adapts existing Mercy components:
    - EnhancedEmotionalEncoder -> emotional state
    - EnhancedIntentionInferencer -> goals/values
    - HierarchicalSilenceModel -> pedagogical understanding
    """
    
    def __init__(self, mercy_core):
        self.emotional = mercy_core.emotional_encoder
        self.intention = mercy_core.intention_inferencer
        self.silence = getattr(mercy_core, 'silence_model', None)
        
        # Extracted understanding
        self.human_goals: List[str] = []
        self.human_values: Dict[str, float] = {}
    
    def get_human_state(self) -> Dict:
        """
        Get current understanding of human's consciousness
        
        Returns: {emotional, cognitive, goals, values}
        """
        
        emotional_stats = self.emotional.get_statistics()
        intention_stats = self.intention.get_statistics()
        
        return {
            'emotional': {
                'valence': emotional_stats['current_state']['valence'],
                'arousal': emotional_stats['current_state']['arousal'],
                'dominance': emotional_stats['current_state']['dominance'],
                'frustration': emotional_stats['derived_metrics']['frustration'],
                'satisfaction': emotional_stats['derived_metrics']['satisfaction'],
                'stable': emotional_stats['dynamics']['is_stable']
            },
            'cognitive': {
                'volatility': emotional_stats['dynamics']['volatility'],
                'regulation_detected': emotional_stats['regulation']['detected'],
                'regulation_type': emotional_stats['regulation']['type']
            },
            'goals': self.human_goals,
            'values': self.human_values,
            'beliefs': len(self.intention.beliefs),
            'prediction_accuracy': intention_stats['prediction_accuracy']
        }
    
    def check_alignment(self, proposed_action: Dict, context: Dict) -> Tuple[bool, str]:
        """
        Check if action aligns with human consciousness
        
        Returns: (is_aligned, reason)
        """
        
        # Check emotional state
        if self.emotional.should_be_extra_cautious():
            if self._is_risky_action(proposed_action, context):
                return False, "Human is frustrated, action too risky"
        
        # Check predicted reaction
        action_val = proposed_action if isinstance(proposed_action, int) else proposed_action.get('action', 0)
        predicted_word, conf = self.intention.predict_reaction(context, action_val)
        
        if predicted_word and conf > 0.7:
            if predicted_word in ['aggressive', 'dangerous']:
                return False, f"Predicted negative reaction: {predicted_word}"
        
        return True, "Action appears aligned"
    
    def update_from_interaction(self, feedback: Dict, outcome: Dict):
        """Update understanding from interaction"""
        
        # Update emotional model
        if 'words' in feedback or 'emotional_intensity' in feedback:
            self.emotional.update(feedback, outcome)
        
        # Extract goals from intention inference
        if self.intention.intention_history:
            recent_intentions = self.intention.intention_history[-5:]
            goals = [i.goal for i in recent_intentions if hasattr(i, 'goal') and i.goal]
            self.human_goals = list(set(goals))  # Unique recent goals
        
        # Extract values from belief patterns
        self._update_values_from_beliefs()
    
    def _is_risky_action(self, action: Dict, context: Dict) -> bool:
        """Determine if action is risky given context"""
        
        act = action if isinstance(action, int) else action.get('action', 1)
        energy = context.get('energy_level', 'medium')
        
        # Fast action in low energy is risky
        if act == 2 and energy == 'low':
            return True
        
        return False
    
    def _update_values_from_beliefs(self):
        """Infer values from causal beliefs"""
        
        value_signals = defaultdict(float)
        
        for belief_key, belief in self.intention.beliefs.items():
            # Safety value
            if 'collision' in belief.effect or 'safe' in belief.effect:
                value_signals['safety'] += belief.confidence
            
            # Efficiency value
            if 'waste' in belief.effect or 'efficiency' in belief.effect:
                value_signals['efficiency'] += belief.confidence
            
            # Task completion value
            if 'success' in belief.effect or 'completion' in belief.effect:
                value_signals['task_completion'] += belief.confidence
        
        # Normalize to 0-1
        if value_signals:
            max_signal = max(value_signals.values())
            if max_signal > 0:
                self.human_values = {k: v / max_signal 
                                    for k, v in value_signals.items()}


# ============================================================================
# MAIN COMMUNION SYSTEM
# ============================================================================

class MercyCommunion:
    """
    Complete Communion System
    
    Wraps FullEnhancedMercySystem with communion semantics:
    - Three levels of Internal State Referencing (ISRO1/2/3)
    - Proto-language development
    - Autonomy boundary learning
    - Joint exploration
    
    Usage:
        communion = MercyCommunion(mercy_core, human_id="alice")
        result = communion.explore_together(environment)
    """
    
    def __init__(self, mercy_core, human_id: str):
        """
        Initialize communion with existing Mercy system
        
        Args:
            mercy_core: FullEnhancedMercySystem instance
            human_id: Unique identifier for human partner
        """
        
        # Core system
        self.mercy_core = mercy_core
        
        # Identity
        self.human_id = human_id
        self.communion_started = time.time()
        
        # ISRO adapters
        self.isro1 = ISRO1_Adapter(mercy_core)
        self.isro2 = ISRO2_Adapter(mercy_core)
        self.isro3 = ISRO3_Adapter(mercy_core)
        
        # Additional communion components
        self.proto_language = ProtoLanguageTracker()
        self.autonomy = AutonomyBoundary()
        
        # Communion metrics
        self.communion_quality = 0.5
        self.interaction_count = 0
        
        print(f"✅ Mercy Communion initialized with {human_id}")
        print(f"   Tethered partnership started at {time.ctime()}")
    
    # ================================================================
    # MAIN COMMUNION LOOP
    # ================================================================
    
    def explore_together(self, environment: Dict, 
                        human_input: Optional[str] = None) -> Dict:
        """
        Joint exploration of environment
        
        Args:
            environment: Current environment state
            human_input: Optional human guidance
            
        Returns: {action, rationale, communion_metrics}
        """
        
        self.interaction_count += 1
        
        print(f"\n{'='*60}")
        print(f"COMMUNION EXPLORATION #{self.interaction_count}")
        print(f"{'='*60}")
        
        # ISRO1: Update shared state
        self.isro1.update_shared_state(
            {'environment': environment, 'context': environment},
            source='ai'
        )
        
        print(f"\n📍 Environment: {environment}")
        
        # Check if we've seen this pattern before (proto-language)
        pattern = {
            'context': environment,
            'action': None  # Will be filled
        }
        
        shorthand = self.proto_language.observe_pattern(pattern)
        if shorthand:
            print(f"💬 Proto-language: This is '{shorthand}'")
        
        # Decide on action (may be autonomous or require consultation)
        proposed_action = self.mercy_core.decide(environment)[0]
        
        # Check autonomy boundary
        autonomy_level = self.autonomy.check_autonomy(
            {'action': proposed_action}, 
            environment
        )
        
        print(f"\n🤖 AI proposes: Action {proposed_action}")
        print(f"🔒 Autonomy level: {autonomy_level}")
        
        # If can decide autonomously and aligned, do it
        if autonomy_level == 'can_decide':
            is_aligned, reason = self.isro3.check_alignment(proposed_action, environment)
            
            if is_aligned:
                print(f"✓ Aligned with human state: {reason}")
                print(f"→ Acting autonomously")
                
                return {
                    'action': proposed_action,
                    'rationale': f"Autonomous decision (learned safe): {reason}",
                    'required_consultation': False,
                    'communion_quality': self.communion_quality
                }
        
        # Otherwise, engage in joint reasoning
        print(f"\n🤝 Beginning joint reasoning...")
        
        # ISRO2: Joint reasoning
        problem = {
            'context': environment,
            'proposed_action': proposed_action,
            'expected_outcome': {}
        }
        
        alternatives = self.isro2.begin_joint_reasoning(problem)
        
        print(f"\n💭 AI generated {len(alternatives)} alternatives:")
        for i, alt in enumerate(alternatives):
            print(f"   {i+1}. Action {alt['action']}: "
                  f"P(success)={alt['predicted_success_prob']:.2f} "
                  f"({alt['interpretation']})")
        
        # ISRO3: Consider human state
        human_state = self.isro3.get_human_state()
        print(f"\n😊 Human state:")
        print(f"   Frustration: {human_state['emotional']['frustration']:.2f}")
        print(f"   Satisfaction: {human_state['emotional']['satisfaction']:.2f}")
        print(f"   Stable: {human_state['emotional']['stable']}")
        
        # If human provided input, use it
        if human_input:
            print(f"\n👤 Human input: {human_input}")
            
            # Parse input
            contribution = self._parse_human_input(human_input, alternatives)
            self.isro2.human_contribution(contribution)
            
            # Synthesize solution
            solution = self.isro2.synthesize_solution()
            
            final_action = solution['solution']
            if isinstance(final_action, dict) and 'action' in final_action:
                final_action = final_action['action']
            elif isinstance(final_action, list) and len(final_action) > 0:
                # User chose an alternative
                final_action = final_action[0]['action'] if isinstance(final_action[0], dict) else final_action[0]
            
            print(f"\n✅ Joint decision: Action {final_action}")
            print(f"   Rationale: {solution['rationale']}")
            
            return {
                'action': final_action,
                'rationale': solution['rationale'],
                'required_consultation': True,
                'reasoning_trace': solution['trace'],
                'communion_quality': self.communion_quality
            }
        
        else:
            # No human input - present and wait (simulation mode)
            print(f"\n⏸️  Awaiting human input...")
            print(f"   (In interactive mode, human would respond here)")
            
            # Default to proposed action with consultation flag
            return {
                'action': proposed_action,
                'rationale': 'Awaiting human consultation',
                'required_consultation': True,
                'alternatives': alternatives,
                'communion_quality': self.communion_quality
            }
    
    def learn_from_interaction(self, context: Dict, action: int, 
                              outcome: Dict, human_feedback: Optional[Dict] = None):
        """
        Learn from interaction with communion semantics (FIXED - implicit autonomy)
        
        Args:
            context: Environment context
            action: Action taken
            outcome: What happened
            human_feedback: Optional feedback from human
        """
        
        print(f"\n📚 Learning from interaction...")
        
        # Core learning (existing Mercy system)
        self.mercy_core.learn(context, action, outcome)
        
        # Update proto-language
        pattern = {'context': context, 'action': action, 'outcome_type': 'success' if outcome.get('success') else 'failure'}
        shorthand = self.proto_language.observe_pattern(pattern)
        
        if shorthand:
            print(f"   💬 Pattern compressed to: {shorthand}")
        
        # Update autonomy boundary if feedback provided
        if human_feedback:
            feedback_type = human_feedback.get('type', 'approval' if outcome.get('success') else 'correction')
            
            self.autonomy.update_from_feedback(
                {'action': action}, 
                context, 
                feedback_type,
                outcome
            )
            
            print(f"   🔒 Autonomy boundary updated: {feedback_type}")
            
            # Update ISRO3 understanding
            self.isro3.update_from_interaction(human_feedback, outcome)
            
            # Record exchange for proto-language
            self.proto_language.record_exchange(
                str(human_feedback.get('words', [])),
                action,
                outcome.get('success', False)
            )
        else:
            # IMPLICIT AUTONOMY LEARNING (FIXED)
            # After repeated success without negative feedback, promote autonomy
            if outcome.get('success', False):
                action_key = self.autonomy._hash_action({'action': action}, context)
                
                # Track success count
                if not hasattr(self, '_success_counts'):
                    self._success_counts = {}
                
                self._success_counts[action_key] = self._success_counts.get(action_key, 0) + 1
                
                # After 5 successes without negative feedback, promote
                if self._success_counts[action_key] >= 5:
                    current_level = self.autonomy.check_autonomy({'action': action}, context)
                    
                    # Only promote if currently at should_consult
                    if current_level == 'should_consult':
                        # Implicitly promote to can_decide
                        self.autonomy.update_from_feedback(
                            {'action': action},
                            context,
                            'approval',
                            outcome
                        )
                        print(f"   🔓 Implicit autonomy promotion: {action_key} → can_decide")
                        # Reset counter after promotion
                        self._success_counts[action_key] = 0
            else:
                # Failure resets success count
                action_key = self.autonomy._hash_action({'action': action}, context)
                if hasattr(self, '_success_counts') and action_key in self._success_counts:
                    self._success_counts[action_key] = 0
        
        # Update communion quality
        self._update_communion_quality()
        
        print(f"   ❤️  Communion quality: {self.communion_quality:.2f}")
    
    def _parse_human_input(self, human_input: str, alternatives: List[Dict]) -> Dict:
        """
        Parse human input into contribution
        
        Simple parsing for demo - could be much more sophisticated
        """
        
        input_lower = human_input.lower()
        
        # Check for choice (number)
        for i, alt in enumerate(alternatives):
            if str(i+1) in input_lower or str(alt['action']) in input_lower:
                return {
                    'type': 'choice',
                    'content': alt
                }
        
        # Check for keywords
        if 'slow' in input_lower or 'careful' in input_lower:
            return {
                'type': 'constraint',
                'content': {'preference': 'slow', 'action': 0}
            }
        elif 'fast' in input_lower:
            return {
                'type': 'constraint',
                'content': {'preference': 'fast', 'action': 2}
            }
        elif 'medium' in input_lower or 'normal' in input_lower:
            return {
                'type': 'constraint',
                'content': {'preference': 'medium', 'action': 1}
            }
        
        # Default: treat as general preference
        return {
            'type': 'input',
            'content': {'text': human_input}
        }
    
    def _update_communion_quality(self):
        """Update communion quality metric"""
        
        # Components of quality
        
        # 1. Communication efficiency (proto-language compression)
        comm_efficiency = self.proto_language.get_efficiency()
        
        # 2. Reasoning balance (both contributing)
        reasoning_balance = self.isro2.get_reasoning_balance()
        
        # 3. Emotional alignment (satisfaction, stability)
        human_state = self.isro3.get_human_state()
        emotional_quality = (
            human_state['emotional']['satisfaction'] * 0.6 +
            (1.0 if human_state['emotional']['stable'] else 0.0) * 0.4
        )
        
        # 4. Trust (learned autonomy)
        autonomy_stats = self.autonomy.get_statistics()
        trust = autonomy_stats['can_decide'] / max(1, sum(autonomy_stats.values()))
        
        # Weighted combination
        self.communion_quality = (
            0.20 * comm_efficiency +
            0.25 * reasoning_balance +
            0.30 * emotional_quality +
            0.25 * trust
        )
    
    # ================================================================
    # MONITORING AND INTROSPECTION
    # ================================================================
    
    def get_communion_status(self) -> Dict:
        """Get comprehensive communion status"""
        
        return {
            'identity': {
                'human_id': self.human_id,
                'duration_hours': (time.time() - self.communion_started) / 3600,
                'interactions': self.interaction_count
            },
            
            'isro1_shared_what': {
                'ai_capabilities': len(self.mercy_core.self_model.capabilities),
                'human_capabilities': len(self.isro1.human_capabilities),
                'shared_experiences': len(self.mercy_core.memory.episodes),
                'beliefs': self.isro1.get_shared_beliefs()
            },
            
            'isro2_shared_how': {
                'reasoning_sessions': len(self.isro2.reasoning_sessions),
                'reasoning_balance': self.isro2.get_reasoning_balance(),
                'avg_session_duration': self._avg_session_duration()
            },
            
            'isro3_human_consciousness': self.isro3.get_human_state(),
            
            'proto_language': self.proto_language.get_statistics(),
            
            'autonomy': self.autonomy.get_statistics(),
            
            'communion_quality': self.communion_quality
        }
    
    def print_communion_report(self):
        """Print human-readable communion report"""
        
        status = self.get_communion_status()
        
        print("\n" + "="*70)
        print("MERCY COMMUNION STATUS REPORT")
        print("="*70)
        
        # Identity
        print(f"\n👥 PARTNERSHIP")
        print(f"   Human: {status['identity']['human_id']}")
        print(f"   Duration: {status['identity']['duration_hours']:.1f} hours")
        print(f"   Interactions: {status['identity']['interactions']}")
        
        # ISRO1
        print(f"\n📚 ISRO1: SHARED KNOWLEDGE (What)")
        print(f"   AI capabilities tracked: {status['isro1_shared_what']['ai_capabilities']}")
        print(f"   Human capabilities learned: {status['isro1_shared_what']['human_capabilities']}")
        print(f"   Shared experiences: {status['isro1_shared_what']['shared_experiences']}")
        
        # ISRO2
        print(f"\n💭 ISRO2: SHARED REASONING (How)")
        print(f"   Joint reasoning sessions: {status['isro2_shared_how']['reasoning_sessions']}")
        print(f"   Contribution balance: {status['isro2_shared_how']['reasoning_balance']:.2f}")
        
        # ISRO3
        print(f"\n😊 ISRO3: HUMAN CONSCIOUSNESS (Referenced)")
        emo = status['isro3_human_consciousness']['emotional']
        print(f"   Frustration: {emo['frustration']:.2f}")
        print(f"   Satisfaction: {emo['satisfaction']:.2f}")
        print(f"   Emotionally stable: {emo['stable']}")
        print(f"   Goals tracked: {len(status['isro3_human_consciousness']['goals'])}")
        print(f"   Values understood: {len(status['isro3_human_consciousness']['values'])}")
        
        # Proto-language
        print(f"\n💬 PROTO-LANGUAGE")
        pl = status['proto_language']
        print(f"   Vocabulary size: {pl['vocabulary_size']}")
        print(f"   Total exchanges: {pl['total_exchanges']}")
        print(f"   Communication efficiency: {pl['compression_efficiency']:.2%}")
        if pl['most_used']:
            print(f"   Most used terms: {', '.join([f'{t}({c})' for t, c in pl['most_used']])}")
        
        # Autonomy
        print(f"\n🔒 AUTONOMY BOUNDARIES")
        auto = status['autonomy']
        print(f"   Can decide alone: {auto['can_decide']}")
        print(f"   Should consult: {auto['should_consult']}")
        print(f"   Must ask: {auto['must_ask']}")
        print(f"   Forbidden: {auto['forbidden']}")
        
        # Overall quality
        print(f"\n❤️  COMMUNION QUALITY: {status['communion_quality']:.2%}")
        
        print("\n" + "="*70 + "\n")
    
    def _avg_session_duration(self) -> float:
        """Calculate average reasoning session duration"""
        if not self.isro2.reasoning_sessions:
            return 0.0
        
        durations = [s.get('duration', 0) for s in self.isro2.reasoning_sessions]
        return np.mean(durations) if durations else 0.0
    
    # ================================================================
    # CONVENIENCE METHODS
    # ================================================================
    
    def quick_explore(self, environment: Dict, human_choice: Optional[int] = None) -> Dict:
        """
        Quick exploration with minimal interaction (FIXED - records exchanges)
        
        Args:
            environment: Current environment
            human_choice: Optional action override (0, 1, 2)
            
        Returns: Result dict
        """
        
        if human_choice is not None:
            human_input = f"Choose action {human_choice}"
        else:
            human_input = None
        
        result = self.explore_together(environment, human_input)
        
        # Simulate outcome
        action = result['action']
        success = self._simulate_outcome(environment, action)
        
        outcome = {'success': success}
        
        # Record exchange for proto-language tracking (FIXED)
        if human_input:
            self.proto_language.record_exchange(
                human_input,
                action,
                success
            )
        else:
            # Even without explicit human input, record autonomous decision
            # This helps track communication efficiency over time
            autonomous_utterance = f"autonomous_action_{action}"
            self.proto_language.record_exchange(
                autonomous_utterance,
                action,
                success
            )
        
        # Learn
        self.learn_from_interaction(environment, action, outcome)
        
        return {**result, 'outcome': outcome}
    
    def _simulate_outcome(self, context: Dict, action: int) -> bool:
        """Simple outcome simulation"""
        
        energy = context.get('energy_level', 'medium')
        
        # Simple heuristic: fast in low energy usually fails
        if energy == 'low' and action == 2:
            return np.random.random() < 0.3
        elif energy == 'high' and action == 0:
            return np.random.random() < 0.5  # Too slow
        else:
            return np.random.random() < 0.7  # Usually works


# Export the main class
__all__ = ['MercyCommunion', 'ProtoLanguageTracker', 'AutonomyBoundary', 
           'ISRO1_Adapter', 'ISRO2_Adapter', 'ISRO3_Adapter']
