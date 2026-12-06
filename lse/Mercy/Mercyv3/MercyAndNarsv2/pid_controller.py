"""
PID Controller - Stabilize Adaptive Thresholds.

Prevents oscillation in suggestion thresholds by using proportional-integral-derivative
control instead of simple linear adaptation.

Based on Logic Proposal Strategy 3.
"""

import time
from dataclasses import dataclass
from typing import Optional


@dataclass
class PIDState:
    """State for PID controller."""
    setpoint: float  # Target acceptance rate (e.g., 0.7)
    kp: float  # Proportional gain
    ki: float  # Integral gain
    kd: float  # Derivative gain

    # Internal state
    integral: float = 0.0
    last_error: float = 0.0
    last_time: float = 0.0


class PIDController:
    """
    PID controller for adaptive threshold adjustment.

    Prevents oscillation in suggestion thresholds by using momentum and
    rate-of-change tracking instead of instant reactions.

    Usage:
        pid = PIDController(
            setpoint=0.7,  # Target 70% acceptance
            kp=0.5,        # Proportional gain
            ki=0.1,        # Integral gain
            kd=0.2         # Derivative gain
        )

        # Each time user accepts/rejects
        current_acceptance = acceptance_count / total_suggestions
        adjustment = pid.update(current_acceptance)

        # Apply adjustment to threshold
        auto_threshold += adjustment
    """

    def __init__(
        self,
        setpoint: float = 0.7,
        kp: float = 0.5,
        ki: float = 0.1,
        kd: float = 0.2,
        output_limits: tuple = (-0.2, 0.2)
    ):
        """
        Args:
            setpoint: Target acceptance rate (0.0-1.0)
            kp: Proportional gain (respond to current error)
            ki: Integral gain (respond to accumulated error)
            kd: Derivative gain (respond to rate of change)
            output_limits: Min/max adjustment per update
        """
        self.state = PIDState(
            setpoint=setpoint,
            kp=kp,
            ki=ki,
            kd=kd,
            last_time=time.time()
        )
        self.output_limits = output_limits

    def update(self, measured_value: float) -> float:
        """
        Compute PID adjustment based on current acceptance rate.

        Args:
            measured_value: Current acceptance rate (0.0-1.0)

        Returns:
            Adjustment to apply to threshold (-0.2 to 0.2)
        """
        current_time = time.time()
        dt = current_time - self.state.last_time

        # Avoid division by zero on first call
        if dt <= 0:
            dt = 0.1

        # Calculate error
        error = self.state.setpoint - measured_value

        # Proportional term
        p_term = self.state.kp * error

        # Integral term (accumulated error over time)
        self.state.integral += error * dt
        i_term = self.state.ki * self.state.integral

        # Derivative term (rate of change)
        d_term = self.state.kd * (error - self.state.last_error) / dt

        # Compute output
        output = p_term + i_term + d_term

        # Apply limits
        output = max(self.output_limits[0], min(self.output_limits[1], output))

        # Update state
        self.state.last_error = error
        self.state.last_time = current_time

        return output

    def reset(self):
        """Reset PID state (integral and derivative terms)."""
        self.state.integral = 0.0
        self.state.last_error = 0.0
        self.state.last_time = time.time()

    def set_setpoint(self, new_setpoint: float):
        """Change target acceptance rate."""
        self.state.setpoint = new_setpoint

    def get_state(self) -> dict:
        """Get current PID state for debugging."""
        return {
            "setpoint": self.state.setpoint,
            "integral": self.state.integral,
            "last_error": self.state.last_error,
            "kp": self.state.kp,
            "ki": self.state.ki,
            "kd": self.state.kd
        }


class WindowedAcceptanceTracker:
    """
    Track acceptance rate over a time window to smooth out noise.

    Integrates with ChurnTracker's window concept.
    """

    def __init__(self, window_seconds: float = 300):
        """
        Args:
            window_seconds: Time window for acceptance tracking (default 5 min)
        """
        self.window_seconds = window_seconds
        self.events: list = []  # List of (timestamp, accepted: bool)

    def record(self, accepted: bool):
        """Record a suggestion acceptance/rejection."""
        self.events.append((time.time(), accepted))
        self._cleanup_old_events()

    def get_acceptance_rate(self) -> Optional[float]:
        """
        Get acceptance rate over the current window.

        Returns:
            Acceptance rate (0.0-1.0) or None if no events
        """
        self._cleanup_old_events()

        if not self.events:
            return None

        accepted = sum(1 for _, acc in self.events if acc)
        total = len(self.events)

        return accepted / total if total > 0 else None

    def _cleanup_old_events(self):
        """Remove events outside the time window."""
        cutoff = time.time() - self.window_seconds
        self.events = [(t, acc) for t, acc in self.events if t > cutoff]

    def get_event_count(self) -> int:
        """Get number of events in current window."""
        self._cleanup_old_events()
        return len(self.events)


def create_pid_controller(
    setpoint: float = 0.7,
    kp: float = 0.5,
    ki: float = 0.1,
    kd: float = 0.2
) -> PIDController:
    """Factory function for PID controller."""
    return PIDController(
        setpoint=setpoint,
        kp=kp,
        ki=ki,
        kd=kd
    )
