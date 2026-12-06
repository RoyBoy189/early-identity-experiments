"""
Tests for Claire v4.1 memory system.
"""

import pytest

from claire.config import Config, DEFAULT_CONFIG
from claire.memory import ScarMemory, CommitmentStore
from claire.models import SDSRegime


class TestScarMemory:
    """Tests for scar memory system."""
    
    def test_should_write_scar_nov(self) -> None:
        """Test scar write gating: NOV > 0.70."""
        memory = ScarMemory()
        
        # High NOV
        should, reason = memory.should_write(
            nov=0.75,
            cp_user=0.0,
            regime=SDSRegime.NORMAL,
            gap_log=0.0,
        )
        assert should is True
        assert reason == "high_nov"
        
        # Low NOV
        should, reason = memory.should_write(
            nov=0.65,
            cp_user=0.0,
            regime=SDSRegime.NORMAL,
            gap_log=0.0,
        )
        assert should is False
    
    def test_should_write_scar_cp_user(self) -> None:
        """Test scar write gating: CP_user > 0.50."""
        memory = ScarMemory()
        
        should, reason = memory.should_write(
            nov=0.3,
            cp_user=0.55,
            regime=SDSRegime.NORMAL,
            gap_log=0.0,
        )
        assert should is True
        assert reason == "user_pushback"
    
    def test_should_write_scar_exploring(self) -> None:
        """Test scar write gating: regime == exploring."""
        memory = ScarMemory()
        
        should, reason = memory.should_write(
            nov=0.3,
            cp_user=0.0,
            regime=SDSRegime.EXPLORING,
            gap_log=0.0,
        )
        assert should is True
        assert reason == "exploring_regime"
    
    def test_should_write_scar_overconfidence(self) -> None:
        """Test scar write gating: gap_log > 0.35."""
        memory = ScarMemory()
        
        should, reason = memory.should_write(
            nov=0.3,
            cp_user=0.0,
            regime=SDSRegime.NORMAL,
            gap_log=0.40,
        )
        assert should is True
        assert reason == "overconfidence"
    
    def test_should_retrieve_degenerating(self) -> None:
        """Test scar retrieve gating: regime == degenerating."""
        memory = ScarMemory()
        
        should, reason = memory.should_retrieve(
            regime=SDSRegime.DEGENERATING,
            mean_entropy=0.5,
            std_entropy=0.1,
            cp_self=0.3,
        )
        assert should is True
        assert reason == "degenerating_regime"
    
    def test_should_retrieve_cp_self(self) -> None:
        """Test scar retrieve gating: CP_self > 0.60."""
        memory = ScarMemory()
        
        should, reason = memory.should_retrieve(
            regime=SDSRegime.NORMAL,
            mean_entropy=0.5,
            std_entropy=0.1,
            cp_self=0.65,
        )
        assert should is True
        assert reason == "high_cp_self"
    
    def test_should_retrieve_sustained_confusion(self) -> None:
        """Test scar retrieve gating: mean_entropy > 0.70 and std < 0.12."""
        memory = ScarMemory()
        
        should, reason = memory.should_retrieve(
            regime=SDSRegime.NORMAL,
            mean_entropy=0.75,
            std_entropy=0.10,
            cp_self=0.3,
        )
        assert should is True
        assert reason == "sustained_confusion"
    
    def test_write_and_retrieve(self) -> None:
        """Test scar write and retrieve operations."""
        memory = ScarMemory()
        
        # Write a scar
        scar = memory.write(
            text="Test scar content",
            source="external",
            tags={"test", "math"},
            cr=0.8,
            cs=0.9,
            nov=0.5,
            gap_log=0.1,
        )
        
        assert scar.text == "Test scar content"
        assert scar.source == "external"
        assert scar.cr == 0.8
        assert scar.access_count == 0
        
        # Retrieve
        retrieved = memory.retrieve(tags={"test"})
        assert len(retrieved) == 1
        assert retrieved[0].id == scar.id
        assert retrieved[0].access_count == 1  # Incremented


class TestCommitmentStore:
    """Tests for commitment storage."""
    
    def test_should_store_with_number(self) -> None:
        """Test commitment storage: strength > 0.25 (lowered for 1B) and contains number."""
        store = CommitmentStore()
        
        # High strength with number
        assert store.should_store("The answer is 42", 0.3) is True
        
        # Low strength with number
        assert store.should_store("The answer is 42", 0.2) is False
    
    def test_should_store_with_is_are(self) -> None:
        """Test commitment storage: strength > 0.25 (lowered for 1B) and contains is/are/was/will."""
        store = CommitmentStore()
        
        # High strength with "is"
        assert store.should_store("The sky is blue", 0.3) is True
        
        # High strength with "are"
        assert store.should_store("Cats are mammals", 0.3) is True
        
        # High strength without criteria
        assert store.should_store("Hello there friend", 0.3) is False
    
    def test_add_commitment(self) -> None:
        """Test adding commitment."""
        store = CommitmentStore()
        
        # Should be stored
        commitment = store.add(
            claim="The result is 42",
            turn=1,
            cr=0.9,
            cs=0.8,  # strength = 0.9 * 0.8 = 0.72 > 0.45
        )
        
        assert commitment is not None
        assert commitment.claim == "The result is 42"
        assert commitment.strength == pytest.approx(0.72)
        
        # Should not be stored (low strength)
        commitment2 = store.add(
            claim="Maybe it's 42",
            turn=2,
            cr=0.3,
            cs=0.3,  # strength = 0.09 < 0.45
        )
        
        assert commitment2 is None
    
    def test_get_claims_with_strength(self) -> None:
        """Test retrieving claims for contradiction checking."""
        store = CommitmentStore()
        
        store.add("The answer is 42", turn=1, cr=0.9, cs=0.8)
        store.add("Paris is the capital", turn=2, cr=0.85, cs=0.9)
        
        claims = store.get_claims_with_strength()
        
        assert len(claims) == 2
        assert all(isinstance(c, tuple) for c in claims)
        assert all(len(c) == 2 for c in claims)
