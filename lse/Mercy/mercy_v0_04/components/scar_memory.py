"""
Simplified Scar Memory for Mercy v0.04

This memory system tracks behavioral experiences without complex
truth value systems, focusing on usage success/failure patterns.
"""

import numpy as np
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from datetime import datetime
import hashlib


@dataclass
class BehavioralScar:
    """Simplified scar representing a behavioral experience"""
    scar_id: str
    state: np.ndarray
    action: int
    reward: float
    next_state: np.ndarray
    success: bool  # True if user feedback was positive
    timestamp: datetime
    usage_count: int = 1
    last_used: Optional[datetime] = None


class SimplifiedScarMemory:
    """
    Simplified scar memory system focusing on behavioral patterns.
    
    This system tracks experiences based on success/failure patterns
    rather than complex truth value systems.
    """
    
    def __init__(self, config):
        self.config = config
        
        # Memory parameters
        self.max_scars = config.max_scars
        self.relevance_threshold = config.relevance_threshold
        self.max_results = config.max_results
        self.decay_rate = config.decay_rate
        self.min_confidence = config.min_confidence
        
        # Storage
        self.scars: Dict[str, BehavioralScar] = {}
        self.success_patterns: Dict[str, List[str]] = {}  # state_hash -> successful scar_ids
        self.failure_patterns: Dict[str, List[str]] = {}  # state_hash -> failed scar_ids
        
        # Statistics
        self.total_scars = 0
        self.successful_scars = 0
        self.failed_scars = 0
        
    def add_experience(self, state: np.ndarray, action: int, reward: float, 
                      next_state: np.ndarray, user_feedback: Optional[bool] = None) -> str:
        """
        Add a new experience to memory.
        
        Args:
            state: Current state
            action: Action taken
            reward: Reward received
            next_state: Next state
            user_feedback: User feedback (True=positive, False=negative, None=neutral)
            
        Returns:
            Scar ID of the created experience
        """
        # Create scar ID
        scar_id = self._generate_scar_id(state, action, reward)
        
        # Determine success based on user feedback
        if user_feedback is not None:
            success = user_feedback
        else:
            # Use reward as proxy for success
            success = reward > 0
        
        # Create scar
        scar = BehavioralScar(
            scar_id=scar_id,
            state=state.copy(),
            action=action,
            reward=reward,
            next_state=next_state.copy(),
            success=success,
            timestamp=datetime.now(),
            usage_count=1,
            last_used=datetime.now()
        )
        
        # Store scar
        self.scars[scar_id] = scar
        
        # Update pattern tracking
        state_hash = self._hash_state(state)
        if success:
            if state_hash not in self.success_patterns:
                self.success_patterns[state_hash] = []
            self.success_patterns[state_hash].append(scar_id)
            self.successful_scars += 1
        else:
            if state_hash not in self.failure_patterns:
                self.failure_patterns[state_hash] = []
            self.failure_patterns[state_hash].append(scar_id)
            self.failed_scars += 1
        
        # Update statistics
        self.total_scars += 1
        
        # Enforce memory limit
        self._enforce_memory_limit()
        
        return scar_id
    
    def get_relevant_scars(self, state: np.ndarray, max_results: Optional[int] = None) -> List[Dict[str, any]]:
        """
        Get relevant scars for given state.
        
        Args:
            state: Query state
            max_results: Maximum number of results to return
            
        Returns:
            List of relevant scar information
        """
        if max_results is None:
            max_results = self.max_results
        
        # Calculate relevance scores
        relevance_scores = []
        
        for scar_id, scar in self.scars.items():
            relevance = self._calculate_relevance(state, scar)
            if relevance >= self.relevance_threshold:
                relevance_scores.append((scar_id, relevance, scar))
        
        # Sort by relevance
        relevance_scores.sort(key=lambda x: x[1], reverse=True)
        
        # Return top results
        results = []
        for scar_id, relevance, scar in relevance_scores[:max_results]:
            results.append({
                'scar_id': scar_id,
                'state': scar.state,
                'action': scar.action,
                'reward': scar.reward,
                'next_state': scar.next_state,
                'success': scar.success,
                'relevance': relevance,
                'usage_count': scar.usage_count,
                'timestamp': scar.timestamp,
                'last_used': scar.last_used
            })
        
        return results
    
    def get_success_patterns(self, state: np.ndarray) -> List[Dict[str, any]]:
        """Get successful patterns for given state"""
        state_hash = self._hash_state(state)
        
        if state_hash not in self.success_patterns:
            return []
        
        successful_scars = []
        for scar_id in self.success_patterns[state_hash]:
            if scar_id in self.scars:
                scar = self.scars[scar_id]
                successful_scars.append({
                    'scar_id': scar_id,
                    'action': scar.action,
                    'reward': scar.reward,
                    'success': scar.success,
                    'usage_count': scar.usage_count,
                    'timestamp': scar.timestamp
                })
        
        return successful_scars
    
    def get_failure_patterns(self, state: np.ndarray) -> List[Dict[str, any]]:
        """Get failure patterns for given state"""
        state_hash = self._hash_state(state)
        
        if state_hash not in self.failure_patterns:
            return []
        
        failed_scars = []
        for scar_id in self.failure_patterns[state_hash]:
            if scar_id in self.scars:
                scar = self.scars[scar_id]
                failed_scars.append({
                    'scar_id': scar_id,
                    'action': scar.action,
                    'reward': scar.reward,
                    'success': scar.success,
                    'usage_count': scar.usage_count,
                    'timestamp': scar.timestamp
                })
        
        return failed_scars
    
    def update_scar_usage(self, scar_id: str) -> None:
        """Update usage count for a scar"""
        if scar_id in self.scars:
            self.scars[scar_id].usage_count += 1
            self.scars[scar_id].last_used = datetime.now()
    
    def _calculate_relevance(self, query_state: np.ndarray, scar: BehavioralScar) -> float:
        """Calculate relevance score between query state and scar"""
        # State similarity
        state_similarity = self._calculate_state_similarity(query_state, scar.state)
        
        # Recency factor
        time_diff = (datetime.now() - scar.timestamp).total_seconds()
        recency_factor = np.exp(-time_diff / 3600)  # Decay over hours
        
        # Usage factor
        usage_factor = min(1.0, scar.usage_count / 10.0)
        
        # Combined relevance
        relevance = state_similarity * 0.6 + recency_factor * 0.2 + usage_factor * 0.2
        
        return relevance
    
    def _calculate_state_similarity(self, state1: np.ndarray, state2: np.ndarray) -> float:
        """Calculate similarity between two states"""
        # Cosine similarity
        dot_product = np.dot(state1, state2)
        norm1 = np.linalg.norm(state1)
        norm2 = np.linalg.norm(state2)
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        similarity = dot_product / (norm1 * norm2)
        return max(0.0, similarity)
    
    def _hash_state(self, state: np.ndarray) -> str:
        """Create hash for state"""
        state_str = ','.join([f"{x:.6f}" for x in state])
        return hashlib.md5(state_str.encode()).hexdigest()[:16]
    
    def _generate_scar_id(self, state: np.ndarray, action: int, reward: float) -> str:
        """Generate unique scar ID"""
        content = f"{state.tobytes()}{action}{reward}{datetime.now().isoformat()}"
        return hashlib.md5(content.encode()).hexdigest()[:16]
    
    def _enforce_memory_limit(self) -> None:
        """Enforce maximum memory limit by removing least relevant scars"""
        if len(self.scars) <= self.max_scars:
            return
        
        # Calculate relevance scores for all scars
        scar_relevance = []
        for scar_id, scar in self.scars.items():
            # Use usage count and recency as relevance proxy
            time_diff = (datetime.now() - scar.timestamp).total_seconds()
            recency_factor = np.exp(-time_diff / 3600)
            usage_factor = min(1.0, scar.usage_count / 10.0)
            relevance = recency_factor * 0.5 + usage_factor * 0.5
            
            scar_relevance.append((scar_id, relevance))
        
        # Sort by relevance
        scar_relevance.sort(key=lambda x: x[1])
        
        # Remove least relevant scars
        scars_to_remove = len(self.scars) - self.max_scars
        for i in range(scars_to_remove):
            scar_id = scar_relevance[i][0]
            self._remove_scar(scar_id)
    
    def _remove_scar(self, scar_id: str) -> None:
        """Remove scar from memory"""
        if scar_id not in self.scars:
            return
        
        scar = self.scars[scar_id]
        
        # Remove from pattern tracking
        state_hash = self._hash_state(scar.state)
        
        if scar.success:
            if state_hash in self.success_patterns:
                if scar_id in self.success_patterns[state_hash]:
                    self.success_patterns[state_hash].remove(scar_id)
                if not self.success_patterns[state_hash]:
                    del self.success_patterns[state_hash]
        else:
            if state_hash in self.failure_patterns:
                if scar_id in self.failure_patterns[state_hash]:
                    self.failure_patterns[state_hash].remove(scar_id)
                if not self.failure_patterns[state_hash]:
                    del self.failure_patterns[state_hash]
        
        # Remove scar
        del self.scars[scar_id]
    
    def get_statistics(self) -> Dict[str, any]:
        """Get memory statistics"""
        return {
            'total_scars': self.total_scars,
            'current_scars': len(self.scars),
            'successful_scars': self.successful_scars,
            'failed_scars': self.failed_scars,
            'success_rate': self.successful_scars / max(1, self.total_scars),
            'success_patterns': len(self.success_patterns),
            'failure_patterns': len(self.failure_patterns),
            'memory_usage': len(self.scars) / self.max_scars
        }
    
    def reset(self) -> None:
        """Reset memory to initial state"""
        self.scars.clear()
        self.success_patterns.clear()
        self.failure_patterns.clear()
        self.total_scars = 0
        self.successful_scars = 0
        self.failed_scars = 0
