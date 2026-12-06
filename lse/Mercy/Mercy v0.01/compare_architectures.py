#!/usr/bin/env python3
"""
Architecture Comparison Test
===========================
Compare the new unified architecture with the old Angel-Demon architecture.
"""

import logging
from typing import Dict, List

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Import both architectures
from unified_mercy import UnifiedMercy
from mercy_with_angel_demon import MercyWithAngelDemon

def compare_architectures():
    """Compare unified vs Angel-Demon architectures."""
    print("Architecture Comparison Test")
    print("="*60)
    
    # Create both systems
    print("Initializing systems...")
    unified_mercy = UnifiedMercy()
    angel_demon_mercy = MercyWithAngelDemon()
    
    # Test inputs designed to trigger different reasoning patterns
    test_inputs = [
        "Hello, how are you?",  # Neutral greeting
        "The sky is blue.",     # Coherent statement
        "The sky is red.",      # Contradicts previous
        "What is quantum physics?",  # Novel topic
        "The sky is blue.",     # Reinforces previous
        "Everything is meaningless.",  # Novel philosophical
        "The sky is blue and beautiful.",  # Elaborates on previous
        "The sky is green.",    # Another contradiction
    ]
    
    print("\nTesting both architectures on same inputs:")
    print("-" * 60)
    
    for i, test_input in enumerate(test_inputs, 1):
        print(f"\nInput {i}: {test_input}")
        print("-" * 40)
        
        # Test unified architecture
        unified_result = unified_mercy.process_input(test_input)
        print(f"Unified Architecture:")
        print(f"  Action: {unified_result['action']} (confidence: {unified_result['confidence']:.3f})")
        print(f"  Response: {unified_result['response']}")
        print(f"  Contradictions: {unified_result['contradictions_found']}")
        
        # Test Angel-Demon architecture
        angel_demon_result = angel_demon_mercy.process_input(test_input)
        print(f"Angel-Demon Architecture:")
        print(f"  Action: {angel_demon_result['action']} (confidence: {angel_demon_result['confidence']:.3f})")
        print(f"  Response: {angel_demon_result['response']}")
        print(f"  Angel Score: {angel_demon_result['angel_score']:.3f}")
        print(f"  Demon Score: {angel_demon_result['demon_score']:.3f}")
        print(f"  Reason: {angel_demon_result['reason']}")
    
    # Test learning with feedback
    print("\n" + "="*60)
    print("Testing Learning with Feedback")
    print("-" * 60)
    
    test_input = "The sky is blue."
    
    print(f"\nTest input: {test_input}")
    print("-" * 40)
    
    # First interaction
    unified_1 = unified_mercy.process_input(test_input)
    angel_demon_1 = angel_demon_mercy.process_input(test_input)
    
    print(f"Before feedback:")
    print(f"  Unified: {unified_1['action']} (confidence: {unified_1['confidence']:.3f})")
    print(f"  Angel-Demon: {angel_demon_1['action']} (confidence: {angel_demon_1['confidence']:.3f})")
    
    # With positive feedback
    unified_2 = unified_mercy.process_input(test_input, "That's correct!")
    angel_demon_2 = angel_demon_mercy.process_input(test_input, "That's correct!")
    
    print(f"After positive feedback:")
    print(f"  Unified: {unified_2['action']} (confidence: {unified_2['confidence']:.3f})")
    print(f"  Angel-Demon: {angel_demon_2['action']} (confidence: {angel_demon_2['confidence']:.3f})")
    
    # With negative feedback
    unified_3 = unified_mercy.process_input(test_input, "That's wrong!")
    angel_demon_3 = angel_demon_mercy.process_input(test_input, "That's wrong!")
    
    print(f"After negative feedback:")
    print(f"  Unified: {unified_3['action']} (confidence: {unified_3['confidence']:.3f})")
    print(f"  Angel-Demon: {angel_demon_3['action']} (confidence: {angel_demon_3['confidence']:.3f})")
    
    # Compare system status
    print("\n" + "="*60)
    print("System Status Comparison")
    print("-" * 60)
    
    unified_status = unified_mercy.get_status()
    angel_demon_status = angel_demon_mercy.get_status()
    
    print(f"Unified Architecture Status:")
    print(f"  Scar Count: {unified_status['scar_count']}")
    print(f"  Total Contradictions: {unified_status['contradictions_total']}")
    print(f"  Strong Beliefs: {unified_status['strong_beliefs']}")
    print(f"  Training Steps: {unified_status['training_steps']}")
    print(f"  Exploration Rate: {unified_status['exploration_rate']:.3f}")
    
    print(f"\nAngel-Demon Architecture Status:")
    print(f"  Scar Count: {angel_demon_status['scar_count']}")
    print(f"  Arbitration Count: {angel_demon_status['arbitration_count']}")
    print(f"  Angel Wins: {angel_demon_status['angel_wins']}")
    print(f"  Demon Wins: {angel_demon_status['demon_wins']}")
    print(f"  Balanced Decisions: {angel_demon_status['balanced_decisions']}")
    print(f"  Exploration Rate: {angel_demon_status['exploration_rate']:.3f}")
    
    # Get detailed summaries
    print("\n" + "="*60)
    print("Detailed Reasoning Analysis")
    print("-" * 60)
    
    unified_reasoning = unified_mercy.get_reasoning_summary()
    angel_demon_summary = angel_demon_mercy.get_arbitration_summary()
    
    print(f"Unified Reasoning Summary:")
    print(f"  Last Action: {unified_reasoning['last_action']}")
    print(f"  Last Confidence: {unified_reasoning['last_confidence']:.3f}")
    print(f"  Last Contradictions: {unified_reasoning['last_contradictions']}")
    print(f"  Memory Summary: {unified_reasoning['memory_summary']}")
    
    print(f"\nAngel-Demon Arbitration Summary:")
    print(f"  Total Decisions: {angel_demon_summary['total_decisions']}")
    print(f"  Recent Actions: {angel_demon_summary['recent_actions']}")
    if 'angel_demon_balance' in angel_demon_summary:
        balance = angel_demon_summary['angel_demon_balance']
        print(f"  Avg Angel Score: {balance['avg_angel_score']:.3f}")
        print(f"  Avg Demon Score: {balance['avg_demon_score']:.3f}")
        print(f"  Balance Ratio: {balance['balance_ratio']:.3f}")
    
    return {
        'unified_mercy': unified_mercy,
        'angel_demon_mercy': angel_demon_mercy,
        'unified_status': unified_status,
        'angel_demon_status': angel_demon_status
    }

