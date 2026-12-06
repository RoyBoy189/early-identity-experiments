#!/usr/bin/env python3
"""
Minimal Angel-Demon Test
========================
Focus solely on the conflict between Angel (coherence) and Demon (novelty).
Debug the core arbitration issue.
"""

import logging
from typing import Dict, List, Tuple
from datetime import datetime

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class MinimalAngel:
    """Minimal Angel ESFM - only coherence evaluation."""
    
    def __init__(self):
        self.name = "Angel"
        self.coherence_threshold = 0.6
        
    def evaluate(self, user_input: str, existing_memory: List[str]) -> Dict[str, float]:
        """Evaluate input for coherence with existing memory."""
        try:
            # Simple coherence calculation
            coherence_score = 0.0
            
            if not existing_memory:
                # No existing memory - neutral coherence
                coherence_score = 0.5
            else:
                # Check word overlap with existing memory
                user_words = set(user_input.lower().split())
                total_overlap = 0
                memory_count = 0
                
                for memory_item in existing_memory:
                    memory_words = set(memory_item.lower().split())
                    overlap = len(user_words.intersection(memory_words))
                    if len(user_words) > 0:
                        total_overlap += overlap / len(user_words)
                        memory_count += 1
                
                if memory_count > 0:
                    coherence_score = total_overlap / memory_count
                else:
                    coherence_score = 0.3
            
            # Angel score (higher coherence = higher score)
            angel_score = min(1.0, coherence_score + 0.2)
            
            logger.info(f"Angel: Input='{user_input}', Coherence={coherence_score:.3f}, Score={angel_score:.3f}")
            
            return {
                'coherence_score': coherence_score,
                'angel_score': angel_score,
                'recommendation': 'Assume_Coherence' if angel_score > self.coherence_threshold else 'Question_User'
            }
            
        except Exception as e:
            logger.error(f"Angel Error: {e}")
            return {
                'coherence_score': 0.5,
                'angel_score': 0.5,
                'recommendation': 'Question_User'
            }

class MinimalDemon:
    """Minimal Demon ESFM - only novelty evaluation."""
    
    def __init__(self):
        self.name = "Demon"
        self.novelty_threshold = 0.4
        
    def evaluate(self, user_input: str, existing_memory: List[str]) -> Dict[str, float]:
        """Evaluate input for novelty against existing memory."""
        try:
            # Simple novelty calculation
            novelty_score = 0.0
            
            if not existing_memory:
                # No existing memory - high novelty
                novelty_score = 0.8
            else:
                # Check word overlap with existing memory
                user_words = set(user_input.lower().split())
                total_novelty = 0
                memory_count = 0
                
                for memory_item in existing_memory:
                    memory_words = set(memory_item.lower().split())
                    overlap = len(user_words.intersection(memory_words))
                    total_words = len(user_words.union(memory_words))
                    
                    if total_words > 0:
                        # Low overlap = high novelty
                        novelty_ratio = 1.0 - (overlap / total_words)
                        total_novelty += novelty_ratio
                        memory_count += 1
                
                if memory_count > 0:
                    novelty_score = total_novelty / memory_count
                else:
                    novelty_score = 0.8
            
            # Demon score (higher novelty = higher score)
            demon_score = min(1.0, novelty_score + 0.1)
            
            logger.info(f"Demon: Input='{user_input}', Novelty={novelty_score:.3f}, Score={demon_score:.3f}")
            
            return {
                'novelty_score': novelty_score,
                'demon_score': demon_score,
                'recommendation': 'Assume_Novelty' if demon_score > self.novelty_threshold else 'Question_User'
            }
            
        except Exception as e:
            logger.error(f"Demon Error: {e}")
            return {
                'novelty_score': 0.5,
                'demon_score': 0.5,
                'recommendation': 'Question_User'
            }

