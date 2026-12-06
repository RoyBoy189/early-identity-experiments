#!/usr/bin/env python3
"""
Tuned Mercy - Fixed Learning System
===================================
Addresses the 4 critical issues: action bias, learning oscillation, 
exploration decay, and subtle learning.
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

class BalancedStateEncoder:
    """State encoder with balanced initialization."""
    
    def __init__(self, vector_size: int = 32):
        self.vector_size = vector_size
        self.word_vectors = {}
        self.word_count = 0
        
    def encode_text(self, text: str) -> np.ndarray:
        """Convert text to a numerical vector."""
        words = text.lower().split()
        
        # Simple bag-of-words approach
        vector = np.zeros(self.vector_size)
        
        for word in words:
            if word not in self.word_vectors:
                # More balanced initialization
                self.word_vectors[word] = np.random.randn(self.vector_size) * 0.2
                self.word_count += 1
            
            vector += self.word_vectors[word]
        
        # Normalize
        if np.linalg.norm(vector) > 0:
            vector = vector / np.linalg.norm(vector)
        
        return vector

class BalancedPolicyNetwork(nn.Module):
    """Policy network with balanced initialization and better training."""
    
    def __init__(self, input_size: int = 32, hidden_size: int = 16, num_actions: int = 3):
        super().__init__()
        self.input_size = input_size
        self.hidden_size = hidden_size
        self.num_actions = num_actions
        
        # Simple feedforward network
        self.fc1 = nn.Linear(input_size, hidden_size)
        self.fc2 = nn.Linear(hidden_size, num_actions)
        self.relu = nn.ReLU()
        self.softmax = nn.Softmax(dim=-1)
        
        # Balanced initialization
        self._init_balanced_weights()
        
    def _init_balanced_weights(self):
        """Initialize weights for balanced action distribution."""
        # Initialize with smaller weights to prevent bias
        for module in [self.fc1, self.fc2]:
            nn.init.xavier_uniform_(module.weight, gain=0.5)  # Smaller gain
            nn.init.zeros_(module.bias)
        
        # Add small random bias to prevent all actions being equal
        with torch.no_grad():
            self.fc2.bias.data += torch.randn_like(self.fc2.bias.data) * 0.1
    
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Forward pass with clear gradient flow."""
        x = self.relu(self.fc1(x))
        x = self.fc2(x)
        return self.softmax(x)
    
    def get_action_probs(self, state: np.ndarray) -> np.ndarray:
        """Get action probabilities for a state."""
        state_tensor = torch.tensor(state, dtype=torch.float32)
        with torch.no_grad():
            probs = self.forward(state_tensor)
        return probs.numpy()
    
    def get_action_log_prob(self, state: np.ndarray, action: int) -> torch.Tensor:
        """Get log probability of a specific action (for training)."""
        state_tensor = torch.tensor(state, dtype=torch.float32)
        probs = self.forward(state_tensor)
        return torch.log(probs[action])

class StableMemory:
    """Memory with stable baseline tracking."""
    
    def __init__(self):
        self.interactions = []
        self.interaction_count = 0
        self.reward_history = []
        self.baseline_reward = 0.0
        self.baseline_window = 20  # Larger window for stability
        
    def add_interaction(self, state: np.ndarray, action: int, reward: float, feedback: str, action_probs: np.ndarray):
        """Add an interaction to memory with enhanced baseline tracking."""
        interaction = {
            'id': self.interaction_count,
            'state': state,
            'action': action,
            'reward': reward,
            'feedback': feedback,
            'action_probs': action_probs,
            'timestamp': datetime.now().isoformat()
        }
        self.interactions.append(interaction)
        self.interaction_count += 1
        
        # Simple baseline calculation
        self.reward_history.append(reward)
        if len(self.reward_history) > self.baseline_window:
            self.reward_history.pop(0)
        
        # Simple moving average baseline
        self.baseline_reward = np.mean(self.reward_history)
        
    def get_recent_interactions(self, count: int = 10) -> List[Dict]:
        """Get recent interactions."""
        return self.interactions[-count:] if self.interactions else []
    
    def get_stats(self) -> Dict:
        """Get enhanced memory statistics."""
        if not self.interactions:
            return {
                'total_interactions': 0, 
                'avg_reward': 0.0,
                'baseline_reward': 0.0,
                'exploration_rate': 0.0
            }
        
        rewards = [i['reward'] for i in self.interactions]
        return {
            'total_interactions': len(self.interactions),
            'avg_reward': np.mean(rewards),
            'min_reward': np.min(rewards),
            'max_reward': np.max(rewards),
            'baseline_reward': self.baseline_reward,
            'recent_trend': np.mean(rewards[-5:]) if len(rewards) >= 5 else np.mean(rewards)
        }

