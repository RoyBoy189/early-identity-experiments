"""
Tests for MERCY V4 Proto-Language System

Acceptance Criteria:
- T-PL1: Alias resolution works
- T-PL2: Patterns logged but not promoted automatically
- T-PL3: Every compression token expands correctly
- T-PL4: User correction beats proto-symbol (ALWAYS)
- T-PL5: Decay removes old unused proto-symbols
- T-PL6: Non-authority invariant holds under all test cases
"""

import time
from proto_language import (
    AliasRegistry, PatternTracker, CompressionManager, ClusterManager,
    ProtoLanguageManager, create_proto_language_manager
)
from conflict_matrix import BeliefPrecedence
from data_structures import (
    Belief, BeliefSource, BeliefType, UnnamedPattern, ProtoSymbol, PatternStatus
)


# ═══════════════════════════════════════════════════════════════════════════
# T-PL1: Alias resolution works
# ═══════════════════════════════════════════════════════════════════════════


def test_alias_resolution():
    """T-PL1: Alias resolution works."""
    registry = AliasRegistry()

    # Add aliases for eligibility trace concept
    registry.add_alias(
        "eligibility_trace",
        {"Tr_t", "e_trace", "correction_trace"}
    )

    # Test resolution
    assert registry.resolve("Tr_t") == "eligibility_trace"
    assert registry.resolve("e_trace") == "eligibility_trace"
    assert registry.resolve("correction_trace") == "eligibility_trace"
    assert registry.resolve("eligibility_trace") == "eligibility_trace"

    # Unknown symbols resolve to themselves
    assert registry.resolve("unknown") == "unknown"

    print("[PASS] T-PL1: Alias resolution works correctly")


def test_alias_manager_integration():
    """Test ProtoLanguageManager alias operations."""
    manager = create_proto_language_manager()

    manager.add_alias("q_value", {"Q_t", "action_value", "q_table"})

    assert manager.resolve_symbol("Q_t") == "q_value"
    assert manager.resolve_symbol("action_value") == "q_value"

    aliases = manager.get_aliases("q_value")
    assert "Q_t" in aliases
    assert "action_value" in aliases

    print("[PASS] T-PL1: ProtoLanguageManager alias integration works")


# ═══════════════════════════════════════════════════════════════════════════
# T-PL2: Patterns logged but not promoted automatically
# ═══════════════════════════════════════════════════════════════════════════


def test_patterns_not_auto_promoted():
    """T-PL2: Patterns are logged but NOT automatically promoted."""
    tracker = PatternTracker()

    # Observe same pattern multiple times
    pattern_text = "user rejects async in file_io"
    for i in range(10):
        tracker.observe_pattern(pattern_text, f"file{i}.py:42")

    # Get the pattern
    patterns = list(tracker.patterns.values())
    assert len(patterns) == 1
    pattern = patterns[0]

    # Verify it's tracked
    assert pattern.frequency == 10
    assert len(pattern.occurrences) == 10

    # BUT: It should NOT be promoted yet
    assert pattern.promoted is False

    # High-frequency patterns should be available for manual promotion
    high_freq = tracker.get_high_frequency_patterns(min_frequency=5)
    assert len(high_freq) == 1
    assert high_freq[0] == pattern

    print("[PASS] T-PL2: Patterns logged but not auto-promoted")


def test_manual_promotion_only():
    """T-PL2: Only manual promotion creates proto-symbols."""
    manager = create_proto_language_manager()

    # Observe pattern multiple times
    pattern_text = "user avoids blocking calls"
    for _ in range(15):
        manager.observe_pattern(pattern_text, "app.py:100")

    # No proto-symbols created yet
    assert len(manager.proto_symbols) == 0

    # Get high-frequency patterns
    patterns = manager.patterns.get_high_frequency_patterns(min_frequency=10)
    assert len(patterns) == 1

    # Manually promote
    pattern_hash = patterns[0].structure_hash
    proto = manager.promote_pattern_to_proto_symbol(
        pattern_hash,
        "avoid_blocking_pattern"
    )

    # Now proto-symbol exists
    assert proto is not None
    assert manager.get_proto_symbol("avoid_blocking_pattern") is not None
    assert len(manager.proto_symbols) == 1

    print("[PASS] T-PL2: Manual promotion creates proto-symbols")


# ═══════════════════════════════════════════════════════════════════════════
# T-PL3: Every compression token expands correctly
# ═══════════════════════════════════════════════════════════════════════════


