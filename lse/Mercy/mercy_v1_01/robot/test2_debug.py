"""Debug version of test2.py"""

import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

print("Step 1: Importing...")
from optimized_mercy import OptimizedMercy, create_optimized_mercy

print("Step 2: Creating validator...")
import numpy as np
import random

all_contexts = [
    {'location': loc, 'energy_level': energy, 'task': task}
    for loc in range(5)
    for energy in ['low', 'medium', 'high']
    for task in ['navigate', 'fetch', 'clean']
]

random.shuffle(all_contexts)
split_idx = int(len(all_contexts) * 0.7)

train_contexts = all_contexts[:split_idx]
test_contexts = all_contexts[split_idx:]

print(f"Train: {len(train_contexts)}, Test: {len(test_contexts)}")

print("Step 3: Creating mercy...")
mercy = create_optimized_mercy()

print("Step 4: Training for 10 episodes...")
for episode in range(10):
    context = random.choice(train_contexts)
    action, _ = mercy.decide(context, 0.0)
    
    # Simple outcome
    success = np.random.random() < 0.6
    outcome = {'success': success}
    
    mercy.learn(context, action, outcome)
    
    if (episode + 1) % 5 == 0:
        stats = mercy.get_comprehensive_stats()
        print(f"  Episode {episode+1}: Success = {stats['training']['success_rate']:.1%}")

print("Step 5: Testing...")
test_results = []
for context in test_contexts[:5]:  # Just test 5
    action, _ = mercy.decide(context, 0.0)
    success = np.random.random() < 0.6
    test_results.append(success)

print(f"Test success: {np.mean(test_results):.1%}")

print("\n✅ Debug test complete!")
