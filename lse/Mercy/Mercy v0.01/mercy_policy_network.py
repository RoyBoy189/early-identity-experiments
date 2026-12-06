#!/usr/bin/env python3
"""
Mercy Policy Network - Redesigned
=================================
A completely reworked policy network that preserves Mercy's core concepts:
- Tabula rasa (no predefined knowledge)
- Emergent intelligence from experience
- Stable learning from feedback
- Three action types with Question_User as emergent state
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
import torch.optim as optim
import numpy as np
import logging
from typing import List, Tuple, Dict, Any
import random

logger = logging.getLogger(__name__)

class MercyPolicyNetwork(nn.Module):
    """Redesigned policy network for Mercy AI system."""
    
    def __init__(self, input_size: int = 22, hidden_size: int = 64):
        super(MercyPolicyNetwork, self).__init__()
        
        self.input_size = input_size
        self.hidden_size = hidden_size
        
        # Three-layer network for better representation learning
        self.fc1 = nn.Linear(input_size, hidden_size)
        self.fc2 = nn.Linear(hidden_size, hidden_size)
        self.fc3 = nn.Linear(hidden_size, 2)  # Only 2 actions: Assume_Coherence, Assume_Novelty
        
        # Dropout for regularization
        self.dropout = nn.Dropout(0.1)
        
        # Training tracking
        self.training_steps = 0
        self.exploration_rate = 0.3  # Start with 30% exploration
        
        # Initialize weights properly
        self._initialize_weights()
        
        logger.info(f"MercyPolicyNetwork: Initialized with input_size={input_size}, hidden_size={hidden_size}")
    
    def _initialize_weights(self):
        """Initialize weights for stable learning."""
        for module in [self.fc1, self.fc2, self.fc3]:
            # Xavier initialization for better gradient flow
            nn.init.xavier_uniform_(module.weight, gain=1.0)
            nn.init.zeros_(module.bias)
        
        # Add small random bias to prevent all actions being equal
        with torch.no_grad():
            self.fc3.bias.data += torch.randn_like(self.fc3.bias.data) * 0.1
    
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Forward pass with proper activation and regularization."""
        x = F.relu(self.fc1(x))
        x = self.dropout(x)
        x = F.relu(self.fc2(x))
        x = self.dropout(x)
        x = self.fc3(x)
        return F.softmax(x, dim=-1)
    
    def get_action_probabilities(self, state_vector: List[float]) -> List[float]:
        """Get action probabilities with proper error handling."""
        try:
            # Convert to tensor
            state_tensor = torch.tensor(state_vector, dtype=torch.float32).unsqueeze(0)
            
            # Get probabilities
            with torch.no_grad():
                probabilities = self.forward(state_tensor)
            
            # Convert to list
            prob_list = probabilities.squeeze().tolist()
            
            # Ensure we have exactly 2 probabilities
            if len(prob_list) != 2:
                logger.error(f"MercyPolicyNetwork: Expected 2 probabilities, got {len(prob_list)}")
                return [0.5, 0.5]
            
            # Normalize to ensure sum is exactly 1.0
            total = sum(prob_list)
            if total == 0 or np.isnan(total):
                logger.warning(f"MercyPolicyNetwork: Invalid probabilities {prob_list}, using defaults")
                return [0.5, 0.5]
            
            normalized_probs = [p / total for p in prob_list]
            
            # Final check for floating point precision
            if abs(sum(normalized_probs) - 1.0) > 1e-6:
                normalized_probs[0] = 1.0 - normalized_probs[1]
            
            logger.info(f"MercyPolicyNetwork: Probabilities [Assume_Coherence: {normalized_probs[0]:.3f}, Assume_Novelty: {normalized_probs[1]:.3f}]")
            return normalized_probs
            
        except Exception as e:
            logger.error(f"MercyPolicyNetwork Error in get_action_probabilities: {e}")
            return [0.5, 0.5]
    
    def select_action(self, state_vector: List[float]) -> Tuple[str, float]:
        """Select action with proper exploration and exploitation."""
        try:
            # Get action probabilities
            probabilities = self.get_action_probabilities(state_vector)
            
            # Validate probabilities
            if not probabilities or len(probabilities) != 2:
                logger.error(f"MercyPolicyNetwork: Invalid probabilities {probabilities}")
                return "Question_User", 0.5
            
            # Check for invalid values
            if any(np.isnan(p) or p < 0 for p in probabilities):
                logger.error(f"MercyPolicyNetwork: Invalid probability values {probabilities}")
                return "Question_User", 0.5
            
            # Epsilon-greedy exploration with proper decay
            epsilon_start = 0.3
            epsilon_end = 0.1
            epsilon_decay = 0.999
            
            # Calculate current epsilon
            current_epsilon = max(epsilon_end, epsilon_start * (epsilon_decay ** self.training_steps))
            
            # Epsilon-greedy decision
            if random.random() < current_epsilon:
                # Exploration: random action
                action_index = random.randint(0, 1)
                selected_action = ["Assume_Coherence", "Assume_Novelty"][action_index]
                confidence = 0.5  # Low confidence for exploration
                logger.info(f"MercyPolicyNetwork: Exploration (epsilon={current_epsilon:.3f}) - {selected_action}")
            else:
                # Exploitation: use probabilities
                action_index = np.argmax(probabilities)
                confidence = probabilities[action_index]
                selected_action = ["Assume_Coherence", "Assume_Novelty"][action_index]
                logger.info(f"MercyPolicyNetwork: Exploitation (epsilon={current_epsilon:.3f}) - {selected_action}")
            
            # Increment training steps
            self.training_steps += 1
            
            return selected_action, confidence
            
        except Exception as e:
            logger.error(f"MercyPolicyNetwork Error in select_action: {e}")
            return "Question_User", 0.5
    
    def get_action_log_probabilities(self, state_vector: List[float]) -> torch.Tensor:
        """Get log probabilities for REINFORCE training."""
        try:
            state_tensor = torch.FloatTensor(state_vector).unsqueeze(0)
            probabilities = self.forward(state_tensor)
            return torch.log(probabilities + 1e-8)  # Add small epsilon to prevent log(0)
            
        except Exception as e:
            logger.error(f"MercyPolicyNetwork Error in get_action_log_probabilities: {e}")
            return torch.log(torch.FloatTensor([[0.5, 0.5]]))
    
    def get_status(self) -> Dict[str, Any]:
        """Get network status."""
        total_params = sum(p.numel() for p in self.parameters())
        trainable_params = sum(p.numel() for p in self.parameters() if p.requires_grad)
        
        return {
            "input_size": self.input_size,
            "hidden_size": self.hidden_size,
            "output_size": 2,
            "total_parameters": total_params,
            "trainable_parameters": trainable_params,
            "training_steps": self.training_steps,
            "exploration_rate": max(0.1, 0.3 * (0.999 ** self.training_steps)),
            "architecture": f"{self.input_size}-{self.hidden_size}-{self.hidden_size}-2"
        }

