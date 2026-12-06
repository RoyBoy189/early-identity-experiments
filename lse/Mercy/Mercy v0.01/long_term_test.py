#!/usr/bin/env python3
"""
Long-Term Learning Test for Tuned Mercy System
==============================================
Test how the system learns and adapts over extended periods.
"""

import torch
import torch.nn as nn
import torch.optim as optim
import numpy as np
import logging
from typing import Dict, List, Tuple, Optional
import json
from datetime import datetime
import random
import time

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class LongTermTester:
    """Test long-term learning capabilities of the tuned Mercy system."""
    
    def __init__(self):
        from tuned_mercy import TunedMercy
        self.mercy = TunedMercy()
        self.test_results = []
        self.learning_trends = []
        
    def run_long_term_test(self, num_cycles: int = 50):
        """Run a long-term learning test."""
        print("Long-Term Learning Test for Tuned Mercy System")
        print("="*60)
        print(f"Testing over {num_cycles} learning cycles...")
        print()
        
        # Test scenarios
        test_scenarios = [
            {
                'name': 'Consistent Positive Feedback',
                'input': 'Hello, how are you?',
                'feedback_pattern': ['positive'] * 10,
                'expected_behavior': 'Should learn to prefer the action that gets positive feedback'
            },
            {
                'name': 'Consistent Negative Feedback', 
                'input': 'What is quantum physics?',
                'feedback_pattern': ['negative'] * 10,
                'expected_behavior': 'Should learn to avoid the action that gets negative feedback'
            },
            {
                'name': 'Mixed Feedback Pattern',
                'input': 'Tell me about your childhood',
                'feedback_pattern': ['positive', 'negative', 'positive', 'negative', 'positive'],
                'expected_behavior': 'Should show some adaptation but may oscillate'
            },
            {
                'name': 'Learning Reversal',
                'input': 'What is the meaning of life?',
                'feedback_pattern': ['positive'] * 5 + ['negative'] * 5,
                'expected_behavior': 'Should learn positive, then unlearn and learn negative'
            }
        ]
        
        # Run each scenario
        for scenario in test_scenarios:
            print(f"\n{'='*60}")
            print(f"SCENARIO: {scenario['name']}")
            print(f"Expected: {scenario['expected_behavior']}")
            print(f"{'='*60}")
            
            self._run_scenario(scenario, num_cycles)
        
        # Analyze overall trends
        print(f"\n{'='*60}")
        print("LONG-TERM LEARNING ANALYSIS")
        print(f"{'='*60}")
        self._analyze_long_term_trends()
        
        return self.test_results
    
    def _run_scenario(self, scenario: Dict, num_cycles: int):
        """Run a specific learning scenario."""
        test_input = scenario['input']
        feedback_pattern = scenario['feedback_pattern']
        
        print(f"\nInput: '{test_input}'")
        print(f"Feedback Pattern: {feedback_pattern}")
        print()
        
        # Track learning progress
        actions_taken = []
        confidences = []
        exploration_rates = []
        training_counts = []
        rewards_received = []
        
        # Initial state
        result = self.mercy.process_input(test_input)
        actions_taken.append(result['action'])
        confidences.append(result['confidence'])
        
        print(f"Initial Action: {result['action']} (confidence: {result['confidence']:.3f})")
        print(f"Initial Probs: {[f'{p:.3f}' for p in result['action_probs']]}")
        print()
        
        # Apply feedback pattern
        for i, feedback_type in enumerate(feedback_pattern):
            # Generate appropriate feedback
            if feedback_type == 'positive':
                feedback = "That was perfect! Great response!"
                expected_reward = 1.5
            elif feedback_type == 'negative':
                feedback = "That was terrible! Wrong approach!"
                expected_reward = -1.5
            else:
                feedback = "That was okay."
                expected_reward = 0.0
            
            # Process with feedback
            result = self.mercy.process_input(test_input, feedback)
            
            # Record metrics
            actions_taken.append(result['action'])
            confidences.append(result['confidence'])
            
            status = self.mercy.get_status()
            exploration_rates.append(status['exploration_rate'])
            training_counts.append(status['training_count'])
            
            # Calculate actual reward
            actual_reward = self.mercy.trainer.calculate_stable_reward(
                feedback,
                np.argmax(result['action_probs']),
                result['action_probs'],
                self.mercy.memory.baseline_reward
            )
            rewards_received.append(actual_reward)
            
            print(f"Cycle {i+1}: {feedback_type.upper()} feedback")
            print(f"  Action: {result['action']} (confidence: {result['confidence']:.3f})")
            print(f"  Probs: {[f'{p:.3f}' for p in result['action_probs']]}")
            print(f"  Expected Reward: {expected_reward:.1f}, Actual: {actual_reward:.3f}")
            print(f"  Exploration Rate: {status['exploration_rate']:.3f}")
            print(f"  Training Count: {status['training_count']}")
            print(f"  Stable Learning: {status['stable_learning']}")
            print()
        
        # Analyze scenario results
        self._analyze_scenario_results(scenario, actions_taken, confidences, 
                                     exploration_rates, training_counts, rewards_received)
    
    def _analyze_scenario_results(self, scenario: Dict, actions_taken: List[str], 
                                 confidences: List[float], exploration_rates: List[float],
                                 training_counts: List[int], rewards_received: List[float]):
        """Analyze results for a specific scenario."""
        print(f"SCENARIO ANALYSIS: {scenario['name']}")
        print("-" * 40)
        
        # Action adaptation analysis
        action_changes = []
        for i in range(1, len(actions_taken)):
            if actions_taken[i] != actions_taken[i-1]:
                action_changes.append(i)
        
        print(f"Action Changes: {len(action_changes)} times")
        if action_changes:
            print(f"  Changes at cycles: {action_changes}")
        
        # Confidence trend analysis
        confidence_trend = np.polyfit(range(len(confidences)), confidences, 1)[0]
        print(f"Confidence Trend: {confidence_trend:.4f} (positive = increasing confidence)")
        
        # Exploration stability
        exploration_variance = np.var(exploration_rates)
        print(f"Exploration Stability: {exploration_variance:.4f} (lower = more stable)")
        
        # Learning effectiveness
        avg_reward = np.mean(rewards_received)
        reward_trend = np.polyfit(range(len(rewards_received)), rewards_received, 1)[0]
        print(f"Average Reward: {avg_reward:.3f}")
        print(f"Reward Trend: {reward_trend:.4f} (positive = improving performance)")
        
        # Learning stability
        final_status = self.mercy.get_status()
        print(f"Final Training Count: {final_status['training_count']}")
        print(f"Final Exploration Rate: {final_status['exploration_rate']:.3f}")
        print(f"Stable Learning: {final_status['stable_learning']}")
        
        # Store results
        scenario_result = {
            'name': scenario['name'],
            'action_changes': len(action_changes),
            'confidence_trend': confidence_trend,
            'exploration_stability': exploration_variance,
            'avg_reward': avg_reward,
            'reward_trend': reward_trend,
            'final_training_count': final_status['training_count'],
            'final_exploration_rate': final_status['exploration_rate'],
            'stable_learning': final_status['stable_learning']
        }
        self.test_results.append(scenario_result)
        
        print()
    
    def _analyze_long_term_trends(self):
        """Analyze overall long-term learning trends."""
        print("OVERALL LONG-TERM TRENDS:")
        print("-" * 30)
        
        if not self.test_results:
            print("No test results to analyze.")
            return
        
        # Aggregate metrics
        total_action_changes = sum(r['action_changes'] for r in self.test_results)
        avg_confidence_trend = np.mean([r['confidence_trend'] for r in self.test_results])
        avg_exploration_stability = np.mean([r['exploration_stability'] for r in self.test_results])
        avg_reward = np.mean([r['avg_reward'] for r in self.test_results])
        avg_reward_trend = np.mean([r['reward_trend'] for r in self.test_results])
        
        print(f"Total Action Changes: {total_action_changes}")
        print(f"Average Confidence Trend: {avg_confidence_trend:.4f}")
        print(f"Average Exploration Stability: {avg_exploration_stability:.4f}")
        print(f"Average Reward: {avg_reward:.3f}")
        print(f"Average Reward Trend: {avg_reward_trend:.4f}")
        
        # Learning effectiveness assessment
        print(f"\nLEARNING EFFECTIVENESS ASSESSMENT:")
        print("-" * 40)
        
        if avg_confidence_trend > 0.01:
            print("✅ Confidence is increasing over time")
        elif avg_confidence_trend < -0.01:
            print("❌ Confidence is decreasing over time")
        else:
            print("⚠️  Confidence is stable (no clear trend)")
        
        if avg_reward_trend > 0.1:
            print("✅ Performance is improving over time")
        elif avg_reward_trend < -0.1:
            print("❌ Performance is degrading over time")
        else:
            print("⚠️  Performance is stable (no clear trend)")
        
        if avg_exploration_stability < 0.01:
            print("✅ Exploration is stable")
        else:
            print("⚠️  Exploration shows some instability")
        
        # Stability assessment
        stable_scenarios = sum(1 for r in self.test_results if r['stable_learning'])
        print(f"Stable Learning Scenarios: {stable_scenarios}/{len(self.test_results)}")
        
        if stable_scenarios == len(self.test_results):
            print("✅ All scenarios maintained stable learning")
        elif stable_scenarios > len(self.test_results) * 0.7:
            print("✅ Most scenarios maintained stable learning")
        else:
            print("❌ Many scenarios showed unstable learning")
        
        # Action adaptation assessment
        if total_action_changes > len(self.test_results) * 2:
            print("✅ System shows good action adaptation")
        elif total_action_changes > len(self.test_results):
            print("⚠️  System shows moderate action adaptation")
        else:
            print("❌ System shows limited action adaptation")
    
    def test_learning_persistence(self, num_cycles: int = 20):
        """Test if learning persists over time."""
        print(f"\n{'='*60}")
        print("LEARNING PERSISTENCE TEST")
        print(f"{'='*60}")
        
        test_input = "Test input for persistence"
        
        # Phase 1: Learn positive feedback
        print("Phase 1: Learning positive feedback...")
        for i in range(num_cycles // 2):
            result = self.mercy.process_input(test_input, "That was perfect!")
            if i % 5 == 0:
                print(f"  Cycle {i+1}: {result['action']} (confidence: {result['confidence']:.3f})")
        
        # Record state after positive learning
        positive_result = self.mercy.process_input(test_input)
        print(f"After positive learning: {positive_result['action']} (confidence: {positive_result['confidence']:.3f})")
        
        # Phase 2: Learn negative feedback
        print("\nPhase 2: Learning negative feedback...")
        for i in range(num_cycles // 2):
            result = self.mercy.process_input(test_input, "That was terrible!")
            if i % 5 == 0:
                print(f"  Cycle {i+1}: {result['action']} (confidence: {result['confidence']:.3f})")
        
        # Record state after negative learning
        negative_result = self.mercy.process_input(test_input)
        print(f"After negative learning: {negative_result['action']} (confidence: {negative_result['confidence']:.3f})")
        
        # Analyze persistence
        print(f"\nPERSISTENCE ANALYSIS:")
        print("-" * 30)
        
        action_persistence = positive_result['action'] != negative_result['action']
        confidence_change = abs(positive_result['confidence'] - negative_result['confidence'])
        
        print(f"Action Changed: {action_persistence}")
        print(f"Confidence Change: {confidence_change:.3f}")
        
        if action_persistence:
            print("✅ Learning shows good persistence (action changed)")
        else:
            print("❌ Learning shows poor persistence (action unchanged)")
        
        if confidence_change > 0.1:
            print("✅ Learning shows good persistence (confidence changed significantly)")
        else:
            print("❌ Learning shows poor persistence (confidence changed little)")
    
    def test_exploration_adaptation(self, num_cycles: int = 30):
        """Test how exploration adapts over time."""
        print(f"\n{'='*60}")
        print("EXPLORATION ADAPTATION TEST")
        print(f"{'='*60}")
        
        test_input = "Exploration test input"
        exploration_rates = []
        actions_taken = []
        
        for i in range(num_cycles):
            result = self.mercy.process_input(test_input)
            exploration_rates.append(result['is_exploration'])
            actions_taken.append(result['action'])
            
            if i % 5 == 0:
                status = self.mercy.get_status()
                print(f"Cycle {i+1}: {result['action']} (exploration: {result['is_exploration']})")
                print(f"  Exploration Rate: {status['exploration_rate']:.3f}")
        
        # Analyze exploration adaptation
        exploration_count = sum(exploration_rates)
        exploration_percentage = exploration_count / len(exploration_rates) * 100
        
        print(f"\nEXPLORATION ANALYSIS:")
        print("-" * 30)
        print(f"Exploration Percentage: {exploration_percentage:.1f}%")
        print(f"Expected Range: 15-40%")
        
        if 15 <= exploration_percentage <= 40:
            print("✅ Exploration rate is in healthy range")
        else:
            print("⚠️  Exploration rate is outside expected range")
        
        # Check for exploration decay
        first_half = np.mean(exploration_rates[:len(exploration_rates)//2])
        second_half = np.mean(exploration_rates[len(exploration_rates)//2:])
        decay_rate = first_half - second_half
        
        print(f"Exploration Decay: {decay_rate:.3f}")
        if decay_rate < 0.1:
            print("✅ Exploration decay is minimal")
        else:
            print("⚠️  Exploration decay is significant")

def main():
    """Run long-term learning tests."""
    tester = LongTermTester()
    
    # Run comprehensive long-term test
    results = tester.run_long_term_test(num_cycles=30)
    
    # Run additional specific tests
    tester.test_learning_persistence(num_cycles=20)
    tester.test_exploration_adaptation(num_cycles=30)
    
    print(f"\n{'='*60}")
    print("LONG-TERM TESTING COMPLETE")
    print(f"{'='*60}")
    print("The system has been tested for:")
    print("- Learning stability over multiple scenarios")
    print("- Action adaptation to feedback")
    print("- Exploration behavior over time")
    print("- Learning persistence and retention")
    print("- Overall performance trends")

if __name__ == "__main__":
    main() 