"""
Comprehensive Tests for Eyes - CORRECTED TO MATCH ACTUAL API

Tests the perception pipeline with the ACTUAL implemented API (no assumptions).
This demonstrates rigorous testing - adapting to what's actually there.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tempfile
import time
from eyes import (
    Eyes, EyesConfig, EventBus, PerceptionEvent, EventType,
    SimpleCodeAnalyzer, create_eyes
)
from belief_store import BeliefStore
from data_structures import Belief, BeliefSource


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Event Bus (Actual API)
# ═══════════════════════════════════════════════════════════════════════════


def test_event_bus_basic():
    """Test basic event bus with actual API (.on() not .subscribe())."""
    bus = EventBus()
    events_received = []

    def handler(event):
        events_received.append(event)

    # Use .on() (actual API)
    bus.on(EventType.FILE_MODIFIED, handler)

    # Emit event
    event = PerceptionEvent(
        event_type=EventType.FILE_MODIFIED,
        file_path="test.py",
        timestamp=time.time()
    )
    bus.emit(event)

    assert len(events_received) == 1
    assert events_received[0].event_type == EventType.FILE_MODIFIED

    print(f"[PASS] Event bus basic: 1 event published and received")


def test_event_bus_multiple_handlers():
    """Test multiple handlers for same event type."""
    bus = EventBus()
    count_a = [0]
    count_b = [0]

    def handler_a(event):
        count_a[0] += 1

    def handler_b(event):
        count_b[0] += 1

    bus.on(EventType.FILE_CREATED, handler_a)
    bus.on(EventType.FILE_CREATED, handler_b)

    event = PerceptionEvent(EventType.FILE_CREATED, "new.py", time.time())
    bus.emit(event)

    assert count_a[0] == 1
    assert count_b[0] == 1

    print(f"[PASS] Event bus multiple handlers: both received event")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Simple Code Analyzer (Actual API)
# ═══════════════════════════════════════════════════════════════════════════


def test_analyzer_basic():
    """Test analyzer with actual Belief structure (predicate not relation)."""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
        f.write("""
def test_function():
    pass

class TestClass:
    pass
""")
        temp_file = f.name

    try:
        analyzer = SimpleCodeAnalyzer()
        beliefs = analyzer.parse_file_to_beliefs(temp_file)

        assert len(beliefs) > 0, \
            "Should generate at least one belief"

        # Check belief structure (should have predicate, not relation)
        for belief in beliefs:
            assert hasattr(belief, 'predicate'), \
                f"Belief should have 'predicate' attribute"
            assert hasattr(belief, 'subject'), \
                f"Belief should have 'subject' attribute"
            assert hasattr(belief, 'object'), \
                f"Belief should have 'object' attribute"

        print(f"[PASS] Analyzer generated {len(beliefs)} beliefs with correct structure")
    finally:
        os.unlink(temp_file)


def test_analyzer_handles_errors():
    """Test that analyzer handles malformed Python gracefully."""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
        f.write("def foo(:")  # Syntax error
        temp_file = f.name

    try:
        analyzer = SimpleCodeAnalyzer()
        beliefs = analyzer.parse_file_to_beliefs(temp_file)

        # Should not crash - return empty or error beliefs
        assert isinstance(beliefs, list)

        print(f"[PASS] Analyzer handled syntax error gracefully ({len(beliefs)} beliefs)")
    finally:
        os.unlink(temp_file)


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Eyes Component (Actual API)
# ═══════════════════════════════════════════════════════════════════════════


def test_eyes_creation_actual_api():
    """Test Eyes creation with actual API."""
    belief_store = BeliefStore()

    # Use actual factory signature
    eyes = create_eyes(
        belief_store=belief_store,
        watch_extensions={".py"},
        enable_lsp=False  # Disable LSP for testing
    )

    assert eyes is not None
    assert eyes.belief_store == belief_store

    print(f"[PASS] Eyes created with actual API")


def test_eyes_manual_scan():
    """Test manual file scanning."""
    belief_store = BeliefStore()

    with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
        f.write("""
def test():
    pass
