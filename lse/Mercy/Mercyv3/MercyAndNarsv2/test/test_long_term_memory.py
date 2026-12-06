"""
Tests for long_term_memory.py
"""

import time

from long_term_memory import (
    LongTermMemory,
    MemoryConfig,
    MemoryType,
    VerificationStatus,
    ConflictStatus,
)


def _make_memory(tmp_path) -> LongTermMemory:
    config = MemoryConfig(storage_path=tmp_path / "memory_store.json")
    return LongTermMemory(config)


def test_store_upgrades_verification_rank(tmp_path):
    memory = _make_memory(tmp_path)

    item1 = memory.store(
        content="User prefers short answers",
        memory_type=MemoryType.PREFERENCE,
        tags={"preference"},
        confidence=0.6,
        verification=VerificationStatus.INFERRED,
        source="system",
    )
    assert item1 is not None
    assert item1.verification == VerificationStatus.INFERRED

    item2 = memory.store(
        content="User prefers short answers",
        memory_type=MemoryType.PREFERENCE,
        tags={"preference"},
        confidence=0.9,
        verification=VerificationStatus.USER_CONFIRMED,
        source="user",
    )
    assert item2 is item1
    assert item2.verification == VerificationStatus.USER_CONFIRMED
    assert item2.confidence >= 0.9


def test_retrieve_prefers_verified_memory(tmp_path):
    memory = _make_memory(tmp_path)

    item_verified = memory.store(
        content="alpha memory",
        memory_type=MemoryType.FACT,
        tags={"alpha"},
        confidence=0.5,
        verification=VerificationStatus.USER_CONFIRMED,
        source="user",
    )
    item_unverified = memory.store(
        content="alpha note",
        memory_type=MemoryType.FACT,
        tags={"alpha"},
        confidence=0.5,
        verification=VerificationStatus.UNVERIFIED,
        source="system",
    )

    assert item_verified is not None
    assert item_unverified is not None

    fixed_time = time.time() - 10
    for item in (item_verified, item_unverified):
        item.timestamp = fixed_time
        item.last_accessed = fixed_time
        item.usefulness_score = 0.5

    results = memory.retrieve(
        query="alpha",
        tags={"alpha"},
        limit=2,
        check_conflicts=False,
    )

    assert len(results) == 2
    assert results[0].verification == VerificationStatus.USER_CONFIRMED


def test_conflict_adapter_check_conflict(tmp_path):
    class BeliefStoreStub:
        def check_conflict(self, content, tags):
            return content == "conflicting fact"

    memory = _make_memory(tmp_path)
    memory.store(
        content="conflicting fact",
        memory_type=MemoryType.FACT,
        tags={"conflict"},
        confidence=0.7,
        verification=VerificationStatus.MERCY_VERIFIED,
        source="mercy",
    )

    results = memory.retrieve(
        query="conflicting",
        tags={"conflict"},
        limit=1,
        check_conflicts=True,
        belief_store=BeliefStoreStub(),
    )

    assert len(results) == 1
    assert results[0].conflict_status == ConflictStatus.NEEDS_CHECK
