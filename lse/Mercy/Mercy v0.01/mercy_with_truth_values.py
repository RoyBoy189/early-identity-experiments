#!/usr/bin/env python3
"""
Mercy with Truth Values - Phase 2
=================================
Combines the stable policy network with scar memory and truth values.
Preserves the working foundation while adding back philosophical depth.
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

# Import the stable policy network
from mercy_policy_network import MercyPolicyNetworkManager
from state_encoder import StateEncoder
from scar_memory import ScarMemory
from mercy_core import Scar, TruthValue

class TruthValueScarMemory(ScarMemory):
    """Enhanced scar memory with truth value tracking."""
    
    def __init__(self):
        super().__init__()
        self.truth_value_history = {}  # Track truth value changes
        self.belief_strength_threshold = 0.7  # Threshold for strong beliefs
        
    def add_scar_with_truth_value(self, content: str, scar_type: str = "interaction", 
                                 initial_truth_value: float = 0.5) -> str:
        """Add a scar with initial truth value."""
        try:
            # Create scar with truth value
            scar = Scar(
                id=str(uuid.uuid4()),
                content=content,
                scar_type=scar_type,
                truth_value=TruthValue(
                    positive_evidence=initial_truth_value,
                    total_evidence=1.0
                ),
                created_at=datetime.now(),
                last_accessed=datetime.now()
            )
            
            # Add to memory
            success = self.add_scar(scar)
            if success:
                # Track truth value history
                self.truth_value_history[scar.id] = [{
                    'value': initial_truth_value,
                    'timestamp': datetime.now(),
                    'reason': 'initial'
                }]
                logger.info(f"TruthValueScarMemory: Added scar {scar.id} with truth value {initial_truth_value:.3f}")
                return scar.id
            else:
                logger.error(f"TruthValueScarMemory: Failed to add scar")
                return None
                
        except Exception as e:
            logger.error(f"TruthValueScarMemory Error in add_scar_with_truth_value: {e}")
            return None
    
    def update_truth_value(self, scar_id: str, new_evidence: float, reason: str = "feedback") -> bool:
        """Update truth value based on new evidence."""
        try:
            scar = self.get_scar(scar_id)
            if not scar:
                logger.error(f"TruthValueScarMemory: Scar {scar_id} not found")
                return False
            
            # Update truth value
            old_value = scar.truth_value.positive_evidence / scar.truth_value.total_evidence
            scar.truth_value.positive_evidence += new_evidence
            scar.truth_value.total_evidence += 1.0
            new_value = scar.truth_value.positive_evidence / scar.truth_value.total_evidence
            
            # Track history
            if scar_id not in self.truth_value_history:
                self.truth_value_history[scar_id] = []
            
            self.truth_value_history[scar_id].append({
                'value': new_value,
                'timestamp': datetime.now(),
                'reason': reason,
                'evidence': new_evidence
            })
            
            logger.info(f"TruthValueScarMemory: Updated scar {scar_id} truth value {old_value:.3f} → {new_value:.3f}")
            return True
            
        except Exception as e:
            logger.error(f"TruthValueScarMemory Error in update_truth_value: {e}")
            return False
    
    def get_belief_strength(self, scar_id: str) -> float:
        """Get belief strength based on truth value."""
        try:
            scar = self.get_scar(scar_id)
            if not scar:
                return 0.5  # Neutral if scar not found
            
            truth_value = scar.truth_value.positive_evidence / scar.truth_value.total_evidence
            # Convert to belief strength (0.0 = very weak, 1.0 = very strong)
            belief_strength = abs(truth_value - 0.5) * 2  # Scale to 0-1
            return belief_strength
            
        except Exception as e:
            logger.error(f"TruthValueScarMemory Error in get_belief_strength: {e}")
            return 0.5
    
    def get_strong_beliefs(self) -> List[Scar]:
        """Get scars with strong beliefs (above threshold)."""
        strong_beliefs = []
        for scar in self.scars.values():
            belief_strength = self.get_belief_strength(scar.id)
            if belief_strength > self.belief_strength_threshold:
                strong_beliefs.append(scar)
        return strong_beliefs
    
    def get_contradictory_beliefs(self, new_content: str) -> List[Scar]:
        """Find scars that might contradict new content (simplified)."""
        # This is a simplified contradiction detection
        # In full Mercy, this would use the ASE engine
        contradictory_scars = []
        
        # Simple keyword-based contradiction detection
        new_words = set(new_content.lower().split())
        
        for scar in self.scars.values():
            scar_words = set(scar.content.lower().split())
            # Check for word overlap (simplified contradiction)
            overlap = len(new_words.intersection(scar_words))
            if overlap > 0 and overlap < len(new_words) * 0.5:  # Partial overlap
                contradictory_scars.append(scar)
        
        return contradictory_scars

class TruthValueTrainer:
    """Trainer that considers truth values and belief strength."""
    
    def __init__(self, policy_network_manager: MercyPolicyNetworkManager, 
                 scar_memory: TruthValueScarMemory):
        self.policy_network_manager = policy_network_manager
        self.scar_memory = scar_memory
        self.training_count = 0
        
    def calculate_truth_aware_reward(self, feedback: str, action: int, 
                                   action_probs: List[float], involved_scars: List[str]) -> float:
        """Calculate reward considering truth values and belief strength."""
        feedback_lower = feedback.lower()
        
        # Base reward from feedback
        if any(word in feedback_lower for word in ['perfect', 'excellent', 'amazing', 'great', 'good']):
            base_reward = 1.0
        elif any(word in feedback_lower for word in ['terrible', 'awful', 'horrible', 'bad', 'wrong']):
            base_reward = -1.0
        elif any(word in feedback_lower for word in ['okay', 'fine', 'alright', 'neutral']):
            base_reward = 0.0
        else:
            base_reward = 0.0
        
        # Truth value adjustment
        truth_adjustment = 0.0
        if involved_scars:
            # Consider belief strength of involved scars
            total_belief_strength = 0.0
            for scar_id in involved_scars:
                belief_strength = self.scar_memory.get_belief_strength(scar_id)
                total_belief_strength += belief_strength
            
            avg_belief_strength = total_belief_strength / len(involved_scars)
            
            # Stronger beliefs should have more impact on reward
            truth_adjustment = base_reward * avg_belief_strength * 0.2
        
        # Confidence adjustment
        confidence = action_probs[action]
        confidence_adjustment = (confidence - 0.5) * 0.1
        
        total_reward = base_reward + truth_adjustment + confidence_adjustment
        
        # Clip reward
        total_reward = np.clip(total_reward, -1.5, 1.5)
        
        return total_reward
    
    def train_on_experience(self, state_vector: List[float], action: int, 
                           reward: float, action_probs: List[float]):
        """Train the network on experience."""
        try:
            # Train the policy network
            result = self.policy_network_manager.train_on_experience(
                state_vector, action, reward, action_probs
            )
            
            self.training_count += 1
            
            logger.info(f"TruthValueTrainer: Trained on experience {self.training_count}")
            logger.info(f"  Reward: {reward:.3f}")
            
            return result
            
        except Exception as e:
            logger.error(f"TruthValueTrainer Error: {e}")
            return None

class MercyWithTruthValues:
    """Mercy system with truth values and stable policy network."""
    
    def __init__(self):
        # Initialize components
        self.state_encoder = StateEncoder()
        self.scar_memory = TruthValueScarMemory()
        
        # Initialize stable policy network
        self.policy_network_manager = MercyPolicyNetworkManager()
        self.policy_network_manager.initialize(input_size=22, hidden_size=64)
        
        # Initialize trainer
        self.trainer = TruthValueTrainer(self.policy_network_manager, self.scar_memory)
        
        # Action mapping
        self.actions = ['Assume_Coherence', 'Assume_Novelty']
        
        # State tracking
        self.last_state = None
        self.last_action = None
        self.last_experience = None
        self.last_involved_scars = []
        
        logger.info("MercyWithTruthValues: Initialized successfully")
    
    def process_input(self, user_input: str, user_feedback: Optional[str] = None) -> Dict:
        """Process user input with truth value consideration."""
        
        # Step 1: Learn from previous feedback (if any)
        if self.last_experience and user_feedback:
            reward = self.trainer.calculate_truth_aware_reward(
                user_feedback,
                self.last_experience['action'],
                self.last_experience['action_probs'],
                self.last_involved_scars
            )
            
            self.trainer.train_on_experience(
                self.last_experience['state'],
                self.last_experience['action'],
                reward,
                self.last_experience['action_probs']
            )
            
            # Update truth values of involved scars
            for scar_id in self.last_involved_scars:
                if 'good' in user_feedback.lower() or 'perfect' in user_feedback.lower():
                    self.scar_memory.update_truth_value(scar_id, 0.5, "positive_feedback")
                elif 'bad' in user_feedback.lower() or 'terrible' in user_feedback.lower():
                    self.scar_memory.update_truth_value(scar_id, -0.5, "negative_feedback")
        
        # Step 2: Process current input
        # Learn: Create state vector
        state_vector = self.state_encoder.create_state_vector(user_input)
        self.last_state = state_vector
        
        # Remember: Policy network selects action
        action_probs = self.policy_network_manager.get_action_probabilities(state_vector)
        action_idx = np.argmax(action_probs)
        action = self.actions[action_idx]
        
        # Act: Check for contradictions with existing beliefs
        contradictory_scars = self.scar_memory.get_contradictory_beliefs(user_input)
        self.last_involved_scars = [scar.id for scar in contradictory_scars]
        
        # Modify: Create new scar with truth value
        scar_id = self.scar_memory.add_scar_with_truth_value(
            content=f"User: {user_input} | Mercy: {self._generate_response(user_input, action)}",
            scar_type="interaction",
            initial_truth_value=0.5  # Start neutral
        )
        
        # Calculate confidence considering belief strength
        confidence = float(action_probs[action_idx])
        if contradictory_scars:
            # Adjust confidence based on belief strength of contradictory scars
            total_belief_strength = sum(
                self.scar_memory.get_belief_strength(scar.id) 
                for scar in contradictory_scars
            )
            avg_belief_strength = total_belief_strength / len(contradictory_scars)
            # Stronger contradictory beliefs reduce confidence
            confidence *= (1.0 - avg_belief_strength * 0.3)
        
        # Store experience for next learning step
        self.last_experience = {
            'state': state_vector,
            'action': action_idx,
            'action_probs': action_probs,
            'confidence': confidence
        }
        
        self.last_action = action
        
        return {
            'action': action,
            'confidence': confidence,
            'action_probs': action_probs,
            'state_vector': state_vector,
            'response': self._generate_response(user_input, action),
            'involved_scars': self.last_involved_scars,
            'contradictory_beliefs': len(contradictory_scars)
        }
    
    def _generate_response(self, user_input: str, action: str) -> str:
        """Generate response based on action and belief strength."""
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
    
    def get_status(self) -> Dict:
        """Get system status with truth value information."""
        strong_beliefs = self.scar_memory.get_strong_beliefs()
        
        return {
            'training_count': self.trainer.training_count,
            'scar_count': len(self.scar_memory.scars),
            'strong_beliefs_count': len(strong_beliefs),
            'policy_network_params': self.policy_network_manager.get_status()['total_parameters'],
            'exploration_rate': self.policy_network_manager.get_status()['exploration_rate'],
            'truth_value_history_entries': sum(len(history) for history in self.scar_memory.truth_value_history.values())
        }
    
    def get_truth_value_summary(self) -> Dict:
        """Get summary of truth values and beliefs."""
        truth_summary = {}
        
        for scar_id, scar in self.scar_memory.scars.items():
            truth_value = scar.truth_value.positive_evidence / scar.truth_value.total_evidence
            belief_strength = self.scar_memory.get_belief_strength(scar_id)
            
            truth_summary[scar_id] = {
                'content': scar.content[:50] + "..." if len(scar.content) > 50 else scar.content,
                'truth_value': truth_value,
                'belief_strength': belief_strength,
                'is_strong_belief': belief_strength > self.scar_memory.belief_strength_threshold
            }
        
        return truth_summary

def test_mercy_with_truth_values():
    """Test the Mercy system with truth values."""
    print("Testing Mercy with Truth Values")
    print("="*50)
    
    # Create system
    mercy = MercyWithTruthValues()
    
    # Test inputs
    test_inputs = [
        "Hello, how are you?",
        "The sky is blue.",
        "The sky is red.",  # Contradicts previous belief
        "What is quantum physics?",
        "The sky is blue."  # Reinforces previous belief
    ]
    
    print("Testing with truth values:")
    print("-" * 50)
    
    for i, test_input in enumerate(test_inputs, 1):
        result = mercy.process_input(test_input)
        print(f"Input {i}: {test_input}")
        print(f"  Action: {result['action']} (confidence: {result['confidence']:.3f})")
        print(f"  Response: {result['response']}")
        print(f"  Contradictory beliefs: {result['contradictory_beliefs']}")
        print()
    
    # Test learning with feedback
    print("Testing learning with feedback:")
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
    print(f"\nSystem Status:")
    print(f"  Training Count: {status['training_count']}")
    print(f"  Scar Count: {status['scar_count']}")
    print(f"  Strong Beliefs: {status['strong_beliefs_count']}")
    print(f"  Truth Value History Entries: {status['truth_value_history_entries']}")
    
    # Show truth value summary
    truth_summary = mercy.get_truth_value_summary()
    print(f"\nTruth Value Summary:")
    for scar_id, info in truth_summary.items():
        print(f"  {scar_id[:8]}...: Truth={info['truth_value']:.3f}, Belief={info['belief_strength']:.3f}, Strong={info['is_strong_belief']}")
    
    return mercy

if __name__ == "__main__":
    mercy = test_mercy_with_truth_values() 