class MercyPolicyNetworkManager:
    """Manager for the Mercy policy network."""
    
    def __init__(self):
        self.policy_network = None
        self.optimizer = None
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        
        logger.info(f"MercyPolicyNetworkManager: Using device {self.device}")
    
    def initialize(self, input_size: int = 22, hidden_size: int = 64):
        """Initialize the policy network."""
        try:
            # Create network
            self.policy_network = MercyPolicyNetwork(input_size, hidden_size).to(self.device)
            
            # Create optimizer with conservative learning rate
            learning_rate = 0.001
            self.optimizer = optim.Adam(self.policy_network.parameters(), lr=learning_rate, weight_decay=1e-5)
            
            logger.info(f"MercyPolicyNetworkManager: Initialized policy network")
            
        except Exception as e:
            logger.error(f"MercyPolicyNetworkManager Error in initialize: {e}")
            raise
    
    def select_action(self, state_vector: List[float]) -> Tuple[str, float]:
        """Select action using the policy network."""
        if self.policy_network is None:
            logger.error("MercyPolicyNetworkManager: Policy network not initialized")
            return "Question_User", 0.5
        
        return self.policy_network.select_action(state_vector)
    
    def get_action_probabilities(self, state_vector: List[float]) -> List[float]:
        """Get action probabilities."""
        if self.policy_network is None:
            logger.error("MercyPolicyNetworkManager: Policy network not initialized")
            return [0.5, 0.5]
        
        return self.policy_network.get_action_probabilities(state_vector)
    
    def get_action_log_probabilities(self, state_vector: List[float]) -> torch.Tensor:
        """Get log probabilities for training."""
        if self.policy_network is None:
            logger.error("MercyPolicyNetworkManager: Policy network not initialized")
            return torch.log(torch.FloatTensor([[0.5, 0.5]]))
        
        return self.policy_network.get_action_log_probabilities(state_vector)
    
    def train_on_experience(self, state_vector: List[float], action: int, reward: float, action_probs: List[float]):
        """Train the network on a single experience."""
        try:
            # Get log probability of the action
            log_probs = self.policy_network.get_action_log_probabilities(state_vector)
            log_prob = log_probs[0, action]  # Index with [batch, action]
            
            # Calculate advantage (how much better than baseline)
            baseline = 0.0  # Simple baseline
            advantage = reward - baseline
            
            # Clip advantage to prevent extreme learning signals
            advantage = np.clip(advantage, -2.0, 2.0)
            
            # Calculate loss
            loss = -log_prob * advantage
            
            # Add entropy bonus for exploration
            probs_tensor = torch.tensor(action_probs, dtype=torch.float32)
            entropy = -torch.sum(probs_tensor * torch.log(probs_tensor + 1e-8))
            entropy_bonus = 0.01 * entropy  # Encourage exploration
            loss = loss - entropy_bonus
            
            # Backward pass
            self.optimizer.zero_grad()
            loss.backward()
            
            # Gradient clipping for stability
            torch.nn.utils.clip_grad_norm_(self.policy_network.parameters(), max_norm=1.0)
            
            self.optimizer.step()
            
            logger.info(f"MercyPolicyNetworkManager: Trained - Loss: {loss.item():.4f}, Reward: {reward:.3f}, Advantage: {advantage:.3f}")
            
            return {
                'loss': loss.item(),
                'reward': reward,
                'advantage': advantage
            }
            
        except Exception as e:
            logger.error(f"MercyPolicyNetworkManager Error in train_on_experience: {e}")
            return None
    
    def save_model(self, filepath: str):
        """Save the policy network."""
        try:
            if self.policy_network is not None:
                torch.save({
                    'model_state_dict': self.policy_network.state_dict(),
                    'optimizer_state_dict': self.optimizer.state_dict() if self.optimizer else None,
                    'training_steps': self.policy_network.training_steps,
                    'config': {
                        'input_size': self.policy_network.input_size,
                        'hidden_size': self.policy_network.hidden_size
                    }
                }, filepath)
                logger.info(f"MercyPolicyNetworkManager: Saved model to {filepath}")
            else:
                logger.error("MercyPolicyNetworkManager: No model to save")
                
        except Exception as e:
            logger.error(f"MercyPolicyNetworkManager Error in save_model: {e}")
    
    def load_model(self, filepath: str):
        """Load the policy network."""
        try:
            if self.policy_network is not None:
                checkpoint = torch.load(filepath)
                self.policy_network.load_state_dict(checkpoint['model_state_dict'])
                if self.optimizer and 'optimizer_state_dict' in checkpoint:
                    self.optimizer.load_state_dict(checkpoint['optimizer_state_dict'])
                if 'training_steps' in checkpoint:
                    self.policy_network.training_steps = checkpoint['training_steps']
                logger.info(f"MercyPolicyNetworkManager: Loaded model from {filepath}")
            else:
                logger.error("MercyPolicyNetworkManager: No model to load")
                
        except Exception as e:
            logger.error(f"MercyPolicyNetworkManager Error in load_model: {e}")
    
    def get_status(self) -> Dict[str, Any]:
        """Get manager status."""
        if self.policy_network is None:
            return {"status": "not_initialized"}
        
        return self.policy_network.get_status()

