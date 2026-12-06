#!/usr/bin/env python3
"""
Unified Mercy Architecture
==========================
Combines human decision patterns, original Mercy goals, and NARS-style unified reasoning.
Single policy network that handles conflict internally through confidence and uncertainty.
"""

import torch
import torch.nn as nn
import torch.optim as optim
import numpy as np
import logging
from typing import Dict, List, Tuple, Optional, Any
import json
from datetime import datetime
import random
import uuid

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Import core components
from state_encoder import StateEncoder
from scar_memory import ScarMemory
from mercy_core import Scar, TruthValue

class UnifiedPolicyNetwork(nn.Module):
    """
    Unified Policy Network - Single network handling all reasoning like NARS.
    Uses confidence and uncertainty to make decisions, not separate angel/demon.
    """
    
    def __init__(self, input_size: int = 22, hidden_size: int = 64):
        super(UnifiedPolicyNetwork, self).__init__()
        
        # Three-layer network with dropout for uncertainty handling
        self.fc1 = nn.Linear(input_size, hidden_size)
        self.dropout1 = nn.Dropout(0.2)
        self.fc2 = nn.Linear(hidden_size, hidden_size)
        self.dropout2 = nn.Dropout(0.2)
        self.fc3 = nn.Linear(hidden_size, 2)  # 2 actions: Assume_Coherence, Assume_Novelty
        
        # Xavier initialization with small bias for uncertainty
        nn.init.xavier_uniform_(self.fc1.weight)
        nn.init.xavier_uniform_(self.fc2.weight)
        nn.init.xavier_uniform_(self.fc3.weight)
        
        # Small random bias to introduce initial uncertainty
        nn.init.uniform_(self.fc1.bias, -0.1, 0.1)
        nn.init.uniform_(self.fc2.bias, -0.1, 0.1)
        nn.init.uniform_(self.fc3.bias, -0.1, 0.1)
        
        self.training_steps = 0
        self.exploration_rate = 0.3
        self.exploration_decay = 0.95
        
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Forward pass with dropout for uncertainty modeling."""
        x = torch.relu(self.fc1(x))
        x = self.dropout1(x)
        x = torch.relu(self.fc2(x))
        x = self.dropout2(x)
        x = self.fc3(x)
        return x
    
    def get_action_probabilities(self, state_vector: List[float]) -> List[float]:
        """Get action probabilities with confidence estimation."""
        try:
            # Convert to tensor
            state_tensor = torch.FloatTensor(state_vector).unsqueeze(0)
            
            # Get logits
            logits = self.forward(state_tensor)
            
            # Apply softmax for probabilities
            probs = torch.softmax(logits, dim=1)
            
            # Convert to list
            prob_list = probs.detach().numpy()[0].tolist()
            
            return prob_list
            
        except Exception as e:
            logger.error(f"UnifiedPolicyNetwork get_action_probabilities error: {e}")
            return [0.5, 0.5]  # Default to uncertainty
    
    def select_action(self, state_vector: List[float]) -> Tuple[str, float]:
        """
        Select action using unified reasoning with confidence.
        Like NARS, uses internal confidence to resolve conflicts.
        """
        try:
            # Get probabilities
            probs = self.get_action_probabilities(state_vector)
            
            # Calculate confidence (how certain the network is)
            max_prob = max(probs)
            min_prob = min(probs)
            confidence = max_prob - min_prob  # Higher difference = more confident
            
            # Epsilon-greedy exploration with confidence consideration
            if random.random() < self.exploration_rate * (1.0 - confidence):
                # More exploration when uncertain
                action_idx = random.randint(0, 1)
            else:
                # Exploit based on probabilities
                action_idx = np.argmax(probs)
            
            # Map to action names
            actions = ['Assume_Coherence', 'Assume_Novelty']
            selected_action = actions[action_idx]
            
            # Update exploration rate
            self.exploration_rate *= self.exploration_decay
            
            return selected_action, confidence
            
        except Exception as e:
            logger.error(f"UnifiedPolicyNetwork select_action error: {e}")
            return 'Assume_Coherence', 0.5
    
    def get_action_log_probabilities(self, state_vector: List[float]) -> torch.Tensor:
        """Get log probabilities for training."""
        try:
            state_tensor = torch.FloatTensor(state_vector).unsqueeze(0)
            logits = self.forward(state_tensor)
            log_probs = torch.log_softmax(logits, dim=1)
            return log_probs
        except Exception as e:
            logger.error(f"UnifiedPolicyNetwork get_action_log_probabilities error: {e}")
            return torch.tensor([[0.0, 0.0]])
    
    def get_status(self) -> Dict:
        """Get network status including confidence metrics."""
        return {
            'training_steps': self.training_steps,
            'exploration_rate': self.exploration_rate,
            'total_parameters': sum(p.numel() for p in self.parameters())
        }

class UnifiedMemory(ScarMemory):
    """
    Enhanced ScarMemory with unified contradiction handling.
    Like NARS, handles belief revision internally.
    """
    
    def __init__(self):
        super().__init__()
        self.contradiction_history = []
        self.belief_strength_threshold = 0.7
        
    def add_scar_with_contradiction_check(self, scar: Scar) -> Dict[str, Any]:
        """
        Add scar and check for contradictions with existing beliefs.
        Unified approach to conflict resolution.
        """
        try:
            # Add the scar
            self.add_scar(scar)
            
            # Check for contradictions with existing scars
            contradictions = []
            for existing_scar in self.scars.values():
                if existing_scar.id != scar.id:
                    contradiction_score = self._calculate_contradiction_score(scar, existing_scar)
                    if contradiction_score > 0.5:  # Significant contradiction
                        contradictions.append({
                            'scar_id': existing_scar.id,
                            'contradiction_score': contradiction_score,
                            'existing_content': existing_scar.content
                        })
            
            # Update truth values based on contradictions
            if contradictions:
                # Reduce truth value of conflicting scars
                for contradiction in contradictions:
                    existing_scar = self.scars[contradiction['scar_id']]
                    # Reduce belief strength when contradictions are found
                    existing_scar.truth_value.positive_evidence *= 0.8
                    existing_scar.truth_value.total_evidence *= 0.9
                
                # Record contradiction
                self.contradiction_history.append({
                    'timestamp': datetime.now(),
                    'new_scar_id': scar.id,
                    'contradictions': contradictions
                })
            
            return {
                'scar_added': True,
                'contradictions_found': len(contradictions),
                'contradiction_details': contradictions
            }
            
        except Exception as e:
            logger.error(f"UnifiedMemory add_scar_with_contradiction_check error: {e}")
            return {'scar_added': False, 'contradictions_found': 0, 'contradiction_details': []}
    
    def _calculate_contradiction_score(self, scar1: Scar, scar2: Scar) -> float:
        """Calculate contradiction score between two scars."""
        try:
            # Simple word-based contradiction detection
            words1 = set(scar1.content.lower().split())
            words2 = set(scar2.content.lower().split())
            
            # Calculate overlap
            overlap = len(words1.intersection(words2))
            total_words = len(words1.union(words2))
            
            if total_words == 0:
                return 0.0
            
            # High overlap with different meanings suggests contradiction
            overlap_ratio = overlap / total_words
            
            # If high overlap but different truth values, likely contradiction
            truth_diff = abs(scar1.truth_value.confidence - scar2.truth_value.confidence)
            
            # Contradiction score based on overlap and truth difference
            contradiction_score = overlap_ratio * (0.5 + truth_diff * 0.5)
            
            return min(1.0, contradiction_score)
            
        except Exception as e:
            logger.error(f"UnifiedMemory _calculate_contradiction_score error: {e}")
            return 0.0
    
    def get_contradiction_summary(self) -> Dict:
        """Get summary of contradiction history."""
        return {
            'total_contradictions': len(self.contradiction_history),
            'recent_contradictions': len(self.contradiction_history[-10:]) if self.contradiction_history else 0,
            'strong_beliefs': len([s for s in self.scars.values() if s.truth_value.confidence > self.belief_strength_threshold])
        }

class UnifiedTrainer:
    """
    Unified trainer that handles learning like NARS - continuous adaptation.
    """
    
    def __init__(self, policy_network: UnifiedPolicyNetwork, memory: UnifiedMemory):
        self.policy_network = policy_network
        self.memory = memory
        self.optimizer = optim.Adam(policy_network.parameters(), lr=0.001)
        self.training_count = 0
        
    def calculate_unified_reward(self, feedback: str, action: str, confidence: float, contradictions: int) -> float:
        """
        Calculate reward using unified reasoning.
        Considers feedback, confidence, and contradiction resolution.
        """
        try:
            # Base reward from feedback
            feedback_lower = feedback.lower()
            if any(word in feedback_lower for word in ['perfect', 'excellent', 'amazing', 'great', 'good', 'correct']):
                base_reward = 1.0
            elif any(word in feedback_lower for word in ['terrible', 'awful', 'horrible', 'bad', 'wrong', 'incorrect']):
                base_reward = -1.0
            else:
                base_reward = 0.0
            
            # Confidence adjustment (like NARS confidence)
            confidence_adjustment = (confidence - 0.5) * 0.5  # ±0.25
            
            # Contradiction penalty (resolving contradictions is good)
            contradiction_penalty = -0.1 * contradictions  # Small penalty for contradictions
            
            # Final reward
            final_reward = base_reward + confidence_adjustment + contradiction_penalty
            
            # Clip to reasonable range
            final_reward = max(-1.0, min(1.0, final_reward))
            
            logger.info(f"UnifiedTrainer: Base={base_reward:.3f}, Confidence={confidence_adjustment:.3f}, Contradictions={contradiction_penalty:.3f}, Final={final_reward:.3f}")
            
            return final_reward
            
        except Exception as e:
            logger.error(f"UnifiedTrainer calculate_unified_reward error: {e}")
            return 0.0
    
    def train_on_experience(self, state: List[float], action: int, reward: float, action_probs: List[float]):
        """Train the unified policy network."""
        try:
            # Get log probabilities
            log_probs = self.policy_network.get_action_log_probabilities(state)
            
            # Get log probability for the taken action
            log_prob = log_probs[0, action]
            
            # Policy gradient loss
            loss = -log_prob * reward
            
            # Add entropy bonus for exploration
            probs = torch.softmax(log_probs, dim=1)
            entropy = -torch.sum(probs * torch.log(probs + 1e-8))
            loss -= 0.01 * entropy  # Small entropy bonus
            
            # Backward pass
            self.optimizer.zero_grad()
            loss.backward()
            
            # Gradient clipping
            torch.nn.utils.clip_grad_norm_(self.policy_network.parameters(), max_norm=1.0)
            
            self.optimizer.step()
            
            # Update training count
            self.policy_network.training_steps += 1
            self.training_count += 1
            
            logger.info(f"UnifiedTrainer: Training step {self.training_count}, Loss {loss.item():.4f}, Reward {reward:.3f}")
            
        except Exception as e:
            logger.error(f"UnifiedTrainer train_on_experience error: {e}")

class UnifiedMercy:
    """
    Unified Mercy system combining human decision patterns, Mercy goals, and NARS-style reasoning.
    Single policy network handles all reasoning internally.
    """
    
    def __init__(self):
        # Initialize components
        self.state_encoder = StateEncoder()
        self.memory = UnifiedMemory()
        
        # Initialize unified policy network
        self.policy_network = UnifiedPolicyNetwork()
        
        # Initialize unified trainer
        self.trainer = UnifiedTrainer(self.policy_network, self.memory)
        
        # State tracking
        self.last_state = None
        self.last_action = None
        self.last_experience = None
        
        logger.info("UnifiedMercy: Initialized successfully")
    
    def process_input(self, user_input: str, user_feedback: Optional[str] = None) -> Dict:
        """
        Process input using unified reasoning.
        Like NARS, handles all reasoning in a single, coherent system.
        """
        
        # Step 1: Learn from previous feedback (if any)
        if self.last_experience and user_feedback:
            # Calculate unified reward
            reward = self.trainer.calculate_unified_reward(
                user_feedback,
                self.last_experience['action'],
                self.last_experience['confidence'],
                self.last_experience['contradictions']
            )
            
            # Train the unified policy network
            self.trainer.train_on_experience(
                self.last_experience['state'],
                self.last_experience['action_idx'],
                reward,
                self.last_experience['action_probs']
            )
        
        # Step 2: Process current input
        # Learn: Create state vector
        state_vector = self.state_encoder.create_state_vector(user_input)
        self.last_state = state_vector
        
        # Remember: Unified policy network selects action
        action, confidence = self.policy_network.select_action(state_vector)
        
        # Act: Generate response based on unified decision
        response = self._generate_unified_response(user_input, action, confidence)
        
        # Modify: Create scar with contradiction checking
        scar_id = str(uuid.uuid4())
        scar = Scar(
            id=scar_id,
            content=f"User: {user_input} | Mercy: {response}",
            scar_type="interaction",
            truth_value=TruthValue(positive_evidence=0.5, total_evidence=1.0),
            created_at=datetime.now(),
            last_accessed=datetime.now()
        )
        
        # Add scar and check for contradictions
        memory_result = self.memory.add_scar_with_contradiction_check(scar)
        contradictions = memory_result['contradictions_found']
        
        # Map action to index for training
        action_idx = 0 if action == 'Assume_Coherence' else 1
        action_probs = self.policy_network.get_action_probabilities(state_vector)
        
        # Store experience for next learning step
        self.last_experience = {
            'state': state_vector,
            'action': action,
            'action_idx': action_idx,
            'action_probs': action_probs,
            'confidence': confidence,
            'contradictions': contradictions
        }
        
        self.last_action = action
        
        return {
            'action': action,
            'confidence': confidence,
            'response': response,
            'contradictions_found': contradictions,
            'memory_result': memory_result,
            'state_vector': state_vector
        }
    
    def _generate_unified_response(self, user_input: str, action: str, confidence: float) -> str:
        """
        Generate response using unified reasoning.
        Confidence determines response certainty, not separate angel/demon.
        """
        
        # Emergent Question_User state: when confidence is low
        if confidence < 0.3:
            return "I'm not sure about this. Could you clarify?"
        
        # Action-based responses with confidence consideration
        if action == 'Assume_Coherence':
            if confidence > 0.7:
                return "This aligns well with my understanding."
            else:
                return "This seems to fit with what I understand, though I'm not entirely sure."
        elif action == 'Assume_Novelty':
            if confidence > 0.7:
                return "This introduces new patterns that I need to consider."
            else:
                return "This seems different from what I've learned before."
        else:
            return "I'm not sure about this. Could you clarify?"
    
    def get_status(self) -> Dict:
        """Get unified system status."""
        memory_summary = self.memory.get_contradiction_summary()
        network_status = self.policy_network.get_status()
        
        return {
            'scar_count': len(self.memory.scars),
            'contradictions_total': memory_summary['total_contradictions'],
            'strong_beliefs': memory_summary['strong_beliefs'],
            'training_steps': network_status['training_steps'],
            'exploration_rate': network_status['exploration_rate'],
            'total_parameters': network_status['total_parameters']
        }
    
    def get_reasoning_summary(self) -> Dict:
        """Get summary of unified reasoning patterns."""
        return {
            'last_action': self.last_action,
            'last_confidence': self.last_experience['confidence'] if self.last_experience else None,
            'last_contradictions': self.last_experience['contradictions'] if self.last_experience else None,
            'memory_summary': self.memory.get_contradiction_summary()
        }

def test_unified_mercy():
    """Test the unified Mercy system."""
    print("Testing Unified Mercy Architecture")
    print("="*50)
    
    # Create system
    mercy = UnifiedMercy()
    
    # Test inputs designed to test unified reasoning
    test_inputs = [
        "Hello, how are you?",  # Neutral - should show uncertainty
        "The sky is blue.",     # Coherent statement
        "The sky is red.",      # Contradicts previous - should trigger contradiction handling
        "What is quantum physics?",  # Novel topic
        "The sky is blue.",     # Reinforces previous
        "Everything is meaningless.",  # Novel philosophical
    ]
    
    print("Testing unified reasoning:")
    print("-" * 50)
    
    for i, test_input in enumerate(test_inputs, 1):
        result = mercy.process_input(test_input)
        print(f"Input {i}: {test_input}")
        print(f"  Action: {result['action']} (confidence: {result['confidence']:.3f})")
        print(f"  Response: {result['response']}")
        print(f"  Contradictions: {result['contradictions_found']}")
        print()
    
    # Test learning with feedback
    print("Testing unified learning:")
    print("-" * 50)
    
    test_input = "The sky is blue."
    
    # First interaction
    result1 = mercy.process_input(test_input)
    print(f"Before feedback: {result1['action']} (confidence: {result1['confidence']:.3f})")
    
    # With positive feedback
    result2 = mercy.process_input(test_input, "That's correct!")
    print(f"After positive feedback: {result2['action']} (confidence: {result2['confidence']:.3f})")
    
    # With negative feedback
    result3 = mercy.process_input(test_input, "That's wrong!")
    print(f"After negative feedback: {result3['action']} (confidence: {result3['confidence']:.3f})")
    
    # Check status
    status = mercy.get_status()
    print(f"\nUnified System Status:")
    print(f"  Scar Count: {status['scar_count']}")
    print(f"  Total Contradictions: {status['contradictions_total']}")
    print(f"  Strong Beliefs: {status['strong_beliefs']}")
    print(f"  Training Steps: {status['training_steps']}")
    print(f"  Exploration Rate: {status['exploration_rate']:.3f}")
    
    # Show reasoning summary
    reasoning_summary = mercy.get_reasoning_summary()
    print(f"\nUnified Reasoning Summary:")
    print(f"  Last Action: {reasoning_summary['last_action']}")
    print(f"  Last Confidence: {reasoning_summary['last_confidence']:.3f}")
    print(f"  Last Contradictions: {reasoning_summary['last_contradictions']}")
    
    return mercy

if __name__ == "__main__":
    mercy = test_unified_mercy() 