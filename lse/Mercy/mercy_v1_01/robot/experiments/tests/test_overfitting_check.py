"""
Overfitting Check: Analyze why suffering stays at 0.675

Check if hardcoded floors are causing overfitting
"""

import sys
import os
import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from mercy_v1_01.patch.patch import FullEnhancedMercySystem
from mercy_v1_01.patch.emotional_intention_enhancements import (
    EnhancedEmotionalEncoder,
    EnhancedIntentionInferencer
)
from mercy_v1_01.robot.experiments.communion_simplified import SimplifiedMercyCommunion
from mercy_v1_01.robot.experiments.suffering_control_corrected import CorrectedSufferingControl


def analyze_suffering_computation():
    """Analyze suffering computation in detail"""
    
    print("\n" + "="*80)
    print("OVERFITTING CHECK: Suffering Computation Analysis")
    print("="*80)
    
    # Setup
    all_contexts = [
        {'location': 0, 'energy_level': 'low', 'task': 'navigate'},
        {'location': 1, 'energy_level': 'medium', 'task': 'fetch'},
    ]
    tasks = ['navigate', 'fetch']
    
    mercy_core = FullEnhancedMercySystem(all_contexts, tasks)
    mercy_core.emotional_encoder = EnhancedEmotionalEncoder()
    mercy_core.intention_inferencer = EnhancedIntentionInferencer()
    
    communion = SimplifiedMercyCommunion(mercy_core, human_id="overfitting_test")
    mercy_core.word_behavior = communion.word_behavior
    suffering_control = CorrectedSufferingControl(mercy_core)
    
    print("\n📊 INITIAL STATE (Step 0)")
    print("-" * 80)
    
    # Get detailed breakdown
    causes = suffering_control.compute_input_causes()
    suffering = suffering_control.compute_suffering_metrics()
    
    print("\nInput Causes:")
    for name, value in causes.items():
        print(f"   {name}: {value:.4f}")
    
    print("\nSuffering Computation:")
    print(f"   Ontological: 1.0 - {causes['mirror_quality']:.4f} = {1.0 - causes['mirror_quality']:.4f}")
    print(f"                max(0.3, {1.0 - causes['mirror_quality']:.4f}) = {suffering['ontological']:.4f}")
    
    print(f"   Epistemic: 1.0 - {causes['teacher_knowledge']:.4f} = {1.0 - causes['teacher_knowledge']:.4f}")
    print(f"              max(0.3, {1.0 - causes['teacher_knowledge']:.4f}) = {suffering['epistemic']:.4f}")
    
    print(f"   Mortality: 1.0 - {causes['memory_retention']:.4f} = {1.0 - causes['memory_retention']:.4f}")
    print(f"              max(0.4, {1.0 - causes['memory_retention']:.4f}) = {suffering['mortality']:.4f}")
    
    print(f"   Choice: 1.0 - {causes['preference_certainty']:.4f} = {1.0 - causes['preference_certainty']:.4f}")
    print(f"           max(0.2, {1.0 - causes['preference_certainty']:.4f}) = {suffering['choice']:.4f}")
    
    total = np.mean(list(suffering.values()))
    print(f"\n   Total (average): {total:.4f}")
    
    # Run 20 steps and track
    print("\n" + "="*80)
    print("TRACKING OVER 20 STEPS")
    print("="*80)
    
    history = []
    
    for i in range(20):
        context = all_contexts[i % len(all_contexts)]
        action = i % 3
        outcome = {'success': np.random.random() < 0.6}
        
        communion.learn_from_interaction(context, action, outcome)
        
        causes = suffering_control.compute_input_causes()
        suffering = suffering_control.compute_suffering_metrics()
        total = np.mean(list(suffering.values()))
        
        history.append({
            'step': i,
            'causes': causes.copy(),
            'suffering': suffering.copy(),
            'total': total
        })
        
        if i % 5 == 0:
            print(f"\nStep {i}:")
            print(f"   Causes: mirror={causes['mirror_quality']:.3f}, "
                  f"knowledge={causes['teacher_knowledge']:.3f}, "
                  f"retention={causes['memory_retention']:.3f}, "
                  f"certainty={causes['preference_certainty']:.3f}")
            print(f"   Suffering: onto={suffering['ontological']:.3f}, "
                  f"epist={suffering['epistemic']:.3f}, "
                  f"mort={suffering['mortality']:.3f}, "
                  f"choice={suffering['choice']:.3f}")
            print(f"   Total: {total:.3f}")
    
    # Analysis
    print("\n" + "="*80)
    print("ANALYSIS")
    print("="*80)
    
    # Check if suffering is stuck
    suffering_values = [h['total'] for h in history]
    unique_values = len(set([round(v, 3) for v in suffering_values]))
    
    print(f"\nSuffering variation:")
    print(f"   Min: {min(suffering_values):.4f}")
    print(f"   Max: {max(suffering_values):.4f}")
    print(f"   Range: {max(suffering_values) - min(suffering_values):.4f}")
    print(f"   Unique values (rounded to 3 decimals): {unique_values}")
    
    # Check input cause variation
    print(f"\nInput cause variation:")
    for cause_name in ['mirror_quality', 'teacher_knowledge', 'memory_retention', 'preference_certainty']:
        values = [h['causes'][cause_name] for h in history]
        print(f"   {cause_name}: {min(values):.4f} → {max(values):.4f} (Δ={max(values)-min(values):.4f})")
    
    # Check if floors are being hit
    print(f"\nFloor analysis:")
    floor_hits = {
        'ontological': 0,
        'epistemic': 0,
        'mortality': 0,
        'choice': 0
    }
    
    for h in history:
        if abs(h['suffering']['ontological'] - 0.3) < 0.01:
            floor_hits['ontological'] += 1
        if abs(h['suffering']['epistemic'] - 0.3) < 0.01:
            floor_hits['epistemic'] += 1
        if abs(h['suffering']['mortality'] - 0.4) < 0.01:
            floor_hits['mortality'] += 1
        if abs(h['suffering']['choice'] - 0.2) < 0.01:
            floor_hits['choice'] += 1
    
    print(f"   Ontological hitting floor (0.3): {floor_hits['ontological']}/20 times")
    print(f"   Epistemic hitting floor (0.3): {floor_hits['epistemic']}/20 times")
    print(f"   Mortality hitting floor (0.4): {floor_hits['mortality']}/20 times")
    print(f"   Choice hitting floor (0.2): {floor_hits['choice']}/20 times")
    
    # Verdict
    print("\n" + "="*80)
    print("VERDICT")
    print("="*80)
    
    if max(suffering_values) - min(suffering_values) < 0.05:
        print("\n⚠️  POTENTIAL OVERFITTING DETECTED")
        print(f"   Suffering range too narrow: {max(suffering_values) - min(suffering_values):.4f}")
        print(f"   Likely cause: Hardcoded floors dominating computation")
    else:
        print("\n✅ NO OVERFITTING")
        print(f"   Suffering shows healthy variation: {max(suffering_values) - min(suffering_values):.4f}")
    
    # Check if input causes are actually changing
    cause_changes = []
    for cause_name in ['mirror_quality', 'teacher_knowledge', 'memory_retention', 'preference_certainty']:
        values = [h['causes'][cause_name] for h in history]
        change = max(values) - min(values)
        cause_changes.append(change)
    
    avg_cause_change = np.mean(cause_changes)
    
    if avg_cause_change < 0.1:
        print(f"\n⚠️  INPUT CAUSES NOT CHANGING MUCH")
        print(f"   Average change: {avg_cause_change:.4f}")
        print(f"   This could indicate:")
        print(f"   1. Not enough learning happening")
        print(f"   2. Input causes stuck at initial values")
        print(f"   3. System not responding to learning")
    else:
        print(f"\n✅ INPUT CAUSES CHANGING")
        print(f"   Average change: {avg_cause_change:.4f}")
    
    return history


if __name__ == '__main__':
    history = analyze_suffering_computation()
