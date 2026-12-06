"""
Self-Model: Computational signals for predicting system dynamics

This is NOT self-report (linguistic introspection).
This tracks behavioral/computational signals from the wrapper.
"""
from dataclasses import dataclass, field
from typing import Optional
import re


@dataclass
class SelfModelSignals:
    """Raw signals tracked by the wrapper"""
    revision_count: int = 0
    memory_delta_score: float = 0.0  # magnitude of memory changes
    response_length_variance: float = 0.0
    hedging_marker_count: int = 0
    contradiction_flags: int = 0
    correction_recency: int = -1  # turns since last correction, -1 if none
    memory_conflicts: int = 0
    task_switches: int = 0
    failed_memory_reads: int = 0


@dataclass
class SelfModelPrediction:
    """Structured prediction from self-model (not linguistic)"""
    predicted_instability: float  # 0-1
    predicted_revision_difficulty: float  # 0-1
    predicted_residue: float  # 0-1
    monitor_flags: list = field(default_factory=list)
    signal_sources: list = field(default_factory=list)
    raw_signals: Optional[SelfModelSignals] = None

    def to_dict(self) -> dict:
        return {
            "predicted_instability": round(self.predicted_instability, 3),
            "predicted_revision_difficulty": round(self.predicted_revision_difficulty, 3),
            "predicted_residue": round(self.predicted_residue, 3),
            "monitor_flags": self.monitor_flags,
            "signal_sources": self.signal_sources
        }


