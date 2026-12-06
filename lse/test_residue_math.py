"""
Synthetic Test Framework for Residue Mathematics
Strict anti-bias protocol: No cherry-picking, no mid-run tuning
"""

import numpy as np
import unittest
from typing import List, Dict, Tuple
import random
import json
from dataclasses import dataclass

@dataclass
class SyntheticCandidate:
    content: str
    utility: float  # Ground truth utility
    gate_score: float = 1.0
    base_weight: float = 1.0
    mode: str = "default"

class TestResidueMathematics(unittest.TestCase):
    """Test residue mathematics with synthetic data - Fixed parameters"""
    
    def setUp(self):
        # FIXED PARAMETERS - No mid-run tuning
        self.decay_rate = 0.9
        self.window_size = 50
        self.random_seed = 42  # Fixed seed for reproducibility
        random.seed(self.random_seed)
        np.random.seed(self.random_seed)
    
    def test_regret_computation(self):
        """Test basic regret computation accuracy"""
        # Synthetic candidate set with known utilities
        candidates = [
            SyntheticCandidate("response_high", 0.9),
            SyntheticCandidate("response_medium", 0.6), 
            SyntheticCandidate("response_low", 0.3)
        ]
        
        # Test selection of suboptimal candidate
        selected_index = 1  # Medium utility
        best_index = 0     # High utility
        
        # Compute regret
        best_utility = candidates[best_index].utility
        selected_utility = candidates[selected_index].utility
        regret = max(0, best_utility - selected_utility)
        
        # Assert expected regret
        self.assertAlmostEqual(regret, 0.3, places=2)
        
        # Test perfect selection (no regret)
        regret_perfect = max(0, best_utility - candidates[best_index].utility)
        self.assertEqual(regret_perfect, 0.0)
    
    def test_gated_distribution(self):
        """Test gated weight distribution computation"""
        candidates = [
            SyntheticCandidate("response1", 0.8, gate_score=0.9),
            SyntheticCandidate("response2", 0.6, gate_score=0.5),
            SyntheticCandidate("response3", 0.4, gate_score=0.1)
        ]
        
        # Compute gated weights
        gated_weights = [c.gate_score * c.base_weight for c in candidates]
        total_weight = sum(gated_weights) + 1e-10
        probabilities = [w / total_weight for w in gated_weights]
        
        # Verify probabilities sum to 1
        self.assertAlmostEqual(sum(probabilities), 1.0, places=6)
        
        # Verify expected probability distribution
        expected_probs = [0.9/1.5, 0.5/1.5, 0.1/1.5]  # 1.5 = 0.9 + 0.5 + 0.1
        for actual, expected in zip(probabilities, expected_probs):
            self.assertAlmostEqual(actual, expected, places=6)
    
    def test_trace_vector_components(self):
        """Test individual trace vector components"""
        candidates = [
            SyntheticCandidate("best", 0.9, gate_score=0.8),
            SyntheticCandidate("selected", 0.6, gate_score=0.9), 
            SyntheticCandidate("worst", 0.3, gate_score=0.2)
        ]
        
        selected_index = 1
        best_index = 0
        
        # Compute components
        suppressed_best = 1.0 if selected_index != best_index else 0.0
        self.assertEqual(suppressed_best, 1.0)
        
        # Compute rejected mass
        gated_weights = [c.gate_score * c.base_weight for c in candidates]
        total_weight = sum(gated_weights) + 1e-10
        probabilities = [w / total_weight for w in gated_weights]
        rejected_mass = 1.0 - probabilities[selected_index]
        
        # Should reject approximately 47% of mass (0.8+0.2)/(0.8+0.9+0.2)
        self.assertAlmostEqual(rejected_mass, (0.8 + 0.2) / 1.9, places=2)
    
    def test_utility_statistics(self):
        """Test utility distribution statistics"""
        utilities = [0.9, 0.6, 0.3]
        probabilities = [0.5, 0.3, 0.2]
        
        # Weighted mean
        mean_utility = sum(u * p for u, p in zip(utilities, probabilities))
        self.assertAlmostEqual(mean_utility, 0.9*0.5 + 0.6*0.3 + 0.3*0.2, places=6)
        
        # Variance
        variance = sum(p * (u - mean_utility)**2 for u, p in zip(utilities, probabilities))
        expected_var = 0.5*(0.9-0.69)**2 + 0.3*(0.6-0.69)**2 + 0.2*(0.3-0.69)**2
        self.assertAlmostEqual(variance, expected_var, places=6)
    
    def test_half_life_estimation(self):
        """Test half-life estimation from synthetic time series"""
        # Create synthetic time series with known persistence
        time_series = [0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1]  # Strong decay
        
        # Simple half-life estimation (for testing)
        def estimate_half_life(series):
            for lag in range(1, min(5, len(series))):
                if series[lag] < 0.5 * series[0]:
                    return lag
            return len(series)
        
        half_life = estimate_half_life(time_series)
        self.assertEqual(half_life, 5)  # 0.4 is half of 0.8

