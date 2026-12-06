#!/usr/bin/env python3
"""
Mercy with Simple Rewards
=========================
Original Mercy architecture with simplified, stable reward system.
Preserves all core concepts while fixing stability issues.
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

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Import original Mercy components
from mercy_core import config, VectorUtils, Scar, TruthValue, Action
from state_encoder import StateEncoder
from policy_network import PolicyNetwork
from scar_memory import ScarMemory
from lfs_engine import LFS_Engine
from reinforce_trainer import ReinforceTrainer
from ase_engine import AseEngine

class SimpleRewardTrainer(ReinforceTrainer):
    """Enhanced trainer with simplified, stable reward system."""
    
    def __init__(self, policy_network_manager, scar_memory: ScarMemory):
        super().__init__(policy_network_manager, scar_memory)
        
        # Simplified reward parameters
        self.reward_clip_range = (-1.5, 1.5)
        self.confidence_adjustment_multiplier = 0.1  # Reduced from 0.5
        self.baseline_adjustment_multiplier = 0.05   # Reduced from 0.3
        
        # Initialize training count
        self.training_count = 0
        
    def calculate_simple_reward(self, feedback: str, action: int, action_probs: np.ndarray, baseline: float) -> float:
        """Calculate simple, stable reward for effective learning."""
        feedback_lower = feedback.lower()
        
        # Simple, clear reward mapping
        if any(word in feedback_lower for word in ['perfect', 'excellent', 'amazing', 'great', 'good']):
            base_reward = 1.0  # Simple positive reward
        elif any(word in feedback_lower for word in ['terrible', 'awful', 'horrible', 'bad', 'wrong']):
            base_reward = -1.0  # Simple negative reward
        elif any(word in feedback_lower for word in ['okay', 'fine', 'alright', 'neutral']):
            base_reward = 0.0  # Neutral
        else:
            base_reward = 0.0  # Default neutral
        
        # Simple confidence adjustment (small effect)
        confidence = action_probs[action]
        confidence_adjustment = (confidence - 0.5) * self.confidence_adjustment_multiplier  # Changed from 0.33 to 0.5 for 2 actions
        
        # Simple baseline adjustment (use 0.0 as default baseline)
        baseline_adjustment = (base_reward - 0.0) * self.baseline_adjustment_multiplier
        
        total_reward = base_reward + confidence_adjustment + baseline_adjustment
        
        # Clip reward to reasonable range
        total_reward = np.clip(total_reward, self.reward_clip_range[0], self.reward_clip_range[1])
        
        return total_reward
    
    def train_on_experience(self, state: np.ndarray, action: int, reward: float, action_probs: np.ndarray):
        """Train on a single experience with stable learning."""
        try:
            # Get log probability of the action
            log_probs = self.policy_network_manager.policy_network.get_action_log_probabilities(state)
            log_prob = log_probs[0, action]  # Index with [batch, action]
            
            # Simple advantage calculation (use 0.0 as baseline)
            baseline = 0.0
            advantage = reward - baseline
            
            # Clip advantage to reasonable range
            advantage = np.clip(advantage, -2.0, 2.0)
            
            # Simple loss calculation
            loss = -log_prob * advantage
            
            # Small entropy bonus for exploration
            probs_tensor = torch.tensor(action_probs, dtype=torch.float32)
            entropy = -torch.sum(probs_tensor * torch.log(probs_tensor + 1e-8))
            entropy_bonus = 0.002 * entropy  # Small entropy bonus
            loss = loss - entropy_bonus
            
            # Backward pass
            self.policy_network_manager.optimizer.zero_grad()
            loss.backward()
            
            # Conservative gradient clipping
            torch.nn.utils.clip_grad_norm_(self.policy_network_manager.policy_network.parameters(), max_norm=0.5)
            
            self.policy_network_manager.optimizer.step()
            
            # Track training count
            self.training_count += 1
            
            logger.info(f"SimpleRewardTrainer: Trained on experience {self.training_count}")
            logger.info(f"  Loss: {loss.item():.4f}, Reward: {reward:.3f}, Advantage: {advantage:.3f}")
            
            return {
                'loss': loss.item(),
                'reward': reward,
                'advantage': advantage,
                'training_count': self.training_count
            }
            
        except Exception as e:
            logger.error(f"SimpleRewardTrainer Error: {e}")
            return None

class MercyWithSimpleRewards:
    """Mercy AI system with original architecture but simplified rewards."""
    
    def __init__(self):
        # Initialize all original Mercy components
        self.state_encoder = StateEncoder()
        self.policy_network = PolicyNetwork(
            input_size=22,  # Match StateEncoder output dimensions
            hidden_size=64,
            output_size=2  # Only 2 actions: Assume_Coherence, Assume_Novelty
        )
        self.scar_memory = ScarMemory()
        self.lfs_engine = LFS_Engine()
        self.lfs_engine.initialize(self.scar_memory)
        self.ase_engine = AseEngine()
        self.ase_engine.initialize(self.scar_memory)
        
        # Use simplified reward trainer
        from policy_network import PolicyNetworkManager
        import torch.optim as optim
        
        policy_network_manager = PolicyNetworkManager()
        policy_network_manager.policy_network = self.policy_network
        policy_network_manager.optimizer = optim.Adam(self.policy_network.parameters(), lr=0.001)
        
        self.trainer = SimpleRewardTrainer(policy_network_manager, self.scar_memory)
        
        # Action mapping
        self.actions = ['Assume_Coherence', 'Assume_Novelty']
        
        # State tracking
        self.last_state = None
        self.last_action = None
        self.last_experience = None
        
        logger.info("MercyWithSimpleRewards: Initialized successfully")
    
    def process_input(self, user_input: str, user_feedback: Optional[str] = None) -> Dict:
        """Process user input and optionally learn from feedback."""
        
        # Step 1: Learn from previous feedback (if any)
        if self.last_experience and user_feedback:
            reward = self.trainer.calculate_simple_reward(
                user_feedback, 
                self.last_experience['action'],
                self.last_experience['action_probs'],
                0.0  # Use 0.0 as default baseline
            )
            
            self.trainer.train_on_experience(
                self.last_experience['state'],
                self.last_experience['action'],
                reward,
                self.last_experience['action_probs']
            )
        
        # Step 2: Process current input (LRA-M cycle)
        # Learn: Create state vector
        state_vector = self.state_encoder.create_state_vector(user_input)
        self.last_state = state_vector
        
        # Remember: Policy network selects action
        action_probs = self.policy_network.get_action_probabilities(state_vector)
        action_idx = np.argmax(action_probs)
        action = self.actions[action_idx]
        
        # Act: ASE engine resolves contradiction (simplified)
        # In original Mercy, this would involve complex conflict resolution
        # For now, we'll use a simplified version
        response = self._generate_response(user_input, action)
        
        # Modify: Create new scar (simplified)
        # For now, we'll skip scar creation to focus on the core system
        # self._create_simplified_scar(user_input, response, action)
        
        # Calculate confidence
        confidence = float(action_probs[action_idx])
        
        # Store experience for next learning step
        self.last_experience = {
            'state': state_vector,
            'action': action_idx,
            'action_probs': action_probs,
            'confidence': confidence # Store confidence
        }
        
        self.last_action = action
        
        return {
            'action': action,
            'confidence': confidence,
            'action_probs': action_probs,
            'state_vector': state_vector,
            'response': response
        }
    
    def _generate_response(self, user_input: str, action: str) -> str:
        """Generate response based on action (with emergent Question_User state)."""
        # Get confidence from the last experience
        confidence = self.last_experience['confidence'] if self.last_experience else 0.5
        
        # Emergent Question_User state: when confidence is low
        if confidence < 0.3:
            return "I'm not sure about this. Could you clarify?"
        
        # Normal action-based responses
        if action == 'Assume_Coherence':
            return "This seems to fit with what I understand, though I'm not entirely sure."
        elif action == 'Assume_Novelty':
            return "This introduces new patterns that I need to consider."
        else:
            return "I'm processing this information."
    
    def _create_simplified_scar(self, user_input: str, response: str, action: str):
        """Create simplified memory scar."""
        # In original Mercy, this would create complex scars with truth values
        # For now, we'll use a simplified approach
        scar_data = {
            'input': user_input,
            'response': response,
            'action': action,
            'timestamp': datetime.now().isoformat()
        }
        # Add to scar memory (simplified)
        # Use the existing add_interaction method instead
        self.scar_memory.add_interaction(
            np.array([0.0] * 22),  # Simplified state vector
            0 if action == 'Assume_Coherence' else 1,  # Action index
            0.0,  # Default reward
            f"Action: {action}",  # Simplified feedback
            [0.5, 0.5]  # Default probabilities
        )
    
    def get_status(self) -> Dict:
        """Get system status."""
        return {
            'training_count': self.trainer.training_count,
            'scar_count': len(self.scar_memory.scars),
            'policy_network_params': sum(p.numel() for p in self.policy_network.parameters()),
            'state_encoder_words': self.state_encoder.word_count if hasattr(self.state_encoder, 'word_count') else 0,
            'baseline_reward': 0.0  # Simplified baseline
        }
    
    def test_variance(self, test_inputs: List[str]) -> Dict:
        """Test variance of the system."""
        states = []
        action_probs = []
        
        for input_text in test_inputs:
            result = self.process_input(input_text)
            states.append(result['state_vector'])
            action_probs.append(result['action_probs'])
        
        # Calculate variations
        state_variations = []
        prob_variations = []
        
        for i in range(len(states) - 1):
            state_var = np.mean(np.abs(states[i] - states[i+1]))
            prob_var = np.mean(np.abs(action_probs[i] - action_probs[i+1]))
            state_variations.append(state_var)
            prob_variations.append(prob_var)
        
        return {
            'avg_state_variation': np.mean(state_variations),
            'avg_prob_variation': np.mean(prob_variations),
            'state_variations': state_variations,
            'prob_variations': prob_variations
        }

def test_mercy_with_simple_rewards():
    """Test the Mercy system with simple rewards."""
    print("Testing Mercy with Simple Rewards")
    print("="*50)
    
    # Create system
    mercy = MercyWithSimpleRewards()
    
    # Test inputs
    test_inputs = [
        "Hello, how are you?",
        "What is quantum physics?",
        "Tell me about your childhood",
        "What is the meaning of life?",
        "How do you make coffee?"
    ]
    
    print("Testing variance with different inputs:")
    print("-" * 50)
    
    for i, test_input in enumerate(test_inputs, 1):
        result = mercy.process_input(test_input)
        print(f"Input {i}: {test_input}")
        print(f"  Action: {result['action']} (confidence: {result['confidence']:.3f})")
        print(f"  Response: {result['response']}")
        print(f"  Action Probs: {[f'{p:.3f}' for p in result['action_probs']]}")
        print()
    
    # Test learning
    print("Testing learning with feedback:")
    print("-" * 50)
    
    test_input = "Hello, how are you?"
    
    # First interaction
    result1 = mercy.process_input(test_input)
    print(f"Before feedback: {result1['action']} (confidence: {result1['confidence']:.3f})")
    print(f"  Response: {result1['response']}")
    
    # With positive feedback
    result2 = mercy.process_input(test_input, "That was perfect!")
    print(f"After positive feedback: {result2['action']} (confidence: {result2['confidence']:.3f})")
    print(f"  Response: {result2['response']}")
    
    # With negative feedback
    result3 = mercy.process_input(test_input, "That was terrible!")
    print(f"After negative feedback: {result3['action']} (confidence: {result3['confidence']:.3f})")
    print(f"  Response: {result3['response']}")
    
    # Check status
    status = mercy.get_status()
    print(f"\nTraining Count: {status['training_count']}")
    print(f"Scar Count: {status['scar_count']}")
    print(f"Baseline Reward: {status['baseline_reward']:.3f}")
    
    return mercy

if __name__ == "__main__":
    mercy = test_mercy_with_simple_rewards() 