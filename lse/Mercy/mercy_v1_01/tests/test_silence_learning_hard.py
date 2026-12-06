"""
Hard Tests for Silence Learning

These tests are STRICT and will fail if silence learning is broken.
"""

import pytest
import numpy as np
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from mercy_v1_01.perception.silence_interpreter import SilenceInterpreter, SilenceType


class TestSilenceInterpreterHard:
    """HARD tests for silence interpretation"""
    
    def setup_method(self):
        """Setup for each test"""
        self.interpreter = SilenceInterpreter(
            thinking_threshold=3.0,
            figure_it_out_threshold=7.0,
            should_know_threshold=12.0
        )
    
    def test_explicit_teaching_always_recognized(self):
        """HARD: Explicit teaching must ALWAYS be recognized"""
        
        context = {'location': 0, 'energy_level': 'low', 'task': 'navigate'}
        human_response = {'action': 1}
        
        silence_type, confidence = self.interpreter.interpret_silence(
            duration=0.0,
            context=context,
            gap_history=[],
            human_response=human_response
        )
        
        # STRICT assertion
        assert silence_type == SilenceType.EXPLICIT_TEACHING, \
            f"Expected EXPLICIT_TEACHING, got {silence_type}"
        assert confidence == 1.0, \
            f"Explicit teaching should have confidence 1.0, got {confidence}"
        assert self.interpreter.stats['explicit_teaching'] == 1, \
            "Stats should increment"
    
    def test_should_know_silence_recognized(self):
        """HARD: Long silence (12s) must be recognized as SHOULD_KNOW"""
        
        context = {'location': 0, 'energy_level': 'low', 'task': 'navigate'}
        
        silence_type, confidence = self.interpreter.interpret_silence(
            duration=12.0,
            context=context,
            gap_history=[],
            human_response=None
        )
        
        # STRICT assertions
        assert silence_type == SilenceType.SHOULD_KNOW, \
            f"12s silence should be SHOULD_KNOW, got {silence_type}"
        assert confidence >= 0.4, \
            f"Should have some confidence, got {confidence}"
        assert self.interpreter.stats['should_know'] == 1, \
            "Stats should increment"
    
    def test_figure_it_out_silence_recognized(self):
        """HARD: Medium silence (6s) must be recognized as FIGURE_IT_OUT"""
        
        context = {'location': 0, 'energy_level': 'medium', 'task': 'navigate'}
        
        silence_type, confidence = self.interpreter.interpret_silence(
            duration=6.0,
            context=context,
            gap_history=[],
            human_response=None
        )
        
        # STRICT assertions
        assert silence_type == SilenceType.FIGURE_IT_OUT, \
            f"6s silence should be FIGURE_IT_OUT, got {silence_type}"
        assert confidence >= 0.7, \
            f"Should have high confidence, got {confidence}"
        assert self.interpreter.stats['figure_it_out'] == 1, \
            "Stats should increment"
    
    def test_all_silence_types_can_be_triggered(self):
        """HARD: ALL silence types must be triggerable"""
        
        context = {'location': 0, 'energy_level': 'low', 'task': 'navigate'}
        
        # Test each type
        test_cases = [
            (0.0, {'action': 1}, SilenceType.EXPLICIT_TEACHING),
            (2.0, None, SilenceType.THINKING),
            (6.0, None, SilenceType.FIGURE_IT_OUT),
            (12.0, None, SilenceType.SHOULD_KNOW),
            (25.0, None, SilenceType.TIMEOUT),
        ]
        
        for duration, response, expected_type in test_cases:
            silence_type, _ = self.interpreter.interpret_silence(
                duration=duration,
                context=context,
                gap_history=[],
                human_response=response
            )
            
            assert silence_type == expected_type, \
                f"Duration {duration}s should give {expected_type}, got {silence_type}"
    
    def test_silence_statistics_accurate(self):
        """HARD: Statistics must be 100% accurate"""
        
        context = {'location': 0, 'energy_level': 'low', 'task': 'navigate'}
        
        # Trigger each type multiple times
        for _ in range(5):
            self.interpreter.interpret_silence(0.0, context, [], {'action': 1})
        
        for _ in range(3):
            self.interpreter.interpret_silence(12.0, context, [], None)
        
        for _ in range(2):
            self.interpreter.interpret_silence(6.0, context, [], None)
        
        stats = self.interpreter.get_statistics()
        
        # STRICT assertions
        assert stats['counts']['explicit_teaching'] == 5, \
            f"Expected 5 explicit, got {stats['counts']['explicit_teaching']}"
        assert stats['counts']['should_know'] == 3, \
            f"Expected 3 should_know, got {stats['counts']['should_know']}"
        assert stats['counts']['figure_it_out'] == 2, \
            f"Expected 2 figure_it_out, got {stats['counts']['figure_it_out']}"
        assert stats['total'] == 10, \
            f"Expected total 10, got {stats['total']}"
    
    def test_context_aware_confidence_adjustment(self):
        """HARD: Confidence must adjust based on context history"""
        
        context = {'location': 0, 'energy_level': 'low', 'task': 'navigate'}
        
        # Create mock gap history with similar contexts
        class MockGap:
            def __init__(self, ctx):
                self.context = ctx
        
        similar_gaps = [
            MockGap({'location': 1, 'energy_level': 'low', 'task': 'navigate'}),
            MockGap({'location': 2, 'energy_level': 'low', 'task': 'navigate'}),
            MockGap({'location': 3, 'energy_level': 'low', 'task': 'navigate'}),
        ]
        
        # Test with no history
        _, conf_no_history = self.interpreter.interpret_silence(
            12.0, context, [], None
        )
        
        # Test with similar history
        _, conf_with_history = self.interpreter.interpret_silence(
            12.0, context, similar_gaps, None
        )
        
        # STRICT assertion: Confidence should be higher with history
        assert conf_with_history > conf_no_history, \
            f"Confidence with history ({conf_with_history}) should be > without ({conf_no_history})"
    
    def test_silence_never_returns_none(self):
        """HARD: Silence interpretation must NEVER return None"""
        
        context = {'location': 0, 'energy_level': 'low', 'task': 'navigate'}
        
        # Test extreme cases
        test_durations = [0.0, 0.1, 1.0, 5.0, 10.0, 15.0, 100.0]
        
        for duration in test_durations:
            silence_type, confidence = self.interpreter.interpret_silence(
                duration, context, [], None
            )
            
            assert silence_type is not None, \
                f"Silence type should never be None for duration {duration}"
            assert confidence is not None, \
                f"Confidence should never be None for duration {duration}"
            assert 0.0 <= confidence <= 1.0, \
                f"Confidence should be in [0, 1], got {confidence}"


