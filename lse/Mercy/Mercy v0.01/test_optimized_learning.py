#!/usr/bin/env python3
"""
Test Optimized Learning Persistence
===================================
Test the improvements made to learning persistence and confidence growth.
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

class OptimizedLearningTester:
    """Test the optimized learning system for persistence and confidence growth."""
    
    def __init__(self):
        from tuned_mercy import TunedMercy
        self.mercy = TunedMercy()
        self.test_results = []
        
    def test_learning_persistence(self, num_cycles: int = 30):
        """Test if learning persists more effectively."""
        print("Testing Optimized Learning Persistence")
        print("="*60)
        print(f"Testing over {num_cycles} learning cycles...")
        print()
        
        test_input = "Test input for persistence"
        
        # Phase 1: Learn positive feedback
        print("Phase 1: Learning positive feedback...")
        positive_actions = []
        positive_confidences = []
        
        for i in range(num_cycles // 2):
            result = self.mercy.process_input(test_input, "That was perfect! Excellent response!")
            positive_actions.append(result['action'])
            positive_confidences.append(result['confidence'])
            
            if i % 5 == 0:
                print(f"  Cycle {i+1}: {result['action']} (confidence: {result['confidence']:.3f})")
                print(f"    Probs: {[f'{p:.3f}' for p in result['action_probs']]}")
        
        # Record state after positive learning
        positive_result = self.mercy.process_input(test_input)
        print(f"After positive learning: {positive_result['action']} (confidence: {positive_result['confidence']:.3f})")
        print(f"  Final Probs: {[f'{p:.3f}' for p in positive_result['action_probs']]}")
        
        # Phase 2: Learn negative feedback
        print("\nPhase 2: Learning negative feedback...")
        negative_actions = []
        negative_confidences = []
        
        for i in range(num_cycles // 2):
            result = self.mercy.process_input(test_input, "That was terrible! Wrong approach!")
            negative_actions.append(result['action'])
            negative_confidences.append(result['confidence'])
            
            if i % 5 == 0:
                print(f"  Cycle {i+1}: {result['action']} (confidence: {result['confidence']:.3f})")
                print(f"    Probs: {[f'{p:.3f}' for p in result['action_probs']]}")
        
        # Record state after negative learning
        negative_result = self.mercy.process_input(test_input)
        print(f"After negative learning: {negative_result['action']} (confidence: {negative_result['confidence']:.3f})")
        print(f"  Final Probs: {[f'{p:.3f}' for p in negative_result['action_probs']]}")
        
        # Analyze persistence
        print(f"\nPERSISTENCE ANALYSIS:")
        print("-" * 30)
        
        action_persistence = positive_result['action'] != negative_result['action']
        confidence_change = abs(positive_result['confidence'] - negative_result['confidence'])
        prob_change = np.mean(np.abs(np.array(positive_result['action_probs']) - np.array(negative_result['action_probs'])))
        
        print(f"Action Changed: {action_persistence}")
        print(f"Confidence Change: {confidence_change:.3f}")
        print(f"Probability Change: {prob_change:.3f}")
        
        # Enhanced persistence metrics
        positive_confidence_trend = np.polyfit(range(len(positive_confidences)), positive_confidences, 1)[0]
        negative_confidence_trend = np.polyfit(range(len(negative_confidences)), negative_confidences, 1)[0]
        
        print(f"Positive Learning Trend: {positive_confidence_trend:.4f}")
        print(f"Negative Learning Trend: {negative_confidence_trend:.4f}")
        
        # Assessment
        if action_persistence:
            print("✅ Learning shows good persistence (action changed)")
        else:
            print("❌ Learning shows poor persistence (action unchanged)")
        
        if confidence_change > 0.15:  # Increased threshold
            print("✅ Learning shows good persistence (confidence changed significantly)")
        else:
            print("❌ Learning shows poor persistence (confidence changed little)")
        
        if prob_change > 0.05:  # New metric
            print("✅ Learning shows good persistence (probabilities changed significantly)")
        else:
            print("❌ Learning shows poor persistence (probabilities changed little)")
        
        return {
            'action_persistence': action_persistence,
            'confidence_change': confidence_change,
            'prob_change': prob_change,
            'positive_trend': positive_confidence_trend,
            'negative_trend': negative_confidence_trend
        }
    
    def test_confidence_growth(self, num_cycles: int = 20):
        """Test if confidence grows more effectively."""
        print(f"\n{'='*60}")
        print("CONFIDENCE GROWTH TEST")
        print(f"{'='*60}")
        
        test_input = "Test input for confidence growth"
        confidences = []
        actions = []
        
        # Apply consistent positive feedback
        for i in range(num_cycles):
            result = self.mercy.process_input(test_input, "That was perfect! Amazing response!")
            confidences.append(result['confidence'])
            actions.append(result['action'])
            
            if i % 5 == 0:
                print(f"Cycle {i+1}: {result['action']} (confidence: {result['confidence']:.3f})")
                print(f"  Probs: {[f'{p:.3f}' for p in result['action_probs']]}")
        
        # Analyze confidence growth
        confidence_trend = np.polyfit(range(len(confidences)), confidences, 1)[0]
        confidence_variance = np.var(confidences)
        final_confidence = confidences[-1]
        initial_confidence = confidences[0]
        confidence_growth = final_confidence - initial_confidence
        
        print(f"\nCONFIDENCE ANALYSIS:")
        print("-" * 30)
        print(f"Initial Confidence: {initial_confidence:.3f}")
        print(f"Final Confidence: {final_confidence:.3f}")
        print(f"Confidence Growth: {confidence_growth:.3f}")
        print(f"Confidence Trend: {confidence_trend:.4f}")
        print(f"Confidence Variance: {confidence_variance:.4f}")
        
        # Assessment
        if confidence_growth > 0.05:
            print("✅ Confidence shows good growth")
        else:
            print("❌ Confidence shows poor growth")
        
        if confidence_trend > 0.001:
            print("✅ Confidence shows positive trend")
        else:
            print("❌ Confidence shows no clear trend")
        
        if confidence_variance < 0.01:
            print("✅ Confidence is stable")
        else:
            print("⚠️  Confidence shows some instability")
        
        return {
            'confidence_growth': confidence_growth,
            'confidence_trend': confidence_trend,
            'confidence_variance': confidence_variance,
            'final_confidence': final_confidence
        }
    
    def test_reward_effectiveness(self, num_cycles: int = 15):
        """Test if the enhanced rewards are more effective."""
        print(f"\n{'='*60}")
        print("REWARD EFFECTIVENESS TEST")
        print(f"{'='*60}")
        
        test_input = "Test input for reward effectiveness"
        
        # Test different reward strengths
        reward_tests = [
            ("That was perfect! Excellent!", "Strong Positive"),
            ("That was great!", "Positive"),
            ("That was okay.", "Neutral"),
            ("That was bad.", "Negative"),
            ("That was terrible! Awful!", "Strong Negative")
        ]
        
        results = []
        for feedback, label in reward_tests:
            # Get initial state
            result1 = self.mercy.process_input(test_input)
            
            # Apply feedback
            result2 = self.mercy.process_input(test_input, feedback)
            
            # Calculate reward
            reward = self.mercy.trainer.calculate_stable_reward(
                feedback,
                np.argmax(result1['action_probs']),
                result1['action_probs'],
                self.mercy.memory.baseline_reward
            )
            
            prob_change = np.mean(np.abs(np.array(result2['action_probs']) - np.array(result1['action_probs'])))
            
            results.append({
                'label': label,
                'reward': reward,
                'prob_change': prob_change,
                'action_change': result1['action'] != result2['action']
            })
            
            print(f"{label:15s}: {feedback}")
            print(f"  Reward: {reward:.3f}")
            print(f"  Probability Change: {prob_change:.4f}")
            print(f"  Action Change: {result1['action']} → {result2['action']}")
            print()
        
        # Analyze reward effectiveness
        avg_reward = np.mean([r['reward'] for r in results])
        avg_prob_change = np.mean([r['prob_change'] for r in results])
        action_changes = sum(1 for r in results if r['action_change'])
        
        print(f"REWARD EFFECTIVENESS ANALYSIS:")
        print("-" * 40)
        print(f"Average Reward: {avg_reward:.3f}")
        print(f"Average Probability Change: {avg_prob_change:.4f}")
        print(f"Action Changes: {action_changes}/{len(results)}")
        
        if avg_reward > 1.0:
            print("✅ Rewards are strong enough")
        else:
            print("❌ Rewards may be too weak")
        
        if avg_prob_change > 0.02:
            print("✅ Rewards cause significant learning")
        else:
            print("❌ Rewards cause minimal learning")
        
        if action_changes >= len(results) * 0.6:
            print("✅ Rewards cause good action adaptation")
        else:
            print("❌ Rewards cause poor action adaptation")
        
        return results
    
    def test_momentum_effects(self, num_cycles: int = 25):
        """Test if momentum helps learning persistence."""
        print(f"\n{'='*60}")
        print("MOMENTUM EFFECTS TEST")
        print(f"{'='*60}")
        
        test_input = "Test input for momentum effects"
        
        # Test with alternating feedback to see momentum effects
        feedback_pattern = ['positive', 'positive', 'negative', 'negative', 'positive'] * 5
        
        actions = []
        confidences = []
        rewards = []
        
        for i, feedback_type in enumerate(feedback_pattern):
            if feedback_type == 'positive':
                feedback = "That was perfect! Excellent response!"
            else:
                feedback = "That was terrible! Wrong approach!"
            
            result = self.mercy.process_input(test_input, feedback)
            actions.append(result['action'])
            confidences.append(result['confidence'])
            
            # Calculate reward
            reward = self.mercy.trainer.calculate_stable_reward(
                feedback,
                np.argmax(result['action_probs']),
                result['action_probs'],
                self.mercy.memory.baseline_reward
            )
            rewards.append(reward)
            
            if i % 5 == 0:
                print(f"Cycle {i+1}: {feedback_type.upper()} feedback")
                print(f"  Action: {result['action']} (confidence: {result['confidence']:.3f})")
                print(f"  Reward: {reward:.3f}")
        
        # Analyze momentum effects
        action_changes = sum(1 for i in range(1, len(actions)) if actions[i] != actions[i-1])
        confidence_variance = np.var(confidences)
        reward_trend = np.polyfit(range(len(rewards)), rewards, 1)[0]
        
        print(f"\nMOMENTUM ANALYSIS:")
        print("-" * 30)
        print(f"Action Changes: {action_changes}/{len(actions)-1}")
        print(f"Confidence Variance: {confidence_variance:.4f}")
        print(f"Reward Trend: {reward_trend:.4f}")
        
        # Check for momentum effects
        if action_changes > len(actions) * 0.3:
            print("✅ System shows good adaptation (momentum working)")
        else:
            print("❌ System shows poor adaptation")
        
        if confidence_variance < 0.02:
            print("✅ Confidence is stable (momentum stabilizing)")
        else:
            print("⚠️  Confidence shows instability")
        
        if abs(reward_trend) < 0.1:
            print("✅ Rewards are stable (momentum balancing)")
        else:
            print("⚠️  Rewards show clear trend")
        
        return {
            'action_changes': action_changes,
            'confidence_variance': confidence_variance,
            'reward_trend': reward_trend
        }

def main():
    """Run comprehensive optimization tests."""
    tester = OptimizedLearningTester()
    
    # Run all tests
    persistence_results = tester.test_learning_persistence(num_cycles=30)
    confidence_results = tester.test_confidence_growth(num_cycles=20)
    reward_results = tester.test_reward_effectiveness(num_cycles=15)
    momentum_results = tester.test_momentum_effects(num_cycles=25)
    
    # Summary
    print(f"\n{'='*60}")
    print("OPTIMIZATION TEST SUMMARY")
    print(f"{'='*60}")
    
    print(f"Learning Persistence:")
    print(f"  Action Persistence: {'✅' if persistence_results['action_persistence'] else '❌'}")
    print(f"  Confidence Change: {persistence_results['confidence_change']:.3f}")
    print(f"  Probability Change: {persistence_results['prob_change']:.3f}")
    
    print(f"\nConfidence Growth:")
    print(f"  Confidence Growth: {confidence_results['confidence_growth']:.3f}")
    print(f"  Confidence Trend: {confidence_results['confidence_trend']:.4f}")
    print(f"  Final Confidence: {confidence_results['final_confidence']:.3f}")
    
    print(f"\nReward Effectiveness:")
    avg_reward = np.mean([r['reward'] for r in reward_results])
    avg_prob_change = np.mean([r['prob_change'] for r in reward_results])
    print(f"  Average Reward: {avg_reward:.3f}")
    print(f"  Average Probability Change: {avg_prob_change:.4f}")
    
    print(f"\nMomentum Effects:")
    print(f"  Action Changes: {momentum_results['action_changes']}")
    print(f"  Confidence Variance: {momentum_results['confidence_variance']:.4f}")
    print(f"  Reward Trend: {momentum_results['reward_trend']:.4f}")
    
    print(f"\n{'='*60}")
    print("OPTIMIZATION TESTING COMPLETE")
    print(f"{'='*60}")
    print("The optimized system has been tested for:")
    print("- Learning persistence improvements")
    print("- Confidence growth enhancement")
    print("- Reward effectiveness")
    print("- Momentum effects on learning")

if __name__ == "__main__":
    main() 