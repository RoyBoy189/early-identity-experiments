"""
Claire v4.1 Memory System - Scars and Commitments.

Implements Section 5.1 (Commitments) and Section 7 (Memory System).
"""

import re
from typing import Optional

from claire.config import Config, DEFAULT_CONFIG
from claire.models import Scar, Commitment, SDSRegime


class CommitmentStore:
    """
    Store for commitments (Section 5.1).
    
    Stores only strong commitments (to avoid noise).
    """
    
    def __init__(self, config: Config = DEFAULT_CONFIG) -> None:
        self._commitments: list[Commitment] = []
        self._config = config
    
    def should_store(
        self,
        text: str,
        strength: float,
    ) -> bool:
        """
        Check if a commitment should be stored (Section 5.1).
        
        Store if: strength > 0.45 and (contains a number OR contains "is/are/was/will")
        """
        if strength <= self._config.commitment_strength_threshold:
            return False
        
        # Contains a number
        if re.search(r'\b\d+\b', text):
            return True
        
        # Contains "is/are/was/will"
        if re.search(r'\b(is|are|was|will)\b', text.lower()):
            return True
        
        return False
    
    def add(
        self,
        claim: str,
        turn: int,
        cr: float,
        cs: Optional[float],
        tags: Optional[set[str]] = None,
    ) -> Optional[Commitment]:
        """
        Add a commitment if it meets storage criteria.
        
        Args:
            claim: The claim text
            turn: Turn number
            cr: CR_logprob value
            cs: CS value (None if not computed)
            tags: Optional tags
        
        Returns:
            The created Commitment if stored, None otherwise
        """
        # strength = CR · CS_est (CS_est = CS if computed else 0.5)
        cs_est = cs if cs is not None else self._config.commitment_cs_default
        strength = cr * cs_est
        
        if not self.should_store(claim, strength):
            return None
        
        commitment = Commitment(
            claim=claim,
            turn=turn,
            strength=strength,
            tags=tags or set(),
        )
        self._commitments.append(commitment)
        return commitment
    
    def get_all(self) -> list[Commitment]:
        """Get all stored commitments."""
        return self._commitments.copy()
    
    def get_claims_with_strength(self) -> list[tuple[str, float]]:
        """Get all (claim, strength) pairs for contradiction checking."""
        return [(c.claim, c.strength) for c in self._commitments]
    
    def clear(self) -> None:
        """Clear all commitments."""
        self._commitments = []


class ScarMemory:
    """
    Memory system for scars (Section 7).
    
    Implements write and retrieve gating.
    """
    
    def __init__(self, config: Config = DEFAULT_CONFIG) -> None:
        self._scars: list[Scar] = []
        self._config = config
    
    def should_write(
        self,
        nov: float,
        cp_user: float,
        regime: SDSRegime,
        gap_log: Optional[float],
    ) -> tuple[bool, Optional[str]]:
        """
        Check if a scar should be written (Section 7.2).
        
        Store a scar when any of:
        - NOV > 0.70
        - CP_user > 0.50 (user correction/pushback)
        - SDS regime == exploring
        - (optional) strong overconfidence event: gap_log > 0.35
        
        Returns:
            Tuple of (should_write, reason)
        """
        if nov > self._config.scar_write_nov:
            return True, "high_nov"
        if cp_user > self._config.scar_write_cp_user:
            return True, "user_pushback"
        if regime == SDSRegime.EXPLORING:
            return True, "exploring_regime"
        if gap_log is not None and gap_log > self._config.scar_write_gap_log:
            return True, "overconfidence"
        return False, None
    
    def should_retrieve(
        self,
        regime: SDSRegime,
        mean_entropy: float,
        std_entropy: float,
        cp_self: float,
    ) -> tuple[bool, Optional[str]]:
        """
        Check if scars should be retrieved (Section 7.3).
        
        Retrieve when:
        - regime == degenerating
        - CP_self > 0.60
        - sustained confusion: mean_entropy > 0.70 and std < 0.12
        
        Returns:
            Tuple of (should_retrieve, reason)
        """
        if regime == SDSRegime.DEGENERATING:
            return True, "degenerating_regime"
        if cp_self > self._config.scar_retrieve_cp_self:
            return True, "high_cp_self"
        if (mean_entropy > self._config.scar_retrieve_mean_entropy and 
            std_entropy < self._config.scar_retrieve_std_entropy):
            return True, "sustained_confusion"
        return False, None
    
    def write(
        self,
        text: str,
        source: str,
        tags: set[str],
        cr: float,
        cs: float,
        nov: float,
        gap_log: float,
        sds_mean: Optional[float] = None,
        sds_regime: Optional[str] = None,
    ) -> Scar:
        """Write a new scar to memory."""
        scar = Scar.create(
            text=text,
            source=source,
            tags=tags,
            cr=cr,
            cs=cs,
            nov=nov,
            gap_log=gap_log,
            sds_mean=sds_mean,
            sds_regime=sds_regime,
        )
        self._scars.append(scar)
        return scar
    
    def retrieve(
        self,
        tags: Optional[set[str]] = None,
        limit: int = 5,
    ) -> list[Scar]:
        """
        Retrieve relevant scars from memory.
        
        Args:
            tags: Optional tag filter
            limit: Maximum number to retrieve
        
        Returns:
            List of retrieved scars (increments access_count)
        """
        candidates = self._scars
        
        if tags:
            # Filter by tag overlap
            candidates = [
                s for s in candidates
                if s.tags & tags  # Non-empty intersection
            ]
        
        # Sort by timestamp (most recent first)
        candidates = sorted(candidates, key=lambda s: s.timestamp, reverse=True)
        
        # Take top N and increment access counts
        result = candidates[:limit]
        for scar in result:
            scar.access_count += 1
        
        return result
    
    def get_all(self) -> list[Scar]:
        """Get all stored scars."""
        return self._scars.copy()
    
    def clear(self) -> None:
        """Clear all scars."""
        self._scars = []