def test_compression_expansion():
    """T-PL3: Every compression token expands correctly (1-to-1 mapping)."""
    manager = CompressionManager()

    # Create compression tokens
    tokens = {
        "PT_async": "user prefers async operations",
        "PT_type_hints": "user wants type hints everywhere",
        "PT_minimal": "user prefers minimal abstractions"
    }

    for token, expansion in tokens.items():
        manager.create_token(token, expansion)

    # Test expansion - every token MUST expand correctly
    for token, expected_expansion in tokens.items():
        expanded = manager.expand(token)
        assert expanded == expected_expansion, \
            f"Token {token} did not expand correctly"

    print("[PASS] T-PL3: All compression tokens expand correctly")


def test_compression_bidirectional():
    """T-PL3: Compression and expansion are bidirectional."""
    manager = CompressionManager()

    # Create token
    expansion = "user rejects synchronous database calls"
    token = "PT_sync_db_reject"
    manager.create_token(token, expansion)

    # Expand
    assert manager.expand(token) == expansion

    # Compress (find token for text)
    found_token = manager.compress(expansion)
    assert found_token == token

    # Round-trip test
    assert manager.expand(manager.compress(expansion)) == expansion

    print("[PASS] T-PL3: Compression is bidirectional")


def test_compression_usage_tracking():
    """T-PL3: Compression token usage is tracked."""
    manager = CompressionManager()

    token = "PT_test"
    manager.create_token(token, "test expansion")

    # Initial usage
    assert manager.get_usage_count(token) == 0

    # Use the token
    manager.expand(token)
    manager.expand(token)
    manager.expand(token)

    # Usage tracked
    assert manager.get_usage_count(token) == 3

    print("[PASS] T-PL3: Compression usage tracked")


# ═══════════════════════════════════════════════════════════════════════════
# T-PL4: User correction beats proto-symbol (ALWAYS)
# ═══════════════════════════════════════════════════════════════════════════


def test_user_correction_beats_proto_symbol():
    """T-PL4: USER_CORRECTION always beats PROTO_SYMBOL."""
    # User correction
    user_belief = Belief(
        subject="user",
        predicate="prefers",
        object="async",
        source=BeliefSource.USER_CORRECTION,
        confidence=1.0
    )

    # Proto-symbol
    proto_belief = Belief(
        subject="user",
        predicate="prefers",
        object="sync",
        source=BeliefSource.PROTO_SYMBOL,
        confidence=0.3,
        belief_type=BeliefType.PATTERN
    )

    # Resolve conflict
    winner = BeliefPrecedence.resolve(user_belief, proto_belief)

    # User correction MUST win
    assert winner == user_belief
    assert winner.source == BeliefSource.USER_CORRECTION
    assert winner.object == "async"

    print("[PASS] T-PL4: USER_CORRECTION beats PROTO_SYMBOL")


def test_proto_symbol_never_overrides():
    """T-PL4: Proto-symbol can NEVER override any existing belief."""
    # Test against all source types

    sources_to_test = [
        BeliefSource.INFERRED,
        BeliefSource.CODE_ANALYSIS,
        BeliefSource.OBSERVED,
        BeliefSource.MERCY,
        BeliefSource.USER_CORRECTION
    ]

    for source in sources_to_test:
        existing = Belief(
            subject="test",
            predicate="value",
            object="existing",
            source=source,
            confidence=0.6
        )

        proto_incoming = Belief(
            subject="test",
            predicate="value",
            object="proto",
            source=BeliefSource.PROTO_SYMBOL,
            confidence=0.3,
            belief_type=BeliefType.PATTERN
        )

        winner = BeliefPrecedence.resolve(existing, proto_incoming)

        # Existing MUST win, proto-symbol CANNOT override
        assert winner == existing, \
            f"Proto-symbol incorrectly overrode {source.name}"
        assert winner.object == "existing"

    print("[PASS] T-PL4: Proto-symbol never overrides any source")


def test_can_proto_symbol_override():
    """T-PL4: can_proto_symbol_override always returns False."""
    existing = Belief(
        subject="test",
        predicate="test",
        object="test",
        source=BeliefSource.INFERRED,
        confidence=0.1
    )

    # Should NEVER be able to override
    assert BeliefPrecedence.can_proto_symbol_override(existing) is False

    print("[PASS] T-PL4: can_proto_symbol_override always False")


# ═══════════════════════════════════════════════════════════════════════════
# T-PL5: Decay removes old unused proto-symbols
# ═══════════════════════════════════════════════════════════════════════════