class StableTrainer:
    """Trainer with stable learning and better exploration."""
    
    def __init__(self, policy_network: BalancedPolicyNetwork, memory: StableMemory):
        self.policy_network = policy_network
        self.memory = memory
        # Conservative learning rate for stability
        self.optimizer = optim.Adam(policy_network.parameters(), lr=0.003, weight_decay=1e-5)
        self.training_count = 0
        
        # Enhanced exploration parameters for better learning
        self.exploration_rate = 0.45  # Higher initial exploration
        self.min_exploration_rate = 0.20  # Higher minimum
        self.exploration_decay = 0.998  # Even slower decay
        
        # Learning stability and momentum
        self.recent_losses = []
        self.stable_learning = True
        self.learning_momentum = 0.0  # Track learning momentum
        
    def select_action(self, state: np.ndarray, action_probs: np.ndarray) -> Tuple[int, bool]:
        """Select action with better exploration."""
        # Exploration: sometimes pick random action
        if random.random() < self.exploration_rate:
            action = random.randint(0, len(action_probs) - 1)
            is_exploration = True
        else:
            # Exploitation: pick best action
            action = np.argmax(action_probs)
            is_exploration = False
        
        # Slower exploration decay
        self.exploration_rate = max(self.min_exploration_rate, 
                                  self.exploration_rate * self.exploration_decay)
        
        return action, is_exploration
    
    def calculate_stable_reward(self, feedback: str, action: int, action_probs: np.ndarray, baseline: float) -> float:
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
        confidence_adjustment = (confidence - 0.33) * 0.1  # Small adjustment
        
        # Simple baseline adjustment
        baseline_adjustment = (base_reward - baseline) * 0.05  # Very small adjustment
        
        total_reward = base_reward + confidence_adjustment + baseline_adjustment
        
        # Clip reward to reasonable range
        total_reward = np.clip(total_reward, -1.5, 1.5)
        
        return total_reward
    
    def train_on_experience(self, state: np.ndarray, action: int, reward: float, action_probs: np.ndarray):
        """Train on a single experience with simple, stable learning."""
        try:
            # Get log probability of the action
            log_prob = self.policy_network.get_action_log_prob(state, action)
            
            # Simple advantage calculation
            baseline = self.memory.baseline_reward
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
            
            # Track recent losses for stability
            self.recent_losses.append(loss.item())
            if len(self.recent_losses) > 10:
                self.recent_losses.pop(0)
            
            # Simple stability checking
            if len(self.recent_losses) >= 5:
                loss_variance = np.var(self.recent_losses)
                if loss_variance > 5.0:  # Lower threshold for stability
                    self.stable_learning = False
                    logger.warning("Unstable learning detected - reducing learning rate")
                    for param_group in self.optimizer.param_groups:
                        param_group['lr'] *= 0.95  # Gentle reduction
            
            # Backward pass
            self.optimizer.zero_grad()
            loss.backward()
            
            # Conservative gradient clipping
            torch.nn.utils.clip_grad_norm_(self.policy_network.parameters(), max_norm=0.5)
            
            self.optimizer.step()
            
            self.training_count += 1
            
            logger.info(f"StableTrainer: Trained on experience {self.training_count}")
            logger.info(f"  Loss: {loss.item():.4f}, Reward: {reward:.3f}, Advantage: {advantage:.3f}")
            logger.info(f"  Exploration Rate: {self.exploration_rate:.3f}")
            logger.info(f"  Stable Learning: {self.stable_learning}")
            
            return {
                'loss': loss.item(),
                'reward': reward,
                'advantage': advantage,
                'training_count': self.training_count,
                'exploration_rate': self.exploration_rate,
                'stable_learning': self.stable_learning
            }
            
        except Exception as e:
            logger.error(f"StableTrainer Error: {e}")
            return None

