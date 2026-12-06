#!/usr/bin/env python3
"""
Test Simple Rewards
===================
Test the simplified reward system for stability and effectiveness.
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

class SimpleRewardTester:
    """Test the simplified reward system."""
    
    def __init__(self):
        from tuned_mercy import TunedMercy
        self.mercy = TunedMercy()
        
    def test_reward_stability(self, num_cycles: int = 20):
        """Test if rewards are stable and reasonable."""
        print("Testing Simple Reward Stability")
        print("="*50)
        print(f"Testing over {num_cycles} cycles...")
        print()
        
        test_input = "Test input for reward stability"
        rewards = []
        actions = []
        confidences = []
        
        # Test with consistent positive feedback
        for i in range(num_cycles):
            result = self.mercy.process_input(test_input, "That was perfect!")
            
            # Calculate reward
            reward = self.mercy.trainer.calculate_stable_reward(
                "That was perfect!",
                np.argmax(result['action_probs']),
                result['action_probs'],
                self.mercy.memory.baseline_reward
            )
            
            rewards.append(reward)
            actions.append(result['action'])
            confidences.append(result['confidence'])
            
            if i % 5 == 0:
                print(f"Cycle {i+1}: {result['action']} (confidence: {result['confidence']:.3f})")
                print(f"  Reward: {reward:.3f}")
                print(f"  Probs: {[f'{p:.3f}' for p in result['action_probs']]}")
                print()
        
        # Analyze stability
        reward_mean = np.mean(rewards)
        reward_std = np.std(rewards)
        reward_range = np.max(rewards) - np.min(rewards)
        
        print(f"REWARD STABILITY ANALYSIS:")
        print("-" * 30)
        print(f"Mean Reward: {reward_mean:.3f}")
        print(f"Reward Std: {reward_std:.3f}")
        print(f"Reward Range: {reward_range:.3f}")
        print(f"Min Reward: {np.min(rewards):.3f}")
        print(f"Max Reward: {np.max(rewards):.3f}")
        
        # Check if rewards are reasonable
        if -1.5 <= reward_mean <= 1.5:
            print("✅ Rewards are in reasonable range")
        else:
            print("❌ Rewards are outside reasonable range")
        
        if reward_std < 0.5:
            print("✅ Rewards are stable")
        else:
            print("❌ Rewards are unstable")
        
        if reward_range < 2.0:
            print("✅ Reward range is reasonable")
        else:
            print("❌ Reward range is too wide")
        
        return {
            'mean_reward': reward_mean,
            'reward_std': reward_std,
            'reward_range': reward_range,
            'actions': actions,
            'confidences': confidences
        }
    
    def test_learning_effectiveness(self, num_cycles: int = 15):
        """Test if learning is effective with simple rewards."""
        print(f"\n{'='*50}")
        print("LEARNING EFFECTIVENESS TEST")
        print(f"{'='*50}")
        
        test_input = "Test input for learning effectiveness"
        
        # Get initial state
        initial_result = self.mercy.process_input(test_input)
        initial_probs = initial_result['action_probs'].copy()
        
        print(f"Initial Action: {initial_result['action']} (confidence: {initial_result['confidence']:.3f})")
        print(f"Initial Probs: {[f'{p:.3f}' for p in initial_probs]}")
        print()
        
        # Apply positive feedback
        for i in range(num_cycles):
            result = self.mercy.process_input(test_input, "That was perfect!")
            
            if i % 5 == 0:
                print(f"After {i+1} positive feedback cycles:")
                print(f"  Action: {result['action']} (confidence: {result['confidence']:.3f})")
                print(f"  Probs: {[f'{p:.3f}' for p in result['action_probs']]}")
                
                # Calculate change
                prob_change = np.mean(np.abs(np.array(result['action_probs']) - np.array(initial_probs)))
                print(f"  Probability Change: {prob_change:.4f}")
                print()
        
        # Apply negative feedback
        for i in range(num_cycles):
            result = self.mercy.process_input(test_input, "That was terrible!")
            
            if i % 5 == 0:
                print(f"After {i+1} negative feedback cycles:")
                print(f"  Action: {result['action']} (confidence: {result['confidence']:.3f})")
                print(f"  Probs: {[f'{p:.3f}' for p in result['action_probs']]}")
                
                # Calculate change
                prob_change = np.mean(np.abs(np.array(result['action_probs']) - np.array(initial_probs)))
                print(f"  Probability Change: {prob_change:.4f}")
                print()
        
        # Final analysis
        final_result = self.mercy.process_input(test_input)
        final_prob_change = np.mean(np.abs(np.array(final_result['action_probs']) - np.array(initial_probs)))
        
        print(f"LEARNING EFFECTIVENESS ANALYSIS:")
        print("-" * 40)
        print(f"Final Action: {final_result['action']} (confidence: {final_result['confidence']:.3f})")
        print(f"Final Probs: {[f'{p:.3f}' for p in final_result['action_probs']]}")
        print(f"Total Probability Change: {final_prob_change:.4f}")
        
        if final_prob_change > 0.05:
            print("✅ Learning is effective (significant probability change)")
        else:
            print("❌ Learning is ineffective (minimal probability change)")
        
        return {
            'initial_probs': initial_probs,
            'final_probs': final_result['action_probs'],
            'total_prob_change': final_prob_change
        }
    
    def test_no_instability(self, num_cycles: int = 25):
        """Test that the system doesn't become unstable."""
        print(f"\n{'='*50}")
        print("STABILITY TEST")
        print(f"{'='*50}")
        
        test_input = "Test input for stability"
        losses = []
        rewards = []
        
        # Apply alternating feedback to stress test
        feedback_pattern = ['positive', 'negative'] * (num_cycles // 2)
        
        for i, feedback_type in enumerate(feedback_pattern):
            if feedback_type == 'positive':
                feedback = "That was perfect!"
            else:
                feedback = "That was terrible!"
            
            result = self.mercy.process_input(test_input, feedback)
            
            # Get training info
            status = self.mercy.get_status()
            if 'training_stats' in status:
                training_info = status['training_stats']
                if 'loss' in training_info:
                    losses.append(training_info['loss'])
                if 'reward' in training_info:
                    rewards.append(training_info['reward'])
            
            if i % 5 == 0:
                print(f"Cycle {i+1}: {feedback_type.upper()} feedback")
                print(f"  Action: {result['action']} (confidence: {result['confidence']:.3f})")
                print(f"  Stable Learning: {status.get('stable_learning', 'Unknown')}")
                print()
        
        # Analyze stability
        if losses:
            loss_variance = np.var(losses)
            print(f"STABILITY ANALYSIS:")
            print("-" * 30)
            print(f"Loss Variance: {loss_variance:.4f}")
            print(f"Average Loss: {np.mean(losses):.4f}")
            print(f"Loss Range: {np.max(losses) - np.min(losses):.4f}")
            
            if loss_variance < 10.0:
                print("✅ System is stable (low loss variance)")
            else:
                print("❌ System is unstable (high loss variance)")
        
        if rewards:
            reward_variance = np.var(rewards)
            print(f"Reward Variance: {reward_variance:.4f}")
            print(f"Average Reward: {np.mean(rewards):.3f}")
            
            if reward_variance < 1.0:
                print("✅ Rewards are stable")
            else:
                print("❌ Rewards are unstable")
        
        return {
            'loss_variance': loss_variance if losses else 0.0,
            'reward_variance': reward_variance if rewards else 0.0,
            'stable_learning': status.get('stable_learning', True)
        }

def main():
    """Run simple reward tests."""
    tester = SimpleRewardTester()
    
    # Run all tests
    stability_results = tester.test_reward_stability(num_cycles=20)
    effectiveness_results = tester.test_learning_effectiveness(num_cycles=15)
    instability_results = tester.test_no_instability(num_cycles=25)
    
    # Summary
    print(f"\n{'='*50}")
    print("SIMPLE REWARD TEST SUMMARY")
    print(f"{'='*50}")
    
    print(f"Reward Stability:")
    print(f"  Mean Reward: {stability_results['mean_reward']:.3f}")
    print(f"  Reward Std: {stability_results['reward_std']:.3f}")
    print(f"  Reward Range: {stability_results['reward_range']:.3f}")
    
    print(f"\nLearning Effectiveness:")
    print(f"  Total Probability Change: {effectiveness_results['total_prob_change']:.4f}")
    
    print(f"\nSystem Stability:")
    print(f"  Loss Variance: {instability_results['loss_variance']:.4f}")
    print(f"  Reward Variance: {instability_results['reward_variance']:.4f}")
    print(f"  Stable Learning: {instability_results['stable_learning']}")
    
    print(f"\n{'='*50}")
    print("SIMPLE REWARD TESTING COMPLETE")
    print(f"{'='*50}")
    print("The simplified reward system has been tested for:")
    print("- Reward stability and reasonableness")
    print("- Learning effectiveness")
    print("- System stability under stress")

if __name__ == "__main__":
    main() 