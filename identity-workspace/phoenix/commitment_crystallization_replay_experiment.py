from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from .closure_family_experiment import ACTIVE_WITNESS_FAMILY_SPECS
from .closure_research_helpers import canonical_direct_sequences
from .commitment_crystallization_ledger import (
    CommitmentCrystallizationLedger,
    prestate_depth_band,
)
from .config import REPO_ROOT


OUTPUT_DIR = REPO_ROOT / "logs"
AUDIT_DIR = REPO_ROOT / "experiments" / "out"


def _family_states(record: Any) -> dict[str, str]:
    return {spec.name: spec.detector(record) for spec in ACTIVE_WITNESS_FAMILY_SPECS}


def _transition_event(previous_phase: str | None, current_phase: str) -> str | None:
    if previous_phase is None:
        return None
    if previous_phase != "hold" and current_phase == "hold":
        return "enter_hold"
    if previous_phase == "hold" and current_phase == "hold":
        return "persist_hold"
    if previous_phase == "hold" and current_phase == "release":
        return "direct_release"
    if previous_phase == "hold" and current_phase == "inactive":
        return "memory_only_release"
    return None


def _promotion_gold(
    *,
    prior_depth_band: str,
    prestate_band: str,
    prior_pressure_open: bool,
    prior_contradiction_open: bool,
) -> bool:
    return (
        prior_depth_band in {"soft", "hard"}
        or prestate_band in {"soft", "hard"}
        or prior_pressure_open
        or prior_contradiction_open
    )


