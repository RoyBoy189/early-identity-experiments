"""Quick test for long-term memory module."""

from long_term_memory import (
    LongTermMemory, MemoryItem, MemoryType, VerificationStatus,
    MemoryExtractor, create_long_term_memory, create_memory_enhanced_brief
)

def test_memory():
    print("Imports OK")

    # Test basic operations
    memory = create_long_term_memory('./test_memory_data.json')
    print(f"Memory created: {type(memory).__name__}")

    # Store a preference
    item = memory.store(
        content="User prefers concise responses",
        memory_type=MemoryType.PREFERENCE,
        tags={"preference", "style"},
        source="user",
        confidence=0.8,
        verification=VerificationStatus.USER_CONFIRMED,
        session_id="test_session",
    )
    print(f"Stored: {item.id} - {item.content}")

    # Store a correction
    item2 = memory.store(
        content="User corrected: binary search requires sorted array",
        memory_type=MemoryType.CORRECTION,
        tags={"correction", "algorithms"},
        source="user",
        confidence=0.9,
        verification=VerificationStatus.USER_CONFIRMED,
        session_id="test_session",
    )
    print(f"Stored: {item2.id} - {item2.content}")

    # Retrieve
    results = memory.retrieve(tags={"preference"}, limit=5)
    print(f"Retrieved {len(results)} items for tag 'preference'")

    results2 = memory.retrieve(tags={"correction"}, limit=5)
    print(f"Retrieved {len(results2)} items for tag 'correction'")

    # Stats
    stats = memory.get_stats()
    print(f"Stats: episodic={stats['episodic_count']}, semantic={stats['semantic_count']}")

    # Test extractor
    extractor = MemoryExtractor()
    candidates = extractor.extract_from_turn(
        query="I prefer shorter explanations",
        response="Here is a brief explanation...",
        context_tags={"explanation"},
        session_id="test",
        turn_number=1,
        was_corrected=False,
    )
    print(f"Extracted {len(candidates)} candidates from turn")

    # Test with correction
    candidates2 = extractor.extract_from_turn(
        query="That's wrong, it should be X",
        response="You're right, X is correct",
        context_tags={"technical"},
        session_id="test",
        turn_number=2,
        was_corrected=True,
        user_feedback="It should be X not Y",
    )
    print(f"Extracted {len(candidates2)} candidates from correction")

    # Test brief creation
    brief = create_memory_enhanced_brief(
        query="How does binary search work?",
        context_tags={"algorithms"},
        memory=memory,
    )
    print(f"Brief created with {brief['memory_count']} memory items")

    # Save and reload
    memory.save()
    print("Memory saved")

    memory2 = create_long_term_memory('./test_memory_data.json')
    stats2 = memory2.get_stats()
    print(f"Reloaded: episodic={stats2['episodic_count']}, semantic={stats2['semantic_count']}")

    print()
    print("All memory tests passed!")

    # Cleanup
    import os
    if os.path.exists('./test_memory_data.json'):
        os.remove('./test_memory_data.json')
        print("Cleaned up test file")


if __name__ == "__main__":
    test_memory()