def analyze_differences(results):
    """Analyze key differences between architectures."""
    print("\n" + "="*60)
    print("Key Differences Analysis")
    print("-" * 60)
    
    unified_status = results['unified_status']
    angel_demon_status = results['angel_demon_status']
    
    # Compare learning patterns
    print("Learning Patterns:")
    print(f"  Unified Training Steps: {unified_status['training_steps']}")
    print(f"  Angel-Demon Arbitrations: {angel_demon_status['arbitration_count']}")
    
    # Compare exploration
    print(f"\nExploration Behavior:")
    print(f"  Unified Exploration Rate: {unified_status['exploration_rate']:.3f}")
    print(f"  Angel-Demon Exploration Rate: {angel_demon_status['exploration_rate']:.3f}")
    
    # Compare memory usage
    print(f"\nMemory Usage:")
    print(f"  Unified Scar Count: {unified_status['scar_count']}")
    print(f"  Angel-Demon Scar Count: {angel_demon_status['scar_count']}")
    
    # Compare conflict resolution
    print(f"\nConflict Resolution:")
    print(f"  Unified Contradictions Handled: {unified_status['contradictions_total']}")
    print(f"  Angel-Demon Balanced Decisions: {angel_demon_status['balanced_decisions']}")
    
    # Philosophical differences
    print(f"\nPhilosophical Approach:")
    print(f"  Unified: Single network with internal confidence-based conflict resolution")
    print(f"  Angel-Demon: Dual ESFMs with external arbitration")
    print(f"  Unified Strong Beliefs: {unified_status['strong_beliefs']}")
    print(f"  Angel-Demon Angel Wins: {angel_demon_status['angel_wins']}")
    print(f"  Angel-Demon Demon Wins: {angel_demon_status['demon_wins']}")

if __name__ == "__main__":
    results = compare_architectures()
    analyze_differences(results) 