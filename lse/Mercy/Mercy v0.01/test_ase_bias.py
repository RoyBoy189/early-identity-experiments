#!/usr/bin/env python3
"""
Test ASE Engine Bias Issue
==========================
Demonstrate and fix the bias toward novelty in early interactions.
"""

import logging
from mercy_engine import MercyEngine
from ase_engine import AseEngine
from scar_memory import ScarMemory

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def test_ase_bias():
    """Test the ASE engine bias issue."""
    print("Testing ASE Engine Bias Issue")
    print("="*50)
    
    # Create components
    scar_memory = ScarMemory()
    ase_engine = AseEngine()
    ase_engine.initialize(scar_memory)
    
    # Test inputs
    test_inputs = [
        "Hello, how are you?",
        "What is artificial intelligence?",
        "I think you're learning well",
        "Can you explain your learning process?",
        "This is very interesting"
    ]
    
    print("Testing ASE Engine with empty memory (no scars):")
    print("-" * 50)
    
    for i, test_input in enumerate(test_inputs, 1):
        # Get Angel and Demon data
        coherence_data = ase_engine.angel.get_coherence_data({"text": test_input}, scar_memory)
        novelty_data = ase_engine.demon.get_novelty_data({"text": test_input}, scar_memory)
        
        match_quality, truth_confidence = coherence_data
        novelty_score = novelty_data
        
        # Calculate confidences
        confidence_angel = match_quality * truth_confidence
        confidence_demon = novelty_score
        
        # Get final decision
        contradiction_data = {"text": test_input}
        final_action, final_confidence, scar_ids, reason = ase_engine.resolve_contradiction(contradiction_data)
        
        print(f"Input {i}: {test_input}")
        print(f"  Angel (Coherence): match_quality={match_quality:.3f}, truth_confidence={truth_confidence:.3f}, confidence={confidence_angel:.3f}")
        print(f"  Demon (Novelty): novelty_score={novelty_score:.3f}, confidence={confidence_demon:.3f}")
        print(f"  Final Decision: {final_action} (confidence={final_confidence:.3f})")
        print()
    
    print("Adding some scars to memory...")
    print("-" * 50)
    
    # Add some scars to memory
    from mercy_core import Scar, TruthValue
    
    scars = [
        Scar("scar_1", "Hello, how are you? I'm doing well.", "interaction", TruthValue(0.8, 1.0)),
        Scar("scar_2", "What is AI? Artificial intelligence is machine learning.", "interaction", TruthValue(0.9, 1.0)),
        Scar("scar_3", "Learning process involves understanding patterns.", "interaction", TruthValue(0.7, 1.0))
    ]
    
    for scar in scars:
        scar_memory.add_scar(scar)
    
    print(f"Added {len(scars)} scars to memory")
    print()
    
    print("Testing ASE Engine with scars in memory:")
    print("-" * 50)
    
    for i, test_input in enumerate(test_inputs, 1):
        # Get Angel and Demon data
        coherence_data = ase_engine.angel.get_coherence_data({"text": test_input}, scar_memory)
        novelty_data = ase_engine.demon.get_novelty_data({"text": test_input}, scar_memory)
        
        match_quality, truth_confidence = coherence_data
        novelty_score = novelty_data
        
        # Calculate confidences
        confidence_angel = match_quality * truth_confidence
        confidence_demon = novelty_score
        
        # Get final decision
        contradiction_data = {"text": test_input}
        final_action, final_confidence, scar_ids, reason = ase_engine.resolve_contradiction(contradiction_data)
        
        print(f"Input {i}: {test_input}")
        print(f"  Angel (Coherence): match_quality={match_quality:.3f}, truth_confidence={truth_confidence:.3f}, confidence={confidence_angel:.3f}")
        print(f"  Demon (Novelty): novelty_score={novelty_score:.3f}, confidence={confidence_demon:.3f}")
        print(f"  Final Decision: {final_action} (confidence={final_confidence:.3f})")
        print()

def demonstrate_solution():
    """Demonstrate a potential solution to the bias issue."""
    print("\n" + "="*50)
    print("Demonstrating Solution: Balanced Initial Confidence")
    print("="*50)
    
    print("The issue is that with empty memory:")
    print("- Angel confidence = 0.0 (no matches)")
    print("- Demon confidence = 1.0 (maximum novelty)")
    print("- Result: Always Assume_Novelty")
    print()
    
    print("Potential solutions:")
    print("1. Set minimum coherence confidence (e.g., 0.3) when no scars exist")
    print("2. Set maximum novelty confidence (e.g., 0.7) when no scars exist")
    print("3. Use a balanced initial state where both have equal confidence")
    print("4. Implement a learning curve that gradually increases coherence bias")
    print()
    
    print("This would create more balanced decision-making in early interactions.")

if __name__ == "__main__":
    test_ase_bias()
    demonstrate_solution() 