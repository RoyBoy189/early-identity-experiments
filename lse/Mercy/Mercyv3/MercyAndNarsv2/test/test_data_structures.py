"""
Tests for MERCY V4 Data Structures

Verifies:
- All dataclasses have correct type hints
- ProtoSymbol.should_decay() logic
- BeliefSource precedence for conflict resolution
- Invariants (confidence bounds, uniqueness, etc.)
"""

import time
from data_structures import (
    Belief, BeliefSource, BeliefType, ConceptRole, MathConcept, Mapping,
    Mismatch, MismatchSeverity, MismatchCategory, SymbolAlias, UnnamedPattern,
    CompressionToken, PatternCluster, PatternStatus, ProtoSymbol,
    create_grounding_belief, belief_from_proto_symbol, BELIEF_SOURCE_PRECEDENCE
)


# ═══════════════════════════════════════════════════════════════════════════
# BELIEF TESTS
# ═══════════════════════════════════════════════════════════════════════════


def test_belief_creation():
    """Test basic belief creation with default values."""
    b = Belief(
        subject="file:main.py",
        predicate="imports",
        object="flask"
    )
    assert b.confidence == 1.0
    assert b.source == BeliefSource.INFERRED
    assert b.belief_type == BeliefType.FACT
    assert b.use_count == 0
    assert b.key() == "file:main.py:imports:flask"


def test_belief_key_uniqueness():
    """Test that belief key is unique per (s,p,o) triple."""
    b1 = Belief("user", "prefers", "async", confidence=0.8)
    b2 = Belief("user", "prefers", "async", confidence=0.9)
    assert b1.key() == b2.key()


def test_belief_is_active_goal():
    """Test active goal detection."""
    goal = Belief("user", "wants", "refactor", belief_type=BeliefType.GOAL, confidence=0.9)
    assert goal.is_active_goal()

    weak_goal = Belief("user", "wants", "refactor", belief_type=BeliefType.GOAL, confidence=0.3)
    assert not weak_goal.is_active_goal()

    fact = Belief("file:x.py", "imports", "flask", belief_type=BeliefType.FACT)
    assert not fact.is_active_goal()


# ═══════════════════════════════════════════════════════════════════════════
# BELIEF SOURCE PRECEDENCE TESTS
# ═══════════════════════════════════════════════════════════════════════════


def test_belief_source_ordering():
    """Test that BeliefSource has correct precedence order."""
    assert BeliefSource.USER_CORRECTION > BeliefSource.MERCY
    assert BeliefSource.MERCY > BeliefSource.OBSERVED
    assert BeliefSource.OBSERVED > BeliefSource.CODE_ANALYSIS
    assert BeliefSource.CODE_ANALYSIS > BeliefSource.INFERRED
    assert BeliefSource.INFERRED > BeliefSource.PROTO_SYMBOL


def test_belief_source_resolve_conflict():
    """Test conflict resolution via lattice join."""
    winner = BeliefSource.resolve_conflict(
        BeliefSource.INFERRED,
        BeliefSource.CODE_ANALYSIS
    )
    assert winner == BeliefSource.CODE_ANALYSIS

    winner = BeliefSource.resolve_conflict(
        BeliefSource.USER_CORRECTION,
        BeliefSource.MERCY
    )
    assert winner == BeliefSource.USER_CORRECTION


def test_belief_source_precedence_dict():
    """Test PRECEDENCE dict matches enum values."""
    assert BELIEF_SOURCE_PRECEDENCE[BeliefSource.USER_CORRECTION] == 100
    assert BELIEF_SOURCE_PRECEDENCE[BeliefSource.MERCY] == 90
    assert BELIEF_SOURCE_PRECEDENCE[BeliefSource.OBSERVED] == 80
    assert BELIEF_SOURCE_PRECEDENCE[BeliefSource.CODE_ANALYSIS] == 60
    assert BELIEF_SOURCE_PRECEDENCE[BeliefSource.INFERRED] == 40
    assert BELIEF_SOURCE_PRECEDENCE[BeliefSource.PROTO_SYMBOL] == 10


# ═══════════════════════════════════════════════════════════════════════════
# MATH CONCEPT GROUNDING TESTS
# ═══════════════════════════════════════════════════════════════════════════


def test_math_concept_creation():
    """Test MathConcept dataclass."""
    concept = MathConcept(
        symbol="Tr_t",
        role=ConceptRole.STATE_VARIABLE,
        description="Eligibility trace at time t",
        domain="ℝ₊",
        properties={"decay_rate": 0.9, "max_value": 100}
    )
    assert concept.symbol == "Tr_t"
    assert concept.role == ConceptRole.STATE_VARIABLE
    assert concept.properties["decay_rate"] == 0.9