def test_proto_symbol_decay():
    """T-PL5: Decay removes old unused proto-symbols."""
    manager = create_proto_language_manager()

    # Create proto-symbol
    pattern = UnnamedPattern("hash1", frequency=5)
    proto = ProtoSymbol(
        symbol="old_pattern",
        pattern=pattern,
        reinforcement_count=2,  # < 3
        last_used=time.time() - (35 * 86400)  # 35 days ago
    )

    manager.proto_symbols["old_pattern"] = proto

    # Check decay
    assert proto.should_decay()  # Should decay

    # Run decay process
    decayed = manager.decay_proto_symbols()

    # Proto-symbol should be removed
    assert "old_pattern" in decayed
    assert "old_pattern" not in manager.proto_symbols

    print("[PASS] T-PL5: Decay removes old proto-symbols")


def test_proto_symbol_no_decay_if_reinforced():
    """T-PL5: Well-reinforced proto-symbols do not decay."""
    manager = create_proto_language_manager()

    # Create well-reinforced proto-symbol
    pattern = UnnamedPattern("hash2", frequency=10)
    proto = ProtoSymbol(
        symbol="reinforced_pattern",
        pattern=pattern,
        reinforcement_count=5,  # >= 3
        last_used=time.time() - (35 * 86400)  # 35 days ago, but reinforced
    )

    manager.proto_symbols["reinforced_pattern"] = proto

    # Should NOT decay
    assert not proto.should_decay()

    # Run decay process
    decayed = manager.decay_proto_symbols()

    # Proto-symbol should still exist
    assert "reinforced_pattern" not in decayed
    assert "reinforced_pattern" in manager.proto_symbols

    print("[PASS] T-PL5: Reinforced proto-symbols don't decay")


def test_proto_symbol_no_decay_if_recent():
    """T-PL5: Recently used proto-symbols do not decay."""
    manager = create_proto_language_manager()

    # Create recently used proto-symbol
    pattern = UnnamedPattern("hash3", frequency=3)
    proto = ProtoSymbol(
        symbol="recent_pattern",
        pattern=pattern,
        reinforcement_count=1,  # Low reinforcement
        last_used=time.time() - (5 * 86400)  # 5 days ago (recent)
    )

    manager.proto_symbols["recent_pattern"] = proto

    # Should NOT decay (too recent)
    assert not proto.should_decay()

    # Run decay process
    decayed = manager.decay_proto_symbols()

    # Proto-symbol should still exist
    assert "recent_pattern" not in decayed
    assert "recent_pattern" in manager.proto_symbols

    print("[PASS] T-PL5: Recent proto-symbols don't decay")


# ═══════════════════════════════════════════════════════════════════════════
# T-PL6: Non-authority invariant holds under all test cases
# ═══════════════════════════════════════════════════════════════════════════


def test_non_authority_invariant_comprehensive():
    """T-PL6: Non-authority invariant holds under ALL test cases."""
    # Comprehensive test of proto-symbol non-authority

    test_cases = [
        # (existing_source, existing_conf, should_proto_win)
        (BeliefSource.INFERRED, 0.1, False),
        (BeliefSource.INFERRED, 0.9, False),
        (BeliefSource.CODE_ANALYSIS, 0.5, False),
        (BeliefSource.OBSERVED, 0.7, False),
        (BeliefSource.MERCY, 0.8, False),
        (BeliefSource.USER_CORRECTION, 1.0, False),
    ]

    for existing_source, existing_conf, should_proto_win in test_cases:
        existing = Belief(
            subject="test",
            predicate="test",
            object="existing",
            source=existing_source,
            confidence=existing_conf
        )

        proto = Belief(
            subject="test",
            predicate="test",
            object="proto",
            source=BeliefSource.PROTO_SYMBOL,
            confidence=0.3,
            belief_type=BeliefType.PATTERN
        )

        winner = BeliefPrecedence.resolve(existing, proto)

        if should_proto_win:
            assert winner == proto, \
                f"Proto should have won against {existing_source.name}"
        else:
            assert winner == existing, \
                f"Proto incorrectly won against {existing_source.name} (conf={existing_conf})"

    print("[PASS] T-PL6: Non-authority invariant holds in all cases")


def test_non_authority_with_low_confidence_existing():
    """T-PL6: Even low-confidence explicit beliefs beat proto-symbols."""
    # Even a very weak INFERRED belief beats proto-symbol
    weak_inferred = Belief(
        subject="test",
        predicate="test",
        object="weak",
        source=BeliefSource.INFERRED,
        confidence=0.01  # Extremely low confidence
    )

    proto = Belief(
        subject="test",
        predicate="test",
        object="proto",
        source=BeliefSource.PROTO_SYMBOL,
        confidence=0.4,  # Higher confidence than existing
        belief_type=BeliefType.PATTERN
    )

    winner = BeliefPrecedence.resolve(weak_inferred, proto)

    # Weak explicit belief STILL wins
    assert winner == weak_inferred
    assert winner.object == "weak"

    print("[PASS] T-PL6: Low-confidence explicit beliefs beat proto-symbols")


