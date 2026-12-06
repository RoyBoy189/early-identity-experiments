"""
Mercy v0.04 - 5000-cycle Endurance Test

Runs the coordinator through 5000 cycles with stochastic feedback and logs
key metrics for stability evaluation.
"""

import numpy as np
import time
from datetime import datetime
import os
import sys

# Ensure parent directory is on path for imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.mercy_config import MercyV04Config
from components import MercyV04Coordinator


def run_endurance(cycles: int = 5000, state_dim: int = 10, action_dim: int = 4):
    config = MercyV04Config()

    # Adjust dimensions for the test
    config.state_encoder.environment_dim = state_dim
    config.state_encoder.context_dimension = 16
    # Attach expected dims to PPO config
    config.ppo.state_dim = state_dim
    config.ppo.action_dim = action_dim

    coordinator = MercyV04Coordinator(config)

    # Logging header
    print("Endurance Test - Mercy v0.04")
    print(f"Start: {datetime.now().isoformat()}")
    print(f"Cycles: {cycles}")
    print("-")

    t0 = time.time()
    last_log = t0

    for c in range(1, cycles + 1):
        raw_state = np.random.randn(state_dim)
        # Simulated user feedback: mostly None, occasional True/False
        user_feedback = None
        r = np.random.rand()
        if r < 0.05:
            user_feedback = True
        elif r < 0.10:
            user_feedback = False

        result = coordinator.step(raw_state, user_feedback)

        # Periodic progress log
        if c % 250 == 0:
            now = time.time()
            print(
                f"Cycle {c}: stability={result['relational_stability']:.3f}, "
                f"silence={result['silence_active']}, lr={coordinator.ppo_policy.current_lr:.6f}, "
                f"entropy={coordinator.ppo_policy.current_entropy:.6f}, dt={now - last_log:.2f}s"
            )
            last_log = now

    dt = time.time() - t0
    status = coordinator.get_system_status()

    print("-")
    print(f"End: {datetime.now().isoformat()} (elapsed {dt:.2f}s)")
    print(f"Final stability: {status['relational_engine']['relational_stability']:.3f}")
    print(
        f"Patterns: total={status['relational_engine']['total_patterns']}, "
        f"core={status['relational_engine']['core_patterns']}, "
        f"contextual={status['relational_engine']['contextual_patterns']}"
    )
    print(f"Silence activations: {status['silence_engine']['silence_activations']}")
    print(f"LR: {status['ppo_policy']['current_lr']:.6f}, Entropy: {status['ppo_policy']['current_entropy']:.6f}")
    print("Done.")


if __name__ == "__main__":
    run_endurance()


