"""
Test that entropy (churn rate) updates correctly

This script tests whether:
1. ChurnTracker is properly initialized
2. BeliefStore notifies ChurnTracker of changes
3. Entropy (churn rate) increases as beliefs are added
"""
import sys
from pathlib import Path
import time

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from belief_store import BeliefStore
from churn_tracker import ChurnTracker
from data_structures import Belief, BeliefSource
from ux_integration import create_mercy_ux


def test_entropy_tracking():
    """Test that entropy updates as beliefs are added."""
    print("\n" + "="*70)
    print("TEST: Entropy / Churn Rate Tracking")
    print("="*70)

    # Initialize with churn tracker
    print("\n[Step 1] Initializing ChurnTracker and BeliefStore...")
    churn_tracker = ChurnTracker()
    belief_store = BeliefStore(churn_tracker=churn_tracker)
    ux = create_mercy_ux(belief_store, churn_tracker=churn_tracker, enable_adaptive_suggestions=True)

    # Check initial entropy
    metrics = ux.health_display.get_health_metrics()
    print(f"✓ Initial entropy: {metrics.churn_rate:.2f} changes/min")
    print(f"✓ Initial status: {metrics.overall_status.name}")

    if metrics.churn_rate != 0.0:
        print(f"⚠ WARNING: Initial entropy should be 0.0, got {metrics.churn_rate}")

    # Add some beliefs
    print("\n[Step 2] Adding 10 beliefs...")
    for i in range(10):
        belief = Belief(
            subject=f"test_func_{i}",
            predicate="returns",
            object=f"value_{i}",
            source=BeliefSource.CODE_ANALYSIS,
            confidence=0.9
        )
        belief_store.add(belief)

    # Small delay to ensure time difference
    time.sleep(0.1)

    # Check updated entropy
    metrics = ux.health_display.get_health_metrics()
    print(f"✓ Updated entropy: {metrics.churn_rate:.2f} changes/min")
    print(f"✓ Updated status: {metrics.overall_status.name}")
    print(f"✓ Belief count: {metrics.belief_count}")

    # Verify entropy increased
    print("\n[Step 3] Verifying entropy tracking...")
    if metrics.churn_rate > 0.0:
        print(f"✅ SUCCESS: Entropy is tracking correctly ({metrics.churn_rate:.2f} changes/min)")
        print(f"   Added 10 beliefs, churn rate updated from 0.0")
        success = True
    else:
        print(f"❌ FAIL: Entropy is still 0.0 after adding 10 beliefs")
        print(f"   ChurnTracker may not be connected to BeliefStore")
        success = False

    # Add more beliefs to see if rate increases
    print("\n[Step 4] Adding 20 more beliefs...")
    for i in range(10, 30):
        belief = Belief(
            subject=f"test_func_{i}",
            predicate="returns",
            object=f"value_{i}",
            source=BeliefSource.INFERRED,
            confidence=0.8
        )
        belief_store.add(belief)

    time.sleep(0.1)
    metrics = ux.health_display.get_health_metrics()
    print(f"✓ Final entropy: {metrics.churn_rate:.2f} changes/min")
    print(f"✓ Final belief count: {metrics.belief_count}")

    # Print summary
    print("\n" + "="*70)
    if success:
        print("✅ ENTROPY TRACKING WORKING")
        print(f"   ChurnTracker properly connected to BeliefStore")
        print(f"   Entropy updates as beliefs are added/modified")
    else:
        print("❌ ENTROPY TRACKING BROKEN")
        print(f"   ChurnTracker may not be receiving notifications")

    print("="*70)

    return success


if __name__ == "__main__":
    # Fix Windows console encoding
    if sys.platform == 'win32':
        sys.stdout.reconfigure(encoding='utf-8')

    try:
        success = test_entropy_tracking()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n❌ TEST CRASHED: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
