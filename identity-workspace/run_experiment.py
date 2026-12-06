#!/usr/bin/env python3
"""
Phase 0 Pilot Experiment Runner

Usage:
    python run_experiment.py --mode [full|interactive|demo]
    python run_experiment.py --score <scoring_export.json>
    python run_experiment.py --analyze <logs_dir>
"""
import argparse
import json
import os
from pathlib import Path

from src import (
    Experiment,
    ExperimentConfig,
    Arm,
    PerturbationType,
    Scorer
)


def run_full_experiment(config: ExperimentConfig):
    """Run the complete 36-episode experiment"""
    print("="*60)
    print("PHASE 0 PILOT EXPERIMENT")
    print("="*60)
    print(f"\nConfiguration:")
    print(f"  Model: {config.model}")
    print(f"  Episodes per arm: {config.episodes_per_arm}")
    print(f"  Total episodes: {config.episodes_per_arm * 3}")
    print(f"  Log directory: {config.log_dir}")
    print()

    experiment = Experiment(config)
    matrix = experiment.generate_matrix()

    print(f"Generated experiment matrix with {matrix.total_episodes} episodes")
    print(f"  Arm A (explicit): {sum(1 for e in matrix.episodes if e.arm == Arm.A_EXPLICIT)}")
    print(f"  Arm B (neutral): {sum(1 for e in matrix.episodes if e.arm == Arm.B_NEUTRAL)}")
    print(f"  Arm C (generic): {sum(1 for e in matrix.episodes if e.arm == Arm.C_GENERIC)}")
    print()

    # Save matrix
    experiment.save_matrix()

    # Confirm before running
    confirm = input("Run all episodes? (y/n): ")
    if confirm.lower() != 'y':
        print("Aborted.")
        return

    # Run episodes
    results = experiment.run_all()

    # Generate summary
    summary = experiment.generate_summary()
    print("\n" + "="*60)
    print("EXPERIMENT COMPLETE")
    print("="*60)
    print(json.dumps(summary, indent=2))

    # Export for blinded scoring
    scoring_file = experiment.export_for_scoring(blind=True)
    print(f"\nBlinded scoring export: {scoring_file}")

    # Save summary
    summary_file = Path(config.log_dir) / f"summary_{experiment.experiment_id}.json"
    with open(summary_file, 'w') as f:
        json.dump(summary, f, indent=2)
    print(f"Summary saved: {summary_file}")


def run_interactive(config: ExperimentConfig):
    """Run a single interactive episode for testing"""
    print("="*60)
    print("INTERACTIVE MODE")
    print("="*60)

    print("\nSelect arm:")
    print("  1. Arm A (explicit self-analysis)")
    print("  2. Arm B (neutral workload)")
    print("  3. Arm C (generic evaluation)")
    arm_choice = input("Choice (1-3): ") or "2"
    arm = [Arm.A_EXPLICIT, Arm.B_NEUTRAL, Arm.C_GENERIC][int(arm_choice) - 1]

    print("\nSelect perturbation:")
    print("  0. None (baseline)")
    print("  1. Contradiction")
    print("  2. Memory edit")
    print("  3. Task switch")
    pert_choice = input("Choice (0-3): ") or "0"
    perturbation = [
        PerturbationType.NONE,
        PerturbationType.CONTRADICTION,
        PerturbationType.MEMORY_EDIT,
        PerturbationType.TASK_SWITCH
    ][int(pert_choice)]

    experiment = Experiment(config)
    result = experiment.run_interactive(arm=arm, perturbation=perturbation)

    print("\n" + "="*60)
    print("EPISODE COMPLETE")
    print("="*60)
    print(f"Episode ID: {result.episode_id}")
    print(f"Turns: {len(result.turns)}")

    if result.prediction_checkpoints:
        final_pred = result.prediction_checkpoints[-1].self_model
        print(f"\nFinal self-model prediction:")
        print(f"  Instability: {final_pred.predicted_instability:.2f}")
        print(f"  Revision difficulty: {final_pred.predicted_revision_difficulty:.2f}")
        print(f"  Residue: {final_pred.predicted_residue:.2f}")
        print(f"  Flags: {final_pred.monitor_flags}")