def test_mercy_policy_network():
    """Test the new Mercy policy network."""
    print("Testing Mercy Policy Network")
    print("="*50)
    
    # Create manager and initialize
    manager = MercyPolicyNetworkManager()
    manager.initialize(input_size=22, hidden_size=64)
    
    # Test inputs
    test_inputs = [
        [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 0.1, 0.2],
        [0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1, 0.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1, 0.0, 0.9, 0.8],
        [0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5],
        [1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0],
        [0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0]
    ]
    
    print("Testing action selection:")
    print("-" * 30)
    
    for i, test_input in enumerate(test_inputs, 1):
        action, confidence = manager.select_action(test_input)
        probs = manager.get_action_probabilities(test_input)
        
        print(f"Input {i}:")
        print(f"  Action: {action} (confidence: {confidence:.3f})")
        print(f"  Probs: [Assume_Coherence: {probs[0]:.3f}, Assume_Novelty: {probs[1]:.3f}]")
        print()
    
    # Test learning
    print("Testing learning:")
    print("-" * 30)
    
    test_input = test_inputs[0]
    
    # Get initial probabilities
    initial_probs = manager.get_action_probabilities(test_input)
    print(f"Initial probs: {[f'{p:.3f}' for p in initial_probs]}")
    
    # Train with positive feedback
    for i in range(5):
        result = manager.train_on_experience(test_input, 0, 1.0, initial_probs)
        if result:
            print(f"Training {i+1}: Loss {result['loss']:.4f}, Reward {result['reward']:.3f}")
    
    # Get final probabilities
    final_probs = manager.get_action_probabilities(test_input)
    print(f"Final probs: {[f'{p:.3f}' for p in final_probs]}")
    
    # Check status
    status = manager.get_status()
    print(f"\nNetwork Status:")
    print(f"  Training Steps: {status['training_steps']}")
    print(f"  Exploration Rate: {status['exploration_rate']:.3f}")
    print(f"  Total Parameters: {status['total_parameters']}")
    
    return manager

if __name__ == "__main__":
    manager = test_mercy_policy_network() 