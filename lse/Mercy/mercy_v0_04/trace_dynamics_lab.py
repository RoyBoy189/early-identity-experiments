"""
Trace Dynamics Investigation Framework

This framework creates specific tests to understand trace behavior in Mercy systems.
Based on the four properties of trace:
1. Non-eliminable remainder
2. Emergent from relation
3. Temporal displacement
4. Productive absence

The tests isolate trace dynamics to understand how they function and what their limits are.
"""

import numpy as np
import matplotlib.pyplot as plt
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from collections import deque
import json


@dataclass
class TraceEvent:
    """Record of a trace-generating event"""
    cycle: int
    event_type: str  # 'contradiction', 'feedback_mismatch', 'pattern_conflict'
    source_vectors: List[np.ndarray]
    trace_magnitude: float
    context_signature: str
    resolution_attempts: int = 0
    productive_outcomes: List[float] = None
    
    def __post_init__(self):
        if self.productive_outcomes is None:
            self.productive_outcomes = []


@dataclass
class TraceCluster:
    """Group of related trace events"""
    cluster_id: str
    member_events: List[str]  # TraceEvent IDs
    temporal_span: Tuple[int, int]  # (start_cycle, end_cycle)
    spatial_distribution: np.ndarray  # Where in vector space this cluster exists
    productive_capacity: float  # How much productive work this cluster has done
    saturation_level: float  # How close to breakdown threshold


class TraceDynamicsLab:
    """Laboratory for studying trace behavior in controlled conditions"""
    
    def __init__(self):
        # Trace storage and tracking
        self.trace_events: Dict[str, TraceEvent] = {}
        self.trace_clusters: Dict[str, TraceCluster] = {}
        self.trace_accumulation_history = []
        self.trace_distribution_history = []
        
        # System parameters for trace dynamics
        self.trace_decay_rate = 0.95  # How quickly trace fades
        self.clustering_threshold = 0.6  # Similarity threshold for trace clustering
        self.saturation_threshold = 8.0  # The "8" limit you mentioned
        self.productivity_measurement_window = 20
        
        # Experimental controls
        self.current_cycle = 0
        self.total_contradictions_introduced = 0
        self.total_trace_generated = 0
        self.trace_breakdown_events = 0