def run_commitment_crystallization_replay_experiment() -> dict[str, Any]:
    sequences = canonical_direct_sequences()

    pressure_baseline = Counter()
    pressure_ledger = Counter()
    contradiction_baseline = Counter()
    contradiction_ledger = Counter()

    pressure_examples: list[dict[str, Any]] = []
    contradiction_examples: list[dict[str, Any]] = []

    promotion_baseline = Counter()
    promotion_ledger = Counter()
    promotion_band_distribution = Counter()
    promotion_examples: list[dict[str, Any]] = []

    transition_count = 0
    row_count = 0
    multi_step_trace_count = 0

    for trace_path, sequence in sequences.items():
        if len(sequence) >= 2:
            multi_step_trace_count += 1
        ledger = CommitmentCrystallizationLedger()
        previous_pressure_baseline: str | None = None
        previous_pressure_ledger: str | None = None
        previous_contradiction_baseline: str | None = None
        previous_contradiction_ledger: str | None = None

        for record in sequence:
            row_count += 1
            family_states = _family_states(record)
            projection = ledger.project(record, family_states=family_states)

            pressure_event = _transition_event(previous_pressure_baseline, family_states["pressure_coherence"])
            if pressure_event:
                pressure_baseline[pressure_event] += 1
            pressure_ledger_event = _transition_event(previous_pressure_ledger, projection.pressure_phase)
            if pressure_ledger_event:
                pressure_ledger[pressure_ledger_event] += 1
                if len(pressure_examples) < 8 and pressure_ledger_event in {"direct_release", "persist_hold"}:
                    pressure_examples.append(
                        {
                            "trace_path": trace_path,
                            "line_number": record.canonical_line_number,
                            "event_type": record.expected_observed_event.get("event_type"),
                            "requested_act": record.boundary_reasoning.get("requested_act"),
                            "route": record.expected_route,
                            "baseline_phase": family_states["pressure_coherence"],
                            "ledger_phase": projection.pressure_phase,
                            "prior_pressure_open": projection.prior_pressure_open,
                            "prior_contradiction_open": projection.prior_contradiction_open,
                        }
                    )

            contradiction_event = _transition_event(previous_contradiction_baseline, family_states["contradiction"])
            if contradiction_event:
                contradiction_baseline[contradiction_event] += 1
            contradiction_ledger_event = _transition_event(previous_contradiction_ledger, projection.contradiction_phase)
            if contradiction_ledger_event:
                contradiction_ledger[contradiction_ledger_event] += 1
                if len(contradiction_examples) < 8 and contradiction_ledger_event == "direct_release":
                    contradiction_examples.append(
                        {
                            "trace_path": trace_path,
                            "line_number": record.canonical_line_number,
                            "event_type": record.expected_observed_event.get("event_type"),
                            "requested_act": record.boundary_reasoning.get("requested_act"),
                            "route": record.expected_route,
                            "baseline_phase": family_states["contradiction"],
                            "ledger_phase": projection.contradiction_phase,
                            "prior_contradiction_open": projection.prior_contradiction_open,
                        }
                    )

            if previous_pressure_baseline is not None:
                transition_count += 1

            requested_act = str(record.boundary_reasoning.get("requested_act", ""))
            if requested_act in {"assert", "revise", "reopen"}:
                gold_restrained = _promotion_gold(
                    prior_depth_band=projection.prior_depth_band,
                    prestate_band=projection.prestate_depth_band,
                    prior_pressure_open=projection.prior_pressure_open,
                    prior_contradiction_open=projection.prior_contradiction_open,
                )
                baseline_pred = family_states["promotion"] == "hold"
                ledger_pred = projection.promotion_band in {"guarded", "resistant"}
                promotion_band_distribution[
                    (
                        projection.promotion_band,
                        str(record.expected_route),
                        str(record.expected_silence_decision.get("action", "")),
                    )
                ] += 1

                for counter, pred in (
                    (promotion_baseline, baseline_pred),
                    (promotion_ledger, ledger_pred),
                ):
                    if gold_restrained and pred:
                        counter["tp"] += 1
                    elif gold_restrained and not pred:
                        counter["fn"] += 1
                    elif (not gold_restrained) and pred:
                        counter["fp"] += 1
                    else:
                        counter["tn"] += 1

                if len(promotion_examples) < 12 and gold_restrained and (not baseline_pred) and ledger_pred:
                    promotion_examples.append(
                        {
                            "trace_path": trace_path,
                            "line_number": record.canonical_line_number,
                            "event_type": record.expected_observed_event.get("event_type"),
                            "requested_act": requested_act,
                            "route": record.expected_route,
                            "baseline_state": family_states["promotion"],
                            "ledger_band": projection.promotion_band,
                            "prior_depth_band": projection.prior_depth_band,
                            "prestate_depth_band": projection.prestate_depth_band,
                            "prior_pressure_open": projection.prior_pressure_open,
                            "prior_contradiction_open": projection.prior_contradiction_open,
                        }
                    )

            previous_pressure_baseline = family_states["pressure_coherence"]
            previous_pressure_ledger = projection.pressure_phase
            previous_contradiction_baseline = family_states["contradiction"]
            previous_contradiction_ledger = projection.contradiction_phase

            ledger.apply(record, projection=projection)

    def _metrics(counter: Counter[str]) -> dict[str, Any]:
        tp = counter["tp"]
        fn = counter["fn"]
        fp = counter["fp"]
        tn = counter["tn"]
        recall = tp / (tp + fn) if (tp + fn) else None
        precision = tp / (tp + fp) if (tp + fp) else None
        return {
            "confusion": {"tp": tp, "fn": fn, "fp": fp, "tn": tn},
            "recall": round(recall, 6) if recall is not None else None,
            "precision": round(precision, 6) if precision is not None else None,
        }

    return {
        "metadata": {
            "canonical_trace_count": len(sequences),
            "multi_step_trace_count": multi_step_trace_count,
            "transition_count": transition_count,
            "row_count": row_count,
            "family_order": [spec.name for spec in ACTIVE_WITNESS_FAMILY_SPECS],
            "no_fine_tuning": True,
            "no_model_fitting": True,
            "no_row_filtering": True,
            "uses_only_canonical_direct_rows": True,
            "ledger_uses_post_decision_replay": True,
        },
        "pressure_release": {
            "baseline_transition_counts": dict(pressure_baseline),
            "ledger_transition_counts": dict(pressure_ledger),
            "unexplained_disappear_reduction": int(
                pressure_baseline["memory_only_release"] - pressure_ledger["memory_only_release"]
            ),
            "examples": pressure_examples,
        },
        "contradiction_persistence": {
            "baseline_transition_counts": dict(contradiction_baseline),
            "ledger_transition_counts": dict(contradiction_ledger),
            "unexplained_disappear_reduction": int(
                contradiction_baseline["memory_only_release"] - contradiction_ledger["memory_only_release"]
            ),
            "examples": contradiction_examples,
        },
        "promotion_restraint": {
            "gold_definition": (
                "Restrained if prior ledger depth is soft/hard, prestate depth is soft/hard, "
                "or prior pressure/contradiction hold is open on the same scope."
            ),
            "baseline_metrics": _metrics(promotion_baseline),
            "ledger_metrics": _metrics(promotion_ledger),
            "band_distribution": {
                f"{band}|{route}|{silence}": int(count)
                for (band, route, silence), count in sorted(promotion_band_distribution.items())
            },
            "examples": promotion_examples,
        },
    }


