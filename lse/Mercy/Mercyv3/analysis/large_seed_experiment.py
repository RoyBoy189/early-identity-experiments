import numpy as np
import time
import sys
import os
import json

# Add parent directory to path to import mercy modules
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from mercy_v3 import MercyRobot
from tests.test_mercy_v3_robot import HuskySimulator
from analysis.variance_analysis import bootstrap_ci, evaluate_greedy

def run_large_seed_experiment(
    num_seeds=5,
    training_duration_sec=300,
    n_eval_episodes=30, 
    results_dir="results"
):
    """
    Trains and evaluates MercyRobot agents over multiple random seeds.
    """
    print("="*70)
    print("RUNNING LARGE-SEED EXPERIMENT")
    print(f"  Number of seeds: {num_seeds}")
    print(f"  Training duration per seed: {training_duration_sec}s")
    print(f"  Evaluation episodes per seed: {n_eval_episodes}")
    print("="*70)

    # Ensure results directory exists
    os.makedirs(results_dir, exist_ok=True)
    
    final_scores = []
    all_results = {}

    for i in range(num_seeds):
        seed = i * 10  # Use different seeds for each run
        print("\n" + "-"*70)
        print(f"RUNNING SEED {i+1}/{num_seeds} (random seed: {seed})")
        print("-"*70)

        # 1. Train a new agent for this seed
        print(f"Training agent for {training_duration_sec} seconds...")
        sim = HuskySimulator(gui=False)
        sim.seed(seed) # Seed the environment for training
        agent = MercyRobot(robot_hardware=sim, user_id=f"seed_{seed}")
        
        agent.start()
        time.sleep(training_duration_sec)
        agent.stop()
        print("Training complete.")

        # 2. Evaluate the trained agent
        print(f"Evaluating agent over {n_eval_episodes} episodes...")
        
        # We need to restart the agent's threads for evaluation
        agent.start()
        
        # The environment for evaluation should also be seeded for determinism
        eval_env_seed = seed + 1 
        eval_scores = evaluate_greedy(
            agent, sim, n_eval=n_eval_episodes, seed=eval_env_seed
        )
        
        agent.stop()
        sim.disconnect()
        print("Evaluation complete.")

        # 3. Store the result for this seed
        mean_score = np.mean(eval_scores)
        final_scores.append(mean_score)
        all_results[f"seed_{seed}"] = {
            "mean_score": mean_score,
            "eval_scores": eval_scores
        }
        print(f"Result for seed {seed}: Mean goals reached = {mean_score:.3f}")

    # 4. Analyze and save all results
    print("\n" + "="*70)
    print("EXPERIMENT COMPLETE - AGGREGATE RESULTS")
    print("="*70)

    mean, std, ci = bootstrap_ci(final_scores)
    
    print(f"All scores: {final_scores}")
    print(f"Mean: {mean:.3f}")
    print(f"Std Dev: {std:.3f}")
    print(f"95% CI: {ci}")

    # Save results to a file
    results_path = os.path.join(results_dir, "large_seed_experiment_results.json")
    with open(results_path, 'w') as f:
        json.dump({
            "final_scores": final_scores,
            "all_results": all_results,
            "mean": mean,
            "std": std,
            "ci_95": ci
        }, f, indent=4)
        
    print(f"\nResults saved to: {results_path}")
    return final_scores

if __name__ == '__main__':
    # Using a smaller number of seeds and shorter training time for the example run.
    # For the real experiment, we'll increase these values.
    run_large_seed_experiment(
        num_seeds=5, 
        training_duration_sec=300, # 5 minutes
        n_eval_episodes=10,
        results_dir="../results" # Save in Mercyv3/results
    )
