#!/usr/bin/env python3
"""
Test ASE Engine Bias Fix
========================
Verify that the balanced initial confidence fix works correctly.
"""

import logging
from ase_engine import AseEngine
from scar_memory import ScarMemory

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def test_ase_fix():
    """Test the ASE engine bias fix."""
    print("Testing ASE Engine Bias Fix")
    print("="*40)
    
    # Create components
    scar_memory = ScarMemory()
    ase_engine = AseEngine()
    ase_engine.initialize(scar_memory)
    
    # Test with empty memory (should use balanced confidence)
    print("Testing with empty memory (should use balanced confidence):")
    print("-" * 50)
    
    test_input = "Hello, how are you?"
    contradiction_data = {"text": test_input}
    
    final_action, final_confidence, scar_ids, reason = ase_engine.resolve_contradiction(contradiction_data)
    
    print(f"Input: {test_input}")
    print(f"Final Decision: {final_action} (confidence={final_confidence:.3f})")
    print(f"Reason: {reason}")
    print()
    
    # Test with scars in memory (should use normal confidence)
    print("Testing with scars in memory (should use normal confidence):")
    print("-" * 50)
    
    # Add a scar
    from mercy_core import Scar, TruthValue
    scar = Scar("test_scar", "Hello, how are you? I'm doing well.", "interaction", TruthValue(0.8, 1.0))
    scar_memory.add_scar(scar)
    
    final_action2, final_confidence2, scar_ids2, reason2 = ase_engine.resolve_contradiction(contradiction_data)
    
    print(f"Input: {test_input}")
    print(f"Final Decision: {final_action2} (confidence={final_confidence2:.3f})")
    print(f"Reason: {reason2}")
    print()
    
    # Check if the fix is working
    print("Fix Verification:")
    print("-" * 50)
    
    if final_confidence < 1.0:  # Should not be maximum confidence with empty memory
        print("✅ Fix working: Confidence is balanced (not maximum)")
    else:
        print("❌ Fix not working: Confidence is still maximum")
    
    if final_action2 != final_action:  # Should have different decisions
        print("✅ Fix working: Different decisions with/without scars")
    else:
        print("❌ Fix not working: Same decisions with/without scars")
    
    print(f"Empty memory decision: {final_action} ({final_confidence:.3f})")
    print(f"With scars decision: {final_action2} ({final_confidence2:.3f})")

if __name__ == "__main__":
    test_ase_fix() 