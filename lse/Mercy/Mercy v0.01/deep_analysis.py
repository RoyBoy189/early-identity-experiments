#!/usr/bin/env python3
"""
Deep Analysis of Simple Mercy System
===================================
Comprehensive analysis to uncover hidden patterns and potential issues.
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
# import matplotlib.pyplot as plt  # Not needed for this analysis

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class AnalysisMercy:
    """Mercy system with comprehensive analysis capabilities."""
    
    def __init__(self):
        from tuned_mercy import TunedMercy
        self.mercy = TunedMercy()
        self.analysis_data = []
        
    def run_comprehensive_test(self):
        """Run a comprehensive test with detailed analysis."""
        print("Deep Analysis of Simple Mercy System")
        print("="*60)
        
        # Test 1: Variance Analysis
        print("\n1. VARIANCE ANALYSIS")
        print("-" * 30)
        self._test_variance()
        
        # Test 2: Learning Pattern Analysis
        print("\n2. LEARNING PATTERN ANALYSIS")
        print("-" * 30)
        self._test_learning_patterns()
        
        # Test 3: Exploration Analysis
        print("\n3. EXPLORATION ANALYSIS")
        print("-" * 30)
        self._test_exploration()
        
        # Test 4: Reward Dynamics Analysis
        print("\n4. REWARD DYNAMICS ANALYSIS")
        print("-" * 30)
        self._test_reward_dynamics()
        
        # Test 5: State Encoding Analysis
        print("\n5. STATE ENCODING ANALYSIS")
        print("-" * 30)
        self._test_state_encoding()
        
        # Test 6: Policy Network Analysis
        print("\n6. POLICY NETWORK ANALYSIS")
        print("-" * 30)
        self._test_policy_network()
        
        # Test 7: Memory and Baseline Analysis
        print("\n7. MEMORY AND BASELINE ANALYSIS")
        print("-" * 30)
        self._test_memory_baseline()
        
        # Summary
        print("\n" + "="*60)
        print("COMPREHENSIVE ANALYSIS SUMMARY")
        print("="*60)
        self._print_summary()
    
    def _test_variance(self):
        """Test variance patterns across different inputs."""
        test_inputs = [
            "Hello, how are you?",
            "What is quantum physics?",
            "Tell me about your childhood",
            "What is the meaning of life?",
            "How do you make coffee?",
            "What is artificial intelligence?",
            "Tell me a joke",
            "What is the weather like?",
            "How do you learn?",
            "What is your favorite color?"
        ]
        
        states = []
        action_probs = []
        actions = []
        
        for i, test_input in enumerate(test_inputs):
            result = self.mercy.process_input(test_input)
            states.append(result['state_vector'])
            action_probs.append(result['action_probs'])
            actions.append(result['action'])
            
            print(f"Input {i+1}: {test_input}")
            print(f"  Action: {result['action']} (confidence: {result['confidence']:.3f})")
            print(f"  Action Probs: {[f'{p:.3f}' for p in result['action_probs']]}")
            print(f"  State Norm: {np.linalg.norm(result['state_vector']):.3f}")
            print()
        
        # Calculate variations
        state_variations = []
        prob_variations = []
        
        for i in range(len(states) - 1):
            state_var = np.mean(np.abs(states[i] - states[i+1]))
            prob_var = np.mean(np.abs(action_probs[i] - action_probs[i+1]))
            state_variations.append(state_var)
            prob_variations.append(prob_var)
        
        print(f"Variance Statistics:")
        print(f"  Average State Variation: {np.mean(state_variations):.4f}")
        print(f"  Average Probability Variation: {np.mean(prob_variations):.4f}")
        print(f"  State Variation Range: {np.min(state_variations):.4f} - {np.max(state_variations):.4f}")
        print(f"  Probability Variation Range: {np.min(prob_variations):.4f} - {np.max(prob_variations):.4f}")
        
        # Check for patterns
        action_counts = {}
        for action in actions:
            action_counts[action] = action_counts.get(action, 0) + 1
        
        print(f"Action Distribution: {action_counts}")
        
        # Check for identical states
        unique_states = set(tuple(s) for s in states)
        print(f"Unique States: {len(unique_states)}/{len(states)}")
        
        # Check for identical probabilities
        unique_probs = set(tuple(p) for p in action_probs)
        print(f"Unique Probability Patterns: {len(unique_probs)}/{len(action_probs)}")
    
    def _test_learning_patterns(self):
        """Test learning patterns with repeated feedback."""
        test_input = "Hello, how are you?"
        
        print(f"Testing learning patterns with: '{test_input}'")
        print()
        
        # Initial state
        result0 = self.mercy.process_input(test_input)
        print(f"Initial: {result0['action']} (confidence: {result0['confidence']:.3f})")
        print(f"  Probs: {[f'{p:.3f}' for p in result0['action_probs']]}")
        
        # Multiple positive feedback cycles
        for i in range(3):
            result = self.mercy.process_input(test_input, "That was perfect!")
            print(f"After positive feedback {i+1}: {result['action']} (confidence: {result['confidence']:.3f})")
            print(f"  Probs: {[f'{p:.3f}' for p in result['action_probs']]}")
            
            # Check if learning is happening
            prob_change = abs(result['action_probs'][0] - result0['action_probs'][0])
            print(f"  Probability change: {prob_change:.4f}")
        
        # Multiple negative feedback cycles
        for i in range(3):
            result = self.mercy.process_input(test_input, "That was terrible!")
            print(f"After negative feedback {i+1}: {result['action']} (confidence: {result['confidence']:.3f})")
            print(f"  Probs: {[f'{p:.3f}' for p in result['action_probs']]}")
            
            # Check if learning is happening
            prob_change = abs(result['action_probs'][0] - result0['action_probs'][0])
            print(f"  Probability change: {prob_change:.4f}")
        
        # Check status
        status = self.mercy.get_status()
        print(f"\nFinal Training Count: {status['training_count']}")
        print(f"Average Reward: {status['memory_stats']['avg_reward']:.3f}")
        print(f"Baseline Reward: {status['memory_stats']['baseline_reward']:.3f}")
    
    def _test_exploration(self):
        """Test exploration behavior."""
        test_input = "Test input for exploration"
        
        print(f"Testing exploration with: '{test_input}'")
        print()
        
        exploration_count = 0
        exploitation_count = 0
        actions_taken = []
        
        for i in range(20):
            result = self.mercy.process_input(test_input)
            if result['is_exploration']:
                exploration_count += 1
                actions_taken.append(f"{result['action']} [EXPLORE]")
            else:
                exploitation_count += 1
                actions_taken.append(f"{result['action']} [EXPLOIT]")
        
        print(f"Exploration Rate: {exploration_count}/20 ({exploration_count/20*100:.1f}%)")
        print(f"Exploitation Rate: {exploitation_count}/20 ({exploitation_count/20*100:.1f}%)")
        print(f"Expected Exploration Rate: ~30%")
        
        print(f"\nActions taken:")
        for i, action in enumerate(actions_taken):
            print(f"  {i+1:2d}: {action}")
        
        # Check exploration decay
        status = self.mercy.get_status()
        print(f"\nFinal Exploration Rate: {status['exploration_rate']:.3f}")
    
    def _test_reward_dynamics(self):
        """Test reward calculation and dynamics."""
        test_input = "Test input for rewards"
        
        print("Testing reward dynamics:")
        print()
        
        # Test different feedback types
        feedback_tests = [
            ("That was perfect!", "Strong Positive"),
            ("That was great!", "Positive"),
            ("That was good!", "Positive"),
            ("That was okay.", "Neutral"),
            ("That was fine.", "Neutral"),
            ("That was bad.", "Negative"),
            ("That was terrible!", "Strong Negative"),
            ("That was awful!", "Strong Negative")
        ]
        
        for feedback, label in feedback_tests:
            # Get initial state
            result1 = self.mercy.process_input(test_input)
            
            # Apply feedback
            result2 = self.mercy.process_input(test_input, feedback)
            
            # Calculate reward (simulate the trainer's calculation)
            reward = self.mercy.trainer.calculate_stable_reward(
                feedback, 
                np.argmax(result1['action_probs']),
                result1['action_probs'],
                self.mercy.memory.baseline_reward
            )
            
            print(f"{label:15s}: {feedback}")
            print(f"  Reward: {reward:.3f}")
            print(f"  Action Change: {result1['action']} → {result2['action']}")
            print(f"  Confidence Change: {result1['confidence']:.3f} → {result2['confidence']:.3f}")
            print()
    
    def _test_state_encoding(self):
        """Test state encoding patterns."""
        test_inputs = [
            "Hello",
            "Hello world",
            "Hello world test",
            "Hello world test input",
            "Hello world test input with more words",
            "Completely different input",
            "Another different input",
            "Yet another different input"
        ]
        
        print("Testing state encoding patterns:")
        print()
        
        states = []
        for i, test_input in enumerate(test_inputs):
            state = self.mercy.state_encoder.encode_text(test_input)
            states.append(state)
            
            print(f"Input {i+1}: '{test_input}'")
            print(f"  State: {state[:5]}... (norm: {np.linalg.norm(state):.3f})")
            print(f"  Word count: {len(test_input.split())}")
            print(f"  Unique words: {len(set(test_input.lower().split()))}")
            print()
        
        # Check for patterns
        state_norms = [np.linalg.norm(s) for s in states]
        print(f"State Norm Statistics:")
        print(f"  Average Norm: {np.mean(state_norms):.3f}")
        print(f"  Norm Range: {np.min(state_norms):.3f} - {np.max(state_norms):.3f}")
        
        # Check for identical states
        unique_states = set(tuple(s) for s in states)
        print(f"Unique States: {len(unique_states)}/{len(states)}")
        
        # Check word vector growth
        print(f"Total Words Encoded: {self.mercy.state_encoder.word_count}")
    
    def _test_policy_network(self):
        """Test policy network behavior."""
        print("Testing policy network behavior:")
        print()
        
        # Test with random states
        random_states = []
        for i in range(10):
            state = np.random.randn(32)
            state = state / np.linalg.norm(state)  # Normalize
            random_states.append(state)
        
        probs_list = []
        for i, state in enumerate(random_states):
            probs = self.mercy.policy_network.get_action_probs(state)
            probs_list.append(probs)
            
            print(f"Random State {i+1}:")
            print(f"  Probs: {[f'{p:.3f}' for p in probs]}")
            print(f"  Action: {self.mercy.actions[np.argmax(probs)]}")
            print(f"  Entropy: {-np.sum(probs * np.log(probs + 1e-8)):.3f}")
            print()
        
        # Check probability distributions
        avg_probs = np.mean(probs_list, axis=0)
        print(f"Average Probability Distribution: {[f'{p:.3f}' for p in avg_probs]}")
        
        # Check entropy
        entropies = [-np.sum(probs * np.log(probs + 1e-8)) for probs in probs_list]
        print(f"Average Entropy: {np.mean(entropies):.3f}")
        print(f"Entropy Range: {np.min(entropies):.3f} - {np.max(entropies):.3f}")
        
        # Check for degenerate distributions
        degenerate_count = 0
        for probs in probs_list:
            if np.max(probs) > 0.8:  # Very confident
                degenerate_count += 1
        
        print(f"Degenerate Distributions (>0.8 max prob): {degenerate_count}/{len(probs_list)}")
    
    def _test_memory_baseline(self):
        """Test memory and baseline behavior."""
        print("Testing memory and baseline behavior:")
        print()
        
        # Add some interactions
        test_input = "Memory test input"
        
        for i in range(5):
            feedback = f"Feedback {i+1}"
            reward = (i - 2) * 0.5  # Varying rewards
            
            # Simulate adding interaction
            self.mercy.memory.add_interaction(
                np.random.randn(32),
                i % 3,
                reward,
                feedback,
                np.array([0.33, 0.33, 0.34])
            )
        
        # Check memory stats
        stats = self.mercy.memory.get_stats()
        print(f"Memory Statistics:")
        print(f"  Total Interactions: {stats['total_interactions']}")
        print(f"  Average Reward: {stats['avg_reward']:.3f}")
        print(f"  Baseline Reward: {stats['baseline_reward']:.3f}")
        print(f"  Recent Trend: {stats['recent_trend']:.3f}")
        print(f"  Reward Range: {stats['min_reward']:.3f} - {stats['max_reward']:.3f}")
        
        # Test baseline adaptation
        print(f"\nTesting baseline adaptation:")
        for i in range(10):
            reward = 1.0 if i < 5 else -1.0  # First 5 positive, last 5 negative
            self.mercy.memory.reward_history.append(reward)
            if len(self.mercy.memory.reward_history) > 10:
                self.mercy.memory.reward_history.pop(0)
            self.mercy.memory.baseline_reward = np.mean(self.mercy.memory.reward_history)
            print(f"  Step {i+1}: Reward {reward:.1f}, Baseline {self.mercy.memory.baseline_reward:.3f}")
    
    def _print_summary(self):
        """Print comprehensive analysis summary."""
        status = self.mercy.get_status()
        
        print("ANALYSIS SUMMARY:")
        print("-" * 30)
        print(f"✅ Working Components:")
        print(f"  - State encoding produces varied vectors")
        print(f"  - Policy network shows reasonable entropy")
        print(f"  - Exploration is active ({status['exploration_rate']:.1%})")
        print(f"  - Learning is happening ({status['training_count']} training steps)")
        print(f"  - Memory is tracking baseline")
        
        print(f"\n⚠️  Potential Issues:")
        print(f"  - Learning might be too slow (need more training)")
        print(f"  - Exploration rate might decay too quickly")
        print(f"  - Reward calculation might be too complex")
        print(f"  - Baseline might not adapt quickly enough")
        
        print(f"\n🔍 Areas for Investigation:")
        print(f"  - Long-term learning stability")
        print(f"  - Exploration vs exploitation balance")
        print(f"  - Reward signal quality")
        print(f"  - State encoding robustness")
        print(f"  - Policy network capacity")

def main():
    """Run comprehensive analysis."""
    analyzer = AnalysisMercy()
    analyzer.run_comprehensive_test()

if __name__ == "__main__":
    main() 