def test_proto_symbol_validation():
    """T-PL6: Proto-symbol beliefs are validated correctly."""
    # Valid proto-symbol belief
    valid_proto = Belief(
        subject="pattern:test",
        predicate="has_structure",
        object="hash",
        source=BeliefSource.PROTO_SYMBOL,
        confidence=0.3,
        belief_type=BeliefType.PATTERN
    )

    assert BeliefPrecedence.validate_proto_symbol_belief(valid_proto)

    # Invalid: confidence too high
    invalid_high_conf = Belief(
        subject="pattern:test",
        predicate="has_structure",
        object="hash",
        source=BeliefSource.PROTO_SYMBOL,
        confidence=0.8,  # Too high
        belief_type=BeliefType.PATTERN
    )

    assert not BeliefPrecedence.validate_proto_symbol_belief(invalid_high_conf)

    # Invalid: wrong belief type
    invalid_type = Belief(
        subject="pattern:test",
        predicate="has_structure",
        object="hash",
        source=BeliefSource.PROTO_SYMBOL,
        confidence=0.3,
        belief_type=BeliefType.FACT  # Should be PATTERN
    )

    assert not BeliefPrecedence.validate_proto_symbol_belief(invalid_type)

    # Invalid: wrong source
    invalid_source = Belief(
        subject="pattern:test",
        predicate="has_structure",
        object="hash",
        source=BeliefSource.INFERRED,  # Not PROTO_SYMBOL
        confidence=0.3,
        belief_type=BeliefType.PATTERN
    )

    assert not BeliefPrecedence.validate_proto_symbol_belief(invalid_source)

    print("[PASS] T-PL6: Proto-symbol validation works")


# ═══════════════════════════════════════════════════════════════════════════
# ADDITIONAL TESTS - ClusterManager, Integration
# ═══════════════════════════════════════════════════════════════════════════


def test_cluster_creation():
    """Test pattern cluster creation and management."""
    manager = ClusterManager()

    pattern1 = UnnamedPattern("hash1", frequency=5)
    pattern2 = UnnamedPattern("hash2", frequency=7)
    pattern3 = UnnamedPattern("hash3", frequency=6)

    cluster = manager.create_cluster(
        "user rejects {operation} in {context}",
        [pattern1, pattern2, pattern3]
    )

    assert len(cluster.members) == 3
    assert cluster.cohesion >= 0  # Cohesion can be 0 or positive
    assert cluster.status == PatternStatus.OBSERVED

    # Can find cluster for pattern
    cluster_id = manager.find_cluster_for_pattern("hash1")
    assert cluster_id is not None

    retrieved = manager.get_cluster(cluster_id)
    assert retrieved == cluster

    print("[PASS] Cluster creation and retrieval works")


def test_proto_language_manager_stats():
    """Test ProtoLanguageManager statistics."""
    manager = create_proto_language_manager()

    # Add some data
    manager.add_alias("test", {"alias1", "alias2"})
    manager.observe_pattern("pattern1", "loc1")
    manager.create_compression_token("PT_test", "test expansion")

    stats = manager.get_stats()

    assert stats["aliases"] == 1
    assert stats["patterns"] == 1
    assert stats["compression_tokens"] == 1
    assert stats["proto_symbols"] == 0  # None promoted yet
    assert stats["clusters"] == 0

    print("[PASS] ProtoLanguageManager statistics work")


# ═══════════════════════════════════════════════════════════════════════════
# TEST RUNNER
# ═══════════════════════════════════════════════════════════════════════════


if __name__ == "__main__":
    tests = [
        # T-PL1
        test_alias_resolution,
        test_alias_manager_integration,
        # T-PL2
        test_patterns_not_auto_promoted,
        test_manual_promotion_only,
        # T-PL3
        test_compression_expansion,
        test_compression_bidirectional,
        test_compression_usage_tracking,
        # T-PL4
        test_user_correction_beats_proto_symbol,
        test_proto_symbol_never_overrides,
        test_can_proto_symbol_override,
        # T-PL5
        test_proto_symbol_decay,
        test_proto_symbol_no_decay_if_reinforced,
        test_proto_symbol_no_decay_if_recent,
        # T-PL6
        test_non_authority_invariant_comprehensive,
        test_non_authority_with_low_confidence_existing,
        test_proto_symbol_validation,
        # Additional
        test_cluster_creation,
        test_proto_language_manager_stats,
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
    print(f"Proto-Language Tests: {passed} passed, {failed} failed")
    print(f"{'='*60}")

    exit(0 if failed == 0 else 1)
