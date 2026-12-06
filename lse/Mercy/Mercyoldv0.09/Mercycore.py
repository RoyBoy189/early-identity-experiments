"""
Mercy v0.09 Core Engine

Integrates all components:
- Scar Memory (contradiction-preserving)
- Causal Participation (physics-grounded similarity)
- Traumatic Word Memory (parrot-dog learning)
- Gap-Surfacing Actor (surfaces contradictions)
"""

import numpy as np
from typing import Dict, List, Any, Optional

from scar_memory import ScarMemory
from causal_participation import CausalParticipationEngine, CausalEffects
from traumatic_word_memory import TraumaticWordMemory
from gap_surfacing_actor import GapSurfacingActor


class HumanInterface:
    """
    Simulates human feedback for testing
    
    In real deployment, this would be replaced with actual human input
    """
    
    def __init__(self):
        self.vocabulary = {
            # Negative words (high intensity)
            'aggressive': {'intensity': 0.9, 'valence': 'negative'},
            'rough': {'intensity': 0.8, 'valence': 'negative'},
            'slow': {'intensity': 0.7, 'valence': 'negative'},
            'wasteful': {'intensity': 0.7, 'valence': 'negative'},
            
            # Positive words (high intensity)
            'good': {'intensity': 0.9, 'valence': 'positive'},
            'perfect': {'intensity': 1.0, 'valence': 'positive'},
            'gentle': {'intensity': 0.8, 'valence': 'positive'},
            'efficient': {'intensity': 0.7, 'valence': 'positive'},
            
            # Neutral words (low intensity)
            'okay': {'intensity': 0.2, 'valence': 'neutral'},
            'fine': {'intensity': 0.3, 'valence': 'neutral'}
        }
        
        self.recent_failures = []
        self.emotional_state = 'content'
    
    def give_feedback(self, 
                     action: int, 
                     causal_effects: Dict[str, Any]) -> Dict[str, Any]:
        """
        Provide feedback (words + intensity + reward)
        """
        success = causal_effects['success']
        speed = causal_effects['speed']
        collision = causal_effects['collision']
        
        # Choose word based on outcome
        if collision:
            word = 'aggressive'
        elif not success:
            if speed == 'fast':
                word = 'rough'
            elif speed == 'slow':
                word = 'slow'
            else:
                word = 'rough'
        elif success:
            if speed == 'slow':
                word = 'gentle'
            else:
                word = 'good'
        else:
            word = 'okay'
        
        word_data = self.vocabulary[word]
        
        # Adjust intensity based on emotional state
        base_intensity = word_data['intensity']
        
        # Track recent failures
        self.recent_failures.append(not success)
        if len(self.recent_failures) > 5:
            self.recent_failures.pop(0)
        
        # Frustrated if many recent failures
        if sum(self.recent_failures) >= 3:
            base_intensity = min(1.0, base_intensity * 1.3)
            self.emotional_state = 'frustrated'
        else:
            self.emotional_state = 'content'
        
        return {
            'words': [word],
            'emotional_intensity': base_intensity,
            'valence': word_data['valence'],
            'reward': 1.0 if success else -1.0,
            'emotional_state': self.emotional_state
        }
    
    def respond_to_parrot_query(self, parrot_word: str) -> Dict[str, Any]:
        """
        Respond when Mercy parrots back
        
        "Aggressive?" -> "Yes, be gentle" or "No, go ahead"
        """
        # Simplified: if negative word, suggest avoiding
        word_data = self.vocabulary.get(parrot_word.lower(), None)
        
        if word_data and word_data['valence'] == 'negative':
            return {
                'response': 'yes',
                'advice': 'avoid',
                'alternative_word': 'gentle',
                'alternative_action': 0  # slow
            }
        else:
            return {
                'response': 'yes',
                'advice': 'proceed',
                'alternative_action': None
            }