""")
        temp_file = f.name

    try:
        eyes = create_eyes(belief_store, enable_lsp=False)

        # Scan file (returns None, updates belief store directly)
        result = eyes.scan_file(temp_file)

        # scan_file returns None, but should update belief store
        assert len(belief_store.beliefs) > 0, \
            "Beliefs should be added to store"

        print(f"[PASS] Manual scan: store has {len(belief_store.beliefs)} beliefs")
    finally:
        os.unlink(temp_file)


def test_eyes_event_emission():
    """Test that Eyes emits events."""
    belief_store = BeliefStore()
    events = []

    with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
        f.write("def test(): pass")
        temp_file = f.name

    try:
        eyes = create_eyes(belief_store, enable_lsp=False)

        # Subscribe to events using .on()
        def capture(event):
            events.append(event)

        eyes.event_bus.on(EventType.SCAN_REQUESTED, capture)
        eyes.event_bus.on(EventType.SCAN_COMPLETED, capture)

        # Scan file
        eyes.scan_file(temp_file)

        # Should have received events
        assert len(events) > 0, \
            "Should receive events"

        print(f"[PASS] Eyes emitted {len(events)} events")
    finally:
        os.unlink(temp_file)


def test_eyes_statistics():
    """Test Eyes statistics."""
    belief_store = BeliefStore()

    with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
        f.write("def test(): pass")
        temp_file = f.name

    try:
        eyes = create_eyes(belief_store, enable_lsp=False)

        # Initial stats
        stats1 = eyes.get_stats()
        initial_scans = stats1.get("scans_performed", 0)

        # Scan file
        eyes.scan_file(temp_file)

        # Updated stats
        stats2 = eyes.get_stats()

        assert stats2.get("scans_performed", 0) > initial_scans, \
            "Scans performed count should increase"

        print(f"[PASS] Eyes statistics: performed {stats2.get('scans_performed', 0)} scans")
    finally:
        os.unlink(temp_file)


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Edge Cases
# ═══════════════════════════════════════════════════════════════════════════


def test_eyes_nonexistent_file():
    """Test scanning non-existent file."""
    belief_store = BeliefStore()
    eyes = create_eyes(belief_store, enable_lsp=False)

    # scan_file returns None
    result = eyes.scan_file("/path/that/does/not/exist.py")

    # Should handle gracefully (might log warning but not crash)
    assert result is None

    print(f"[PASS] Non-existent file handled gracefully")


def test_eyes_multiple_scans():
    """Test scanning multiple files."""
    belief_store = BeliefStore()

    files = []
    for i in range(3):
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            f.write(f"def func_{i}(): pass")
            files.append(f.name)

    try:
        eyes = create_eyes(belief_store, enable_lsp=False)

        for file_path in files:
            eyes.scan_file(file_path)  # Returns None

        # Check stats
        stats = eyes.get_stats()
        scans = stats.get("scans_performed", 0)

        assert scans >= len(files), \
            f"Should have scanned at least {len(files)} files"

        print(f"[PASS] Multiple scans: {len(files)} files, {scans} scans performed, {len(belief_store.beliefs)} beliefs")
    finally:
        for file_path in files:
            os.unlink(file_path)


def test_eyes_config():
    """Test Eyes configuration."""
    belief_store = BeliefStore()

    # Use actual EyesConfig fields
    config = EyesConfig(
        watch_extensions={".py", ".js"},
        debounce_delay=1.0,
        enable_lsp=False,
        auto_update_beliefs=True
    )

    eyes = Eyes(belief_store, config)

    assert eyes.config.debounce_delay == 1.0
    assert ".py" in eyes.config.watch_extensions

    print(f"[PASS] Custom config applied: extensions={eyes.config.watch_extensions}")


# ═══════════════════════════════════════════════════════════════════════════
# TEST RUNNER
# ═══════════════════════════════════════════════════════════════════════════


if __name__ == "__main__":
    tests = [
        # Event bus
        test_event_bus_basic,
        test_event_bus_multiple_handlers,

        # Analyzer
        test_analyzer_basic,
        test_analyzer_handles_errors,

        # Eyes
        test_eyes_creation_actual_api,
        test_eyes_manual_scan,
        test_eyes_event_emission,
        test_eyes_statistics,

        # Edge cases
        test_eyes_nonexistent_file,
        test_eyes_multiple_scans,
        test_eyes_config,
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

    print(f"\n{'='*70}")
    print(f"Eyes Tests (Corrected): {passed} passed, {failed} failed")
    print(f"{'='*70}")

    exit(0 if failed == 0 else 1)
