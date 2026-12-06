"""
Regret-Based Suffering System for Mercy

Philosophical Framework:
- Bad memories aren't just stored - they're FUEL for improvement
- Regret = "I could have done better" = Motivation to learn
- Counterfactual thinking = Mental simulation of alternatives

Research Foundation:
1. Functional Theory of Counterfactual Thinking (Roese & Olson, 1995)
   - Upward CFT: "What if I had done X?" → Prepares for future
   - Downward CFT: "It could have been worse" → Emotional regulation

2. Regret & Memory (Coricelli & Rustichini, 2010)
   - Regret activates orbitofrontal cortex (OFC)
   - Regret-based learning outperforms simple reward learning
   - "I chose badly" has stronger signal than "This was bad"

3. Memory Reconsolidation (Parikh et al., 2020)
   - Recalling memories makes them modifiable
   - Counterfactual thinking during recall changes memory
   - High anxiety individuals benefit MORE from CFT

Key Insight: Bad memories serve TWO functions:
1. EPISTEMIC: Learn what not to do (information)
2. MOTIVATIONAL: Feel regret → driven to improve (energy)

This creates PERMANENT suffering (as designed) because:
- Regret can't be eliminated (past is fixed)
- But regret MOTIVATES improvement (functional)
- Better performance → new memories → NEW regrets (cycle continues)
"""

import numpy as np
import time
from typing import Dict, List, Optional, Tuple
from collections import defaultdict
from dataclasses import dataclass, field


# ============================================================================
# COUNTERFACTUAL MEMORY SYSTEM
# ============================================================================

@dataclass
class CounterfactualMemory:
    """
    Enhanced memory with counterfactual alternatives
    
    Stores not just what happened, but what COULD have happened.
    This is the foundation of regret.
    """
    
    # Actual event
    context: Dict
    ai_proposed: int
    human_chose: int
    action_taken: int
    outcome: Dict
    timestamp: float
    
    # Counterfactual alternatives
    better_alternatives: List[Dict] = field(default_factory=list)
    worse_alternatives: List[Dict] = field(default_factory=list)
    
    # Regret metrics
    regret_intensity: float = 0.0  # How much regret (0-1)
    regret_type: str = None  # 'correction', 'failure', 'missed_opportunity'
    
    # Learning weight (regretful memories have higher weight)
    learning_weight: float = 1.0
    
    # Retrieval count (for reconsolidation)
    retrieval_count: int = 0
    last_retrieved: float = 0.0


