#!/usr/bin/env python3
"""
Mercy AI System - Main Engine
=============================
Main orchestrator that coordinates all components of the Mercy AI system.
Handles the complete LRA-M cycle, user interaction, and system state management.
"""

import sys
import logging
import json
import time
import numpy as np
from typing import Dict, List, Any, Optional, Tuple
from mercy_core import config, VectorUtils
from scar_memory import ScarMemory
from state_encoder import StateEncoder
from policy_network import PolicyNetwork
from ase_engine import AseEngine
from reinforce_trainer import ReinforceTrainer
from lfs_engine import LFS_Engine
from bt_evolution_engine import BTEvolutionEngine
from sequential_learning_manager import SequentialLearningManager
from datetime import datetime

logger = logging.getLogger(__name__)

class MercyEngine:
    """Main orchestrator for the Mercy AI system."""
    
    def __init__(self):
        # Core components
        self.scar_memory: Optional[ScarMemory] = None
        self.state_encoder: Optional[StateEncoder] = None
        self.policy_network: Optional[PolicyNetwork] = None
        self.ase_engine: Optional[AseEngine] = None
        self.reinforce_trainer: Optional[ReinforceTrainer] = None
        self.lfs_engine: Optional[LFS_Engine] = None
        
        # New advanced components
        self.bt_evolution_engine: Optional[BTEvolutionEngine] = None
        self.sequential_learning_manager: Optional[SequentialLearningManager] = None
        
        # State management
        self.action_history: List[Dict[str, Any]] = []
        self.session_start_time: float = 0.0
        self.interaction_count: int = 0
        self.last_state: Optional[List[float]] = None
        self.last_action: Optional[int] = None
        self.last_experience: Optional[Dict[str, Any]] = None # Added for learning loop
        
        # Configuration
        self.debug_mode: bool = False
        
        logger.info("MercyEngine: Initialized")
    
    def initialize(self) -> bool:
        """Initialize all components of the Mercy AI system."""
        try:
            logger.info("MercyEngine: Starting initialization")
            
            # Initialize core components
            logger.info("MercyEngine: Initializing ScarMemory")
            self.scar_memory = ScarMemory()
            
            logger.info("MercyEngine: Initializing StateEncoder")
            self.state_encoder = StateEncoder()
            
            logger.info("MercyEngine: Initializing PolicyNetwork")
            self.policy_network = PolicyNetwork(
                input_size=22,  # Match StateEncoder output dimensions
                hidden_size=config.get("POLICY_HIDDEN_SIZE", 64),
                output_size=config.get("POLICY_OUTPUT_SIZE", 3)
            )
            
            logger.info("MercyEngine: Initializing ASE Engine")
            self.ase_engine = AseEngine()
            self.ase_engine.initialize(self.scar_memory)
            
            logger.info("MercyEngine: Initializing LFS Engine")
            self.lfs_engine = LFS_Engine()
            self.lfs_engine.initialize(self.scar_memory)
            
            logger.info("MercyEngine: Initializing ReinforceTrainer")
            # Create PolicyNetworkManager to wrap the PolicyNetwork
            from policy_network import PolicyNetworkManager
            import torch.optim as optim
            
            policy_network_manager = PolicyNetworkManager()
            policy_network_manager.policy_network = self.policy_network
            policy_network_manager.optimizer = optim.Adam(self.policy_network.parameters(), lr=0.001)
            
            self.reinforce_trainer = ReinforceTrainer(policy_network_manager, self.scar_memory)
            
            # Initialize new advanced components
            logger.info("MercyEngine: Initializing B(t) Evolution Engine")
            self.bt_evolution_engine = BTEvolutionEngine()
            self.bt_evolution_engine.initialize(self.scar_memory, self.lfs_engine)
            
            logger.info("MercyEngine: Initializing Sequential Learning Manager")
            self.sequential_learning_manager = SequentialLearningManager()
            self.sequential_learning_manager.initialize(self.scar_memory)
            
            # Initialize session tracking
            self.session_start_time = time.time()
            self.interaction_count = 0
            
            logger.info("MercyEngine: Initialization complete")
            return True
            
        except Exception as e:
            logger.error(f"MercyEngine Initialization Error: {e}")
            return False
    
    def process_user_input(self, user_input: str, user_feedback: str = None) -> Dict[str, Any]:
        """Process user input through the complete LRA-M cycle with proper learning loop."""
        try:
            logger.info(f"MercyEngine: Processing user input: {user_input[:50]}...")
            
            # --- Step 1: Learn from the PREVIOUS turn's feedback (THE FIX) ---
            if self.last_experience is not None and user_feedback is not None:
                logger.info("MercyEngine: Training on previous experience with feedback")
                
                # Get LFS status of the scar involved in the last action
                lfs_of_last_action = self.scar_memory.get_lfs_for_scar(self.last_experience['involved_scar_id'])
                
                # Calculate reward from user feedback and structural outcome
                reward = self._calculate_reward(user_feedback, lfs_of_last_action)
                
                # Train the policy network on the experience from the last turn
                self.reinforce_trainer.train_on_experience(self.last_experience, reward)
                
                logger.info(f"MercyEngine: Trained on experience with reward: {reward:.3f}")
            
            # --- Step 2: Process the CURRENT turn's input ---
            # Learn: Create state vector from input
            state_vector = self.state_encoder.create_state_vector({"text": user_input})
            self.last_state = state_vector
            
            # Get relevant scars for ASE
            relevant_scars = self.scar_memory.get_all_scars()[:5]  # Get first 5 scars for now
            
            # Act: ASE engine resolves contradiction (THIS IS THE ACTUAL DECISION)
            contradiction_data = {"text": user_input, "relevant_scars": relevant_scars}
            final_action, confidence, scar_ids, reason = self.ase_engine.resolve_contradiction(contradiction_data)
            metadata = {"scar_ids": scar_ids, "reason": reason}
            
            # Convert ASE action to policy network format for training
            if final_action == 'Assume_Coherence':
                action_index = 0
                action_probs = [0.8, 0.2]  # High coherence probability
            elif final_action == 'Assume_Novelty':
                action_index = 1
                action_probs = [0.2, 0.8]  # High novelty probability
            else:  # Question_User
                action_index = 0  # Default to coherence
                action_probs = [0.5, 0.5]  # Neutral
            
            # Calculate log probability of the ACTUAL action taken
            log_prob_of_action = np.log(action_probs[action_index])
            self.last_action = action_index
            
            # Generate response based on action
            response = self._generate_response(final_action, user_input, relevant_scars, confidence)
            
            # Modify: Create new scar from interaction
            involved_scar_id = self._create_interaction_scar(user_input, response, final_action, confidence, metadata)
            
            # Store the new experience for the NEXT turn's learning
            self.last_experience = {
                'state': state_vector,
                'action_log_prob': log_prob_of_action,
                'action_index': action_index,  # Store which action was taken
                'involved_scar_id': involved_scar_id
            }
            
            # Update advanced components
            self._update_advanced_components()
            
            # Update interaction count
            self.interaction_count += 1
            
            # Record action history
            self.action_history.append({
                'input': user_input,
                'action': final_action,
                'confidence': confidence,
                'response': response,
                'timestamp': time.time()
            })
            
            # Limit action history size
            if len(self.action_history) > config.get("MAX_ACTION_HISTORY", 1000):
                self.action_history = self.action_history[-config.get("MAX_ACTION_HISTORY", 1000):]
            
            result = {
                'success': True,
                'response': response,
                'action': final_action,
                'confidence': confidence,
                'metadata': metadata
            }
            
            logger.info(f"MercyEngine: Processed input successfully - Action: {final_action}, Confidence: {confidence:.3f}")
            return result
            
        except Exception as e:
            logger.error(f"MercyEngine Error in process_user_input: {e}")
            return {
                'success': False,
                'response': 'I encountered an error processing your input.',
                'action': 'Assume_Coherence',  # Default action
                'confidence': 0.0,  # Default confidence
                'error': str(e)
            }
    
    def _select_action(self, action_probs: List[float]) -> int:
        """Select action based on probabilities."""
        try:
            import numpy as np
            return np.random.choice(len(action_probs), p=action_probs)
        except Exception as e:
            logger.error(f"MercyEngine Error in _select_action: {e}")
            return 0  # Default to Assume_Coherence
    
    def _select_action_with_log_prob(self, action_probs: List[float]) -> Tuple[int, float]:
        """Select action based on probabilities and return log probability."""
        try:
            import numpy as np
            action_index = np.random.choice(len(action_probs), p=action_probs)
            log_prob_of_action = np.log(action_probs[action_index])
            return action_index, log_prob_of_action
        except Exception as e:
            logger.error(f"MercyEngine Error in _select_action_with_log_prob: {e}")
            return 0, 0.0 # Default to Assume_Coherence and 0.0
    
    def _index_to_action(self, action_index: int) -> str:
        """Convert action index to action string."""
        actions = ['Assume_Coherence', 'Assume_Novelty', 'Question_User']
        return actions[action_index] if 0 <= action_index < len(actions) else 'Assume_Coherence'
    
    def _generate_response(self, action: str, user_input: str, relevant_scars: List, confidence: float) -> str:
        """Generate response based on selected action."""
        try:
            if action == 'Assume_Coherence':
                if relevant_scars:
                    best_scar = relevant_scars[0]  # Use first scar for now
                    return f"This aligns with what I understand: {best_scar.content}"
                else:
                    return "This seems to fit with what I understand, though I'm not entirely sure."
            
            elif action == 'Assume_Novelty':
                return "This introduces new patterns I haven't encountered before. I'm learning from this interaction."
            
            elif action == 'Question_User':
                return "I'm uncertain about this. Could you help me understand better?"
            
            else:
                return "I'm processing this information."
                
        except Exception as e:
            logger.error(f"MercyEngine Error in _generate_response: {e}")
            return "I'm processing your input."
    
    def _create_interaction_scar(self, user_input: str, response: str, action: str, confidence: float, metadata: Dict[str, Any]) -> str:
        """Create a new scar from the interaction and return its ID."""
        try:
            from mercy_core import Scar, TruthValue
            
            scar = Scar(
                id=f"interaction_{self.interaction_count}",
                content=f"User: {user_input} | Mercy: {response}",
                scar_type='interaction',
                truth_value=TruthValue(positive_evidence=0.7, total_evidence=1.0),
                tags=['interaction', action.lower()]
            )
            scar.confidence = confidence
            scar.action = action
            scar.emotional_valence = metadata.get('emotional_valence', 0.0)
            scar.complexity_score = metadata.get('input_complexity', 0.0)
            
            self.scar_memory.add_scar(scar)
            logger.debug(f"MercyEngine: Created interaction scar {scar.id}")
            
            return scar.id
            
        except Exception as e:
            logger.error(f"MercyEngine Error in _create_interaction_scar: {e}")
            return "" # Return empty string on error
    
    def _calculate_reward(self, user_feedback: str, lfs_status: Optional[str]) -> float:
        """Calculate reward from user feedback and LFS status."""
        try:
            reward = 0.0
            
            # Base reward from user feedback sentiment
            feedback_lower = user_feedback.lower()
            if any(word in feedback_lower for word in ['good', 'great', 'excellent', 'helpful', 'correct']):
                reward += 1.0
            elif any(word in feedback_lower for word in ['bad', 'wrong', 'incorrect', 'unhelpful', 'confusing']):
                reward -= 1.0
            elif any(word in feedback_lower for word in ['okay', 'fine', 'alright', 'neutral']):
                reward += 0.0
            else:
                # Default neutral reward for unclear feedback
                reward += 0.0
            
            # Additional reward from LFS status
            if lfs_status == 'LFS_ORIGIN':
                reward += 0.5  # Bonus for maintaining origin
            elif lfs_status == 'LFS_DEATH':
                reward -= 0.5  # Penalty for death state
            elif lfs_status == 'LFS_TRANSFORMATION':
                reward += 0.2  # Small bonus for transformation
            
            # Clamp reward to reasonable range
            reward = max(-2.0, min(2.0, reward))
            
            logger.debug(f"MercyEngine: Calculated reward {reward:.3f} from feedback: {user_feedback[:30]}...")
            return reward
            
        except Exception as e:
            logger.error(f"MercyEngine Error in _calculate_reward: {e}")
            return 0.0  # Default neutral reward
    
    def _update_advanced_components(self) -> None:
        """Update advanced components after each interaction."""
        try:
            # Update B(t) Evolution Engine
            if self.bt_evolution_engine:
                self.bt_evolution_engine.process_interaction()
            
            # Update Sequential Learning Manager
            if self.sequential_learning_manager:
                self.sequential_learning_manager.process_interaction()
                
        except Exception as e:
            logger.error(f"MercyEngine Error in _update_advanced_components: {e}")
    
    def handle_user_feedback(self, feedback: str) -> Dict[str, Any]:
        """Handle user feedback for learning."""
        try:
            logger.info(f"MercyEngine: Processing user feedback: {feedback[:50]}...")
            
            # Create feedback scar
            from mercy_core import Scar, TruthValue
            
            feedback_scar = Scar(
                id=f"feedback_{int(time.time())}",
                content=feedback,
                scar_type='feedback',
                truth_value=TruthValue(positive_evidence=0.8, total_evidence=1.0),
                tags=['feedback']
            )
            feedback_scar.confidence = 0.8
            
            self.scar_memory.add_scar(feedback_scar)
            
            # Train on feedback if we have recent interaction data
            if self.last_state is not None and self.last_action is not None:
                # Simple reward based on feedback sentiment
                reward = 0.5  # Default neutral reward
                if any(word in feedback.lower() for word in ['good', 'correct', 'right', 'helpful']):
                    reward = 1.0
                elif any(word in feedback.lower() for word in ['bad', 'wrong', 'incorrect', 'useless']):
                    reward = -1.0
                
                # Create a simple action history for training
                from mercy_core import Action
                action_history = [Action(
                    action_type=self._index_to_action(self.last_action),
                    confidence=reward,  # Use reward as confidence
                    scar_ids=[],  # Empty for now
                    timestamp=datetime.now()
                )]
                
                training_result = self.reinforce_trainer.train_on_feedback(feedback, action_history)
            
            return {
                'success': True,
                'training_result': {
                    'success': True,
                    'training_info': {
                        'reward': reward if 'reward' in locals() else 0.0,
                        'advantage': 0.0
                    }
                }
            }
            
        except Exception as e:
            logger.error(f"MercyEngine Error in handle_user_feedback: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_status(self) -> Dict[str, Any]:
        """Get comprehensive system status."""
        try:
            status = {
                'interaction_count': self.interaction_count,
                'session_duration': time.time() - self.session_start_time,
                'action_history_size': len(self.action_history),
                'debug_mode': self.debug_mode
            }
            
            # Add component statuses
            if self.scar_memory:
                status['scar_memory_status'] = self.scar_memory.get_status()
            
            if self.bt_evolution_engine:
                status['evolution_status'] = self.bt_evolution_engine.get_evolution_status()
            
            if self.sequential_learning_manager:
                status['learning_status'] = self.sequential_learning_manager.get_learning_status()
            
            if self.reinforce_trainer:
                status['training_stats'] = self.reinforce_trainer.get_training_stats()
            
            return status
            
        except Exception as e:
            logger.error(f"MercyEngine Error in get_status: {e}")
            return {'error': str(e)}
    
    def save_state(self, filename: str) -> bool:
        """Save system state to file."""
        try:
            state_data = {
                'scar_memory': self.scar_memory.save_memory(filename.replace('.json', '_memory.json')),
                'policy_network': self.policy_network.state_dict() if self.policy_network else None,
                'action_history': self.action_history,
                'interaction_count': self.interaction_count,
                'session_start_time': self.session_start_time
            }
            
            with open(filename, 'w') as f:
                json.dump(state_data, f, indent=2, default=str)
            
            logger.info(f"MercyEngine: State saved to {filename}")
            return True
            
        except Exception as e:
            logger.error(f"MercyEngine Error in save_state: {e}")
            return False
    
    def load_state(self, filename: str) -> bool:
        """Load system state from file."""
        try:
            with open(filename, 'r') as f:
                state_data = json.load(f)
            
            # Load scar memory
            if 'scar_memory' in state_data:
                self.scar_memory.load_memory(filename.replace('.json', '_memory.json'))
            
            # Load policy network
            if 'policy_network' in state_data and state_data['policy_network'] and self.policy_network:
                self.policy_network.load_state_dict(state_data['policy_network'])
            
            # Load other state
            self.action_history = state_data.get('action_history', [])
            self.interaction_count = state_data.get('interaction_count', 0)
            self.session_start_time = state_data.get('session_start_time', time.time())
            
            logger.info(f"MercyEngine: State loaded from {filename}")
            return True
            
        except Exception as e:
            logger.error(f"MercyEngine Error in load_state: {e}")
            return False
    
    def shutdown(self) -> None:
        """Shutdown the Mercy AI system."""
        try:
            logger.info("MercyEngine: Shutting down Mercy AI system")
            
            # Save final state
            self.save_state("mercy_final_state.json")
            
            # Log final statistics
            final_stats = self.get_status()
            logger.info(f"MercyEngine: Final statistics - {final_stats}")
            
        except Exception as e:
            logger.error(f"MercyEngine Error in shutdown: {e}") 