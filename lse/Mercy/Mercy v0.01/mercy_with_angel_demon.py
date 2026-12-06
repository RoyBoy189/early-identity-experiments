#!/usr/bin/env python3
"""
Mercy with Angel-Demon Balance
==============================
Implements the ASE Engine that balances Angel (coherence) and Demon (novelty) ESFMs.
This is the core of Mercy's philosophical approach - not always agreeing with one side.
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

class AngelESFM:
    """Angel ESFM - Promotes coherence and consistency."""
    
    def __init__(self):
        self.name = "Angel"
        self.coherence_threshold = 0.6
        self.consistency_bonus = 0.3
        
    def evaluate(self, user_input: str, existing_scars: List[Scar]) -> Dict[str, float]:
        """Evaluate input for coherence with existing beliefs."""
        try:
            # Calculate coherence score
            coherence_score = 0.0
            consistency_count = 0
            
            if not existing_scars:
                # No existing beliefs - neutral coherence
                coherence_score = 0.5
            else:
                # Check coherence with existing scars
                user_words = set(user_input.lower().split())
                
                for scar in existing_scars:
                    scar_words = set(scar.content.lower().split())
                    # Calculate word overlap as coherence measure
                    overlap = len(user_words.intersection(scar_words))
                    if overlap > 0:
                        coherence_score += overlap / len(user_words)
                        consistency_count += 1
                
                if consistency_count > 0:
                    coherence_score /= consistency_count
                else:
                    coherence_score = 0.3  # Low coherence if no overlap
            
            # Angel prefers high coherence
            angel_score = min(1.0, coherence_score + self.consistency_bonus)
            
            logger.info(f"AngelESFM: Coherence score {coherence_score:.3f} → Angel score {angel_score:.3f}")
            
            return {
                'coherence_score': coherence_score,
                'angel_score': angel_score,
                'consistency_count': consistency_count,
                'recommendation': 'Assume_Coherence' if angel_score > self.coherence_threshold else 'Question_User'
            }
            
        except Exception as e:
            logger.error(f"AngelESFM Error: {e}")
            return {
                'coherence_score': 0.5,
                'angel_score': 0.5,
                'consistency_count': 0,
                'recommendation': 'Question_User'
            }

class DemonESFM:
    """Demon ESFM - Promotes novelty and contradiction."""
    
    def __init__(self):
        self.name = "Demon"
        self.novelty_threshold = 0.4
        self.contradiction_bonus = 0.2
        
    def evaluate(self, user_input: str, existing_scars: List[Scar]) -> Dict[str, float]:
        """Evaluate input for novelty and contradiction."""
        try:
            # Calculate novelty score
            novelty_score = 0.0
            contradiction_count = 0
            
            if not existing_scars:
                # No existing beliefs - high novelty
                novelty_score = 0.8
            else:
                # Check novelty against existing scars
                user_words = set(user_input.lower().split())
                
                for scar in existing_scars:
                    scar_words = set(scar.content.lower().split())
                    # Calculate word overlap as contradiction measure
                    overlap = len(user_words.intersection(scar_words))
                    if overlap > 0:
                        # Some overlap - check for contradiction
                        if overlap < len(user_words) * 0.7:  # Partial overlap suggests contradiction
                            novelty_score += 0.5
                            contradiction_count += 1
                        else:
                            # High overlap - low novelty
                            novelty_score += 0.1
                    else:
                        # No overlap - high novelty
                        novelty_score += 0.8
                
                if len(existing_scars) > 0:
                    novelty_score /= len(existing_scars)
            
            # Demon prefers high novelty
            demon_score = min(1.0, novelty_score + self.contradiction_bonus)
            
            logger.info(f"DemonESFM: Novelty score {novelty_score:.3f} → Demon score {demon_score:.3f}")
            
            return {
                'novelty_score': novelty_score,
                'demon_score': demon_score,
                'contradiction_count': contradiction_count,
                'recommendation': 'Assume_Novelty' if demon_score > self.novelty_threshold else 'Question_User'
            }
            
        except Exception as e:
            logger.error(f"DemonESFM Error: {e}")
            return {
                'novelty_score': 0.5,
                'demon_score': 0.5,
                'contradiction_count': 0,
                'recommendation': 'Question_User'
            }

class ASEEngine:
    """Adaptive Synthesis Engine - Balances Angel and Demon."""
    
    def __init__(self, scar_memory: ScarMemory):
        self.angel_esfm = AngelESFM()
        self.demon_esfm = DemonESFM()
        self.scar_memory = scar_memory
        self.arbitration_history = []
        
    def resolve_contradiction(self, user_input: str) -> Dict[str, Any]:
        """Resolve contradiction between Angel and Demon ESFMs."""
        try:
            # Get existing scars
            existing_scars = list(self.scar_memory.scars.values())
            
            # Get Angel evaluation
            angel_result = self.angel_esfm.evaluate(user_input, existing_scars)
            
            # Get Demon evaluation
            demon_result = self.demon_esfm.evaluate(user_input, existing_scars)
            
            # Calculate arbitration
            angel_score = angel_result['angel_score']
            demon_score = demon_result['demon_score']
            
            # Determine final action based on balance
            if angel_score > demon_score + 0.2:
                # Angel significantly stronger - Assume_Coherence
                final_action = 'Assume_Coherence'
                confidence = angel_score
                reason = f"Angel dominant (Angel: {angel_score:.3f}, Demon: {demon_score:.3f})"
            elif demon_score > angel_score + 0.2:
                # Demon significantly stronger - Assume_Novelty
                final_action = 'Assume_Novelty'
                confidence = demon_score
                reason = f"Demon dominant (Angel: {angel_score:.3f}, Demon: {demon_score:.3f})"
            else:
                # Close balance - Question_User (emergent state)
                final_action = 'Question_User'
                confidence = min(angel_score, demon_score)
                reason = f"Balanced conflict (Angel: {angel_score:.3f}, Demon: {demon_score:.3f})"
            
            # Store arbitration history
            arbitration_record = {
                'timestamp': datetime.now(),
                'user_input': user_input,
                'angel_score': angel_score,
                'demon_score': demon_score,
                'final_action': final_action,
                'confidence': confidence,
                'reason': reason
            }
            self.arbitration_history.append(arbitration_record)
            
            logger.info(f"ASEEngine: {reason}")
            logger.info(f"ASEEngine: Final action '{final_action}' with confidence {confidence:.3f}")
            
            return {
                'final_action': final_action,
                'confidence': confidence,
                'angel_score': angel_score,
                'demon_score': demon_score,
                'reason': reason,
                'angel_result': angel_result,
                'demon_result': demon_result
            }
            
        except Exception as e:
            logger.error(f"ASEEngine Error: {e}")
            return {
                'final_action': 'Question_User',
                'confidence': 0.5,
                'angel_score': 0.5,
                'demon_score': 0.5,
                'reason': 'Error in arbitration',
                'angel_result': {},
                'demon_result': {}
            }
    
    def get_arbitration_history(self) -> List[Dict]:
        """Get history of arbitration decisions."""
        return self.arbitration_history

class MercyWithAngelDemon:
    """Mercy system with proper Angel-Demon balance."""
    
    def __init__(self):
        # Initialize components
        self.state_encoder = StateEncoder()
        self.scar_memory = ScarMemory()
        
        # Initialize ASE Engine
        self.ase_engine = ASEEngine(self.scar_memory)
        
        # Initialize stable policy network
        self.policy_network_manager = MercyPolicyNetworkManager()
        self.policy_network_manager.initialize(input_size=22, hidden_size=64)
        
        # State tracking
        self.last_state = None
        self.last_action = None
        self.last_experience = None
        self.last_arbitration = None
        
        logger.info("MercyWithAngelDemon: Initialized successfully")
    
    def process_input(self, user_input: str, user_feedback: Optional[str] = None) -> Dict:
        """Process user input with Angel-Demon arbitration."""
        
        # Step 1: Learn from previous feedback (if any)
        if self.last_experience and user_feedback:
            # Calculate reward based on feedback
            feedback_lower = user_feedback.lower()
            if any(word in feedback_lower for word in ['perfect', 'excellent', 'amazing', 'great', 'good']):
                reward = 1.0
            elif any(word in feedback_lower for word in ['terrible', 'awful', 'horrible', 'bad', 'wrong']):
                reward = -1.0
            else:
                reward = 0.0
            
            # Train the policy network
            self.policy_network_manager.train_on_experience(
                self.last_experience['state'],
                self.last_experience['action'],
                reward,
                self.last_experience['action_probs']
            )
        
        # Step 2: Process current input
        # Learn: Create state vector
        state_vector = self.state_encoder.create_state_vector(user_input)
        self.last_state = state_vector
        
        # Remember: Policy network gets probabilities (but we'll use ASE for final decision)
        action_probs = self.policy_network_manager.get_action_probabilities(state_vector)
        
        # Act: ASE engine resolves contradiction between Angel and Demon
        arbitration_result = self.ase_engine.resolve_contradiction(user_input)
        final_action = arbitration_result['final_action']
        confidence = arbitration_result['confidence']
        
        # Map ASE action to policy network format for training
        if final_action == 'Assume_Coherence':
            action_idx = 0
        elif final_action == 'Assume_Novelty':
            action_idx = 1
        else:  # Question_User
            action_idx = 0  # Default to coherence for training
        
        # Modify: Create new scar
        scar_id = str(uuid.uuid4())
        scar = Scar(
            id=scar_id,
            content=f"User: {user_input} | Mercy: {self._generate_response(user_input, final_action)}",
            scar_type="interaction",
            truth_value=TruthValue(positive_evidence=0.5, total_evidence=1.0),
            created_at=datetime.now(),
            last_accessed=datetime.now()
        )
        self.scar_memory.add_scar(scar)
        
        # Store experience for next learning step
        self.last_experience = {
            'state': state_vector,
            'action': action_idx,
            'action_probs': action_probs,
            'confidence': confidence
        }
        
        self.last_action = final_action
        self.last_arbitration = arbitration_result
        
        return {
            'action': final_action,
            'confidence': confidence,
            'action_probs': action_probs,
            'state_vector': state_vector,
            'response': self._generate_response(user_input, final_action),
            'angel_score': arbitration_result['angel_score'],
            'demon_score': arbitration_result['demon_score'],
            'reason': arbitration_result['reason']
        }
    
    def _generate_response(self, user_input: str, action: str) -> str:
        """Generate response based on ASE action."""
        # Get confidence from the last experience
        confidence = self.last_experience['confidence'] if self.last_experience else 0.5
        
        # Emergent Question_User state: when confidence is low
        if confidence < 0.3:
            return "I'm not sure about this. Could you clarify?"
        
        # Action-based responses
        if action == 'Assume_Coherence':
            return "This seems to fit with what I understand, though I'm not entirely sure."
        elif action == 'Assume_Novelty':
            return "This introduces new patterns that I need to consider."
        else:  # Question_User
            return "I'm not sure about this. Could you clarify?"
    
    def get_status(self) -> Dict:
        """Get system status with Angel-Demon information."""
        arbitration_history = self.ase_engine.get_arbitration_history()
        
        # Calculate Angel vs Demon balance
        angel_wins = sum(1 for record in arbitration_history if record['angel_score'] > record['demon_score'])
        demon_wins = sum(1 for record in arbitration_history if record['demon_score'] > record['angel_score'])
        balanced = len(arbitration_history) - angel_wins - demon_wins
        
        return {
            'scar_count': len(self.scar_memory.scars),
            'arbitration_count': len(arbitration_history),
            'angel_wins': angel_wins,
            'demon_wins': demon_wins,
            'balanced_decisions': balanced,
            'policy_network_params': self.policy_network_manager.get_status()['total_parameters'],
            'exploration_rate': self.policy_network_manager.get_status()['exploration_rate']
        }
    
    def get_arbitration_summary(self) -> Dict:
        """Get summary of recent arbitration decisions."""
        history = self.ase_engine.get_arbitration_history()
        recent_history = history[-10:] if len(history) > 10 else history
        
        summary = {
            'total_decisions': len(history),
            'recent_decisions': len(recent_history),
            'recent_actions': {},
            'angel_demon_balance': {}
        }
        
        # Count recent actions
        for record in recent_history:
            action = record['final_action']
            summary['recent_actions'][action] = summary['recent_actions'].get(action, 0) + 1
        
        # Calculate Angel-Demon balance
        if recent_history:
            avg_angel_score = np.mean([r['angel_score'] for r in recent_history])
            avg_demon_score = np.mean([r['demon_score'] for r in recent_history])
            summary['angel_demon_balance'] = {
                'avg_angel_score': avg_angel_score,
                'avg_demon_score': avg_demon_score,
                'balance_ratio': avg_angel_score / avg_demon_score if avg_demon_score > 0 else float('inf')
            }
        
        return summary

def test_mercy_with_angel_demon():
    """Test the Mercy system with Angel-Demon balance."""
    print("Testing Mercy with Angel-Demon Balance")
    print("="*50)
    
    # Create system
    mercy = MercyWithAngelDemon()
    
    # Test inputs designed to trigger different Angel-Demon responses
    test_inputs = [
        "Hello, how are you?",  # Neutral - should be balanced
        "The sky is blue.",     # Coherent statement - Angel should prefer
        "The sky is red.",      # Contradicts previous - Demon should prefer
        "What is quantum physics?",  # Novel topic - Demon should prefer
        "The sky is blue.",     # Reinforces previous - Angel should prefer
        "Everything is meaningless.",  # Novel philosophical - Demon should prefer
        "The sky is blue and beautiful.",  # Elaborates on previous - Angel should prefer
    ]
    
    print("Testing Angel-Demon arbitration:")
    print("-" * 50)
    
    for i, test_input in enumerate(test_inputs, 1):
        result = mercy.process_input(test_input)
        print(f"Input {i}: {test_input}")
        print(f"  Action: {result['action']} (confidence: {result['confidence']:.3f})")
        print(f"  Response: {result['response']}")
        print(f"  Angel Score: {result['angel_score']:.3f}, Demon Score: {result['demon_score']:.3f}")
        print(f"  Reason: {result['reason']}")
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
    print(f"  Scar Count: {status['scar_count']}")
    print(f"  Arbitration Count: {status['arbitration_count']}")
    print(f"  Angel Wins: {status['angel_wins']}")
    print(f"  Demon Wins: {status['demon_wins']}")
    print(f"  Balanced Decisions: {status['balanced_decisions']}")
    
    # Show arbitration summary
    arbitration_summary = mercy.get_arbitration_summary()
    print(f"\nArbitration Summary:")
    print(f"  Total Decisions: {arbitration_summary['total_decisions']}")
    print(f"  Recent Actions: {arbitration_summary['recent_actions']}")
    if 'angel_demon_balance' in arbitration_summary:
        balance = arbitration_summary['angel_demon_balance']
        print(f"  Avg Angel Score: {balance['avg_angel_score']:.3f}")
        print(f"  Avg Demon Score: {balance['avg_demon_score']:.3f}")
        print(f"  Balance Ratio: {balance['balance_ratio']:.3f}")
    
    return mercy

if __name__ == "__main__":
    mercy = test_mercy_with_angel_demon() 