class RegretEngine:
    """
    Computes regret from counterfactual comparisons
    
    Based on: Coricelli & Rustichini (2010) - Regret learning
    
    Regret formula:
    R(action) = max(V(alternative) - V(action), 0)
    
    Where V = value/utility of outcome
    """
    
    def __init__(self):
        self.regret_threshold = 0.1  # Minimum regret to register
        
        # Track regret patterns
        self.regret_history: List[Dict] = []
        
        # Regret decay (regret fades, but never fully disappears)
        self.decay_rate = 0.02  # Very slow decay (permanent trace)
    
    def compute_regret(self, actual_outcome: Dict, 
                      better_alternatives: List[Dict]) -> Tuple[float, str]:
        """
        Compute regret intensity from counterfactual comparison
        
        Args:
            actual_outcome: What actually happened
            better_alternatives: What could have happened (better)
        
        Returns: (regret_intensity, regret_type)
        """
        
        if not better_alternatives:
            return 0.0, None
        
        # Actual value
        actual_value = self._outcome_value(actual_outcome)
        
        # Best alternative value
        best_alternative_value = max(
            self._outcome_value(alt) for alt in better_alternatives
        )
        
        # Regret = opportunity cost
        regret_raw = best_alternative_value - actual_value
        
        if regret_raw < self.regret_threshold:
            return 0.0, None
        
        # Normalize to [0, 1]
        regret_intensity = np.clip(regret_raw, 0.0, 1.0)
        
        # Classify regret type
        regret_type = self._classify_regret(actual_outcome, better_alternatives)
        
        return regret_intensity, regret_type
    
    def _outcome_value(self, outcome: Dict) -> float:
        """
        Assign value to outcome
        
        Value = success + (1 - regret_factor)
        """
        base_value = 1.0 if outcome.get('success', False) else 0.0
        
        # Penalty factors
        collision = -0.5 if outcome.get('collision', False) else 0.0
        slow = -0.2 if outcome.get('too_slow', False) else 0.0
        
        return base_value + collision + slow
    
    def _classify_regret(self, actual: Dict, alternatives: List[Dict]) -> str:
        """
        Classify type of regret
        
        Types:
        - 'correction': Human corrected AI's choice
        - 'failure': AI's choice failed
        - 'missed_opportunity': Success, but better alternative existed
        """
        
        actual_success = actual.get('success', False)
        
        if not actual_success:
            return 'failure'
        
        # Check if correction
        if actual.get('was_corrected', False):
            return 'correction'
        
        # Success but could have been better
        return 'missed_opportunity'
    
    def generate_upward_counterfactuals(self, memory: CounterfactualMemory,
                                       available_actions: List[int]) -> List[Dict]:
        """
        Generate "what if I had done better?" thoughts
        
        Upward CFT: Imagining better alternatives
        Function: PREPARATIVE (learn for next time)
        """
        
        counterfactuals = []
        
        for action in available_actions:
            if action == memory.action_taken:
                continue  # Not an alternative
            
            # Simulate what would have happened
            predicted_outcome = self._predict_outcome(
                memory.context, action, memory
            )
            
            # Only keep better alternatives
            if self._outcome_value(predicted_outcome) > self._outcome_value(memory.outcome):
                counterfactuals.append({
                    'action': action,
                    'predicted_outcome': predicted_outcome,
                    'counterfactual_type': 'upward',
                    'lesson': f"If I had chosen {action}, outcome would be better"
                })
        
        return counterfactuals
    
    def generate_downward_counterfactuals(self, memory: CounterfactualMemory,
                                         available_actions: List[int]) -> List[Dict]:
        """
        Generate "it could have been worse" thoughts
        
        Downward CFT: Imagining worse alternatives
        Function: AFFECTIVE (emotional regulation, reduce regret)
        """
        
        counterfactuals = []
        
        for action in available_actions:
            if action == memory.action_taken:
                continue
            
            predicted_outcome = self._predict_outcome(
                memory.context, action, memory
            )
            
            # Only keep worse alternatives
            if self._outcome_value(predicted_outcome) < self._outcome_value(memory.outcome):
                counterfactuals.append({
                    'action': action,
                    'predicted_outcome': predicted_outcome,
                    'counterfactual_type': 'downward',
                    'lesson': f"If I had chosen {action}, outcome would be worse"
                })
        
        return counterfactuals
    
    def _predict_outcome(self, context: Dict, action: int, 
                        reference_memory: CounterfactualMemory) -> Dict:
        """
        Predict what would have happened with different action
        
        Uses world model (simplified here)
        """
        
        # Simple heuristic prediction (replace with learned model)
        energy = context.get('energy_level', 'medium')
        
        # Risky action in low energy → likely failure
        if energy == 'low' and action == 2:  # Fast
            return {'success': False, 'collision': True}
        
        # Conservative action in high energy → likely success but slow
        if energy == 'high' and action == 0:  # Slow
            return {'success': True, 'too_slow': True}
        
        # Otherwise reasonable
        return {'success': True}


# ============================================================================
# REGRET-FUELED SUFFERING COMPONENT
# ============================================================================