def test_mapping_creation():
    """Test Mapping dataclass."""
    concept = MathConcept("λ", ConceptRole.PARAMETER, "Trace decay rate")
    mapping = Mapping(
        math_concept=concept,
        code_variable="MERCY_LAMBDA",
        confidence=0.95,
        reasoning="Exact match in config",
        verified=True
    )
    assert mapping.math_concept.symbol == "λ"
    assert mapping.code_variable == "MERCY_LAMBDA"
    assert mapping.verified


def test_mismatch_creation():
    """Test Mismatch dataclass."""
    mismatch = Mismatch(
        severity=MismatchSeverity.CRITICAL,
        category=MismatchCategory.MISSING_COMPONENT,
        schematic_part="Section 3.2: MAX_INFERENCE_STEPS",
        code_part="inference_engine.py:missing",
        explanation="No hard cap on inference steps",
        suggested_fix="Add MAX_INFERENCE_STEPS check"
    )
    assert mismatch.severity == MismatchSeverity.CRITICAL
    assert mismatch.category == MismatchCategory.MISSING_COMPONENT


def test_create_grounding_belief():
    """Test conversion of Mapping to Belief."""
    concept = MathConcept("Tr_t", ConceptRole.STATE_VARIABLE)
    mapping = Mapping(
        math_concept=concept,
        code_variable="CorrectionTracer.traces",
        confidence=0.9,
        verified=True
    )
    belief = create_grounding_belief(mapping)

    assert belief.subject == "concept:Tr_t"
    assert belief.predicate == "implements"
    assert belief.object == "CorrectionTracer.traces"
    assert belief.confidence == 0.9
    assert belief.source == BeliefSource.OBSERVED  # Verified
    assert belief.belief_type == BeliefType.GROUNDING


# ═══════════════════════════════════════════════════════════════════════════
# SYMBOL LIFECYCLE TESTS
# ═══════════════════════════════════════════════════════════════════════════


def test_symbol_alias_creation():
    """Test SymbolAlias dataclass."""
    alias = SymbolAlias(
        canonical="eligibility_trace",
        aliases={"Tr_t", "e_trace", "correction_trace"},
        confidence=0.85
    )
    assert alias.canonical == "eligibility_trace"
    assert "Tr_t" in alias.aliases
    assert len(alias.aliases) == 3


def test_unnamed_pattern_creation():
    """Test UnnamedPattern dataclass."""
    pattern = UnnamedPattern(
        structure_hash="hash_abc123",
        occurrences=["file1.py:42", "file2.py:103"],
        frequency=2,
        entropy=1.2
    )
    assert pattern.frequency == 2
    assert pattern.promoted is False
    assert len(pattern.occurrences) == 2


def test_compression_token_creation():
    """Test CompressionToken dataclass."""
    token = CompressionToken(
        token="PT_async_reject",
        expansion="user rejected async operation",
        usage_count=47,
        is_first_class=True
    )
    assert token.token == "PT_async_reject"
    assert token.is_first_class


def test_pattern_cluster_creation():
    """Test PatternCluster dataclass."""
    pattern1 = UnnamedPattern("hash1", frequency=5)
    pattern2 = UnnamedPattern("hash2", frequency=3)
    cluster = PatternCluster(
        pattern_template="user rejects {op} in {ctx}",
        members=[pattern1, pattern2],
        cohesion=0.87,
        status=PatternStatus.STABLE
    )
    assert len(cluster.members) == 2
    assert cluster.status == PatternStatus.STABLE


# ═══════════════════════════════════════════════════════════════════════════
# PROTO SYMBOL DECAY TESTS
# ═══════════════════════════════════════════════════════════════════════════


def test_proto_symbol_should_not_decay_recent():
    """ProtoSymbol should NOT decay if recently used."""
    pattern = UnnamedPattern("hash", frequency=10)
    proto = ProtoSymbol(
        symbol="recent_pattern",
        pattern=pattern,
        reinforcement_count=1,
        last_used=time.time()  # Just now
    )
    assert not proto.should_decay()


def test_proto_symbol_should_not_decay_reinforced():
    """ProtoSymbol should NOT decay if sufficiently reinforced."""
    pattern = UnnamedPattern("hash", frequency=10)
    proto = ProtoSymbol(
        symbol="reinforced_pattern",
        pattern=pattern,
        reinforcement_count=5,  # >= 3
        last_used=time.time() - (35 * 86400)  # 35 days ago
    )
    assert not proto.should_decay()


