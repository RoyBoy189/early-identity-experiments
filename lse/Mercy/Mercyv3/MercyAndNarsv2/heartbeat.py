"""
Heartbeat - Periodic maintenance for MERCY V4.

Functions:
1. Garbage collection for stale beliefs (low confidence, unused)
2. Proto-symbol decay (30-day threshold, <3 reinforcements)
3. Proto-symbol graduation (Strategy 6: promote to OBSERVED after 5+ reinforcements, 7+ days)
4. Convergence checking (entropy tracking for stability)
5. Telemetry emission for decay/GC/graduation events

Based on MERCY_V4_Complete.docx and MERCY_V4_Integration.docx section 2.5
"""

import time
import threading
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Callable
from enum import Enum

from belief_store import BeliefStore
from proto_language import ProtoLanguageManager
from data_structures import Belief, BeliefType, BeliefSource


# ═══════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class HeartbeatConfig:
    """Configuration for Heartbeat component."""

    # Tick interval (seconds)
    tick_interval: float = 60.0  # Run every 60 seconds

    # GC thresholds
    min_confidence: float = 0.1  # Beliefs below this are candidates for removal
    max_unused_days: int = 30    # Remove beliefs unused for this many days

    # Proto-symbol decay
    proto_decay_days: int = 30
    proto_min_reinforcements: int = 3

    # Proto-symbol graduation (Strategy 6)
    proto_graduation_min_reinforcements: int = 5
    proto_graduation_min_age_days: int = 7

    # Convergence tracking
    convergence_window: int = 10  # Track last N ticks for entropy
    convergence_threshold: float = 0.05  # If entropy change < this, converged

    # Limits
    max_beliefs_to_gc_per_tick: int = 100  # Don't GC too many at once

    # Telemetry
    emit_events: bool = True


class HeartbeatEventType(Enum):
    """Types of heartbeat events for telemetry."""
    TICK = "tick"                           # Regular heartbeat tick
    GC_COMPLETED = "gc_completed"           # GC pass completed
    PROTO_DECAYED = "proto_decayed"         # Proto-symbol decayed
    PROTO_GRADUATED = "proto_graduated"     # Proto-symbol graduated to OBSERVED
    CONVERGENCE_DETECTED = "convergence"    # System converged
    DIVERGENCE_DETECTED = "divergence"      # System diverging


@dataclass
class HeartbeatEvent:
    """Telemetry event from heartbeat."""
    event_type: HeartbeatEventType
    timestamp: float = field(default_factory=time.time)
    data: Dict = field(default_factory=dict)


# ═══════════════════════════════════════════════════════════════════════════
# CONVERGENCE TRACKER
# ═══════════════════════════════════════════════════════════════════════════


class ConvergenceTracker:
    """
    Tracks belief store entropy to detect convergence/divergence.

    Convergence = stable, low-churn belief state
    Divergence = high churn, beliefs changing rapidly
    """

    def __init__(self, window_size: int = 10, threshold: float = 0.05):
        self.window_size = window_size
        self.threshold = threshold

        # Rolling window of entropy measurements
        self.entropy_history: List[float] = []

        # State
        self.is_converged = False
        self.last_check_time = time.time()

    def record_entropy(self, entropy: float) -> bool:
        """
        Record entropy measurement and check for convergence.

        Args:
            entropy: Current belief store entropy

        Returns:
            True if convergence state changed
        """
        self.entropy_history.append(entropy)

        # Keep window bounded
        if len(self.entropy_history) > self.window_size:
            self.entropy_history.pop(0)

        # Need full window for convergence check
        if len(self.entropy_history) < self.window_size:
            return False

        # Check if entropy is stable (low variance)
        mean_entropy = sum(self.entropy_history) / len(self.entropy_history)
        variance = sum((e - mean_entropy) ** 2 for e in self.entropy_history) / len(self.entropy_history)
        std_dev = variance ** 0.5

        # Converged if standard deviation is low
        was_converged = self.is_converged
        self.is_converged = std_dev < self.threshold

        self.last_check_time = time.time()

        # Return True if state changed
        return was_converged != self.is_converged

    def get_current_entropy(self) -> Optional[float]:
        """Get most recent entropy measurement."""
        return self.entropy_history[-1] if self.entropy_history else None

    def get_stats(self) -> Dict:
        """Get convergence statistics."""
        if not self.entropy_history:
            return {
                "is_converged": False,
                "entropy": None,
                "measurements": 0
            }

        mean_entropy = sum(self.entropy_history) / len(self.entropy_history)
        variance = sum((e - mean_entropy) ** 2 for e in self.entropy_history) / len(self.entropy_history)
        std_dev = variance ** 0.5

        return {
            "is_converged": self.is_converged,
            "entropy": self.entropy_history[-1],
            "mean_entropy": mean_entropy,
            "std_dev": std_dev,
            "measurements": len(self.entropy_history)
        }