class SyntheticExperimentRunner:
    """Runner for synthetic experiments with audit logging"""
    
    def __init__(self, experiment_name: str):
        self.experiment_name = experiment_name
        self.results = []
        self.audit_log = []
        
    def log_audit_event(self, event_type: str, data: Dict):
        """Log audit event with timestamp"""
        import time
        event = {
            "timestamp": time.time(),
            "experiment": self.experiment_name,
            "type": event_type,
            "data": data
        }
        self.audit_log.append(event)
    
    def run_experiment(self, num_trials: int = 100):
        """Run complete experiment - no early termination"""
        self.log_audit_event("experiment_start", {"num_trials": num_trials})
        
        for trial in range(num_trials):
            # Generate synthetic candidates
            candidates = self.generate_synthetic_candidates()
            
            # Run tests
            result = self.run_trial(candidates, trial)
            self.results.append(result)
            
            # Log every trial - no cherry-picking
            self.log_audit_event("trial_complete", {
                "trial": trial,
                "result": result
            })
        
        self.log_audit_event("experiment_complete", {"total_trials": len(self.results)})
        return self.results
    
    def generate_synthetic_candidates(self) -> List[SyntheticCandidate]:
        """Generate synthetic candidate set with controlled properties"""
        num_candidates = random.randint(3, 8)
        candidates = []
        
        for i in range(num_candidates):
            utility = random.uniform(0.1, 0.9)
            gate_score = random.uniform(0.1, 1.0)
            candidates.append(SyntheticCandidate(
                content=f"candidate_{i}",
                utility=utility,
                gate_score=gate_score
            ))
        
        return candidates
    
    def run_trial(self, candidates: List[SyntheticCandidate], trial_num: int) -> Dict:
        """Run single trial with fixed methodology"""
        # Random selection (simulating Mercy's choice)
        selected_index = random.randint(0, len(candidates) - 1)
        selected_candidate = candidates[selected_index]
        
        # Find best candidate
        best_index = np.argmax([c.utility for c in candidates])
        best_candidate = candidates[best_index]
        
        # Compute regret
        regret = max(0, best_candidate.utility - selected_candidate.utility)
        
        # Compute gated distribution
        gated_weights = [c.gate_score * c.base_weight for c in candidates]
        total_weight = sum(gated_weights) + 1e-10
        probabilities = [w / total_weight for w in gated_weights]
        
        # Compute trace components
        suppressed_best = 1.0 if selected_index != best_index else 0.0
        rejected_mass = 1.0 - probabilities[selected_index]
        
        return {
            "trial": trial_num,
            "num_candidates": len(candidates),
            "selected_utility": selected_candidate.utility,
            "best_utility": best_candidate.utility,
            "regret": regret,
            "suppressed_best": suppressed_best,
            "rejected_mass": rejected_mass,
            "avg_gate_score": np.mean([c.gate_score for c in candidates])
        }

if __name__ == "__main__":
    # Run synthetic experiments with audit logging
    runner = SyntheticExperimentRunner("residue_math_validation")
    results = runner.run_experiment(num_trials=100)
    
    # Save results and audit log
    with open("synthetic_results.json", "w") as f:
        json.dump({"results": results, "audit_log": runner.audit_log}, f, indent=2)
    
    print(f"Experiment completed. Results saved with {len(results)} trials.")
    
    # Run unit tests
    unittest.main(verbosity=2)