class TestSilenceIntegrationHard:
    """HARD integration tests for silence in full system"""
    
    def test_silence_learning_end_to_end(self):
        """HARD: Full silence learning cycle must work"""
        
        # This test will be implemented when full system is integrated
        # For now, verify the interpreter works standalone
        
        interpreter = SilenceInterpreter()
        
        # Simulate 100 gaps with mixed responses
        explicit_count = 0
        silence_count = 0
        
        for i in range(100):
            if i % 2 == 0:
                # Explicit teaching
                response = {'action': np.random.randint(0, 3)}
            else:
                # Silence
                response = None
            
            context = {
                'location': i % 5,
                'energy_level': ['low', 'medium', 'high'][i % 3],
                'task': 'navigate'
            }
            
            duration = 12.0 if response is None else 0.0
            
            silence_type, _ = interpreter.interpret_silence(
                duration, context, [], response
            )
            
            if silence_type == SilenceType.EXPLICIT_TEACHING:
                explicit_count += 1
            else:
                silence_count += 1
        
        # STRICT assertions
        assert explicit_count == 50, \
            f"Expected 50 explicit, got {explicit_count}"
        assert silence_count == 50, \
            f"Expected 50 silence, got {silence_count}"
        
        stats = interpreter.get_statistics()
        assert stats['total'] == 100, \
            f"Expected 100 total, got {stats['total']}"


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])