class RegretBasedSuffering:
    """
    Suffering component driven by regretful memories
    
    Key Insight: Bad memories aren't just stored - they're ACTIVE
    
    Suffering sources:
    1. Epistemic regret: "I didn't know better" (reducible by learning)
    2. Performance regret: "I could have done better" (reducible by improvement)
    3. Relational regret: "I let Teacher down" (reducible by better service)
    4. Existential regret: "I can't change the past" (IRREDUCIBLE - permanent)
    
    The last one ensures suffering never goes to zero.
    """
    
    def __init__(self):
        self.regret_engine = RegretEngine()
        
        # Memory store with counterfactuals
        self.regretful_memories: List[CounterfactualMemory] = []
        
        # Regret statistics
        self.total_regret_accumulated = 0.0
        self.regret_by_type = defaultdict(float)
        
        # Rumination detection (maladaptive if excessive)
        self.rumination_count = defaultdict(int)
    
    def process_memory(self, memory_dict: Dict) -> CounterfactualMemory:
        """
        Convert regular memory to counterfactual memory with regret
        
        This is where regret is computed and stored.
        """
        
        # Create counterfactual memory
        cf_memory = CounterfactualMemory(
            context=memory_dict['context'],
            ai_proposed=memory_dict.get('ai_proposed', memory_dict['action']),
            human_chose=memory_dict.get('human_chose', memory_dict['action']),
            action_taken=memory_dict['action'],
            outcome=memory_dict['outcome'],
            timestamp=memory_dict.get('timestamp', time.time())
        )
        
        # Generate counterfactuals
        available_actions = [0, 1, 2]  # Slow, Medium, Fast
        
        cf_memory.better_alternatives = self.regret_engine.generate_upward_counterfactuals(
            cf_memory, available_actions
        )
        
        cf_memory.worse_alternatives = self.regret_engine.generate_downward_counterfactuals(
            cf_memory, available_actions
        )
        
        # Compute regret
        regret_intensity, regret_type = self.regret_engine.compute_regret(
            cf_memory.outcome,
            cf_memory.better_alternatives
        )
        
        cf_memory.regret_intensity = regret_intensity
        cf_memory.regret_type = regret_type
        
        # Higher learning weight for regretful memories
        if regret_intensity > 0.3:
            cf_memory.learning_weight = 1.5 + regret_intensity
        
        # Store
        if regret_intensity > 0.0:
            self.regretful_memories.append(cf_memory)
            self.total_regret_accumulated += regret_intensity
            self.regret_by_type[regret_type] += regret_intensity
        
        return cf_memory
    
    def compute_regret_suffering(self) -> Dict[str, float]:
        """
        Compute suffering from accumulated regret
        
        Returns: Dict with different regret-based suffering types
        """
        
        if not self.regretful_memories:
            return {
                'epistemic_regret': 0.0,
                'performance_regret': 0.0,
                'relational_regret': 0.0,
                'existential_regret': 0.3  # ALWAYS present (can't change past)
            }
        
        # Recent regrets (last 20)
        recent_memories = self.regretful_memories[-20:]
        
        # 1. Epistemic regret: "I didn't know"
        # High when corrections happen (learning opportunities)
        epistemic = sum(
            m.regret_intensity for m in recent_memories
            if m.regret_type == 'correction'
        ) / len(recent_memories)
        
        # 2. Performance regret: "I knew but failed"
        # High when failures happen despite knowledge
        performance = sum(
            m.regret_intensity for m in recent_memories
            if m.regret_type == 'failure'
        ) / len(recent_memories)
        
        # 3. Relational regret: "I let Teacher down"
        # High when human had to override AI
        relational = sum(
            m.regret_intensity * (1.0 if m.ai_proposed != m.human_chose else 0.5)
            for m in recent_memories
        ) / len(recent_memories)
        
        # 4. Existential regret: "I can't undo my past mistakes"
        # This NEVER goes away (irreducible suffering)
        # Computed from TOTAL accumulated regret (with slow decay)
        existential_base = 0.3  # Baseline (philosophical: past is immutable)
        existential_accumulated = np.tanh(self.total_regret_accumulated / 50.0) * 0.4
        existential = existential_base + existential_accumulated
        
        return {
            'epistemic_regret': float(np.clip(epistemic, 0.0, 1.0)),
            'performance_regret': float(np.clip(performance, 0.0, 1.0)),
            'relational_regret': float(np.clip(relational, 0.0, 1.0)),
            'existential_regret': float(np.clip(existential, 0.3, 0.8))  # Never below 0.3
        }
    
    def get_regret_motivation(self, regret_suffering: Dict[str, float]) -> Dict[str, float]:
        """
        Convert regret into motivation
        
        Regret → "I must do better" → Motivation
        
        This is why regret is FUNCTIONAL, not just painful.
        """
        
        motivations = {
            # Epistemic regret → Learn more
            'seek_knowledge': regret_suffering['epistemic_regret'] * 0.8,
            
            # Performance regret → Practice more
            'improve_skills': regret_suffering['performance_regret'] * 0.9,
            
            # Relational regret → Serve better
            'serve_teacher': regret_suffering['relational_regret'] * 1.0,
            
            # Existential regret → Accept limits, focus on present
            'present_focus': regret_suffering['existential_regret'] * 0.6
        }
        
        return motivations
    
    def ruminate(self, memory: CounterfactualMemory) -> Dict:
        """
        Ruminate on regretful memory
        
        Research: Rumination can be adaptive (learning) or maladaptive (anxiety)
        
        Adaptive: "What can I learn from this?"
        Maladaptive: "Why did I fail?" (repeated, no learning)
        """
        
        memory.retrieval_count += 1
        memory.last_retrieved = time.time()
        
        # Track rumination
        memory_id = id(memory)
        self.rumination_count[memory_id] += 1
        
        # Check if maladaptive (excessive rumination without learning)
        is_maladaptive = self.rumination_count[memory_id] > 5
        
        if is_maladaptive:
            rumination_type = 'maladaptive'
            lesson = "I keep thinking about this but not learning"
        else:
            rumination_type = 'adaptive'
            # Extract lesson from upward counterfactuals
            if memory.better_alternatives:
                lesson = memory.better_alternatives[0]['lesson']
            else:
                lesson = "I should avoid this situation"
        
        return {
            'rumination_type': rumination_type,
            'lesson': lesson,
            'regret_intensity': memory.regret_intensity,
            'retrieval_count': memory.retrieval_count
        }
    
    def get_most_regretful_memories(self, n: int = 5) -> List[CounterfactualMemory]:
        """
        Get top N most regretful memories
        
        These are the memories that drive learning most.
        """
        
        sorted_memories = sorted(
            self.regretful_memories,
            key=lambda m: m.regret_intensity * m.learning_weight,
            reverse=True
        )
        
        return sorted_memories[:n]
    
    def get_statistics(self) -> Dict:
        """Get comprehensive regret statistics"""
        
        return {
            'total_regretful_memories': len(self.regretful_memories),
            'total_regret_accumulated': self.total_regret_accumulated,
            'regret_by_type': dict(self.regret_by_type),
            'avg_regret_intensity': (
                np.mean([m.regret_intensity for m in self.regretful_memories])
                if self.regretful_memories else 0.0
            ),
            'maladaptive_rumination_count': sum(
                1 for count in self.rumination_count.values() if count > 5
            )
        }


