"""
Enhanced Episodic Memory - With Confidence Decay

Extends v1.0 episodic memory with temporal confidence decay.

Research Foundation:
- Ebbinghaus (1885): Forgetting curve - exponential decay over time
- Wixted & Ebbesen (1991): On the form of forgetting
- Dudai (2004): Memory consolidation and reconsolidation
- Anderson & Schooler (1991): Reflections of the environment in memory
"""

import time
import numpy as np
from typing import Dict, List, Optional
from collections import defaultdict

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from mercy_v1.memory.episodic_memory import EpisodicMemory, Episode


class EnhancedEpisodicMemory(EpisodicMemory):
    """
    Enhanced episodic memory with confidence decay
    
    Key Innovation: Temporal decay for transferred episodes
    - Gap resolutions: NEVER decay (permanent learning)
    - Transferred episodes: Decay over time (validate or forget)
    - Real experiences: Slow decay (consolidate if retrieved)
    
    Research Insight: Memory strength decays exponentially with time
    unless reinforced by retrieval (Anderson & Schoole r 1991)
    """
    
    def __init__(self, max_size=1000, decay_rate=0.01, decay_threshold=0.3):
        """
        Initialize enhanced episodic memory
        
        Args:
            max_size: Maximum episodes to store
            decay_rate: Decay rate per day (0.01 = 1% per day)
            decay_threshold: Minimum confidence before pruning
        """
        super().__init__(max_size)
        
        # Decay parameters
        self.decay_rate = decay_rate
        self.decay_threshold = decay_threshold
        
        # Track last decay time
        self.last_decay_time = time.time()
        self.decay_interval = 3600  # Apply decay every hour
        
        # Statistics
        self.decay_stats = {
            'episodes_decayed': 0,
            'episodes_pruned': 0,
            'avg_confidence': []
        }
    
    def query(self, context: Dict, threshold: float = 0.8) -> List[Episode]:
        """
        Enhanced query with automatic decay application
        
        Applies decay before querying to ensure fresh confidence values
        """
        
        # Apply decay if enough time has passed
        self._apply_decay_if_needed()
        
        # Base query from v1.0
        results = super().query(context, threshold)
        
        # Update retrieval counts (strengthens memory)
        for episode in results:
            episode.retrieval_count += 1
            episode.last_retrieved = time.time()
            
            # Retrieval strengthens confidence (anti-decay)
            if hasattr(episode, 'confidence'):
                episode.confidence = min(1.0, episode.confidence * 1.05)
        
        return results
    
    def _apply_decay_if_needed(self):
        """Apply confidence decay if interval has passed"""
        
        current_time = time.time()
        time_since_decay = current_time - self.last_decay_time
        
        if time_since_decay >= self.decay_interval:
            self._apply_confidence_decay()
            self.last_decay_time = current_time
    
    def _apply_confidence_decay(self):
        """
        Apply temporal confidence decay to episodes
        
        Decay formula (Ebbinghaus): C(t) = C(0) * e^(-decay_rate * t)
        
        Where:
        - C(t) = confidence at time t
        - C(0) = initial confidence
        - decay_rate = decay rate per day
        - t = time in days
        """
        
        current_time = time.time()
        episodes_decayed = 0
        episodes_pruned = 0
        
        for episode in self.episodes[:]:  # Copy list to allow removal
            # Skip gap resolutions (NEVER decay)
            if episode.episode_type == 'gap_resolution':
                continue
            
            # Skip recently retrieved episodes (retrieval strengthens)
            if episode.last_retrieved and (current_time - episode.last_retrieved) < 86400:
                continue  # Retrieved in last 24 hours
            
            # Compute age in days
            age_days = (current_time - episode.timestamp) / 86400
            
            # Apply exponential decay
            if not hasattr(episode, 'confidence'):
                # Initialize confidence from learning weight
                episode.confidence = min(1.0, episode.learning_weight / 3.0)
            
            # Decay formula
            decay_factor = np.exp(-self.decay_rate * age_days)
            episode.confidence *= decay_factor
            
            # Also decay learning weight
            episode.learning_weight *= decay_factor
            
            episodes_decayed += 1
            
            # Prune if below threshold
            if episode.confidence < self.decay_threshold:
                # Only prune transferred episodes (not real experiences)
                if episode.episode_type == 'transferred':
                    self.episodes.remove(episode)
                    
                    # Remove from index
                    context_key = self._hash_context(episode.context)
                    if context_key in self.context_index:
                        if episode in self.context_index[context_key]:
                            self.context_index[context_key].remove(episode)
                    
                    episodes_pruned += 1
        
        # Update statistics
        self.decay_stats['episodes_decayed'] += episodes_decayed
        self.decay_stats['episodes_pruned'] += episodes_pruned
        
        # Track average confidence
        if self.episodes:
            confidences = [
                getattr(e, 'confidence', 1.0) 
                for e in self.episodes
            ]
            self.decay_stats['avg_confidence'].append(np.mean(confidences))
    
    def store(self, context, action, outcome, feedback, intention, 
             episode_type, learning_weight):
        """
        Enhanced store with confidence initialization
        """
        
        # Store using base method
        episode = super().store(
            context, action, outcome, feedback, intention,
            episode_type, learning_weight
        )
        
        # Initialize confidence
        if episode_type == 'gap_resolution':
            episode.confidence = 1.0  # Gap resolutions start at max confidence
        elif episode_type == 'transferred':
            # Transferred episodes start with confidence based on transfer tier
            transfer_confidence = feedback.get('transfer_confidence', 0.7)
            episode.confidence = transfer_confidence
        else:
            # Real experiences start with confidence from learning weight
            episode.confidence = min(1.0, learning_weight / 3.0)
        
        return episode
    
    def get_high_confidence_episodes(self, min_confidence: float = 0.7) -> List[Episode]:
        """Get episodes with high confidence"""
        
        self._apply_decay_if_needed()
        
        return [
            e for e in self.episodes
            if getattr(e, 'confidence', 1.0) >= min_confidence
        ]
    
    def get_decay_statistics(self) -> Dict:
        """Get decay statistics"""
        
        return {
            'episodes_decayed': self.decay_stats['episodes_decayed'],
            'episodes_pruned': self.decay_stats['episodes_pruned'],
            'avg_confidence': np.mean(self.decay_stats['avg_confidence']) if self.decay_stats['avg_confidence'] else 1.0,
            'current_avg_confidence': np.mean([
                getattr(e, 'confidence', 1.0) for e in self.episodes
            ]) if self.episodes else 0.0,
            'low_confidence_count': sum(
                1 for e in self.episodes 
                if getattr(e, 'confidence', 1.0) < self.decay_threshold
            )
        }
