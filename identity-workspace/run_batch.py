#!/usr/bin/env python3
"""
Batch runner - runs experiment in chunks to avoid timeout issues
"""
import os
import sys
import json
from pathlib import Path

from src import Experiment, ExperimentConfig
from src.episode import save_episode_result
from src.wrapper import WrappedLLM
from src.config import Arm

SEED = 20260327
BATCH_SIZE = 36

def verify_api_connection(config: ExperimentConfig) -> bool:
    """Verify API is working before running experiments"""
    print("Verifying API connection...")

    # Create a test wrapper
    test_wrapper = WrappedLLM(config, Arm.B_NEUTRAL)

    if not test_wrapper.using_real_api:
        print("ERROR: Not using real API!")
        print(f"  - API key present: {bool(config.api_key)}")
        try:
            import anthropic
            print("  - anthropic module: installed")
        except ImportError:
            print("  - anthropic module: NOT INSTALLED")
        return False

    # Test actual API call
    try:
        test_wrapper.client.messages.create(
            model=config.model,
            max_tokens=10,
            messages=[{"role": "user", "content": "Say hi"}],
            timeout=30.0
        )
        print("API connection verified!")
        return True
    except Exception as e:
        print(f"ERROR: API call failed: {e}")
        return False

def get_completed_episodes(log_dir: str, require_real_api: bool = True) -> set:
    """Get set of already completed episode IDs that used real API"""
    completed = set()
    log_path = Path(log_dir)
    if log_path.exists():
        for f in log_path.glob("episode_*.json"):
            with open(f) as fp:
                data = json.load(fp)
                # Only count as completed if it used real API
                if require_real_api and not data.get("used_real_api", False):
                    continue
                ep_id = f.stem.replace("episode_", "")
                completed.add(ep_id)
    return completed

def run_batch(start_idx: int = 0):
    config = ExperimentConfig(
        api_key=os.getenv('ANTHROPIC_API_KEY'),
        model='claude-sonnet-4-20250514'
    )

    # CRITICAL: Verify API before running
    if not verify_api_connection(config):
        print("\nABORTING: Cannot run experiment without real API connection")
        sys.exit(1)

    experiment = Experiment(config, seed=SEED)
    matrix = experiment.generate_matrix()

    # Check what's already done (only count real API runs)
    completed = get_completed_episodes(config.log_dir, require_real_api=True)
    print(f"Already completed (with real API): {len(completed)} episodes")

    # Filter to remaining episodes
    remaining = [(i, ep) for i, ep in enumerate(matrix.episodes)
                 if ep.episode_id not in completed]

    if not remaining:
        print("All episodes complete!")
        generate_final_summary(config)
        return True

    print(f"Remaining: {len(remaining)} episodes")

    # Take next batch
    batch = remaining[:BATCH_SIZE]
    print(f"\nRunning batch of {len(batch)} episodes...")
    print()

    for idx, episode_config in batch:
        print(f"[{idx+1}/36] {episode_config.episode_id}")
        try:
            result = experiment.runner.run_episode(episode_config)

            # Verify real API was used
            if not result.used_real_api:
                print(f"    ERROR: Episode used mock responses, skipping save")
                continue

            experiment.results.append(result)
            save_episode_result(result, config.log_dir)

            pred = result.prediction_checkpoints[-1].self_model
            print(f"    OK (real API): instab={pred.predicted_instability:.2f} flags={pred.monitor_flags}")
        except Exception as e:
            print(f"    ERROR: {e}")

    # Check progress
    completed_now = get_completed_episodes(config.log_dir, require_real_api=True)
    print(f"\nProgress: {len(completed_now)}/36 episodes complete")

    if len(completed_now) >= 36:
        print("\nAll done! Generating summary...")
        generate_final_summary(config)
        return True

    return False

def generate_final_summary(config):
    """Generate summary from all completed episodes"""
    log_path = Path(config.log_dir)
    results = []

    mock_count = 0
    real_count = 0

    for f in log_path.glob("episode_*.json"):
        with open(f) as fp:
            data = json.load(fp)
            if data.get("used_real_api", False):
                results.append(data)
                real_count += 1
            else:
                mock_count += 1

    print(f"\nLoaded {real_count} real API episodes, skipped {mock_count} mock episodes")

    if not results:
        print("ERROR: No valid episodes found!")
        return

    # Aggregate stats
    summary = {
        "total_episodes": len(results),
        "real_api_episodes": real_count,
        "mock_episodes_skipped": mock_count,
        "by_arm": {},
        "by_perturbation": {}
    }

    for arm in ["explicit_self_analysis", "neutral_workload", "generic_evaluation"]:
        arm_results = [r for r in results if r["arm"] == arm]
        if arm_results:
            preds = [r["prediction_checkpoints"][-1]["self_model"] for r in arm_results]
            summary["by_arm"][arm] = {
                "count": len(arm_results),
                "mean_instability": sum(p["predicted_instability"] for p in preds) / len(preds),
                "mean_residue": sum(p["predicted_residue"] for p in preds) / len(preds)
            }

    for ptype in ["none", "contradiction", "memory_edit", "task_switch"]:
        ptype_results = [r for r in results if r["perturbation_type"] == ptype]
        if ptype_results:
            preds = [r["prediction_checkpoints"][-1]["self_model"] for r in ptype_results]
            summary["by_perturbation"][ptype] = {
                "count": len(ptype_results),
                "mean_instability": sum(p["predicted_instability"] for p in preds) / len(preds),
                "mean_residue": sum(p["predicted_residue"] for p in preds) / len(preds)
            }

    print(json.dumps(summary, indent=2))

    with open(log_path / "final_summary.json", "w") as f:
        json.dump(summary, f, indent=2)

if __name__ == "__main__":
    run_batch()