class TunedMercy:
    """Tuned Mercy AI system with fixes for all identified issues."""
    
    def __init__(self):
        self.state_encoder = BalancedStateEncoder()
        self.policy_network = BalancedPolicyNetwork()
        self.memory = StableMemory()
        self.trainer = StableTrainer(self.policy_network, self.memory)
        
        # Action mapping
        self.actions = ['Assume_Coherence', 'Assume_Novelty', 'Question_User']
        
        # State tracking
        self.last_state = None
        self.last_action = None
        self.last_experience = None
        
        logger.info("TunedMercy: Initialized successfully")
    
    def process_input(self, user_input: str, user_feedback: Optional[str] = None) -> Dict:
        """Process user input and optionally learn from feedback."""
        
        # Step 1: Learn from previous feedback (if any)
        if self.last_experience and user_feedback:
            reward = self.trainer.calculate_stable_reward(
                user_feedback, 
                self.last_experience['action'],
                self.last_experience['action_probs'],
                self.memory.baseline_reward
            )
            
            self.trainer.train_on_experience(
                self.last_experience['state'],
                self.last_experience['action'],
                reward,
                self.last_experience['action_probs']
            )
            
            self.memory.add_interaction(
                self.last_experience['state'],
                self.last_experience['action'],
                reward,
                user_feedback,
                self.last_experience['action_probs']
            )
        
        # Step 2: Process current input
        # Encode state
        state_vector = self.state_encoder.encode_text(user_input)
        self.last_state = state_vector
        
        # Get action probabilities
        action_probs = self.policy_network.get_action_probs(state_vector)
        
        # Select action with better exploration
        action_idx, is_exploration = self.trainer.select_action(state_vector, action_probs)
        action = self.actions[action_idx]
        
        # Calculate confidence
        confidence = float(action_probs[action_idx])
        
        # Store experience for next learning step
        self.last_experience = {
            'state': state_vector,
            'action': action_idx,
            'action_probs': action_probs,
            'is_exploration': is_exploration
        }
        
        self.last_action = action
        
        return {
            'action': action,
            'confidence': confidence,
            'action_probs': action_probs,
            'state_vector': state_vector,
            'is_exploration': is_exploration
        }
    
    def get_status(self) -> Dict:
        """Get enhanced system status."""
        memory_stats = self.memory.get_stats()
        
        return {
            'training_count': self.trainer.training_count,
            'memory_stats': memory_stats,
            'policy_network_params': sum(p.numel() for p in self.policy_network.parameters()),
            'state_encoder_words': self.state_encoder.word_count,
            'exploration_rate': self.trainer.exploration_rate,
            'stable_learning': self.trainer.stable_learning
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

def test_tuned_mercy():
    """Test the tuned Mercy system."""
    print("Testing Tuned Mercy System")
    print("="*50)
    
    # Create system
    mercy = TunedMercy()
    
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
        exploration_marker = " [EXPLORATION]" if result['is_exploration'] else ""
        print(f"Input {i}: {test_input}")
        print(f"  Action: {result['action']}{exploration_marker} (confidence: {result['confidence']:.3f})")
        print(f"  Action Probs: {[f'{p:.3f}' for p in result['action_probs']]}")
        print(f"  State Vector: {result['state_vector'][:5]}... (norm: {np.linalg.norm(result['state_vector']):.3f})")
        print()
    
    # Test learning
    print("Testing stable learning with feedback:")
    print("-" * 50)
    
    test_input = "Hello, how are you?"
    
    # First interaction
    result1 = mercy.process_input(test_input)
    print(f"Before feedback: {result1['action']} (confidence: {result1['confidence']:.3f})")
    print(f"  Action Probs: {[f'{p:.3f}' for p in result1['action_probs']]}")
    
    # With positive feedback
    result2 = mercy.process_input(test_input, "That was perfect!")
    print(f"After positive feedback: {result2['action']} (confidence: {result2['confidence']:.3f})")
    print(f"  Action Probs: {[f'{p:.3f}' for p in result2['action_probs']]}")
    
    # With negative feedback
    result3 = mercy.process_input(test_input, "That was terrible!")
    print(f"After negative feedback: {result3['action']} (confidence: {result3['confidence']:.3f})")
    print(f"  Action Probs: {[f'{p:.3f}' for p in result3['action_probs']]}")
    
    # Check status
    status = mercy.get_status()
    print(f"\nTraining Count: {status['training_count']}")
    print(f"Memory Interactions: {status['memory_stats']['total_interactions']}")
    print(f"Average Reward: {status['memory_stats']['avg_reward']:.3f}")
    print(f"Baseline Reward: {status['memory_stats']['baseline_reward']:.3f}")
    print(f"Exploration Rate: {status['exploration_rate']:.3f}")
    print(f"Stable Learning: {status['stable_learning']}")
    
    # Test variance
    variance_results = mercy.test_variance(test_inputs)
    print(f"\nVariance Analysis:")
    print(f"  Average State Variation: {variance_results['avg_state_variation']:.4f}")
    print(f"  Average Probability Variation: {variance_results['avg_prob_variation']:.4f}")
    
    return mercy

if __name__ == "__main__":
    mercy = test_tuned_mercy() 