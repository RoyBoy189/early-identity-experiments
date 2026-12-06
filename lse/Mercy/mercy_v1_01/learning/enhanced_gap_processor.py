"""
Enhanced Gap Processor - With Silence Integration

Extends v1.0 gap processor with full silence interpretation.

Research Foundation:
- Schultz et al. (1997): Prediction error and reward
- Shafto et al. (2014): Pedagogical reasoning
- Levinson (2016): Turn-taking in communication
"""

import time
from typing import Dict, Optional
import numpy as np

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from mercy_v1.learning.gap_processor import GapLearningProcessor
from mercy_v1_01.perception.silence_interpreter import SilenceInterpreter, SilenceType
from mercy_v1.decision.decision_types import Gap, GapResolution


class EnhancedGapProcessor(GapLearningProcessor):
    """
    Enhanced gap processor with silence interpretation
    
    Key Innovation: Silence is interpreted BEFORE action selection
    
    Flow:
    1. Surface gap
    2. Wait for human (with timeout)
    3. Interpret silence type
    4. Select action based on silence type
    5. Execute and learn
    """
    
    def __init__(self, episodic_memory, transfer_engine):
        """Initialize with silence interpreter"""
        super().__init__(episodic_memory, transfer_engine)
        
        # Add silence interpreter
        self.silence_interpreter = SilenceInterpreter(
            thinking_threshold=3.0,
            figure_it_out_threshold=7.0,
            should_know_threshold=12.0,
            timeout_threshold=20.0
        )
    
    def process_gap(self, gap: Gap, context: Dict) -> GapResolution:
        """
        Enhanced gap processing with silence interpretation
        
        Overrides v1.0 to use silence interpreter
        """
        
        self.stats['total_gaps_processed'] += 1
        
        # STEP 1: Surface gap and wait
        gap_query = self._format_gap_query(gap)
        
        start_time = time.time()
        human_response = self._wait_for_human(timeout=self.silence_timeout)
        
        # Use simulated silence duration if set (for testing)
        if self.simulated_silence_duration is not None:
            silence_duration = self.simulated_silence_duration
            self.simulated_silence_duration = None
        else:
            silence_duration = time.time() - start_time
        
        # STEP 2: Interpret silence using silence interpreter
        silence_type, confidence = self.silence_interpreter.interpret_silence(
            duration=silence_duration,
            context=context,
            gap_history=self.episodic.gap_resolution_index,
            human_response=human_response
        )
        
        # STEP 3: Select action based on silence type
        if silence_type == SilenceType.EXPLICIT_TEACHING:
            # Human provided explicit response
            action = human_response['action']
            learning_mode = 'explicit_teaching'
            base_weight = 3.0 * confidence
            self.stats['explicit_teachings'] += 1
        
        elif silence_type == SilenceType.SHOULD_KNOW:
            # Long silence: "You should know this"
            # Transfer from similar gap resolutions
            action = self._learn_from_similar_gaps(gap)
            learning_mode = 'silence_should_know'
            base_weight = 2.0 * confidence
            self.stats['silence_should_know'] += 1
        
        elif silence_type == SilenceType.FIGURE_IT_OUT:
            # Medium silence: "Figure it out"
            # Guided exploration
            action = self._explore_safely(gap)
            learning_mode = 'silence_explore'
            base_weight = 1.5 * confidence
            self.stats['silence_explore'] += 1
        
        elif silence_type == SilenceType.THINKING:
            # Short pause: Human is thinking
            # Wait a bit more, then default
            time.sleep(1.0)
            action = self._default_safe_action(context)
            learning_mode = 'thinking_pause'
            base_weight = 1.0
        
        else:  # TIMEOUT
            # Very long silence: System timeout
            action = self._default_safe_action(context)
            learning_mode = 'timeout'
            base_weight = 1.0
        
        # STEP 4: Execute action and observe
        outcome = self._execute_action(context, action)
        
        # STEP 5: Compute prediction error
        expected = self._compute_expected_outcome(gap.contradictory_episodes)
        actual = 1.0 if outcome.get('success', False) else 0.0
        prediction_error = abs(actual - expected)
        
        # Learning weight scales with prediction error and confidence
        learning_weight = base_weight * (1.0 + prediction_error)
        
        # STEP 6: Store as episodic (gap resolution)
        episode = self.episodic.store(
            context=context,
            action=action,
            outcome=outcome,
            feedback={
                'learning_mode': learning_mode,
                'silence_type': silence_type.value,
                'silence_confidence': confidence
            },
            intention=gap.intention if hasattr(gap, 'intention') and gap.intention else None,
            episode_type='gap_resolution',
            learning_weight=learning_weight
        )
        
        # STEP 7: Transfer to similar contexts
        transferred_count = self.transfer.transfer_gap_learning(
            episode, context, gap_confidence=confidence
        )
        
        # Create resolution object
        resolution = GapResolution(
            gap=gap,
            action=action,
            outcome=outcome,
            learning_mode=learning_mode,
            learning_weight=learning_weight,
            prediction_error=prediction_error,
            silence_duration=silence_duration,
            transferred_to_count=transferred_count,
            episode=episode
        )
        
        return resolution
    
    def get_silence_statistics(self) -> Dict:
        """Get silence interpretation statistics"""
        return self.silence_interpreter.get_statistics()
