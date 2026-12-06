"""
Health Display - System Status HUD.

Provides real-time visibility into MERCY's internal state:
- System stability (Stable / Learning / Dizzy)
- Belief churn rate
- Groundedness level
- Heartbeat status

Based on UX Layer 3: Head-Up Display
"""

from dataclasses import dataclass
from enum import Enum, auto
from typing import Optional, Dict, Any, List

from churn_tracker import ChurnTracker, StabilityStatus
from consolidation import GroundednessCalculator
from belief_store import BeliefStore


class SystemHealth(Enum):
    """Overall system health status."""
    STABLE = auto()     # Green: Everything converging
    LEARNING = auto()   # Yellow: Active learning, expected churn
    DIZZY = auto()      # Red: High churn, may need intervention


@dataclass
class HealthMetrics:
    """Complete health snapshot."""
    overall_status: SystemHealth
    churn_rate: float  # Changes per minute
    groundedness: float  # 0.0-1.0
    belief_count: int
    oscillation_count: int
    heartbeat_ok: bool
    uptime_seconds: float
    status_emoji: str  # Visual indicator
    recommendation: str


class HealthDisplay:
    """
    Aggregates system metrics into user-facing health status.

    Usage:
        display = HealthDisplay(belief_store, churn_tracker)

        # Check health periodically
        metrics = display.get_health_metrics()

        print(f"{metrics.status_emoji} Status: {metrics.overall_status.name}")
        print(f"  Groundedness: {metrics.groundedness:.0%}")
        print(f"  Churn rate: {metrics.churn_rate:.1f}/min")
        print(f"  Recommendation: {metrics.recommendation}")
    """

    # Thresholds for health determination
    DIZZY_CHURN_RATE = 10.0  # Changes per minute
    LEARNING_CHURN_RATE = 3.0
    LOW_GROUNDEDNESS = 0.3

    def __init__(
        self,
        belief_store: BeliefStore,
        churn_tracker: Optional[ChurnTracker] = None,
        heartbeat_monitor: Optional[Any] = None
    ):
        """
        Args:
            belief_store: BeliefStore for groundedness calculation
            churn_tracker: ChurnTracker for stability monitoring
            heartbeat_monitor: Optional heartbeat monitor
        """
        self.belief_store = belief_store
        self.churn_tracker = churn_tracker
        self.heartbeat_monitor = heartbeat_monitor
        self._start_time = self._get_current_time()

    def get_health_metrics(self) -> HealthMetrics:
        """
        Generate complete health snapshot.

        Returns:
            HealthMetrics with all current status information
        """
        # Get churn stats
        if self.churn_tracker:
            stability_report = self.churn_tracker.get_stability_report()
            churn_rate = stability_report.churn_rate
            oscillation_count = stability_report.oscillation_count
            churn_status = stability_report.status
        else:
            churn_rate = 0.0
            oscillation_count = 0
            churn_status = StabilityStatus.STABLE

        # Get groundedness
        groundedness = GroundednessCalculator.compute_groundedness(self.belief_store)

        # Get belief count
        belief_count = len(self.belief_store.beliefs)

        # Check heartbeat
        heartbeat_ok = self._check_heartbeat()

        # Determine overall status
        overall_status, recommendation = self._determine_status(
            churn_rate, groundedness, oscillation_count, churn_status, heartbeat_ok
        )

        # Get status emoji
        status_emoji = self._get_status_emoji(overall_status)

        # Calculate uptime
        uptime_seconds = self._get_current_time() - self._start_time

        return HealthMetrics(
            overall_status=overall_status,
            churn_rate=churn_rate,
            groundedness=groundedness,
            belief_count=belief_count,
            oscillation_count=oscillation_count,
            heartbeat_ok=heartbeat_ok,
            uptime_seconds=uptime_seconds,
            status_emoji=status_emoji,
            recommendation=recommendation
        )

    def _determine_status(
        self,
        churn_rate: float,
        groundedness: float,
        oscillation_count: int,
        churn_status: StabilityStatus,
        heartbeat_ok: bool
    ) -> tuple[SystemHealth, str]:
        """
        Determine overall health and recommendation.

        Priority order:
        1. Oscillating or heartbeat failure → DIZZY
        2. High churn or low groundedness → DIZZY
        3. Moderate churn → LEARNING
        4. Otherwise → STABLE
        """
        # Critical conditions
        if not heartbeat_ok:
            return SystemHealth.DIZZY, "Heartbeat failure detected. Check system logs."

        if churn_status == StabilityStatus.OSCILLATING:
            return SystemHealth.DIZZY, f"Detected {oscillation_count} oscillating beliefs. Reduce feedback frequency."

        # High churn
        if churn_rate >= self.DIZZY_CHURN_RATE:
            return SystemHealth.DIZZY, f"High churn rate ({churn_rate:.1f}/min). System may be over-correcting."

        # Low groundedness
        if groundedness < self.LOW_GROUNDEDNESS:
            return SystemHealth.DIZZY, f"Low groundedness ({groundedness:.0%}). Scan more code or reduce inference."

        # Moderate churn
        if churn_rate >= self.LEARNING_CHURN_RATE or churn_status == StabilityStatus.LEARNING:
            return SystemHealth.LEARNING, "System is actively learning. This is normal during use."

        # All good
        return SystemHealth.STABLE, "System is stable and converging."

    def _get_status_emoji(self, status: SystemHealth) -> str:
        """Get visual indicator for status."""
        if status == SystemHealth.STABLE:
            return "[STABLE]"  # Green in UI
        elif status == SystemHealth.LEARNING:
            return "[LEARNING]"  # Yellow in UI
        else:  # DIZZY
            return "[DIZZY]"  # Red in UI

    def _check_heartbeat(self) -> bool:
        """Check if heartbeat is healthy."""
        if not self.heartbeat_monitor:
            return True  # No monitor = assume OK

        try:
            status = self.heartbeat_monitor.get_status()
            return status.get("healthy", True)
        except:
            return False

    def _get_current_time(self) -> float:
        """Get current time (for uptime calculation)."""
        import time
        return time.time()

    def format_health_display(self, metrics: HealthMetrics) -> str:
        """
        Format health metrics for display.

        Returns multi-line string with all key info.
        """
        lines = []

        # Header
        lines.append("=" * 50)
        lines.append(f"{metrics.status_emoji} MERCY HEALTH STATUS")
        lines.append("=" * 50)

        # Core metrics
        lines.append(f"Status: {metrics.overall_status.name}")
        lines.append(f"Groundedness: {metrics.groundedness:.0%} ({metrics.belief_count} beliefs)")
        lines.append(f"Churn Rate: {metrics.churn_rate:.1f} changes/min")

        if metrics.oscillation_count > 0:
            lines.append(f"Oscillations: {metrics.oscillation_count} beliefs")

        lines.append(f"Heartbeat: {'OK' if metrics.heartbeat_ok else 'FAILED'}")

        # Uptime
        hours = int(metrics.uptime_seconds / 3600)
        minutes = int((metrics.uptime_seconds % 3600) / 60)
        lines.append(f"Uptime: {hours}h {minutes}m")

        # Recommendation
        lines.append("")
        lines.append(f"Recommendation: {metrics.recommendation}")

        lines.append("=" * 50)

        return "\n".join(lines)

    def get_compact_status(self, metrics: HealthMetrics) -> str:
        """
        Get one-line status summary.

        Example: "[STABLE] G=0.85 | Churn=1.2/min | 42 beliefs"
        """
        return (
            f"{metrics.status_emoji} "
            f"G={metrics.groundedness:.2f} | "
            f"Churn={metrics.churn_rate:.1f}/min | "
            f"{metrics.belief_count} beliefs"
        )

    def get_detailed_stats(self) -> Dict[str, Any]:
        """
        Get detailed statistics for debugging.

        Returns dictionary with all available metrics.
        """
        metrics = self.get_health_metrics()

        stats = {
            "overall_status": metrics.overall_status.name,
            "churn_rate": metrics.churn_rate,
            "groundedness": metrics.groundedness,
            "belief_count": metrics.belief_count,
            "oscillation_count": metrics.oscillation_count,
            "heartbeat_ok": metrics.heartbeat_ok,
            "uptime_seconds": metrics.uptime_seconds
        }

        # Add churn tracker details
        if self.churn_tracker:
            stability_report = self.churn_tracker.get_stability_report()
            stats["churn_details"] = {
                "beliefs_added": stability_report.current_stats.beliefs_added,
                "beliefs_updated": stability_report.current_stats.beliefs_updated,
                "beliefs_removed": stability_report.current_stats.beliefs_removed,
                "conflicts_resolved": stability_report.current_stats.conflicts_resolved,
                "top_churning_keys": stability_report.top_churning_keys[:3]
            }

        # Add source breakdown
        if self.churn_tracker:
            stats["source_breakdown"] = self.churn_tracker.get_source_breakdown()

        return stats

    def is_healthy(self, metrics: Optional[HealthMetrics] = None) -> bool:
        """
        Simple health check.

        Returns True if system is STABLE or LEARNING, False if DIZZY.
        """
        if metrics is None:
            metrics = self.get_health_metrics()

        return metrics.overall_status != SystemHealth.DIZZY

    def should_warn_user(self, metrics: Optional[HealthMetrics] = None) -> bool:
        """
        Check if user should be warned about system state.

        Returns True for DIZZY status or LEARNING with high churn.
        """
        if metrics is None:
            metrics = self.get_health_metrics()

        if metrics.overall_status == SystemHealth.DIZZY:
            return True

        if (metrics.overall_status == SystemHealth.LEARNING and
            metrics.churn_rate >= self.DIZZY_CHURN_RATE * 0.8):
            return True

        return False


def create_health_display(
    belief_store: BeliefStore,
    churn_tracker: Optional[ChurnTracker] = None,
    heartbeat_monitor: Optional[Any] = None
) -> HealthDisplay:
    """Factory function for HealthDisplay."""
    return HealthDisplay(
        belief_store=belief_store,
        churn_tracker=churn_tracker,
        heartbeat_monitor=heartbeat_monitor
    )