class MinimalASE:
    """Minimal Adaptive Synthesis Engine - only arbitration."""
    
    def __init__(self):
        self.angel = MinimalAngel()
        self.demon = MinimalDemon()
        self.memory = []
        self.arbitration_history = []
        
    def resolve_conflict(self, user_input: str) -> Dict[str, any]:
        """Resolve conflict between Angel and Demon."""
        try:
            # Get Angel evaluation
            angel_result = self.angel.evaluate(user_input, self.memory)
            
            # Get Demon evaluation
            demon_result = self.demon.evaluate(user_input, self.memory)
            
            # Extract scores
            angel_score = angel_result['angel_score']
            demon_score = demon_result['demon_score']
            
            # Simple arbitration logic
            if angel_score > demon_score + 0.2:
                # Angel significantly stronger
                final_action = 'Assume_Coherence'
                confidence = angel_score
                reason = f"Angel dominant (Angel: {angel_score:.3f}, Demon: {demon_score:.3f})"
            elif demon_score > angel_score + 0.2:
                # Demon significantly stronger
                final_action = 'Assume_Novelty'
                confidence = demon_score
                reason = f"Demon dominant (Angel: {angel_score:.3f}, Demon: {demon_score:.3f})"
            else:
                # Close balance
                final_action = 'Question_User'
                confidence = min(angel_score, demon_score)
                reason = f"Balanced conflict (Angel: {angel_score:.3f}, Demon: {demon_score:.3f})"
            
            # Record arbitration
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
            
            # Add to memory
            self.memory.append(user_input)
            
            logger.info(f"ASE: {reason}")
            logger.info(f"ASE: Final action '{final_action}' with confidence {confidence:.3f}")
            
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
            logger.error(f"ASE Error: {e}")
            return {
                'final_action': 'Question_User',
                'confidence': 0.5,
                'angel_score': 0.5,
                'demon_score': 0.5,
                'reason': 'Error in arbitration',
                'angel_result': {},
                'demon_result': {}
            }
    
    def get_status(self) -> Dict:
        """Get minimal system status."""
        angel_wins = sum(1 for record in self.arbitration_history if record['angel_score'] > record['demon_score'])
        demon_wins = sum(1 for record in self.arbitration_history if record['demon_score'] > record['angel_score'])
        balanced = len(self.arbitration_history) - angel_wins - demon_wins
        
        return {
            'memory_count': len(self.memory),
            'arbitration_count': len(self.arbitration_history),
            'angel_wins': angel_wins,
            'demon_wins': demon_wins,
            'balanced_decisions': balanced
        }

def test_minimal_angel_demon():
    """Test the minimal Angel-Demon system."""
    print("Minimal Angel-Demon Test")
    print("="*50)
    
    # Create minimal ASE
    ase = MinimalASE()
    
    # Test inputs designed to trigger different conflicts
    test_inputs = [
        "Hello, how are you?",  # Neutral
        "The sky is blue.",     # Coherent statement
        "The sky is red.",      # Contradicts previous
        "What is quantum physics?",  # Novel topic
        "The sky is blue.",     # Reinforces previous
        "Everything is meaningless.",  # Novel philosophical
        "The sky is blue and beautiful.",  # Elaborates on previous
        "The sky is green.",    # Another contradiction
    ]
    
    print("Testing Angel-Demon conflict resolution:")
    print("-" * 50)
    
    for i, test_input in enumerate(test_inputs, 1):
        print(f"\nInput {i}: {test_input}")
        print("-" * 30)
        
        result = ase.resolve_conflict(test_input)
        
        print(f"Action: {result['final_action']} (confidence: {result['confidence']:.3f})")
        print(f"Angel Score: {result['angel_score']:.3f}")
        print(f"Demon Score: {result['demon_score']:.3f}")
        print(f"Reason: {result['reason']}")
    
    # Check final status
    status = ase.get_status()
    print(f"\nFinal Status:")
    print(f"  Memory Count: {status['memory_count']}")
    print(f"  Arbitration Count: {status['arbitration_count']}")
    print(f"  Angel Wins: {status['angel_wins']}")
    print(f"  Demon Wins: {status['demon_wins']}")
    print(f"  Balanced Decisions: {status['balanced_decisions']}")
    
    return ase

if __name__ == "__main__":
    ase = test_minimal_angel_demon() 