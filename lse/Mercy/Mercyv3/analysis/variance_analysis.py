import numpy as np
import time
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from mercy_v3 import MercyRobot
from tests.test_mercy_v3_robot import HuskySimulator

def bootstrap_ci(data, n_boot=5000, alpha=0.05):
    data = np.array(data)
    n = len(data)
    means = []
    for _ in range(n_boot):
        sample = np.random.choice(data, size=n, replace=True)
        means.append(sample.mean())
    lo = np.percentile(means, 100*alpha/2)
    hi = np.percentile(means, 100*(1-alpha/2))
    return data.mean(), data.std(ddof=1), (lo, hi)

def evaluate_greedy(agent: MercyRobot, env: HuskySimulator, n_eval=30, seed=0, episode_duration_sec=30):
    """
    Evaluates the greedy policy of a trained agent.

    NOTE: This function is adapted for the asynchronous architecture of MercyV3.
    It runs the agent for a fixed duration for each evaluation episode and uses
    the number of goals reached as the performance metric.
    """
    results = []
    agent.brain_loop.mercy.set_eval_mode(True)

    # Reset goal counter for a clean evaluation
    print("  Resetting goal counter for evaluation.")
    agent.brain_loop.goals_reached = 0
    
    for i in range(n_eval):
        print(f"Running evaluation episode {i+1}/{n_eval}...")
        env.seed(seed + i)
        env.reset()

        # It's not clear how to reset the agent's internal state for a new episode
        # without re-training. For now, we assume the agent's state carries over.
        # This might be intended for meta-learning, but could also introduce variance.

        # Run the simulation for a fixed duration
        start_time = time.time()
        initial_goals_reached = agent.get_status()['brain']['goals_reached']
        
        # The agent runs in its own threads. We just let it run.
        while time.time() - start_time < episode_duration_sec:
            time.sleep(1)

        final_goals_reached = agent.get_status()['brain']['goals_reached']
        
        # The "reward" for this episode is the number of goals reached.
        episode_reward = final_goals_reached - initial_goals_reached
        results.append(episode_reward)
        print(f"  Episode {i+1} completed. Goals reached: {episode_reward}")

    agent.brain_loop.mercy.set_eval_mode(False)
    return results

def get_trained_agent(training_duration_sec=60) -> MercyRobot:
    """
    Trains a MercyRobot agent for a given duration and returns it.
    This is a placeholder for a more sophisticated training and loading mechanism.
    """
    print("\n" + "="*70)
    print(f"Training a new agent for {training_duration_sec} seconds...")
    print("="*70)
    
    sim = HuskySimulator(gui=False)
    agent = MercyRobot(robot_hardware=sim, user_id="variance_analysis_agent")
    
    agent.start()
    time.sleep(training_duration_sec)
    agent.stop()
    
    print("\nTraining complete.")
    return agent, sim


if __name__ == '__main__':
    # This is an example of how to run the deterministic evaluation.
    
    # 1. Get a trained agent
    # In a real scenario, you would load a saved agent.
    # For now, we train a new one for a short period.
    trained_agent, sim = get_trained_agent(training_duration_sec=120)

    # 2. Run the deterministic evaluation
    print("\n" + "="*70)
    print("Running deterministic evaluation...")
    print("="*70)
    
    # Need to restart the agent for evaluation
    trained_agent.start()
    
    final_scores = evaluate_greedy(trained_agent, sim, n_eval=30, seed=42)
    
    trained_agent.stop()
    sim.disconnect()

    # 3. Analyze the results
    mean, std, ci = bootstrap_ci(final_scores)
    print("\n" + "="*70)
    print("Deterministic Evaluation Results")
    print("="*70)
    print(f"Scores: {final_scores}")
    print(f"Mean: {mean:.3f}")
    print(f"Std Dev: {std:.3f}")
    print(f"95% CI: {ci}")