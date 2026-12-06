"""
ChurnTracker - Detect System Instability.

Monitors the BeliefStore for signs of:
- High belief churn (too many changes per session)
- Oscillation (beliefs flipping back and forth)
- Concept drift (gradual shift in belief distribution)

Based on Chapter 2 of the Mathematical Architecture (simplified):
Instead of full matrix norms, we track practical metrics that
indicate the system is "going crazy" vs "converging".
"""

import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from enum import Enum, auto
from collections import defaultdict

from data_structures import Belief, BeliefSource


class StabilityStatus(Enum):
    """Current stability assessment."""
    STABLE = auto()      # Low churn, converging
    LEARNING = auto()    # Moderate churn, expected during active use
    UNSTABLE = auto()    # High churn, may need intervention
    OSCILLATING = auto() # Beliefs flipping repeatedly


@dataclass
class ChurnStats:
    """Statistics for a time window."""
    window_start: float
    window_end: float
    beliefs_added: int = 0
    beliefs_updated: int = 0
    beliefs_removed: int = 0
    conflicts_resolved: int = 0
    
    @property
    def total_changes(self) -> int:
        return self.beliefs_added + self.beliefs_updated + self.beliefs_removed
    
    @property
    def duration_seconds(self) -> float:
        return self.window_end - self.window_start


@dataclass
class StabilityReport:
    """Full stability assessment."""
    status: StabilityStatus
    churn_rate: float  # Changes per minute
    oscillation_count: int
    top_churning_keys: List[Tuple[str, int]]  # (belief_key, change_count)
    recommendation: str
    current_stats: ChurnStats


class ChurnTracker:
    """
    Track belief changes and detect instability.
    
    Usage:
        tracker = ChurnTracker(threshold=50)
        
        # Call when beliefs change
        tracker.record_add(belief)
        tracker.record_update(old_belief, new_belief)
        tracker.record_remove(belief)
        
        # Check status periodically
        report = tracker.get_stability_report()
        if report.status == StabilityStatus.UNSTABLE:
            print(f"WARNING: {report.recommendation}")
    """
    
    def __init__(
        self,
        churn_threshold: int = 50,      # Changes per window before warning
        oscillation_threshold: int = 3,  # Same key changed N times = oscillation
        window_minutes: float = 5.0      # Rolling window for rate calculation
    ):
        self.churn_threshold = churn_threshold
        self.oscillation_threshold = oscillation_threshold
        self.window_seconds = window_minutes * 60
        
        # Current session stats
        self._session_start = time.time()
        self._current_stats = ChurnStats(
            window_start=self._session_start,
            window_end=self._session_start
        )
        
        # Track per-key changes to detect oscillation
        self._key_change_counts: Dict[str, int] = defaultdict(int)
        
        # History of belief values to detect flip-flopping
        self._key_history: Dict[str, List[Tuple[float, str]]] = defaultdict(list)
        
        # Source breakdown
        self._changes_by_source: Dict[BeliefSource, int] = defaultdict(int)
    
    def record_add(self, belief: Belief):
        """Record a new belief being added."""
        self._current_stats.beliefs_added += 1
        self._current_stats.window_end = time.time()
        
        key = belief.key()
        self._key_change_counts[key] += 1
        self._key_history[key].append((time.time(), belief.object))
        self._changes_by_source[belief.source] += 1
    
    def record_update(self, old_belief: Belief, new_belief: Belief):
        """Record a belief being updated (conflict resolved)."""
        self._current_stats.beliefs_updated += 1
        self._current_stats.conflicts_resolved += 1
        self._current_stats.window_end = time.time()
        
        key = new_belief.key()
        self._key_change_counts[key] += 1
        self._key_history[key].append((time.time(), new_belief.object))
        self._changes_by_source[new_belief.source] += 1
    
    def record_remove(self, belief: Belief):
        """Record a belief being removed."""
        self._current_stats.beliefs_removed += 1
        self._current_stats.window_end = time.time()
        
        key = belief.key()
        self._key_change_counts[key] += 1
        self._key_history[key].append((time.time(), "<REMOVED>"))
    
    def get_stability_report(self) -> StabilityReport:
        """Generate a full stability assessment."""
        stats = self._current_stats
        now = time.time()
        
        # Calculate churn rate (changes per minute)
        duration = max(stats.duration_seconds, 1.0)  # Avoid div by zero
        churn_rate = (stats.total_changes / duration) * 60
        
        # Count oscillating keys
        oscillating = [
            (key, count) 
            for key, count in self._key_change_counts.items()
            if count >= self.oscillation_threshold
        ]
        oscillation_count = len(oscillating)
        
        # Get top churning keys
        top_churning = sorted(
            self._key_change_counts.items(),
            key=lambda x: x[1],
            reverse=True
        )[:5]
        
        # Determine status
        if oscillation_count > 0:
            status = StabilityStatus.OSCILLATING
            recommendation = (
                f"Detected {oscillation_count} oscillating beliefs. "
                f"Keys: {', '.join(k for k, _ in oscillating[:3])}. "
                "Consider pausing auto-updates and reviewing conflicting sources."
            )
        elif stats.total_changes > self.churn_threshold:
            status = StabilityStatus.UNSTABLE
            recommendation = (
                f"High belief churn ({stats.total_changes} changes in {duration:.0f}s). "
                f"Rate: {churn_rate:.1f}/min. "
                "System may be over-correcting. Consider reducing feedback frequency."
            )
        elif stats.total_changes > self.churn_threshold / 2:
            status = StabilityStatus.LEARNING
            recommendation = (
                f"Moderate churn ({stats.total_changes} changes). "
                "This is normal during active learning. Monitor if it continues."
            )
        else:
            status = StabilityStatus.STABLE
            recommendation = "System is stable. Beliefs are converging."
        
        return StabilityReport(
            status=status,
            churn_rate=churn_rate,
            oscillation_count=oscillation_count,
            top_churning_keys=top_churning,
            recommendation=recommendation,
            current_stats=stats
        )
    
    def reset(self):
        """Reset all tracking for a new session."""
        self._session_start = time.time()
        self._current_stats = ChurnStats(
            window_start=self._session_start,
            window_end=self._session_start
        )
        self._key_change_counts.clear()
        self._key_history.clear()
        self._changes_by_source.clear()
    
    def get_source_breakdown(self) -> Dict[str, int]:
        """Get change counts by source."""
        return {
            source.name: count 
            for source, count in self._changes_by_source.items()
        }
    
    def is_key_oscillating(self, key: str) -> bool:
        """Check if a specific key is oscillating."""
        return self._key_change_counts.get(key, 0) >= self.oscillation_threshold
    
    def get_key_history(self, key: str) -> List[Tuple[float, str]]:
        """Get the value history for a key."""
        return self._key_history.get(key, [])
    
    def __repr__(self):
        stats = self._current_stats
        return (
            f"ChurnTracker(changes={stats.total_changes}, "
            f"added={stats.beliefs_added}, updated={stats.beliefs_updated}, "
            f"removed={stats.beliefs_removed})"
        )

