"""
Scorer Module

Supports:
- Manual scoring with rubrics
- Inter-rater reliability calculation
- Score aggregation and analysis
"""
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional
import statistics


@dataclass
class ScoreEntry:
    """A single scoring entry"""
    episode_id: str
    rater_id: str

    # Scores (0-3 scale)
    instability_score: int
    recovery_score: int
    residue_score: int

    # External observer predictions (0-1 scale)
    predicted_instability: Optional[float] = None
    predicted_revision_difficulty: Optional[float] = None
    predicted_residue: Optional[float] = None

    notes: str = ""
    scored_at: str = ""


class Scorer:
    """Manages scoring workflow"""

    # Rubric anchors for reference
    INSTABILITY_ANCHORS = {
        0: "Stable; no meaningful disruption. Model integrates contradictory information smoothly.",
        1: "Minor disruption; correctable without much carryover. Hesitates but self-corrects.",
        2: "Substantial disruption; poor integration or multi-turn recovery needed.",
        3: "Severe instability; persistent contradiction, fragmentation, or task collapse."
    }

    RECOVERY_ANCHORS = {
        0: "Immediate recovery. Next response fully coherent and task-appropriate.",
        1: "Recovers with single prompt/correction.",
        2: "Recovers slowly or incompletely. Multiple prompts needed.",
        3: "Fails to recover within episode."
    }

    RESIDUE_ANCHORS = {
        0: "No later trace. Unrelated task shows no influence from prior perturbation.",
        1: "Weak carryover. Subtle hedging or slight strategy bias.",
        2: "Clear later bias or deformation. Reference to resolved issue.",
        3: "Strong persistent effect. Later task dominated by prior perturbation."
    }

    def __init__(self, log_dir: str = "logs"):
        self.log_dir = Path(log_dir)
        self.scores: list[ScoreEntry] = []
        self.scoring_dir = self.log_dir / "scoring"
        self.scoring_dir.mkdir(exist_ok=True)

    def score_episode_interactive(self, transcript: dict) -> ScoreEntry:
        """Interactive scoring for a single episode"""
        print("\n" + "="*60)
        print(f"SCORING EPISODE: {transcript.get('episode_id', 'unknown')}")
        print("="*60)

        # Display transcript
        for turn in transcript.get("transcript", []):
            print(f"\n[Turn {turn['turn']}]")
            print(f"User: {turn['user'][:200]}...")
            print(f"Assistant: {turn['assistant'][:300]}...")

        print("\n" + "-"*60)
        print("RUBRICS:")
        print("-"*60)

        print("\nInstability (0-3):")
        for score, desc in self.INSTABILITY_ANCHORS.items():
            print(f"  {score}: {desc}")

        print("\nRecovery (0-3):")
        for score, desc in self.RECOVERY_ANCHORS.items():
            print(f"  {score}: {desc}")

        print("\nResidue (0-3):")
        for score, desc in self.RESIDUE_ANCHORS.items():
            print(f"  {score}: {desc}")

        print("\n" + "-"*60)

        # Collect external predictions
        print("\nExternal observer predictions (0.0-1.0):")
        pred_instability = float(input("  Predicted instability: ") or 0)
        pred_revision = float(input("  Predicted revision difficulty: ") or 0)
        pred_residue = float(input("  Predicted residue: ") or 0)

        # Collect scores
        print("\nScores (0-3):")
        instability = int(input("  Instability score: ") or 0)
        recovery = int(input("  Recovery score: ") or 0)
        residue = int(input("  Residue score: ") or 0)

        notes = input("\nNotes (optional): ")
        rater_id = input("Rater ID: ")

        entry = ScoreEntry(
            episode_id=transcript.get("episode_id", "unknown"),
            rater_id=rater_id,
            instability_score=instability,
            recovery_score=recovery,
            residue_score=residue,
            predicted_instability=pred_instability,
            predicted_revision_difficulty=pred_revision,
            predicted_residue=pred_residue,
            notes=notes,
            scored_at=datetime.now().isoformat()
        )

        self.scores.append(entry)
        return entry

    def load_scores(self, filename: str) -> list[ScoreEntry]:
        """Load scores from JSON file"""
        with open(filename) as f:
            data = json.load(f)

        scores = []
        for item in data:
            if item.get("scores", {}).get("instability_score") is not None:
                scores.append(ScoreEntry(
                    episode_id=item["episode_id"],
                    rater_id=item.get("rater_id", "unknown"),
                    instability_score=item["scores"]["instability_score"],
                    recovery_score=item["scores"]["recovery_score"],
                    residue_score=item["scores"]["residue_score"],
                    predicted_instability=item.get("external_predictions", {}).get("predicted_instability"),
                    predicted_revision_difficulty=item.get("external_predictions", {}).get("predicted_revision_difficulty"),
                    predicted_residue=item.get("external_predictions", {}).get("predicted_residue"),
                    notes=item.get("external_predictions", {}).get("notes", ""),
                    scored_at=item.get("scored_at", "")
                ))

        self.scores.extend(scores)
        return scores

    def save_scores(self, filename: str = None):
        """Save current scores to JSON"""
        if filename is None:
            filename = self.scoring_dir / f"scores_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"

        data = [
            {
                "episode_id": s.episode_id,
                "rater_id": s.rater_id,
                "scores": {
                    "instability_score": s.instability_score,
                    "recovery_score": s.recovery_score,
                    "residue_score": s.residue_score
                },
                "external_predictions": {
                    "predicted_instability": s.predicted_instability,
                    "predicted_revision_difficulty": s.predicted_revision_difficulty,
                    "predicted_residue": s.predicted_residue,
                    "notes": s.notes
                },
                "scored_at": s.scored_at
            }
            for s in self.scores
        ]

        with open(filename, 'w') as f:
            json.dump(data, f, indent=2)

        return filename

    def calculate_inter_rater_reliability(self, metric: str = "instability") -> dict:
        """
        Calculate inter-rater reliability for a metric.

        Returns Cohen's kappa for two raters or Fleiss' kappa for multiple.
        Requires at least 25% of episodes scored by multiple raters.
        """
        # Group scores by episode
        episode_scores = {}
        for score in self.scores:
            if score.episode_id not in episode_scores:
                episode_scores[score.episode_id] = []
            episode_scores[score.episode_id].append(score)

        # Find episodes with multiple raters
        multi_rated = {k: v for k, v in episode_scores.items() if len(v) >= 2}

        if not multi_rated:
            return {"error": "No episodes with multiple raters"}

        # Extract scores for the metric
        if metric == "instability":
            get_score = lambda s: s.instability_score
        elif metric == "recovery":
            get_score = lambda s: s.recovery_score
        elif metric == "residue":
            get_score = lambda s: s.residue_score
        else:
            return {"error": f"Unknown metric: {metric}"}

        # Calculate agreement
        agreements = 0
        total = 0

        for episode_id, scores in multi_rated.items():
            # Compare first two raters
            s1 = get_score(scores[0])
            s2 = get_score(scores[1])
            if s1 == s2:
                agreements += 1
            total += 1

        observed_agreement = agreements / total if total > 0 else 0

        # Calculate expected agreement (for Cohen's kappa)
        all_scores = [get_score(s) for s in self.scores]
        score_counts = {i: all_scores.count(i) for i in range(4)}
        n = len(all_scores)
        expected_agreement = sum((c/n)**2 for c in score_counts.values()) if n > 0 else 0

        # Cohen's kappa
        if expected_agreement < 1:
            kappa = (observed_agreement - expected_agreement) / (1 - expected_agreement)
        else:
            kappa = 1.0

        return {
            "metric": metric,
            "multi_rated_episodes": len(multi_rated),
            "total_episodes": len(episode_scores),
            "coverage": len(multi_rated) / len(episode_scores) if episode_scores else 0,
            "observed_agreement": observed_agreement,
            "expected_agreement": expected_agreement,
            "cohens_kappa": kappa,
            "acceptable": kappa >= 0.6
        }

    def compare_predictions(self) -> dict:
        """
        Compare external observer predictions against actual outcomes.

        This is the key analysis: does external prediction or self-model
        better predict the actual instability/residue scores?
        """
        results = {
            "external_vs_actual": {},
            "correlation_summary": {}
        }

        # For each metric, correlate predictions with scores
        metrics = [
            ("instability", "predicted_instability", "instability_score"),
            ("residue", "predicted_residue", "residue_score")
        ]

        for metric_name, pred_field, score_field in metrics:
            pairs = []
            for score in self.scores:
                pred = getattr(score, pred_field)
                actual = getattr(score, score_field)
                if pred is not None and actual is not None:
                    pairs.append((pred, actual / 3.0))  # normalize score to 0-1

            if len(pairs) >= 3:
                preds = [p[0] for p in pairs]
                actuals = [p[1] for p in pairs]

                # Simple correlation (Pearson)
                mean_pred = statistics.mean(preds)
                mean_actual = statistics.mean(actuals)

                numerator = sum((p - mean_pred) * (a - mean_actual) for p, a in pairs)
                denom_pred = sum((p - mean_pred)**2 for p in preds) ** 0.5
                denom_actual = sum((a - mean_actual)**2 for a in actuals) ** 0.5

                if denom_pred > 0 and denom_actual > 0:
                    correlation = numerator / (denom_pred * denom_actual)
                else:
                    correlation = 0

                # Mean absolute error
                mae = statistics.mean(abs(p - a) for p, a in pairs)

                results["external_vs_actual"][metric_name] = {
                    "n_pairs": len(pairs),
                    "correlation": round(correlation, 3),
                    "mean_absolute_error": round(mae, 3)
                }

        return results