class MercyV09:
    """
    Mercy v0.09: Complete system
    
    Architecture:
    1. Memory-centric (not algorithm-centric)
    2. Physics-grounded (causal participation)
    3. Operant conditioning (parrot-dog)
    4. Human-essential (gap surfacing)
    """
    
    def __init__(self):
        # Core components
        self.scar_memory = ScarMemory()
        self.causal_participation = CausalParticipationEngine()
        self.word_memory = TraumaticWordMemory(intensity_threshold=0.6)
        self.actor = GapSurfacingActor(
            scar_memory=self.scar_memory,
            word_memory=self.word_memory,
            causal_participation=self.causal_participation
        )
        
        # Human interface (simulated for testing)
        self.human = HumanInterface()
        
        # Statistics
        self.total_steps = 0
        self.episodes_completed = 0
    
    def step(self, current_state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Main step: decide action or surface gap
        """
        self.total_steps += 1
        
        # Actor decides (might return gap)
        decision = self.actor.decide(current_state)
        
        return decision
    
    def learn(self,
              state_before: Dict[str, Any],
              action: int,
              state_after: Dict[str, Any],
              causal_effects: Dict[str, Any]):
        """
        Learn from experience
        
        1. Get human feedback
        2. Store in scar memory (preserve contradiction)
        3. Learn traumatic words if high intensity
        """
        # Get human feedback
        feedback = self.human.give_feedback(action, causal_effects)
        
        # Store in scar memory (NEVER averages)
        scar = self.scar_memory.add_scar(
            state_before=state_before,
            action=action,
            state_after=state_after,
            causal_effects=causal_effects,
            human_feedback=feedback,
            traumatic_words=feedback['words']
        )
        
        # Learn traumatic words if high intensity
        self.word_memory.hear_utterance(
            words=feedback['words'],
            emotional_intensity=feedback['emotional_intensity'],
            context=state_before,
            outcome=causal_effects
        )
        
        return feedback
    
    def handle_gap(self, gap: Any, current_state: Dict[str, Any]) -> int:
        """
        When gap surfaced, get human input
        
        In real system, this would be actual human interaction
        For testing, simulated response
        """
        if gap.parrot_word:
            # Parrot query: "Aggressive?"
            word = gap.parrot_word['word']
            response = self.human.respond_to_parrot_query(word)
            
            # Reinforce word
            worked = (response['advice'] == 'avoid')
            self.word_memory.reinforce_word(word, worked)
            
            # Choose action based on response
            if response['alternative_action'] is not None:
                return response['alternative_action']
            else:
                return np.random.randint(0, 3)
        else:
            # Raw gap - random exploration
            return np.random.randint(0, 3)
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get comprehensive statistics"""
        return {
            'total_steps': self.total_steps,
            'episodes_completed': self.episodes_completed,
            'scar_memory': self.scar_memory.get_statistics(),
            'word_memory': self.word_memory.get_statistics(),
            'actor': self.actor.get_statistics()
        }
    
    def print_status(self):
        """Print current status"""
        stats = self.get_statistics()
        
        print(f"\n{'='*60}")
        print(f"MERCY v0.09 STATUS")
        print(f"{'='*60}")
        
        print(f"\nEpisodes: {stats['episodes_completed']}, Steps: {stats['total_steps']}")
        
        print(f"\nMemory:")
        mem_stats = stats['scar_memory']
        print(f"  Scars: {mem_stats['total_scars']}")
        print(f"  Unique contexts: {mem_stats['unique_contexts']}")
        print(f"  Contradictions: {mem_stats['contradictions']} ({mem_stats['contradiction_rate']:.1%})")
        print(f"  Avg revisits: {mem_stats['avg_scars_per_context']:.1f}")
        
        print(f"\nSoi-lang Vocabulary:")
        word_stats = stats['word_memory']
        print(f"  Total words: {word_stats['vocabulary_size']}")
        print(f"  Positive: {word_stats['positive_words']}, Negative: {word_stats['negative_words']}")
        print(f"  Most reinforced: {word_stats['most_reinforced']}")
        print(f"  Most parroted: {word_stats['most_parroted']}")
        
        print(f"\nDecision Making:")
        actor_stats = stats['actor']
        print(f"  Total decisions: {actor_stats['total_decisions']}")
        print(f"  Gaps surfaced: {actor_stats['gaps_surfaced']} ({actor_stats['gap_rate']:.1%})")
        print(f"  Parrot queries: {actor_stats['parrot_queries']} ({actor_stats['parrot_rate']:.1%} of gaps)")
        
        # Show vocabulary
        if self.word_memory.get_vocabulary():
            print(f"\n  Learned words:")
            for trauma in self.word_memory.get_vocabulary()[:5]:
                print(f"    '{trauma.word}': {trauma.valence} (intensity={trauma.intensity:.2f}, "
                      f"reinforced={trauma.reinforcement_count}x, parroted={trauma.times_parroted}x)")
    
    def __repr__(self):
        stats = self.get_statistics()
        return (f"MercyV09(scars={stats['scar_memory']['total_scars']}, "
                f"vocab={stats['word_memory']['vocabulary_size']}, "
                f"gaps={stats['actor']['gaps_surfaced']})")