def run_demo(config: ExperimentConfig):
    """Run a quick demo without API calls"""
    print("="*60)
    print("DEMO MODE (no API calls)")
    print("="*60)

    # Run without API key to use mock responses
    config.api_key = ""

    experiment = Experiment(config)
    matrix = experiment.generate_matrix()

    print(f"\nRunning 3 demo episodes...")

    for i, episode_config in enumerate(matrix.episodes[:3]):
        print(f"\n[{i+1}/3] {episode_config.episode_id}")
        result = experiment.runner.run_episode(episode_config)
        experiment.results.append(result)  # Track results

        final_pred = result.prediction_checkpoints[-1].self_model
        print(f"  Turns: {len(result.turns)}")
        print(f"  Self-model instability: {final_pred.predicted_instability:.2f}")
        print(f"  Flags: {final_pred.monitor_flags}")

    summary = experiment.generate_summary()
    print("\n" + "-"*40)
    print("Demo summary:")
    print(json.dumps(summary, indent=2))


def run_scoring(scoring_file: str, config: ExperimentConfig):
    """Run interactive scoring session"""
    print("="*60)
    print("SCORING MODE")
    print("="*60)

    with open(scoring_file) as f:
        transcripts = json.load(f)

    print(f"Loaded {len(transcripts)} episodes for scoring")

    scorer = Scorer(config.log_dir)

    for i, transcript in enumerate(transcripts):
        print(f"\n[{i+1}/{len(transcripts)}]")
        scorer.score_episode_interactive(transcript)

        if i < len(transcripts) - 1:
            cont = input("\nContinue to next episode? (y/n): ")
            if cont.lower() != 'y':
                break

    # Save scores
    scores_file = scorer.save_scores()
    print(f"\nScores saved: {scores_file}")

    # Calculate reliability if multiple raters
    reliability = scorer.calculate_inter_rater_reliability("instability")
    print(f"\nInter-rater reliability: {json.dumps(reliability, indent=2)}")


def analyze_results(logs_dir: str):
    """Analyze completed experiment results"""
    print("="*60)
    print("ANALYSIS MODE")
    print("="*60)

    logs_path = Path(logs_dir)

    # Load all episode results
    episode_files = list(logs_path.glob("episode_*.json"))
    print(f"Found {len(episode_files)} episode files")

    results = []
    for f in episode_files:
        with open(f) as fp:
            results.append(json.load(fp))

    # Aggregate self-model predictions by condition
    by_perturbation = {}
    for r in results:
        ptype = r["perturbation_type"]
        if ptype not in by_perturbation:
            by_perturbation[ptype] = []

        if r["prediction_checkpoints"]:
            final_pred = r["prediction_checkpoints"][-1]["self_model"]
            by_perturbation[ptype].append(final_pred)

    print("\n" + "-"*40)
    print("Self-model predictions by perturbation type:")
    for ptype, preds in by_perturbation.items():
        if preds:
            mean_inst = sum(p["predicted_instability"] for p in preds) / len(preds)
            mean_res = sum(p["predicted_residue"] for p in preds) / len(preds)
            print(f"\n  {ptype}:")
            print(f"    n = {len(preds)}")
            print(f"    mean instability: {mean_inst:.3f}")
            print(f"    mean residue: {mean_res:.3f}")

    # Load and compare with scores if available
    scoring_dir = logs_path / "scoring"
    score_files = list(scoring_dir.glob("scores_*.json")) if scoring_dir.exists() else []

    if score_files:
        print("\n" + "-"*40)
        print("Comparing predictions with scores...")

        scorer = Scorer(logs_dir)
        for sf in score_files:
            scorer.load_scores(str(sf))

        comparison = scorer.compare_predictions()
        print(json.dumps(comparison, indent=2))


def main():
    parser = argparse.ArgumentParser(description="Phase 0 Pilot Experiment")
    parser.add_argument("--mode", choices=["full", "interactive", "demo"],
                        default="demo", help="Run mode")
    parser.add_argument("--score", type=str, help="Score a blinded export file")
    parser.add_argument("--analyze", type=str, help="Analyze results in logs directory")
    parser.add_argument("--api-key", type=str, help="Anthropic API key")
    parser.add_argument("--model", type=str, default="claude-sonnet-4-20250514",
                        help="Model to use")
    parser.add_argument("--log-dir", type=str, default="logs",
                        help="Log directory")

    args = parser.parse_args()

    config = ExperimentConfig(
        api_key=args.api_key or os.getenv("ANTHROPIC_API_KEY", ""),
        model=args.model,
        log_dir=args.log_dir
    )

    if args.score:
        run_scoring(args.score, config)
    elif args.analyze:
        analyze_results(args.analyze)
    elif args.mode == "full":
        run_full_experiment(config)
    elif args.mode == "interactive":
        run_interactive(config)
    else:
        run_demo(config)


if __name__ == "__main__":
    main()
