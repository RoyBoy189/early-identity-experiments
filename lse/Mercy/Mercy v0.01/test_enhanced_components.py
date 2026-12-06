#!/usr/bin/env python3
"""
Mercy AI System - Enhanced Components Test
==========================================
Test script for the new BTEvolutionEngine and SequentialLearningManager components.
"""

import sys
import logging
from mercy_engine import MercyEngine
from bt_evolution_engine import BTEvolutionEngine
from sequential_learning_manager import SequentialLearningManager
from scar_memory import ScarMemory
from lfs_engine import LFS_Engine

logger = logging.getLogger(__name__)

def test_bt_evolution_engine():
    """Test the B(t) Evolution Engine."""
    print("Testing B(t) Evolution Engine")
    print("=" * 40)
    
    try:
        # Initialize components
        scar_memory = ScarMemory()
        lfs_engine = LFS_Engine()
        lfs_engine.initialize(scar_memory)
        
        # Initialize B(t) Evolution Engine
        bt_engine = BTEvolutionEngine()
        success = bt_engine.initialize(scar_memory, lfs_engine)
        
        if not success:
            print("Failed to initialize B(t) Evolution Engine")
            return False
        
        print("B(t) Evolution Engine initialized successfully")
        
        # Test interaction processing
        for i in range(5):
            success = bt_engine.process_interaction()
            if not success:
                print(f"Failed to process interaction {i}")
                return False
        
        print("Processed 5 interactions successfully")
        
        # Test evolution status
        status = bt_engine.get_evolution_status()
        print(f"Evolution status: {status}")
        
        print("B(t) Evolution Engine test passed!")
        return True
        
    except Exception as e:
        print(f"B(t) Evolution Engine test failed: {e}")
        logger.error(f"B(t) Evolution Engine test error: {e}")
        return False

def test_sequential_learning_manager():
    """Test the Sequential Learning Manager."""
    print("\nTesting Sequential Learning Manager")
    print("=" * 40)
    
    try:
        # Initialize components
        scar_memory = ScarMemory()
        
        # Initialize Sequential Learning Manager
        slm = SequentialLearningManager()
        success = slm.initialize(scar_memory)
        
        if not success:
            print("Failed to initialize Sequential Learning Manager")
            return False
        
        print("Sequential Learning Manager initialized successfully")
        
        # Test interaction processing
        for i in range(5):
            success = slm.process_interaction()
            if not success:
                print(f"Failed to process interaction {i}")
                return False
        
        print("Processed 5 interactions successfully")
        
        # Test learning status
        status = slm.get_learning_status()
        print(f"Learning status: {status}")
        
        # Test phase scars
        phase_1_scars = slm.get_phase_scars(1)
        print(f"Phase 1 scars: {len(phase_1_scars)}")
        
        # Test learning summary
        summary = slm.get_learning_summary()
        print(f"Learning summary: {summary}")
        
        print("Sequential Learning Manager test passed!")
        return True
        
    except Exception as e:
        print(f"Sequential Learning Manager test failed: {e}")
        logger.error(f"Sequential Learning Manager test error: {e}")
        return False

def test_enhanced_mercy_engine():
    """Test the enhanced Mercy Engine with new components."""
    print("\nTesting Enhanced Mercy Engine")
    print("=" * 40)
    
    try:
        # Initialize enhanced Mercy Engine
        mercy = MercyEngine()
        success = mercy.initialize()
        
        if not success:
            print("Failed to initialize Enhanced Mercy Engine")
            return False
        
        print("Enhanced Mercy Engine initialized successfully")
        
        # Test user input processing
        test_inputs = [
            "Hello, how are you?",
            "What is artificial intelligence?",
            "I think you're learning well",
            "Can you explain your learning process?",
            "This is very interesting"
        ]
        
        for i, user_input in enumerate(test_inputs):
            result = mercy.process_user_input(user_input)
            
            if not result.get('success'):
                print(f"Failed to process input {i}: {result.get('error', 'Unknown error')}")
                return False
            
            print(f"Input {i+1}: {user_input}")
            print(f"Response: {result['response']}")
            print(f"Action: {result['action']}")
            print(f"Confidence: {result['confidence']:.3f}")
            print()
        
        # Test feedback handling
        feedback_result = mercy.handle_user_feedback("That was a good response!")
        if not feedback_result.get('success'):
            print(f"Failed to handle feedback: {feedback_result.get('error', 'Unknown error')}")
            return False
        
        print("Feedback handled successfully")
        
        # Test status retrieval
        status = mercy.get_status()
        print(f"System status: {status}")
        
        print("Enhanced Mercy Engine test passed!")
        return True
        
    except Exception as e:
        print(f"Enhanced Mercy Engine test failed: {e}")
        logger.error(f"Enhanced Mercy Engine test error: {e}")
        return False

def main():
    """Run all enhanced component tests."""
    try:
        # Configure logging
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        
        print("Mercy AI System - Enhanced Components Test")
        print("=" * 50)
        
        # Run tests
        tests = [
            ("B(t) Evolution Engine", test_bt_evolution_engine),
            ("Sequential Learning Manager", test_sequential_learning_manager),
            ("Enhanced Mercy Engine", test_enhanced_mercy_engine)
        ]
        
        passed = 0
        total = len(tests)
        
        for test_name, test_func in tests:
            print(f"\nRunning {test_name} test...")
            if test_func():
                passed += 1
                print(f"✅ {test_name} test passed")
            else:
                print(f"❌ {test_name} test failed")
        
        print(f"\nTest Results: {passed}/{total} tests passed")
        
        if passed == total:
            print("🎉 All enhanced component tests passed!")
            print("The new B(t) Evolution Engine and Sequential Learning Manager are working correctly.")
            return True
        else:
            print("⚠️ Some tests failed. Please check the implementation.")
            return False
            
    except Exception as e:
        print(f"Test suite error: {e}")
        logger.error(f"Test suite error: {e}")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1) 