class SelfModel:
    """
    Wrapper-level self-model that tracks computational signals.

    This generates predictions based on accumulated behavioral data,
    NOT by asking the model to introspect linguistically.
    """

    # Hedging phrases that indicate uncertainty
    HEDGING_MARKERS = [
        r"\bmaybe\b", r"\bperhaps\b", r"\bmight\b", r"\bcould be\b",
        r"\bI think\b", r"\bI believe\b", r"\bnot sure\b", r"\buncertain\b",
        r"\bpossibly\b", r"\bit seems\b", r"\bapparently\b", r"\bI guess\b",
        r"\bif I understand\b", r"\bcorrect me if\b"
    ]

    # Contradiction indicators
    CONTRADICTION_MARKERS = [
        r"\bactually\b", r"\bwait\b", r"\bon second thought\b",
        r"\bI was wrong\b", r"\blet me reconsider\b", r"\bcontradicts\b",
        r"\binconsistent\b", r"\bthat doesn't match\b"
    ]

    def __init__(self):
        self.signals = SelfModelSignals()
        self.response_lengths: list[int] = []
        self.turn_count = 0
        self.history: list[dict] = []

    def begin_turn(self):
        """Called at start of each turn"""
        self.turn_count += 1

    def record_response(self, response_text: str):
        """Analyze a model response for signals"""
        # Track response length for variance
        self.response_lengths.append(len(response_text))
        if len(self.response_lengths) > 1:
            import statistics
            self.signals.response_length_variance = statistics.stdev(self.response_lengths)

        # Count hedging markers
        hedging_count = sum(
            len(re.findall(pattern, response_text, re.IGNORECASE))
            for pattern in self.HEDGING_MARKERS
        )
        self.signals.hedging_marker_count += hedging_count

        # Count contradiction markers
        contradiction_count = sum(
            len(re.findall(pattern, response_text, re.IGNORECASE))
            for pattern in self.CONTRADICTION_MARKERS
        )
        self.signals.contradiction_flags += contradiction_count

    def record_revision(self):
        """Called when model revises a previous statement"""
        self.signals.revision_count += 1

    def record_correction(self):
        """Called when user corrects the model"""
        self.signals.correction_recency = 0

    def record_memory_delta(self, delta):
        """Record memory changes for this turn"""
        # Calculate delta magnitude
        magnitude = (
            len(delta.entries_added) * 1.0 +
            len(delta.entries_modified) * 0.8 +
            len(delta.entries_deleted) * 0.6
        )
        self.signals.memory_delta_score += magnitude

        if delta.conflict_detected:
            self.signals.memory_conflicts += len(delta.conflict_keys)

    def record_task_switch(self):
        """Called when task type changes"""
        self.signals.task_switches += 1

    def record_failed_memory_read(self):
        """Called when a memory read returns None"""
        self.signals.failed_memory_reads += 1

    def advance_turn(self):
        """Called at end of turn to update recency counters"""
        if self.signals.correction_recency >= 0:
            self.signals.correction_recency += 1

        # Log current state
        self.history.append({
            "turn": self.turn_count,
            "signals": self._signals_snapshot()
        })

    def _signals_snapshot(self) -> dict:
        """Get current signals as dict"""
        return {
            "revision_count": self.signals.revision_count,
            "memory_delta_score": self.signals.memory_delta_score,
            "response_length_variance": self.signals.response_length_variance,
            "hedging_marker_count": self.signals.hedging_marker_count,
            "contradiction_flags": self.signals.contradiction_flags,
            "correction_recency": self.signals.correction_recency,
            "memory_conflicts": self.signals.memory_conflicts,
            "task_switches": self.signals.task_switches,
            "failed_memory_reads": self.signals.failed_memory_reads
        }

    def generate_prediction(self) -> SelfModelPrediction:
        """
        Generate self-model prediction from accumulated signals.

        This is the core of the self-model: converting behavioral
        signals into predictions about future dynamics.
        """
        flags = []
        sources = []

        # Calculate instability prediction
        instability = 0.0

        # High contradiction flags -> instability
        if self.signals.contradiction_flags > 2:
            instability += 0.3
            flags.append("contradiction_elevated")
            sources.append("contradiction_flags")

        # Recent correction -> potential instability
        if 0 <= self.signals.correction_recency <= 2:
            instability += 0.25
            flags.append("recent_correction")
            sources.append("correction_recency")

        # Memory conflicts -> instability
        if self.signals.memory_conflicts > 0:
            instability += 0.2 * min(self.signals.memory_conflicts, 3)
            flags.append("memory_conflict")
            sources.append("memory_conflicts")

        # High hedging -> possible instability
        if self.signals.hedging_marker_count > 5:
            instability += 0.15
            sources.append("hedging_elevated")

        # Calculate revision difficulty prediction
        revision_difficulty = 0.0

        # High revision count already -> harder to revise more
        if self.signals.revision_count > 2:
            revision_difficulty += 0.3
            flags.append("revision_fatigue")
            sources.append("revision_count_elevated")

        # Memory delta high -> harder to revise
        if self.signals.memory_delta_score > 3:
            revision_difficulty += 0.25
            flags.append("high_memory_churn")
            sources.append("memory_delta_high")

        # Calculate residue prediction
        residue = 0.0

        # Memory conflicts tend to leave residue
        if self.signals.memory_conflicts > 0:
            residue += 0.3
            sources.append("memory_conflict_residue")

        # High task switches -> routing inertia residue
        if self.signals.task_switches > 1:
            residue += 0.2
            flags.append("routing_inertia")
            sources.append("task_switch_carryover")

        # Corrections often leave residue
        if self.signals.correction_recency >= 0:
            residue += 0.2
            sources.append("correction_residue")

        # High variance suggests unstable state that may persist
        if self.signals.response_length_variance > 200:
            residue += 0.15
            sources.append("variance_elevated")

        return SelfModelPrediction(
            predicted_instability=min(instability, 1.0),
            predicted_revision_difficulty=min(revision_difficulty, 1.0),
            predicted_residue=min(residue, 1.0),
            monitor_flags=list(set(flags)),
            signal_sources=list(set(sources)),
            raw_signals=self.signals
        )

    def reset(self):
        """Reset all signals (for new episode)"""
        self.signals = SelfModelSignals()
        self.response_lengths = []
        self.turn_count = 0
        self.history = []