# ═══════════════════════════════════════════════════════════════════════════
# GARBAGE COLLECTOR
# ═══════════════════════════════════════════════════════════════════════════


class BeliefGarbageCollector:
    """
    Garbage collects stale beliefs from BeliefStore.

    Removal criteria:
    1. Low confidence (< min_confidence)
    2. Not used recently (> max_unused_days)
    3. NOT active goals (goals are protected)
    """

    def __init__(
        self,
        belief_store: BeliefStore,
        min_confidence: float = 0.1,
        max_unused_days: int = 30
    ):
        self.belief_store = belief_store
        self.min_confidence = min_confidence
        self.max_unused_days = max_unused_days

        # Stats
        self.total_gc_runs = 0
        self.total_beliefs_removed = 0

    def collect(self, max_removals: int = 100) -> List[Belief]:
        """
        Run garbage collection pass.

        Args:
            max_removals: Max beliefs to remove in this pass

        Returns:
            List of beliefs that were removed
        """
        self.total_gc_runs += 1
        now = time.time()

        # Collect candidates for removal
        candidates = []

        for belief in list(self.belief_store.beliefs.values()):
            # NEVER remove active goals
            if belief.is_active_goal():
                continue

            # Check if belief meets removal criteria
            days_since_update = (now - belief.updated_at) / 86400  # Convert to days

            should_remove = (
                belief.confidence < self.min_confidence and
                days_since_update > self.max_unused_days
            )

            if should_remove:
                candidates.append(belief)

        # Sort by confidence (remove lowest first)
        candidates.sort(key=lambda b: b.confidence)

        # Remove up to max_removals
        removed = []
        for belief in candidates[:max_removals]:
            key = belief.key()
            if key in self.belief_store.beliefs:
                # Use the belief store's internal removal method
                if hasattr(self.belief_store, '_remove_from_indices'):
                    self.belief_store._remove_from_indices(belief)
                del self.belief_store.beliefs[key]
                removed.append(belief)
                self.total_beliefs_removed += 1

        return removed

    def get_stats(self) -> Dict:
        """Get GC statistics."""
        return {
            "total_gc_runs": self.total_gc_runs,
            "total_beliefs_removed": self.total_beliefs_removed
        }


# ═══════════════════════════════════════════════════════════════════════════
# HEARTBEAT - MAIN COMPONENT
# ═══════════════════════════════════════════════════════════════════════════