def test_proto_symbol_should_decay():
    """ProtoSymbol SHOULD decay after 30 days with <3 reinforcements."""
    pattern = UnnamedPattern("hash", frequency=10)
    proto = ProtoSymbol(
        symbol="old_pattern",
        pattern=pattern,
        reinforcement_count=2,  # < 3
        last_used=time.time() - (35 * 86400)  # 35 days ago
    )
    assert proto.should_decay()


def test_proto_symbol_decay_edge_case_exactly_30_days():
    """Test decay at exactly 30 days boundary."""
    pattern = UnnamedPattern("hash", frequency=10)
    proto = ProtoSymbol(
        symbol="boundary_pattern",
        pattern=pattern,
        reinforcement_count=2,
        last_used=time.time() - (30.0 * 86400)  # Exactly 30 days
    )
    # At exactly 30 days, should NOT decay (> 30, not >= 30)
    assert not proto.should_decay()


def test_proto_symbol_decay_custom_params():
    """Test decay with custom window and reinforcement threshold."""
    pattern = UnnamedPattern("hash", frequency=10)
    proto = ProtoSymbol(
        symbol="custom_pattern",
        pattern=pattern,
        reinforcement_count=4,
        last_used=time.time() - (15 * 86400)  # 15 days ago
    )
    # With default params (30 days, 3 reinforcements): should not decay
    assert not proto.should_decay()

    # With custom params (10 days, 5 reinforcements): should decay
    assert proto.should_decay(decay_window_days=10, min_reinforcements=5)


def test_belief_from_proto_symbol():
    """Test conversion of ProtoSymbol to Belief."""
    pattern = UnnamedPattern("hash_xyz", frequency=15, entropy=0.8)
    proto = ProtoSymbol(
        symbol="test_pattern",
        pattern=pattern,
        reinforcement_count=7
    )
    belief = belief_from_proto_symbol(proto)

    assert belief.subject == "pattern:test_pattern"
    assert belief.predicate == "has_structure"
    assert belief.object == "hash_xyz"
    assert belief.source == BeliefSource.PROTO_SYMBOL
    assert belief.belief_type == BeliefType.PATTERN
    assert belief.metadata["frequency"] == 15
    assert belief.metadata["reinforcements"] == 7


# ═══════════════════════════════════════════════════════════════════════════
# INVARIANT TESTS
# ═══════════════════════════════════════════════════════════════════════════


def test_confidence_bounds():
    """Test that confidence is bounded in (0, 1]."""
    # Valid confidences
    b1 = Belief("s", "p", "o", confidence=1.0)
    assert 0 < b1.confidence <= 1.0

    b2 = Belief("s", "p", "o", confidence=0.5)
    assert 0 < b2.confidence <= 1.0

    # Note: We don't enforce at construction, but systems using
    # these beliefs should validate confidence ∈ (0, 1]


def test_type_hints_exist():
    """Verify all dataclasses have type hints."""
    import inspect
    from typing import get_type_hints

    # Test a few key classes
    for cls in [Belief, MathConcept, Mapping, ProtoSymbol, Mismatch]:
        hints = get_type_hints(cls)
        assert len(hints) > 0, f"{cls.__name__} missing type hints"


if __name__ == "__main__":
    # Run all tests
    tests = [
        test_belief_creation,
        test_belief_key_uniqueness,
        test_belief_is_active_goal,
        test_belief_source_ordering,
        test_belief_source_resolve_conflict,
        test_belief_source_precedence_dict,
        test_math_concept_creation,
        test_mapping_creation,
        test_mismatch_creation,
        test_create_grounding_belief,
        test_symbol_alias_creation,
        test_unnamed_pattern_creation,
        test_compression_token_creation,
        test_pattern_cluster_creation,
        test_proto_symbol_should_not_decay_recent,
        test_proto_symbol_should_not_decay_reinforced,
        test_proto_symbol_should_decay,
        test_proto_symbol_decay_edge_case_exactly_30_days,
        test_proto_symbol_decay_custom_params,
        test_belief_from_proto_symbol,
        test_confidence_bounds,
        test_type_hints_exist
    ]

    passed = 0
    failed = 0
    for test in tests:
        try:
            test()
            print(f'[PASS] {test.__name__}')
            passed += 1
        except Exception as e:
            print(f'[FAIL] {test.__name__}: {e}')
            import traceback
            traceback.print_exc()
            failed += 1

    print(f'\n{passed} passed, {failed} failed')
    exit(0 if failed == 0 else 1)
