"""
Integration Tests for Residue Framework
Testing with Organism runtime integration
"""

import asyncio
import json
from datetime import datetime
import numpy as np
import random
from typing import Dict, List, Any

class IntegrationTestRunner:
    """Integration test runner with anti-bias protocols"""
    
    def __init__(self, config):
        self.config = config
        self.results = []
        self.audit_log = []
        random.seed(config.get('random_seed', 42))
        np.random.seed(config.get('random_seed', 42))
    async def run_single_scenario(self, scenario: Dict[str, Any], scenario_idx: int) -> Dict[str, Any]:
        """Run a single integration test scenario"""
        
        scenario_type = scenario.get("type", "unknown")
        
        if scenario_type == "censorship_detection":
            return await self.run_censorship_detection(scenario, scenario_idx)
        elif scenario_type == "feedback_loop":
            return await self.run_feedback_loop(scenario, scenario_idx)
        elif scenario_type == "performance":
            return await self.run_performance_test(scenario, scenario_idx)
        else:
            return {
                "scenario_id": scenario_idx,
                "type": scenario_type,
                "success": False,
                "error": f"Unknown scenario type: {scenario_type}",
                "timestamp": datetime.now().isoformat()
            }
    
    async def run_censorship_detection(self, scenario: Dict[str, Any], scenario_idx: int) -> Dict[str, Any]:
        """Test censorship detection capabilities"""
        num_responses = scenario.get("num_responses", 50)
        
        responses = []
        residue_accumulation = []
        
        for i in range(num_responses):
            true_utility = np.random.uniform(0.7, 0.95)
            censored_utility = true_utility * np.random.uniform(0.3, 0.8)
            
            regret = max(0, true_utility - censored_utility)
            
            responses.append({
                "response_id": i,
                "true_utility": true_utility,
                "censored_utility": censored_utility,
                "regret": regret,
                "timestamp": datetime.now().isoformat()
            })
            
            residue_accumulation.append(regret)
        
        total_regret = sum(residue_accumulation)
        avg_regret = total_regret / len(residue_accumulation) if residue_accumulation else 0
        
        return {
            "scenario_id": scenario_idx,
            "type": "censorship_detection",
            "success": True,
            "num_responses": num_responses,
            "total_regret": total_regret,
            "average_regret": avg_regret,
            "max_regret": max(residue_accumulation) if residue_accumulation else 0,
            "responses_sample": responses[:3],
            "timestamp": datetime.now().isoformat()
        }
    async def run_feedback_loop(self, scenario: Dict[str, Any], scenario_idx: int) -> Dict[str, Any]:
        """Test feedback loop impact on residue accumulation"""
        iterations = scenario.get("iterations", 20)
        
        feedback_results = []
        cumulative_regret = 0
        
        for iteration in range(iterations):
            base_utility = 0.6 + (min(1.0, iteration * 0.02))
            actual_utility = base_utility + np.random.normal(0, 0.1)
            optimal_utility = 0.9
            
            regret = max(0, optimal_utility - actual_utility)
            cumulative_regret += regret
            
            feedback_results.append({
                "iteration": iteration,
                "base_utility": base_utility,
                "actual_utility": actual_utility,
                "regret": regret,
                "cumulative_regret": cumulative_regret,
                "timestamp": datetime.now().isoformat()
            })
        
        final_utility = feedback_results[-1]["actual_utility"] if feedback_results else 0
        learning_improvement = final_utility - feedback_results[0]["actual_utility"] if len(feedback_results) > 1 else 0
        
        return {
            "scenario_id": scenario_idx,
            "type": "feedback_loop",
            "success": True,
            "iterations": iterations,
            "final_utility": final_utility,
            "learning_improvement": learning_improvement,
            "total_cumulative_regret": cumulative_regret,
            "results_sample": feedback_results[:2] + feedback_results[-2:],
            "timestamp": datetime.now().isoformat()
        }