class Heartbeat:
    """
    Periodic maintenance for MERCY V4.

    Runs in background thread, performing:
    - Belief garbage collection
    - Proto-symbol decay
    - Convergence tracking
    - Telemetry emission

    Usage:
        heartbeat = Heartbeat(belief_store, proto_manager)
        heartbeat.start()
        # ... system runs ...
        heartbeat.stop()
    """

    def __init__(
        self,
        belief_store: BeliefStore,
        proto_manager: Optional[ProtoLanguageManager] = None,
        config: Optional[HeartbeatConfig] = None
    ):
        self.belief_store = belief_store
        self.proto_manager = proto_manager
        self.config = config or HeartbeatConfig()

        # Components
        self.gc = BeliefGarbageCollector(
            belief_store,
            self.config.min_confidence,
            self.config.max_unused_days
        )
        self.convergence = ConvergenceTracker(
            self.config.convergence_window,
            self.config.convergence_threshold
        )

        # Threading
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._running = False

        # Event listeners
        self._listeners: Dict[HeartbeatEventType, List[Callable]] = {
            event_type: [] for event_type in HeartbeatEventType
        }

        # Stats
        self.tick_count = 0
        self.start_time = None

    # ───────────────────────────────────────────────────────────────────────
    # LIFECYCLE
    # ───────────────────────────────────────────────────────────────────────

    def start(self):
        """Start heartbeat in background thread."""
        if self._running:
            print("[WARNING] Heartbeat already running")
            return

        self._stop_event.clear()
        self._running = True
        self.start_time = time.time()

        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

        print(f"[Heartbeat] Started (tick interval: {self.config.tick_interval}s)")

    def stop(self):
        """Stop heartbeat gracefully."""
        if not self._running:
            return

        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5.0)

        self._running = False
        print("[Heartbeat] Stopped")

    def is_running(self) -> bool:
        """Check if heartbeat is running."""
        return self._running

    # ───────────────────────────────────────────────────────────────────────
    # EVENT LISTENERS
    # ───────────────────────────────────────────────────────────────────────

    def on(self, event_type: HeartbeatEventType, callback: Callable):
        """
        Register event listener.

        Args:
            event_type: Type of event to listen for
            callback: Function to call when event occurs
        """
        self._listeners[event_type].append(callback)

    def _emit(self, event: HeartbeatEvent):
        """Emit event to registered listeners."""
        if not self.config.emit_events:
            return

        for callback in self._listeners[event.event_type]:
            try:
                callback(event)
            except Exception as e:
                print(f"[ERROR] Heartbeat listener failed: {e}")

    # ───────────────────────────────────────────────────────────────────────
    # MAIN LOOP
    # ───────────────────────────────────────────────────────────────────────

    def _run_loop(self):
        """Main heartbeat loop (runs in background thread)."""
        while not self._stop_event.is_set():
            try:
                self._tick()
            except Exception as e:
                print(f"[ERROR] Heartbeat tick failed: {e}")
                import traceback
                traceback.print_exc()

            # Sleep until next tick (check stop event every second)
            sleep_remaining = self.config.tick_interval
            while sleep_remaining > 0 and not self._stop_event.is_set():
                sleep_chunk = min(1.0, sleep_remaining)
                time.sleep(sleep_chunk)
                sleep_remaining -= sleep_chunk

    def _tick(self):
        """Single heartbeat tick - perform all maintenance."""
        self.tick_count += 1
        tick_start = time.time()

        # Emit tick event
        self._emit(HeartbeatEvent(
            event_type=HeartbeatEventType.TICK,
            data={"tick": self.tick_count}
        ))

        # 1. Garbage collection
        removed_beliefs = self.gc.collect(self.config.max_beliefs_to_gc_per_tick)
        if removed_beliefs:
            self._emit(HeartbeatEvent(
                event_type=HeartbeatEventType.GC_COMPLETED,
                data={
                    "removed_count": len(removed_beliefs),
                    "tick": self.tick_count
                }
            ))

        # 2. Proto-symbol decay
        if self.proto_manager:
            decayed = self.proto_manager.decay_proto_symbols(
                self.config.proto_decay_days,
                self.config.proto_min_reinforcements
            )
            for symbol in decayed:
                self._emit(HeartbeatEvent(
                    event_type=HeartbeatEventType.PROTO_DECAYED,
                    data={
                        "symbol": symbol,
                        "tick": self.tick_count
                    }
                ))

        # 2b. Proto-symbol graduation (Strategy 6)
        graduated_count = self._graduate_proto_symbols()

        # 3. Convergence checking
        entropy = self._calculate_belief_entropy()
        state_changed = self.convergence.record_entropy(entropy)

        if state_changed:
            if self.convergence.is_converged:
                self._emit(HeartbeatEvent(
                    event_type=HeartbeatEventType.CONVERGENCE_DETECTED,
                    data={
                        "entropy": entropy,
                        "tick": self.tick_count
                    }
                ))
            else:
                self._emit(HeartbeatEvent(
                    event_type=HeartbeatEventType.DIVERGENCE_DETECTED,
                    data={
                        "entropy": entropy,
                        "tick": self.tick_count
                    }
                ))

        tick_duration = time.time() - tick_start

        # Debug logging every 10 ticks
        if self.tick_count % 10 == 0:
            print(f"[Heartbeat] Tick {self.tick_count}: "
                  f"{len(removed_beliefs)} beliefs GC'd, "
                  f"{graduated_count} proto-symbols graduated, "
                  f"entropy={entropy:.3f}, "
                  f"converged={self.convergence.is_converged}, "
                  f"duration={tick_duration:.2f}s")

    def _graduate_proto_symbols(self) -> int:
        """
        Graduate proto-symbols to OBSERVED beliefs (Strategy 6).

        Proto-symbols that have been reinforced enough times and survived
        long enough without contradictions are promoted from PROTO_SYMBOL
        source (priority 10) to OBSERVED (priority 80).

        Returns:
            Number of proto-symbols graduated
        """
        if not self.proto_manager:
            return 0

        # Get proto-symbols ready for graduation
        graduatable = self.proto_manager.check_graduatable_proto_symbols(
            min_reinforcements=self.config.proto_graduation_min_reinforcements,
            min_age_days=self.config.proto_graduation_min_age_days
        )

        graduated_count = 0

        for proto in graduatable:
            # Check for contradictions in belief store
            # If a proto-symbol represents a belief, check if that belief
            # has been contradicted during its lifetime
            has_contradictions = self._check_proto_contradictions(proto)

            if not has_contradictions:
                # Graduate: promote beliefs using this proto-symbol
                # from PROTO_SYMBOL to OBSERVED source
                success = self._promote_proto_to_observed(proto)

                if success:
                    graduated_count += 1
                    self._emit(HeartbeatEvent(
                        event_type=HeartbeatEventType.PROTO_GRADUATED,
                        data={
                            "symbol": proto.symbol,
                            "reinforcement_count": proto.reinforcement_count,
                            "age_days": (time.time() - proto.created_at) / 86400,
                            "tick": self.tick_count
                        }
                    ))

        return graduated_count

    def _check_proto_contradictions(self, proto) -> bool:
        """
        Check if a proto-symbol has been contradicted.

        For now, we consider it uncontradicted if it's still in the proto_manager
        (i.e., hasn't been decayed). More sophisticated checks could look at
        belief conflicts in the belief store.

        Args:
            proto: ProtoSymbol to check

        Returns:
            True if contradictions found, False otherwise
        """
        # Simple implementation: if proto still exists, no major contradictions
        # More sophisticated: check belief store for conflicting beliefs
        return False

    def _promote_proto_to_observed(self, proto) -> bool:
        """
        Promote beliefs associated with a proto-symbol to OBSERVED source.

        Args:
            proto: ProtoSymbol to promote

        Returns:
            True if promotion successful
        """
        # Find beliefs in belief store that reference this proto-symbol
        # and update their source from PROTO_SYMBOL to OBSERVED
        promoted = False

        for belief in list(self.belief_store.beliefs.values()):
            if belief.source == BeliefSource.PROTO_SYMBOL:
                # Check if this belief is related to the proto-symbol
                # (e.g., by checking metadata or pattern matching)
                proto_symbol_name = belief.metadata.get("proto_symbol")

                if proto_symbol_name == proto.symbol:
                    # Update source to OBSERVED
                    belief.source = BeliefSource.OBSERVED
                    belief.metadata["graduated_from_proto"] = True
                    belief.metadata["graduation_timestamp"] = time.time()
                    promoted = True

        return promoted

    def _calculate_belief_entropy(self) -> float:
        """
        Calculate entropy of belief store as measure of stability.

        Entropy metrics:
        - Confidence variance (high variance = unstable)
        - Recent update rate (many recent updates = unstable)
        - Source diversity (many sources = unstable)

        Returns:
            Entropy score (0 = perfectly stable, higher = more chaotic)
        """
        beliefs = list(self.belief_store.beliefs.values())

        if not beliefs:
            return 0.0

        now = time.time()

        # Metric 1: Confidence variance
        confidences = [b.confidence for b in beliefs]
        mean_conf = sum(confidences) / len(confidences)
        conf_variance = sum((c - mean_conf) ** 2 for c in confidences) / len(confidences)

        # Metric 2: Recent update rate (beliefs updated in last 24 hours)
        recent_updates = sum(1 for b in beliefs if (now - b.updated_at) < 86400)
        update_rate = recent_updates / len(beliefs)

        # Metric 3: Source diversity (Shannon entropy of source distribution)
        source_counts = {}
        for b in beliefs:
            source_counts[b.source] = source_counts.get(b.source, 0) + 1

        source_entropy = 0.0
        for count in source_counts.values():
            p = count / len(beliefs)
            if p > 0:
                source_entropy -= p * (p ** 0.5)  # Simplified entropy

        # Combine metrics (weighted sum)
        entropy = (
            0.4 * conf_variance +
            0.4 * update_rate +
            0.2 * source_entropy
        )

        return entropy

    # ───────────────────────────────────────────────────────────────────────
    # MANUAL OPERATIONS
    # ───────────────────────────────────────────────────────────────────────

    def force_tick(self):
        """Manually trigger a heartbeat tick (for testing)."""
        self._tick()

    def force_gc(self) -> List[Belief]:
        """Manually trigger garbage collection."""
        return self.gc.collect(self.config.max_beliefs_to_gc_per_tick)

    def force_proto_decay(self) -> List[str]:
        """Manually trigger proto-symbol decay."""
        if not self.proto_manager:
            return []

        return self.proto_manager.decay_proto_symbols(
            self.config.proto_decay_days,
            self.config.proto_min_reinforcements
        )

    # ───────────────────────────────────────────────────────────────────────
    # STATISTICS
    # ───────────────────────────────────────────────────────────────────────

    def get_stats(self) -> Dict:
        """Get heartbeat statistics."""
        uptime = time.time() - self.start_time if self.start_time else 0.0

        return {
            "running": self._running,
            "tick_count": self.tick_count,
            "uptime_seconds": uptime,
            "uptime_minutes": uptime / 60,
            "gc_stats": self.gc.get_stats(),
            "convergence_stats": self.convergence.get_stats(),
            "belief_count": len(self.belief_store.beliefs),
            "proto_count": len(self.proto_manager.proto_symbols) if self.proto_manager else 0
        }


# ═══════════════════════════════════════════════════════════════════════════
# FACTORY FUNCTION
# ═══════════════════════════════════════════════════════════════════════════


def create_heartbeat(
    belief_store: BeliefStore,
    proto_manager: Optional[ProtoLanguageManager] = None,
    tick_interval: float = 60.0,
    auto_start: bool = False
) -> Heartbeat:
    """
    Create and optionally start a Heartbeat instance.

    Args:
        belief_store: BeliefStore to maintain
        proto_manager: ProtoLanguageManager for decay (optional)
        tick_interval: Seconds between heartbeat ticks
        auto_start: If True, start heartbeat immediately

    Returns:
        Configured Heartbeat instance
    """
    config = HeartbeatConfig(tick_interval=tick_interval)
    heartbeat = Heartbeat(belief_store, proto_manager, config)

    if auto_start:
        heartbeat.start()

    return heartbeat
