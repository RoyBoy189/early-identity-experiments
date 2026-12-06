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
        
    def inject_controlled_contradiction(self, vector1: np.ndarray, vector2: np.ndarray,
                                     contradiction_type: str = "artificial") -> str:
        """Inject a controlled contradiction to study trace generation"""
        self.current_cycle += 1
        self.total_contradictions_introduced += 1
        
        # Calculate trace magnitude from contradiction
        trace_magnitude = self._calculate_trace_magnitude(vector1, vector2)
        
        # Create trace event
        event_id = f"trace_{self.current_cycle}_{contradiction_type}"
        trace_event = TraceEvent(
            cycle=self.current_cycle,
            event_type=contradiction_type,
            source_vectors=[vector1.copy(), vector2.copy()],
            trace_magnitude=trace_magnitude,
            context_signature=self._create_signature(vector1, vector2)
        )
        
        self.trace_events[event_id] = trace_event
        self.total_trace_generated += trace_magnitude
        
        # Update trace accumulation history
        current_total = sum(event.trace_magnitude for event in self.trace_events.values())
        self.trace_accumulation_history.append(current_total)
        
        # Check for saturation
        if current_total > self.saturation_threshold:
            self.trace_breakdown_events += 1
            self._handle_trace_saturation()
        
        return event_id
    
    def _calculate_trace_magnitude(self, v1: np.ndarray, v2: np.ndarray) -> float:
        """Calculate how much trace a contradiction generates"""
        # Trace emerges from the unresolvable difference
        cosine_sim = np.dot(v1, v2) / (np.linalg.norm(v1) * np.linalg.norm(v2) + 1e-8)
        difference = 1.0 - abs(cosine_sim)  # How different they are
        
        # Magnitude difference also contributes
        mag_diff = abs(np.linalg.norm(v1) - np.linalg.norm(v2))
        
        trace_magnitude = difference + mag_diff * 0.2
        return min(2.0, trace_magnitude)  # Cap at 2.0
    
    def _create_signature(self, v1: np.ndarray, v2: np.ndarray) -> str:
        """Create signature for the contradiction context"""
        combined = np.concatenate([v1, v2])
        return f"sig_{hash(tuple(combined.round(3))) % 100000}"
    
    def _handle_trace_saturation(self):
        """Handle what happens when trace exceeds saturation threshold"""
        # Find oldest trace events and force them into clusters
        old_events = sorted(self.trace_events.items(), 
                          key=lambda x: x[1].cycle)[:5]  # 5 oldest
        
        for event_id, event in old_events:
            # Force clustering to manage saturation
            event.trace_magnitude *= 0.7  # Reduce by 30%
    
    def study_trace_distribution_effects(self, num_events: int = 50, 
                                       distribution_pattern: str = "random") -> Dict[str, any]:
        """Study how different trace distribution patterns affect system behavior"""
        results = {
            'pattern': distribution_pattern,
            'events_created': 0,
            'clusters_formed': 0,
            'saturation_events': 0,
            'productivity_scores': [],
            'distribution_entropy': []
        }
        
        for i in range(num_events):
            # Generate contradictions based on distribution pattern
            if distribution_pattern == "random":
                v1 = np.random.normal(0, 1, 10)
                v2 = np.random.normal(0, 1, 10)
            elif distribution_pattern == "clustered":
                center = np.random.normal(0, 0.5, 10)
                v1 = center + np.random.normal(0, 0.2, 10)
                v2 = center + np.random.normal(0, 0.2, 10)
            elif distribution_pattern == "opposing":
                base = np.random.normal(0, 1, 10)
                v1 = base
                v2 = -base + np.random.normal(0, 0.1, 10)
            else:  # sparse
                v1 = np.zeros(10)
                v2 = np.zeros(10)
                v1[np.random.randint(0, 10)] = np.random.normal(0, 2)
                v2[np.random.randint(0, 10)] = np.random.normal(0, 2)
            
            event_id = self.inject_controlled_contradiction(v1, v2, f"{distribution_pattern}_study")
            results['events_created'] += 1
            
            # Measure current distribution entropy
            entropy = self._calculate_trace_distribution_entropy()
            results['distribution_entropy'].append(entropy)
        
        results['saturation_events'] = self.trace_breakdown_events
        return results
    
    def _calculate_trace_distribution_entropy(self) -> float:
        """Calculate entropy of trace distribution across vector space"""
        if not self.trace_events:
            return 0.0
        
        # Simple entropy based on spatial distribution of trace events
        positions = []
        for event in self.trace_events.values():
            if event.source_vectors:
                avg_pos = np.mean(event.source_vectors, axis=0)
                positions.append(avg_pos)
        
        if len(positions) < 2:
            return 0.0
        
        # Calculate pairwise distances
        distances = []
        for i in range(len(positions)):
            for j in range(i+1, len(positions)):
                dist = np.linalg.norm(positions[i] - positions[j])
                distances.append(dist)
        
        # Entropy approximation
        return np.std(distances) if distances else 0.0
    
    def test_trace_saturation_threshold(self, start_threshold: float = 5.0, 
                                      end_threshold: float = 12.0, 
                                      step_size: float = 0.5) -> Dict[str, any]:
        """Test different saturation thresholds to find optimal operating range"""
        results = {
            'thresholds_tested': [],
            'breakdown_rates': [],
            'productivity_levels': [],
            'optimal_range': None
        }
        
        original_threshold = self.saturation_threshold
        
        for threshold in np.arange(start_threshold, end_threshold + step_size, step_size):
            # Reset system for this test
            self._reset_for_threshold_test()
            self.saturation_threshold = threshold
            
            # Inject controlled amount of trace
            breakdown_count = 0
            
            for i in range(100):  # 100 test contradictions
                v1 = np.random.normal(0, 1, 10)
                v2 = np.random.normal(0, 1, 10)
                
                initial_breakdown_count = self.trace_breakdown_events
                event_id = self.inject_controlled_contradiction(v1, v2, "threshold_test")
                
                if self.trace_breakdown_events > initial_breakdown_count:
                    breakdown_count += 1
            
            breakdown_rate = breakdown_count / 100.0
            
            results['thresholds_tested'].append(threshold)
            results['breakdown_rates'].append(breakdown_rate)
            results['productivity_levels'].append(0.5)  # Placeholder
        
        # Find optimal range (high productivity, low breakdown rate)
        optimal_idx = self._find_optimal_threshold_index(
            results['breakdown_rates'], results['productivity_levels'])
        if optimal_idx is not None:
            results['optimal_range'] = results['thresholds_tested'][optimal_idx]
        
        # Restore original threshold
        self.saturation_threshold = original_threshold
        
        return results
    
    def _reset_for_threshold_test(self):
        """Reset system state for threshold testing"""
        self.trace_events.clear()
        self.trace_clusters.clear()
        self.trace_accumulation_history.clear()
        self.current_cycle = 0
        self.trace_breakdown_events = 0
    
    def _find_optimal_threshold_index(self, breakdown_rates: List[float], 
                                    productivity_levels: List[float]) -> Optional[int]:
        """Find threshold with best balance of low breakdown, high productivity"""
        if not breakdown_rates or not productivity_levels:
            return None
        
        # Composite score: high productivity, low breakdown rate
        scores = []
        for i in range(len(breakdown_rates)):
            score = productivity_levels[i] * (1.0 - breakdown_rates[i])
            scores.append(score)
        
        return np.argmax(scores) if scores else None
    
    def get_comprehensive_trace_report(self) -> Dict[str, any]:
        """Generate comprehensive report on trace dynamics"""
        total_trace = sum(event.trace_magnitude for event in self.trace_events.values())
        
        return {
            'total_trace_events': len(self.trace_events),
            'active_trace_clusters': len(self.trace_clusters),
            'total_trace_magnitude': total_trace,
            'trace_saturation_level': total_trace / self.saturation_threshold,
            'breakdown_events': self.trace_breakdown_events,
            'average_resolution_attempts': np.mean([event.resolution_attempts for event in self.trace_events.values()]) if self.trace_events else 0,
            'trace_distribution_entropy': self._calculate_trace_distribution_entropy(),
            'system_parameters': {
                'saturation_threshold': self.saturation_threshold,
                'decay_rate': self.trace_decay_rate,
                'clustering_threshold': self.clustering_threshold
            }
        }


