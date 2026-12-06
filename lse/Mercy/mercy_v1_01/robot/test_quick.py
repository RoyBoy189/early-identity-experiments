"""Quick test to verify optimized_mercy works"""

import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

print("Testing imports...")

try:
    from optimized_mercy import OptimizedMercy, create_optimized_mercy, create_baseline_mercy
    print("✅ Imports successful")
except Exception as e:
    print(f"❌ Import failed: {e}")
    sys.exit(1)

print("\nTesting OptimizedMercy creation...")

try:
    mercy = create_optimized_mercy()
    print("✅ OptimizedMercy created")
except Exception as e:
    print(f"❌ Creation failed: {e}")
    sys.exit(1)

print("\nTesting decide...")

try:
    context = {'location': 0, 'energy_level': 'low', 'task': 'navigate'}
    action, reason = mercy.decide(context, 0.0)
    print(f"✅ Decide works: action={action}, reason={reason}")
except Exception as e:
    print(f"❌ Decide failed: {e}")
    sys.exit(1)

print("\nTesting learn...")

try:
    outcome = {'success': True}
    mercy.learn(context, action, outcome)
    print("✅ Learn works")
except Exception as e:
    print(f"❌ Learn failed: {e}")
    sys.exit(1)

print("\nTesting stats...")

try:
    stats = mercy.get_comprehensive_stats()
    print(f"✅ Stats work: {stats['training']['episodes']} episodes")
except Exception as e:
    print(f"❌ Stats failed: {e}")
    sys.exit(1)

print("\n✅ ALL TESTS PASSED!")