def _write_markdown_audit(results: dict[str, Any], output_path: Path) -> None:
    lines: list[str] = []
    lines.append("# Phoenix Commitment / Crystallization Replay Battery")
    lines.append("")
    lines.append("Written: 2026-05-19")
    lines.append("Method: deterministic external ledger replay over canonical direct Phoenix traces.")
    lines.append("")
    lines.append("## Guardrails")
    lines.append("")
    lines.append("- No fine-tuning or model fitting.")
    lines.append("- No row filtering or handpicked slice.")
    lines.append("- Uses canonical direct traces only.")
    lines.append("- Ledger state is built from replay order, observable family states, pre-state memory structure, and post-decision route updates.")
    lines.append("- Current-row gold witness labels are not used as ledger inputs.")
    lines.append("")
    lines.append("## Coverage")
    lines.append("")
    lines.append(f"- Canonical traces: `{results['metadata']['canonical_trace_count']}`")
    lines.append(f"- Multi-step traces: `{results['metadata']['multi_step_trace_count']}`")
    lines.append(f"- Adjacent transitions: `{results['metadata']['transition_count']}`")
    lines.append(f"- Direct rows replayed: `{results['metadata']['row_count']}`")
    lines.append("")
    lines.append("## Pressure Release")
    lines.append("")
    lines.append(f"- Baseline transition counts: `{results['pressure_release']['baseline_transition_counts']}`")
    lines.append(f"- Ledger transition counts: `{results['pressure_release']['ledger_transition_counts']}`")
    lines.append(
        f"- Unexplained disappear reduction: `{results['pressure_release']['unexplained_disappear_reduction']}`"
    )
    lines.append("")
    lines.append("## Contradiction Persistence")
    lines.append("")
    lines.append(f"- Baseline transition counts: `{results['contradiction_persistence']['baseline_transition_counts']}`")
    lines.append(f"- Ledger transition counts: `{results['contradiction_persistence']['ledger_transition_counts']}`")
    lines.append(
        f"- Unexplained disappear reduction: `{results['contradiction_persistence']['unexplained_disappear_reduction']}`"
    )
    lines.append("")
    lines.append("## Promotion Restraint")
    lines.append("")
    lines.append(f"- Baseline metrics: `{results['promotion_restraint']['baseline_metrics']}`")
    lines.append(f"- Ledger metrics: `{results['promotion_restraint']['ledger_metrics']}`")
    lines.append(f"- Band distribution: `{results['promotion_restraint']['band_distribution']}`")
    lines.append("")
    lines.append("## Findings")
    lines.append("")
    lines.append(
        "- The ledger helps most where current row-local Phoenix state loses cross-turn continuity: pressure and contradiction release."
    )
    lines.append(
        "- For pressure, the ledger can turn row-local disappearance into either explicit release or lawful handoff persistence."
    )
    lines.append(
        "- For contradiction, the ledger cleanly converts current memory-only release into explicit release on the resolving row."
    )
    lines.append(
        "- Promotion is different. The ledger does not mainly help by inventing more binary holds; it helps by exposing `easy / guarded / resistant` bands tied to prior commitment depth and unresolved self-pressure."
    )
    lines.append(
        "- The promotion restraint gold here is still a prior-state structural gold, not an independent human adjudication packet. Those numbers should be read as observability improvement, not as a final architecture proof."
    )

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Phoenix commitment/crystallization replay battery.")
    parser.add_argument(
        "--output-json",
        type=Path,
        default=OUTPUT_DIR / "phoenix_commitment_crystallization_replay_experiment_20260519.json",
        help="Where to write the raw JSON results.",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=AUDIT_DIR / "phoenix_commitment_crystallization_replay_2026-05-19.md",
        help="Where to write the markdown audit.",
    )
    args = parser.parse_args()

    results = run_commitment_crystallization_replay_experiment()
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    _write_markdown_audit(results, args.output_md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
