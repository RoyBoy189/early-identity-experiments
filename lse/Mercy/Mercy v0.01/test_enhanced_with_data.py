#!/usr/bin/env python3
"""
Test Enhanced Components with Initial Data
=========================================
Test how the enhanced components work when fed with initial datasets.
"""

import logging
from mercy_engine import MercyEngine

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def test_enhanced_with_initial_data():
    """Test enhanced components with initial datasets loaded."""
    print("Testing Enhanced Components with Initial Data")
    print("="*50)
    
    # Create and initialize enhanced engine
    engine = MercyEngine()
    success = engine.initialize()
    
    if not success:
        print("❌ Failed to initialize enhanced engine")
        return False
    
    print("✅ Enhanced engine initialized successfully")
    print()
    
    # Test inputs that should now have coherence due to initial data
    test_inputs = [
        "Hello, how are you?",
        "What is artificial intelligence?",
        "Tell me about your learning process",
        "What is the LRA-M cycle?",
        "How do you make decisions?",
        "What are your core principles?",
        "Tell me about your memory system",
        "How do you handle contradictions?",
        "What is tabula rasa learning?",
        "How do you develop emergent intelligence?"
    ]
    
    print("Testing enhanced processing with initial data:")
    print("-" * 50)
    
    coherence_count = 0
    novelty_count = 0
    
    for i, test_input in enumerate(test_inputs, 1):
        try:
            result = engine.process_user_input(test_input)
            
            if result['success']:
                action = result['action']
                confidence = result['confidence']
                response = result['response']
                
                if action == 'Assume_Coherence':
                    coherence_count += 1
                elif action == 'Assume_Novelty':
                    novelty_count += 1
                
                print(f"Input {i}: {test_input}")
                print(f"Action: {action} (confidence={confidence:.3f})")
                print(f"Response: {response[:100]}...")
                print()
            else:
                print(f"❌ Failed to process input {i}: {result.get('error', 'Unknown error')}")
                
        except Exception as e:
            print(f"❌ Error processing input {i}: {e}")
    
    # Analyze results
    print("Results Analysis:")
    print("-" * 50)
    print(f"Total inputs processed: {len(test_inputs)}")
    print(f"Assume_Coherence decisions: {coherence_count}")
    print(f"Assume_Novelty decisions: {novelty_count}")
    print(f"Coherence rate: {coherence_count/len(test_inputs)*100:.1f}%")
    print(f"Novelty rate: {novelty_count/len(test_inputs)*100:.1f}%")
    
    # Check if the initial data helped
    if coherence_count > 0:
        print("✅ Initial data is working: System can now make coherence decisions")
    else:
        print("❌ Initial data may not be working: All decisions are novelty")
    
    # Test system status
    print("\nSystem Status:")
    print("-" * 50)
    status = engine.get_status()
    
    if 'learning_status' in status:
        learning_status = status['learning_status']
        print(f"Current Phase: {learning_status.get('current_phase', 'Unknown')}")
        print(f"Phase Name: {learning_status.get('phase_name', 'Unknown')}")
        print(f"System Identity Loaded: {learning_status.get('system_identity_loaded', False)}")
        print(f"Human Contradictions Loaded: {learning_status.get('human_contradictions_loaded', False)}")
        print(f"Total Scars: {learning_status.get('total_scars', 0)}")
    
    if 'evolution_status' in status:
        evolution_status = status['evolution_status']
        print(f"B(t) Evolution Interactions: {evolution_status.get('interaction_count', 0)}")
        print(f"Current Phase: {evolution_status.get('current_phase', 0)}")
    
    if 'scar_memory_status' in status:
        scar_status = status['scar_memory_status']
        print(f"Scar Memory Count: {scar_status.get('scar_count', 0)}")
        print(f"Memory Usage: {scar_status.get('memory_usage_percent', 0):.2f}%")
    
    return True

def test_sequential_learning_phases():
    """Test the sequential learning phases with data."""
    print("\n" + "="*50)
    print("Testing Sequential Learning Phases")
    print("="*50)
    
    # Create engine
    engine = MercyEngine()
    engine.initialize()
    
    # Test Phase 1 (System Identity)
    print("Phase 1: System Identity")
    print("-" * 30)
    
    phase1_inputs = [
        "What is your name?",
        "What type of AI are you?",
        "How do you learn?",
        "What is your approach to decision-making?"
    ]
    
    for i, test_input in enumerate(phase1_inputs, 1):
        result = engine.process_user_input(test_input)
        if result['success']:
            print(f"Input {i}: {test_input}")
            print(f"Action: {result['action']} (confidence={result['confidence']:.3f})")
            print(f"Response: {result['response'][:80]}...")
            print()
    
    # Simulate many interactions to reach Phase 2
    print("Simulating interactions to reach Phase 2...")
    for i in range(100):
        engine.sequential_learning_manager.process_interaction()
    
    # Test Phase 2 (Human Complexity)
    print("\nPhase 2: Human Complexity")
    print("-" * 30)
    
    phase2_inputs = [
        "I want to be alone but I'm lonely",
        "I believe in science but I'm spiritual",
        "What is the meaning of life?",
        "Are we free or determined?"
    ]
    
    for i, test_input in enumerate(phase2_inputs, 1):
        result = engine.process_user_input(test_input)
        if result['success']:
            print(f"Input {i}: {test_input}")
            print(f"Action: {result['action']} (confidence={result['confidence']:.3f})")
            print(f"Response: {result['response'][:80]}...")
            print()
    
    # Check learning status
    learning_status = engine.sequential_learning_manager.get_learning_status()
    print(f"Current Phase: {learning_status.get('current_phase', 'Unknown')}")
    print(f"Phase Name: {learning_status.get('phase_name', 'Unknown')}")
    print(f"System Identity Loaded: {learning_status.get('system_identity_loaded', False)}")
    print(f"Human Contradictions Loaded: {learning_status.get('human_contradictions_loaded', False)}")

if __name__ == "__main__":
    test_enhanced_with_initial_data()
    test_sequential_learning_phases() 