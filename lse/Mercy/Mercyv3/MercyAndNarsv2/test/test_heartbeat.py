"""
Tests for Heartbeat - Periodic maintenance component.

Acceptance Criteria:
- GC removes beliefs below confidence threshold
- Proto-symbols decay correctly
- Convergence detection works
- Telemetry events fire
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import time
from heartbeat import (
    Heartbeat, HeartbeatConfig, HeartbeatEventType, ConvergenceTracker,
    BeliefGarbageCollector, create_heartbeat
)
from belief_store import BeliefStore
from proto_language import ProtoLanguageManager, UnnamedPattern, ProtoSymbol
from data_structures import Belief, BeliefSource, BeliefType


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Garbage Collection
# ═══════════════════════════════════════════════════════════════════════════


def test_gc_removes_low_confidence_beliefs():
    """Test that GC removes beliefs with low confidence."""
    belief_store = BeliefStore()

    # Add beliefs with varying confidence
    high_conf = Belief("user", "prefers", "async", confidence=0.9, source=BeliefSource.MERCY)
    low_conf = Belief("user", "prefers", "sync", confidence=0.05, source=BeliefSource.INFERRED)
    medium_conf = Belief("user", "prefers", "typed", confidence=0.5, source=BeliefSource.OBSERVED)

    belief_store.add(high_conf)
    belief_store.add(low_conf)
    belief_store.add(medium_conf)

    # Make low_conf old enough for GC (MUST set AFTER add(), which overwrites updated_at)
    low_conf.updated_at = time.time() - (35 * 86400)  # 35 days ago

    # Run GC
    gc = BeliefGarbageCollector(belief_store, min_confidence=0.1, max_unused_days=30)
    removed = gc.collect()

    # Should remove low_conf (confidence 0.05, unused for 35 days)
    assert len(removed) == 1
    assert removed[0].object == "sync"

    # High and medium confidence should remain
    assert len(belief_store.beliefs) == 2

    print(f"[PASS] GC removed {len(removed)} low-confidence beliefs")


def test_gc_protects_active_goals():
    """Test that GC never removes active goals."""
    belief_store = BeliefStore()

    # Add an active goal with low confidence
    goal = Belief("user", "wants", "learn_rust", confidence=0.8,
                  source=BeliefSource.MERCY, belief_type=BeliefType.GOAL)

    # Add a low-confidence preference
    pref = Belief("user", "prefers", "something", confidence=0.05, source=BeliefSource.INFERRED)

    belief_store.add(goal)
    belief_store.add(pref)

    # Set ages AFTER add() (which overwrites updated_at)
    goal.updated_at = time.time() - (60 * 86400)  # 60 days ago (very old)
    pref.updated_at = time.time() - (35 * 86400)  # 35 days ago

    # Run GC
    gc = BeliefGarbageCollector(belief_store, min_confidence=0.1, max_unused_days=30)
    removed = gc.collect()

    # Should remove pref but NOT goal
    assert len(removed) == 1
    assert removed[0].object == "something"

    # Goal should remain despite being old
    remaining = list(belief_store.beliefs.values())
    assert len(remaining) == 1
    assert remaining[0].object == "learn_rust"

    print(f"[PASS] GC protected active goal, removed {len(removed)} other beliefs")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Proto-Symbol Decay
# ═══════════════════════════════════════════════════════════════════════════


def test_proto_symbol_decay():
    """Test that proto-symbols decay after 30 days with <3 reinforcements."""
    proto_manager = ProtoLanguageManager()

    # Add proto-symbols with different ages and reinforcement counts
    old_unreinforced = ProtoSymbol(
        symbol="old_pattern",
        pattern=UnnamedPattern("hash1"),
        reinforcement_count=2,
        last_used=time.time() - (35 * 86400)  # 35 days ago
    )

    old_reinforced = ProtoSymbol(
        symbol="stable_pattern",
        pattern=UnnamedPattern("hash2"),
        reinforcement_count=5,
        last_used=time.time() - (35 * 86400)  # 35 days ago, but reinforced
    )

    recent = ProtoSymbol(
        symbol="recent_pattern",
        pattern=UnnamedPattern("hash3"),
        reinforcement_count=1,
        last_used=time.time() - (5 * 86400)  # 5 days ago
    )

    proto_manager.proto_symbols["old_pattern"] = old_unreinforced
    proto_manager.proto_symbols["stable_pattern"] = old_reinforced
    proto_manager.proto_symbols["recent_pattern"] = recent

    # Run decay
    decayed = proto_manager.decay_proto_symbols(decay_window_days=30, min_reinforcements=3)

    # Should decay old_unreinforced only
    assert len(decayed) == 1
    assert "old_pattern" in decayed

    # Stable and recent should remain
    assert "stable_pattern" in proto_manager.proto_symbols
    assert "recent_pattern" in proto_manager.proto_symbols

    print(f"[PASS] Proto-symbol decay: {len(decayed)} symbols decayed")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Convergence Tracking
# ═══════════════════════════════════════════════════════════════════════════


def test_convergence_detection():
    """Test that convergence tracker detects stable entropy."""
    tracker = ConvergenceTracker(window_size=5, threshold=0.05)

    # Feed stable entropy values
    stable_entropies = [0.5, 0.51, 0.49, 0.50, 0.52]
    for entropy in stable_entropies:
        changed = tracker.record_entropy(entropy)

    # Should detect convergence
    assert tracker.is_converged, "Failed to detect convergence"

    stats = tracker.get_stats()
    assert stats["is_converged"]
    assert stats["std_dev"] < 0.05

    print(f"[PASS] Convergence detected: entropy std_dev = {stats['std_dev']:.4f}")


def test_divergence_detection():
    """Test that convergence tracker detects unstable entropy."""
    tracker = ConvergenceTracker(window_size=5, threshold=0.05)

    # Feed first with stable values to converge
    for entropy in [0.5, 0.51, 0.49, 0.50, 0.52]:
        tracker.record_entropy(entropy)

    assert tracker.is_converged

    # Now feed unstable values
    unstable_entropies = [0.3, 0.7, 0.2, 0.9, 0.1]
    for entropy in unstable_entropies:
        changed = tracker.record_entropy(entropy)

    # Should detect divergence
    assert not tracker.is_converged, "Failed to detect divergence"

    stats = tracker.get_stats()
    assert not stats["is_converged"]
    assert stats["std_dev"] > 0.05

    print(f"[PASS] Divergence detected: entropy std_dev = {stats['std_dev']:.4f}")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Telemetry Events
# ═══════════════════════════════════════════════════════════════════════════


def test_telemetry_events():
    """Test that heartbeat emits telemetry events."""
    belief_store = BeliefStore()
    proto_manager = ProtoLanguageManager()

    config = HeartbeatConfig(
        tick_interval=0.1,  # Fast ticks for testing
        emit_events=True
    )

    heartbeat = Heartbeat(belief_store, proto_manager, config)

    # Track events
    events_received = []

    def track_event(event):
        events_received.append(event)

    # Register listeners
    heartbeat.on(HeartbeatEventType.TICK, track_event)
    heartbeat.on(HeartbeatEventType.GC_COMPLETED, track_event)
    heartbeat.on(HeartbeatEventType.CONVERGENCE_DETECTED, track_event)

    # Force a tick manually (don't start background thread for this test)
    heartbeat.force_tick()

    # Should have received at least a TICK event
    assert len(events_received) > 0
    assert any(e.event_type == HeartbeatEventType.TICK for e in events_received)

    print(f"[PASS] Telemetry: {len(events_received)} events received")
    for event in events_received:
        print(f"  {event.event_type.value}: {event.data}")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Heartbeat Integration
# ═══════════════════════════════════════════════════════════════════════════


def test_heartbeat_lifecycle():
    """Test heartbeat start/stop lifecycle."""
    belief_store = BeliefStore()

    config = HeartbeatConfig(tick_interval=0.5)  # Fast ticks
    heartbeat = Heartbeat(belief_store, config=config)

    # Start heartbeat
    heartbeat.start()
    assert heartbeat.is_running()

    # Wait for a few ticks
    time.sleep(1.5)

    # Should have at least 2 ticks
    assert heartbeat.tick_count >= 2

    # Stop heartbeat
    heartbeat.stop()
    assert not heartbeat.is_running()

    tick_count_after_stop = heartbeat.tick_count
    time.sleep(1.0)

    # Tick count should not increase after stop
    assert heartbeat.tick_count == tick_count_after_stop

    print(f"[PASS] Heartbeat lifecycle: {heartbeat.tick_count} ticks completed")


def test_heartbeat_stats():
    """Test heartbeat statistics reporting."""
    belief_store = BeliefStore()
    proto_manager = ProtoLanguageManager()

    heartbeat = create_heartbeat(belief_store, proto_manager, tick_interval=1.0, auto_start=False)

    # Force a manual tick
    heartbeat.force_tick()

    stats = heartbeat.get_stats()

    assert "tick_count" in stats
    assert "running" in stats
    assert "gc_stats" in stats
    assert "convergence_stats" in stats
    assert "belief_count" in stats
    assert "proto_count" in stats

    assert stats["tick_count"] == 1
    assert stats["belief_count"] == len(belief_store.beliefs)

    print(f"[PASS] Heartbeat stats:")
    for key, value in stats.items():
        if not isinstance(value, dict):
            print(f"  {key}: {value}")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Manual Operations
# ═══════════════════════════════════════════════════════════════════════════


def test_force_gc():
    """Test manual GC trigger."""
    belief_store = BeliefStore()

    # Add stale belief
    stale = Belief("user", "prefers", "old_thing", confidence=0.05, source=BeliefSource.INFERRED)
    belief_store.add(stale)

    # Set age AFTER add() (which overwrites updated_at)
    stale.updated_at = time.time() - (40 * 86400)  # 40 days ago

    heartbeat = create_heartbeat(belief_store)

    # Force GC
    removed = heartbeat.force_gc()

    assert len(removed) == 1
    assert removed[0].object == "old_thing"

    print(f"[PASS] Force GC removed {len(removed)} beliefs")


def test_force_proto_decay():
    """Test manual proto-symbol decay trigger."""
    belief_store = BeliefStore()
    proto_manager = ProtoLanguageManager()

    # Add old unreinforced proto-symbol
    old_proto = ProtoSymbol(
        symbol="test_pattern",
        pattern=UnnamedPattern("hash"),
        reinforcement_count=1,
        last_used=time.time() - (35 * 86400)
    )
    proto_manager.proto_symbols["test_pattern"] = old_proto

    heartbeat = create_heartbeat(belief_store, proto_manager)

    # Force decay
    decayed = heartbeat.force_proto_decay()

    assert len(decayed) == 1
    assert "test_pattern" in decayed

    print(f"[PASS] Force proto decay: {len(decayed)} symbols decayed")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Configuration
# ═══════════════════════════════════════════════════════════════════════════


def test_custom_configuration():
    """Test custom heartbeat configuration."""
    belief_store = BeliefStore()

    config = HeartbeatConfig(
        tick_interval=2.0,
        min_confidence=0.2,
        max_unused_days=7,
        proto_decay_days=14,
        proto_min_reinforcements=5,
        convergence_window=20,
        max_beliefs_to_gc_per_tick=50
    )

    heartbeat = Heartbeat(belief_store, config=config)

    assert heartbeat.config.tick_interval == 2.0
    assert heartbeat.config.min_confidence == 0.2
    assert heartbeat.config.max_unused_days == 7
    assert heartbeat.config.proto_decay_days == 14
    assert heartbeat.config.proto_min_reinforcements == 5
    assert heartbeat.config.convergence_window == 20
    assert heartbeat.config.max_beliefs_to_gc_per_tick == 50

    print(f"[PASS] Custom configuration applied")


# ═══════════════════════════════════════════════════════════════════════════
# TEST RUNNER
# ═══════════════════════════════════════════════════════════════════════════


if __name__ == "__main__":
    tests = [
        test_gc_removes_low_confidence_beliefs,
        test_gc_protects_active_goals,
        test_proto_symbol_decay,
        test_convergence_detection,
        test_divergence_detection,
        test_telemetry_events,
        test_heartbeat_lifecycle,
        test_heartbeat_stats,
        test_force_gc,
        test_force_proto_decay,
        test_custom_configuration,
    ]

    passed = 0
    failed = 0

    for test in tests:
        try:
            test()
            passed += 1
        except AssertionError as e:
            print(f"[FAIL] {test.__name__}: {e}")
            import traceback
            traceback.print_exc()
            failed += 1
        except Exception as e:
            print(f"[ERROR] {test.__name__}: {e}")
            import traceback
            traceback.print_exc()
            failed += 1

    print(f"\n{'='*60}")
    print(f"Heartbeat Tests: {passed} passed, {failed} failed")
    print(f"{'='*60}")

    exit(0 if failed == 0 else 1)
