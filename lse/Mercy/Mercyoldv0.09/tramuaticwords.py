"""
Traumatic Word Memory: Parrot-Dog Learning

From Experiment 7: Simple operant conditioning.
Mercy remembers words said with HIGH EMOTIONAL INTENSITY (traumatic moments).
Parrots them back in similar contexts (like dog checking before acting).
"""

import numpy as np
from collections import defaultdict
from typing import Dict, List, Any, Optional


class TraumaticWord:
    """
    A single word learned from high-intensity moment
    
    Like how a dog remembers "NO!" or "GOOD BOY!" because of
    HOW it was said, not complex semantic analysis.
    """
    
    def __init__(self,
                 word: str,
                 intensity: float,
                 valence: str,  # 'positive' or 'negative'
                 contexts: List[Dict[str, Any]] = None):
        self.word = word
        self.intensity = intensity
        self.valence = valence
        self.contexts = contexts or []
        self.reinforcement_count = 0
        self.times_parroted = 0
    
    def __repr__(self):
        return f"TraumaticWord('{self.word}', {self.valence}, reinforced={self.reinforcement_count})"


class TraumaticWordMemory:
    """
    Memory for words learned through emotional intensity
    
    Key principle: Words stick when said with HIGH INTENSITY
    (Like dog training: "NO!" vs "no")
    
    NOT: Semantic analysis
    BUT: Operant conditioning
    """
    
    def __init__(self, intensity_threshold: float = 0.6):
        self.traumatic_words: Dict[str, TraumaticWord] = {}
        self.intensity_threshold = intensity_threshold
        self.word_history = []
        
        # Statistics
        self.total_utterances_heard = 0
        self.high_intensity_utterances = 0
    
    def hear_utterance(self,
                      words: List[str],
                      emotional_intensity: float,
                      context: Dict[str, Any],
                      outcome: Dict[str, Any]):
        """
        Human says something - Mercy listens
        
        Like a dog: pays attention to HOW it's said (intensity)
        High intensity â†’ remember word
        Low intensity â†’ ignore
        """
        self.total_utterances_heard += 1
        
        # Only remember HIGH INTENSITY words (traumatic)
        if emotional_intensity < self.intensity_threshold:
            return
        
        self.high_intensity_utterances += 1
        
        # Determine valence from outcome
        valence = 'positive' if outcome.get('success', False) else 'negative'
        
        # Learn each word
        for word in words:
            word = word.lower().strip('!?.,"')  # Clean
            
            if word not in self.traumatic_words:
                # New traumatic word!
                self.traumatic_words[word] = TraumaticWord(
                    word=word,
                    intensity=emotional_intensity,
                    valence=valence,
                    contexts=[context]
                )
            else:
                # Reinforce existing word
                existing = self.traumatic_words[word]
                existing.contexts.append(context)
                # Update intensity (weighted average)
                existing.intensity = (existing.intensity * 0.7 + 
                                    emotional_intensity * 0.3)
            
            # Record in history
            self.word_history.append({
                'word': word,
                'intensity': emotional_intensity,
                'valence': valence,
                'context': context
            })
    
    def find_relevant_word(self, current_context: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Find traumatic word relevant to current context
        
        Like dog remembering "DOWN!" when about to jump
        """
        if not self.traumatic_words:
            return None
        
        # Extract context features
        current_location = current_context.get('location', 0)
        current_energy = current_context.get('energy_level', 'medium')
        current_task = current_context.get('task', 'none')
        
        # Find words associated with similar contexts
        best_word = None
        best_match_count = 0
        
        for word, trauma in self.traumatic_words.items():
            # Count how many past contexts match current
            match_count = 0
            
            for past_context in trauma.contexts:
                if past_context.get('location') == current_location:
                    match_count += 1
                if past_context.get('energy_level') == current_energy:
                    match_count += 1
                if past_context.get('task') == current_task:
                    match_count += 1
            
            if match_count > best_match_count:
                best_match_count = match_count
                best_word = word
        
        # Need at least some match
        if best_match_count < 2:
            return None
        
        trauma = self.traumatic_words[best_word]
        trauma.times_parroted += 1
        
        return {
            'word': best_word,
            'intensity': trauma.intensity,
            'valence': trauma.valence,
            'contexts_seen': len(trauma.contexts),
            'times_parroted': trauma.times_parroted
        }
    
    def reinforce_word(self, word: str, worked: bool):
        """
        Reinforce or weaken word association
        
        Like dog training:
        - Did "DOWN!" prevent jumping? â†’ reinforce
        - Did "DOWN!" not apply? â†’ weaken
        """
        if word not in self.traumatic_words:
            return
        
        trauma = self.traumatic_words[word]
        
        if worked:
            trauma.reinforcement_count += 1
        else:
            trauma.reinforcement_count -= 1
    
    def get_vocabulary(self) -> List[TraumaticWord]:
        """
        Get all learned words (Soi-lang vocabulary)
        """
        # Sort by intensity (most traumatic first)
        return sorted(
            self.traumatic_words.values(),
            key=lambda t: t.intensity,
            reverse=True
        )
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get learning statistics"""
        vocab = self.get_vocabulary()
        
        positive_words = [w for w in vocab if w.valence == 'positive']
        negative_words = [w for w in vocab if w.valence == 'negative']
        
        return {
            'vocabulary_size': len(vocab),
            'positive_words': len(positive_words),
            'negative_words': len(negative_words),
            'total_utterances_heard': self.total_utterances_heard,
            'high_intensity_rate': (self.high_intensity_utterances / 
                                   max(1, self.total_utterances_heard)),
            'most_reinforced': max(vocab, key=lambda w: w.reinforcement_count).word if vocab else None,
            'most_parroted': max(vocab, key=lambda w: w.times_parroted).word if vocab else None
        }
    
    def __len__(self):
        return len(self.traumatic_words)
    
    def __repr__(self):
        stats = self.get_statistics()
        return (f"TraumaticWordMemory(vocab={stats['vocabulary_size']}, "
                f"pos={stats['positive_words']}, neg={stats['negative_words']})")