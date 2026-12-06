"""
Silence Interpreter - Novel Contribution

Interprets human silence as pedagogical signal with multiple meanings.

Research Foundation:
- Temporal dynamics of communication (Levinson 2016)
- Pedagogical signals in human teaching (Shafto et al. 2014)
- Active learning with implicit feedback (Settles 2009)
"""

import time
from typing import Optional, Dict, Tuple
from enum import Enum
import numpy as np


class SilenceType(Enum):
    """Types of silence with different pedagogical meanings"""
    EXPLICIT_TEACHING = "explicit"      # No silence, direct response
    SHOULD_KNOW = "should_know"         # Long silence: "You should know this"
    FIGURE_IT_OUT = "figure_it_out"     # Medium silence: "Try to figure it out"
    THINKING = "thinking"                # Short pause: "I'm thinking"
    TIMEOUT = "timeout"                  # Very long: System timeout


class SilenceInterpreter:
    """
    Interpret silence duration and context to infer pedagogical intent
    
    Key Innovation: Silence carries information about:
    1. Human's belief about agent's knowledge
    2. Desired learning mode (transfer vs exploration)
    3. Confidence in agent's capability
    """
    
    def __init__(self, 
                 thinking_threshold: float = 3.0,
                 figure_it_out_threshold: float = 7.0,
                 should_know_threshold: float = 12.0,
                 timeout_threshold: float = 20.0):
        """
        Initialize silence interpreter with thresholds
        
        Args:
            thinking_threshold: < 3s = human is thinking
            figure_it_out_threshold: 3-7s = try to figure it out
            should_know_threshold: 7-12s = you should know this
            timeout_threshold: > 12s = system timeout
        """
        self.thinking_threshold = thinking_threshold
        self.figure_it_out_threshold = figure_it_out_threshold
        self.should_know_threshold = should_know_threshold
        self.timeout_threshold = timeout_threshold
        
        # Track silence patterns for adaptation
        self.silence_history = []
        self.context_silence_patterns = {}  # context_type -> typical silence
        
        # Statistics
        self.stats = {
            'explicit_teaching': 0,
            'should_know': 0,
            'figure_it_out': 0,
            'thinking': 0,
            'timeout': 0
        }
    
    def interpret_silence(self, 
                         duration: float,
                         context: Dict,
                         gap_history: list,
                         human_response: Optional[Dict]) -> Tuple[SilenceType, float]:
        """
        Interpret silence with context awareness
        
        Args:
            duration: Silence duration in seconds
            context: Current context (location, energy, task)
            gap_history: Previous gaps in similar contexts
            human_response: Human's response (None if silence)
        
        Returns:
            (SilenceType, confidence) tuple
        """
        
        # If explicit response, no silence
        if human_response is not None:
            self.stats['explicit_teaching'] += 1
            return SilenceType.EXPLICIT_TEACHING, 1.0
        
        # Interpret based on duration
        silence_type, base_confidence = self._duration_based_interpretation(duration)
        
        # Adjust confidence based on context
        adjusted_confidence = self._context_aware_adjustment(
            silence_type, base_confidence, context, gap_history
        )
        
        # Record for pattern learning
        self._record_silence_pattern(silence_type, duration, context)
        
        # Update stats
        self.stats[silence_type.value] += 1
        
        return silence_type, adjusted_confidence
    
    def _duration_based_interpretation(self, duration: float) -> Tuple[SilenceType, float]:
        """
        Base interpretation from duration alone
        
        Returns: (SilenceType, confidence)
        
        Ranges:
        - [0, thinking_threshold): THINKING
        - [thinking_threshold, figure_it_out_threshold): FIGURE_IT_OUT
        - [figure_it_out_threshold, should_know_threshold): SHOULD_KNOW (lower confidence)
        - [should_know_threshold, timeout_threshold): SHOULD_KNOW (higher confidence)
        - [timeout_threshold, inf): TIMEOUT
        """
        
        if duration < self.thinking_threshold:
            # Short pause: Human is thinking, will respond
            return SilenceType.THINKING, 0.6
        
        elif duration < self.figure_it_out_threshold:
            # Medium silence: "Try to figure it out"
            # Human wants agent to explore/learn
            return SilenceType.FIGURE_IT_OUT, 0.8
        
        elif duration < self.should_know_threshold:
            # Approaching "should know" - moderate confidence
            return SilenceType.SHOULD_KNOW, 0.7
        
        elif duration < self.timeout_threshold:
            # Clear "should know" signal - high confidence
            # Human expects agent to transfer from similar experience
            return SilenceType.SHOULD_KNOW, 0.9
        
        else:
            # Very long: System timeout (>= timeout_threshold)
            return SilenceType.TIMEOUT, 0.5
    
    def _context_aware_adjustment(self,
                                  silence_type: SilenceType,
                                  base_confidence: float,
                                  context: Dict,
                                  gap_history: list) -> float:
        """
        Adjust confidence based on context
        
        Key insight: "Should know" is more confident if:
        - Similar contexts have been seen before
        - Recent gaps were in similar contexts
        - Human has been consistent in this context type
        """
        
        if silence_type != SilenceType.SHOULD_KNOW:
            return base_confidence
        
        # Check if similar contexts exist
        similar_count = self._count_similar_contexts(context, gap_history)
        
        if similar_count == 0:
            # No similar contexts - human might be wrong
            # Reduce confidence in "should know" interpretation
            return base_confidence * 0.5
        
        elif similar_count >= 3:
            # Many similar contexts - high confidence
            return min(0.95, base_confidence * 1.2)
        
        else:
            # Some similar contexts - moderate confidence
            return base_confidence
    
    def _count_similar_contexts(self, context: Dict, gap_history: list) -> int:
        """Count how many similar contexts have been seen"""
        
        similar_count = 0
        
        for past_gap in gap_history:
            if self._contexts_similar(context, past_gap.context):
                similar_count += 1
        
        return similar_count
    
    def _contexts_similar(self, ctx1: Dict, ctx2: Dict) -> bool:
        """Check if two contexts are similar"""
        
        # Same energy and task = similar
        if (ctx1.get('energy_level') == ctx2.get('energy_level') and
            ctx1.get('task') == ctx2.get('task')):
            return True
        
        # Same location and task = similar
        if (ctx1.get('location') == ctx2.get('location') and
            ctx1.get('task') == ctx2.get('task')):
            return True
        
        return False
    
    def _record_silence_pattern(self, silence_type: SilenceType, 
                                duration: float, context: Dict):
        """Record silence pattern for learning"""
        
        self.silence_history.append({
            'type': silence_type,
            'duration': duration,
            'context': context,
            'timestamp': time.time()
        })
        
        # Keep last 100 silences
        if len(self.silence_history) > 100:
            self.silence_history.pop(0)
        
        # Update context-specific patterns
        context_key = f"{context.get('energy_level')}_{context.get('task')}"
        
        if context_key not in self.context_silence_patterns:
            self.context_silence_patterns[context_key] = []
        
        self.context_silence_patterns[context_key].append({
            'type': silence_type,
            'duration': duration
        })
    
    def get_typical_silence_for_context(self, context: Dict) -> Optional[SilenceType]:
        """Get typical silence type for this context"""
        
        context_key = f"{context.get('energy_level')}_{context.get('task')}"
        
        if context_key not in self.context_silence_patterns:
            return None
        
        patterns = self.context_silence_patterns[context_key]
        
        if not patterns:
            return None
        
        # Return most common silence type
        type_counts = {}
        for pattern in patterns:
            silence_type = pattern['type']
            type_counts[silence_type] = type_counts.get(silence_type, 0) + 1
        
        return max(type_counts.items(), key=lambda x: x[1])[0]
    
    def get_statistics(self) -> Dict:
        """Get silence interpretation statistics"""
        
        total = sum(self.stats.values())
        
        if total == 0:
            return self.stats
        
        return {
            'counts': self.stats,
            'percentages': {
                k: v / total * 100 for k, v in self.stats.items()
            },
            'total': total
        }
