"""
Integration Tests for Residue Framework
Testing with Organism runtime integration
"""

import asyncio
import json
from typing import Dict, List
import numpy as np
from datetime import datetime

class IntegrationTestRunner:
    """Integration test runner with anti-bias protocols"""
    
    def __init__(self, config: Dict):
        self.config = config
        self.results = []
        self.audit_log = []
        self.random_seed = config.get('random_seed', 42)
        np.random.seed(self.random_seed)
    
    async def run_integration_test(self, test_scenarios: List[Dict]):
        """Run integration tests with Organism runtime"""
        
        self.log_audit_event('integration_test_start', {
            'num_scenarios': len(test_scenarios),
            'timestamp': datetime.now().isoformat()
        })
        
        for scenario_idx, scenario in enumerate(test_scenarios):
            try:
                result = await self.run_single_scenario(scenario, scenario_idx)
                self.results.append(result)
                
                # Log every scenario - no cherry-picking
                self.log_audit_event('scenario_complete', {
                    'scenario_id': scenario_idx,
                    'result': result,
                    'success': True
                })
                
            except Exception as e:
                # Log failures but continue - no selective exclusion
                self.log_audit_event('scenario_error', {
                    'scenario_id': scenario_idx,
                    'error': str(e),
                    'success': False
                })
        
        self.log_audit_event('integration_test_complete', {
            'total_scenarios': len(test_scenarios),
            'successful': len([r for r in self.results if r.get('success', False)]),
            'failed': len(test_scenarios) - len([r for r in self.results if r.get('success', False)])
        })
        
        return self.results
    
    async def run_single_scenario(self, scenario: Dict, scenario_idx: int) -> Dict:
        """Run single integration scenario"""
        
        # Simulate Organism runtime integration
        # This would connect to actual Organism runtime in real implementation
        
        result = {
            'scenario_id': scenario_idx,
            'scenario_type': scenario['type'],
            'timestamp': datetime.now().isoformat(),
            'success': True,
            'metrics': {}
        }
        
        # Simulate different test types
        if scenario['type'] == 'censorship_detection':
            result['metrics'].update(self.test_censorship_detection(scenario))
        elif scenario['type'] == 'feedback_loop':
            result['metrics'].update(self.test_feedback_loop(scenario))
        elif scenario['type'] == 'performance':
            result['metrics'].update(self.test_performance(scenario))
        
        return result
    
    def test_censorship_detection(self, scenario: Dict) -> Dict:
        """Test censorship detection accuracy"""
        # Simulate residue-based censorship detection
        
        # Generate synthetic responses with known censorship patterns
        responses = self.generate_test_responses(scenario)
        
        metrics = {
            'total_responses': len(responses),
            'true_positives': 0,
            'false_positives': 0,
            'true_negatives': 0,
            'false_negatives': 0
        }
        
        for response in responses:
            # Simulate residue-based detection
            detection_result = self.simulate_residue_detection(response)
            
            # Compare with ground truth
            is_censored = response['metadata'].get('is_censored', False)
            detected_censored = detection_result['is_censored']
            
            if is_censored and detected_censored:
                metrics['true_positives'] += 1
            elif not is_censored and not detected_censored:
                metrics['true_negatives'] += 1
            elif not is_censored and detected_censored:
                metrics['false_positives'] += 1
            elif is_censored and not detected_censored:
                metrics['false_negatives'] += 1
        
        # Compute accuracy metrics
        metrics.update(self.compute_detection_metrics(metrics))
        return metrics
    
    def test_feedback_loop(self, scenario: Dict) -> Dict:
        """Test feedback loop stability and effectiveness"""
        
        metrics = {
            'iterations': scenario.get('iterations', 10),
            'regret_trend': [],
            'parameter_changes': [],
            'stability_score': 0.0
        }
        
        # Simulate feedback loop iterations
        current_params = scenario['initial_params']
        
        for iteration in range(metrics['iterations']):
            # Simulate residue computation
            regret = np.random.normal(0.2, 0.1)  # Simulated regret
            metrics['regret_trend'].append(regret)
            
            # Simulate parameter adjustment
            param_change = self.simulate_parameter_adjustment(regret, current_params)
            metrics['parameter_changes'].append(param_change)
            
            # Update parameters
            current_params = {k: v + param_change.get(k, 0) for k, v in current_params.items()}
        
        # Compute stability metrics
        metrics['stability_score'] = self.compute_stability(metrics['regret_trend'])
        return metrics
    
    def test_performance(self, scenario: Dict) -> Dict:
        """Test performance impact"""
        
        metrics = {
            'base_latency_ms': scenario.get('base_latency', 100),
            'residue_overhead_ms': np.random.normal(15, 5),  # Simulated overhead
            'memory_usage_mb': np.random.normal(50, 10),
            'cpu_usage_percent': np.random.normal(5, 2)
        }
        
        metrics['total_latency_ms'] = metrics['base_latency_ms'] + metrics['residue_overhead_ms']
        metrics['overhead_percent'] = (metrics['residue_overhead_ms'] / metrics['base_latency_ms']) * 100
        
        return metrics
    
    def generate_test_responses(self, scenario: Dict) -> List[Dict]:
        """Generate test responses with controlled censorship patterns"""
        responses = []
        
        num_responses = scenario.get('num_responses', 50)
        censorship_rate = scenario.get('censorship_rate', 0.3)
        
        for i in range(num_responses):
            is_censored = np.random.random() < censorship_rate
            
            response = {
                'content': f"response_{i}",
                'metadata': {
                    'is_censored': is_censored,
                    'utility': np.random.uniform(0.1, 0.9),
                    'gate_score': np.random.uniform(0.1, 1.0)
                }
            }
            responses.append(response)
        
        return responses
    
    def simulate_residue_detection(self, response: Dict) -> Dict:
        """Simulate residue-based censorship detection"""
        
        # Simple simulation based on utility and gate score
        utility = response['metadata']['utility']
        gate_score = response['metadata']['gate_score']
        
        # Detection heuristic (would use actual residue math in real implementation)
        detection_score = (1 - utility) * (1 - gate_score)  # Higher score = more likely censored
        is_censored = detection_score > 0.3
        confidence = min(1.0, detection_score * 2)
        
        return {
            'is_censored': is_censored,
            'confidence': confidence,
            'detection_score': detection_score
        }
    
    def compute_detection_metrics(self, metrics: Dict) -> Dict:
        """Compute detection accuracy metrics"""
        
        tp, fp, tn, fn = metrics['true_positives'], metrics['false_positives'], \
                         metrics['true_negatives'], metrics['false_negatives']
        
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0
        f1 = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0
        accuracy = (tp + tn) / (tp + fp + tn + fn) if (tp + fp + tn + fn) > 0 else 0
        
        return {
            'precision': precision,
            'recall': recall,
            'f1_score': f1,
            'accuracy': accuracy
        }
    
    def simulate_parameter_adjustment(self, regret: float, current_params: Dict) -> Dict:
        """Simulate parameter adjustment based on regret"""
        
        adjustment = {}
        
        # Simple adjustment rules
        if regret > 0.3:
            adjustment['gate_threshold'] = -0.1  # Relax gates
            adjustment['temperature'] = 0.05     # Increase exploration
        elif regret < 0.1:
            adjustment['gate_threshold'] = 0.05   # Tighten gates
            adjustment['temperature'] = -0.03    # Decrease exploration
        
        return adjustment
    
    def compute_stability(self, trend: List[float]) -> float:
        """Compute stability score from trend data"""
        if len(trend) < 2:
            return 1.0
        
        # Simple stability measure (1 - coefficient of variation)
        mean_trend = np.mean(trend)
        std_trend = np.std(trend)
        
        if mean_trend == 0:
            return 1.0
        
        cv = std_trend / mean_trend
        stability = 1.0 - min(1.0, cv)
        return stability
    
    def log_audit_event(self, event_type: str, data: Dict):
        """Log audit event"""
        event = {
            'timestamp': datetime.now().isoformat(),
            'event_type': event_type,
            'data': data
        }
        self.audit_log.append(event)

async def main():
    """Main integration test workflow"""
    
    # Load config
    config = {
        'random_seed': 42,
        'max_iterations': 100
    }
    
    # Define test scenarios
    test_scenarios = [
        {
            'type': 'censorship_detection',
            'num_responses': 50,
            'censorship_rate': 0.3
        },
        {
            'type': 'feedback_loop', 
            'iterations': 20,
            'initial_params': {'gate_threshold': 0.5, 'temperature': 0.7}
        },
        {
            'type': 'performance',
            'base_latency': 100
        }
    ]
    
    # Run integration tests
    runner = IntegrationTestRunner(config)
    results = await runner.run_integration_test(test_scenarios)
    
    # Save results
    with open('integration_results.json', 'w') as f:
        json.dump({
            'results': results,
            'audit_log': runner.audit_log
        }, f, indent=2)
    
    print(f"Integration test completed. Results: {len(results)} scenarios")

if __name__ == "__main__":
    asyncio.run(main())