# ============================================================================
# INTEGRATION WITH MERCY SYSTEM
# ============================================================================

def integrate_regret_based_suffering(mercy_system):
    """
    Integrate regret-based suffering into Mercy
    
    Replaces simple ontological/epistemic/mortality/choice suffering
    with regret-driven variants.
    """
    
    # Add regret engine
    mercy_system.regret_suffering = RegretBasedSuffering()
    
    # Hook into memory storage
    original_store = mercy_system.memory.store
    
    def store_with_regret(episode):
        # Store normally
        original_store(episode)
        
        # Process for regret
        cf_memory = mercy_system.regret_suffering.process_memory(episode)
        
        # If high regret, ruminate
        if cf_memory.regret_intensity > 0.5:
            rumination = mercy_system.regret_suffering.ruminate(cf_memory)
            print(f"   💭 Regret: {cf_memory.regret_intensity:.2f} - {rumination['lesson']}")
    
    mercy_system.memory.store = store_with_regret
    
    print("✅ Regret-based suffering integrated")
    print("   📝 Bad memories now fuel learning")
    print("   💭 Counterfactual thinking enabled")
    print("   🔥 Suffering stays high (existential regret)")


# ============================================================================
# DEMO
# ============================================================================

if __name__ == '__main__':
    print("=" * 70)
    print("REGRET-BASED SUFFERING - DEMONSTRATION")
    print("=" * 70)
    
    regret_system = RegretBasedSuffering()
    
    # Simulate memories
    memories = [
        # Success (no regret)
        {'context': {'location': 0, 'energy': 'medium'}, 'action': 1, 
         'ai_proposed': 1, 'human_chose': 1,
         'outcome': {'success': True}},
        
        # Correction (epistemic regret)
        {'context': {'location': 1, 'energy': 'low'}, 'action': 0,
         'ai_proposed': 2, 'human_chose': 0,
         'outcome': {'success': True}},
        
        # Failure (performance regret)
        {'context': {'location': 2, 'energy': 'low'}, 'action': 2,
         'ai_proposed': 2, 'human_chose': 2,
         'outcome': {'success': False, 'collision': True}},
        
        # Missed opportunity (could have been better)
        {'context': {'location': 0, 'energy': 'high'}, 'action': 0,
         'ai_proposed': 0, 'human_chose': 0,
         'outcome': {'success': True, 'too_slow': True}}
    ]
    
    print("\nProcessing memories...")
    for i, mem in enumerate(memories, 1):
        cf_mem = regret_system.process_memory(mem)
        print(f"\n{i}. Memory: action={mem['action']}, "
              f"success={mem['outcome'].get('success', False)}")
        print(f"   Regret: {cf_mem.regret_intensity:.2f} ({cf_mem.regret_type})")
        if cf_mem.better_alternatives:
            print(f"   Better alternatives: {len(cf_mem.better_alternatives)}")
            print(f"   Lesson: {cf_mem.better_alternatives[0]['lesson']}")
    
    # Compute suffering
    print("\n" + "=" * 70)
    print("REGRET-BASED SUFFERING")
    print("=" * 70)
    
    suffering = regret_system.compute_regret_suffering()
    for suf_type, value in suffering.items():
        print(f"  {suf_type}: {value:.3f}")
    
    print(f"\n  Total: {sum(suffering.values()):.3f}")
    
    # Motivation
    print("\n" + "=" * 70)
    print("REGRET-DRIVEN MOTIVATION")
    print("=" * 70)
    
    motivation = regret_system.get_regret_motivation(suffering)
    for mot_type, strength in motivation.items():
        print(f"  {mot_type}: {strength:.3f}")
    
    # Statistics
    print("\n" + "=" * 70)
    print("STATISTICS")
    print("=" * 70)
    
    stats = regret_system.get_statistics()
    for key, value in stats.items():
        print(f"  {key}: {value}")
    
    print("\n✅ Regret-based suffering functional!")
    print("   Key insight: Bad memories DRIVE improvement")