def run_trace_investigation_suite():
    """Run comprehensive trace investigation tests"""
    lab = TraceDynamicsLab()
    
    print("=== TRACE DYNAMICS INVESTIGATION SUITE ===\n")
    
    # Test 1: Trace Distribution Effects
    print("1. Testing trace distribution patterns...")
    for pattern in ['random', 'clustered', 'opposing', 'sparse']:
        lab._reset_for_threshold_test()
        results = lab.study_trace_distribution_effects(30, pattern)
        print(f"   {pattern}: {results['events_created']} events, "
              f"{results['saturation_events']} saturation events, "
              f"avg entropy: {np.mean(results['distribution_entropy']) if results['distribution_entropy'] else 0:.3f}")
    
    # Test 2: Saturation Threshold Analysis
    print("\n2. Testing saturation thresholds...")
    lab._reset_for_threshold_test()
    threshold_results = lab.test_trace_saturation_threshold(6.0, 10.0, 0.5)
    optimal = threshold_results['optimal_range']
    print(f"   Optimal threshold: {optimal:.1f}")
    print(f"   Tested range: {threshold_results['thresholds_tested'][0]:.1f} - {threshold_results['thresholds_tested'][-1]:.1f}")
    
    # Final comprehensive report
    print("\n3. Final trace analysis...")
    final_report = lab.get_comprehensive_trace_report()
    print(f"   Total trace events: {final_report['total_trace_events']}")
    print(f"   Saturation level: {final_report['trace_saturation_level']:.1%}")
    print(f"   Distribution entropy: {final_report['trace_distribution_entropy']:.3f}")
    
    return {
        'threshold_analysis': threshold_results,
        'final_report': final_report
    }


if __name__ == "__main__":
    results = run_trace_investigation_suite()
    print("\n=== INVESTIGATION COMPLETE ===")
    print("Key findings available in returned results dictionary")
