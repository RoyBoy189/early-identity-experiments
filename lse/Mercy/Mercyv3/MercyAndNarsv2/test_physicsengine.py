"""Simple physics engine for testing MERCY's surgical focus."""
import time

def calculate_decay(value, rate):
    """Calculate exponential decay."""
    return value * (1 - rate)

def apply_force(mass, acceleration):
    """Calculate force using F=ma."""
    return mass * acceleration

def get_velocity(distance, time_elapsed):
    """Calculate velocity."""
    if time_elapsed == 0:
        return 0
    return distance / time_elapsed

def get_status():
    """Get system status - THIS HAS A BUG!"""
    # BUG: Returns invalid string instead of DriftStatus enum
    return "MAYBE_OK"  # Should return DriftStatus.UNDEFINED or similar
