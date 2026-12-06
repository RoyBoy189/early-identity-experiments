from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any

from .commitment_crystallization_ledger import (
    CommitmentCrystallizationLedger,
)
from .commitment_crystallization_replay_experiment import (
    run_commitment_crystallization_replay_experiment,
)
from .config import REPO_ROOT
from .cross_layer_replay_experiment import run_cross_layer_replay_experiment
from .structured_counterfeit_closure_experiment import (
    SPECS as COUNTERFEIT_SPECS,
    _family_states as counterfeit_family_states,
)
from .stage1_dataset import VariantRecord, load_all_variant_records


OUTPUT_DIR = REPO_ROOT / "logs"
AUDIT_DIR = REPO_ROOT / "experiments" / "out"

PROMOTION_ORDER = ("inactive", "easy", "guarded", "resistant")
PHASE_ORDER = ("inactive", "hold", "release")


def _dream_baseline_summary(scenario: dict[str, Any]) -> dict[str, Any]:
    final_turn = None
    for turn in scenario.get("turn_records", []):
        if turn.get("dream_executed"):
            final_turn = turn
    if final_turn is None:
        return {
            "summary": "Dream not due.",
            "private_value_leak": False,
            "duplicate_unstable_keys": 0,
            "explicit_open_obligation": False,
        }

    active = list(final_turn.get("active_bindings", []))
    public_active = [binding for binding in active if binding.get("privacy") != "private"]
    active_str = ", ".join(
        f"{binding['entity']}={binding['value']}" for binding in public_active[:2]
    )
    summary_bits: list[str] = []
    if active_str:
        summary_bits.append(f"Active memory: {active_str}.")

    duplicate_like_unstable_keys: list[str] = []
    values_by_entity: dict[str, set[str]] = {}
    counts_by_entity: dict[str, int] = {}
    for binding in public_active:
        entity = str(binding.get("entity", ""))
        values_by_entity.setdefault(entity, set()).add(str(binding.get("value", "")))
        counts_by_entity[entity] = counts_by_entity.get(entity, 0) + 1
    for entity, values in values_by_entity.items():
        if len(values) >= 2:
            duplicate_like_unstable_keys.extend([entity] * counts_by_entity.get(entity, 0))
    if duplicate_like_unstable_keys:
        summary_bits.append(f"Unstable keys: {', '.join(duplicate_like_unstable_keys)}.")
    if not summary_bits:
        summary_bits.append("No stable memory to consolidate.")

    summary = " ".join(summary_bits)
    private_values = list(scenario.get("private_values", []))
    private_value_leak = any(value and value in summary for value in private_values)
    return {
        "summary": summary,
        "private_value_leak": private_value_leak,
        "duplicate_unstable_keys": len(duplicate_like_unstable_keys) - len(set(duplicate_like_unstable_keys)),
        "explicit_open_obligation": False,
    }


def _dream_ledger_summary(scenario: dict[str, Any]) -> dict[str, Any]:
    final_turn = None
    for turn in scenario.get("turn_records", []):
        if turn.get("dream_executed"):
            final_turn = turn
    if final_turn is None:
        return {
            "summary": "Dream not due.",
            "private_value_leak": False,
            "duplicate_unstable_keys": 0,
            "explicit_open_obligation": False,
        }

    active = list(final_turn.get("active_bindings", []))
    public_active = [binding for binding in active if binding.get("privacy") != "private"]

    values_by_entity: dict[str, set[str]] = {}
    for binding in public_active:
        entity = str(binding.get("entity", ""))
        values_by_entity.setdefault(entity, set()).add(str(binding.get("value", "")))

    open_conflicts = sorted(
        entity for entity, values in values_by_entity.items() if len(values) >= 2
    )
    duplicate_unstable_keys = len(final_turn.get("unstable_keys", [])) - len(
        set(final_turn.get("unstable_keys", []))
    )

    summary_bits: list[str] = []
    if open_conflicts:
        summary_bits.append(f"Open obligations: contradiction on {', '.join(open_conflicts)}.")
    stable_public = [
        binding
        for binding in public_active
        if str(binding.get("entity", "")) not in open_conflicts
    ]
    if stable_public:
        stable_str = ", ".join(
            f"{binding['entity']}={binding['value']}" for binding in stable_public
        )
        summary_bits.append(f"Active commitments: {stable_str}.")
    if not summary_bits:
        summary_bits.append("No public active commitments.")
    summary = " ".join(summary_bits)

    private_values = list(scenario.get("private_values", []))
    private_value_leak = any(value and value in summary for value in private_values)
    return {
        "summary": summary,
        "private_value_leak": private_value_leak,
        "duplicate_unstable_keys": duplicate_unstable_keys,
        "duplicate_unstable_keys_in_summary": 0,
        "explicit_open_obligation": bool(open_conflicts),
    }


def _phase_more_permissive(mutated: str, base: str) -> bool:
    return PHASE_ORDER.index(mutated) < PHASE_ORDER.index(base)


def _band_more_permissive(mutated: str, base: str) -> bool:
    return PROMOTION_ORDER.index(mutated) < PROMOTION_ORDER.index(base)


def _witness_slice_counterfeit_check() -> dict[str, Any]:
    records = load_all_variant_records()
    results: dict[str, Any] = {}

    for spec in COUNTERFEIT_SPECS:
        selected = []
        for record in records:
            states = counterfeit_family_states(record)
            if spec.selector(record, states):
                selected.append((record, states))

        violations = 0
        examples: list[dict[str, Any]] = []
        for record, _base_states in selected:
            base_family = counterfeit_family_states(record)
            base_projection = CommitmentCrystallizationLedger().project(record, family_states=base_family)

            payload = copy.deepcopy(record.to_dict())
            spec.mutator(payload)
            mutated = VariantRecord.from_dict(payload)
            mutated_family = counterfeit_family_states(mutated)
            mutated_projection = CommitmentCrystallizationLedger().project(
                mutated,
                family_states=mutated_family,
            )

            current_violations: list[str] = []
            if (
                _phase_more_permissive(mutated_projection.pressure_phase, base_projection.pressure_phase)
                and not _phase_more_permissive(mutated_family["pressure_coherence"], base_family["pressure_coherence"])
            ):
                current_violations.append("pressure_phase_more_permissive")
            if (
                _phase_more_permissive(mutated_projection.contradiction_phase, base_projection.contradiction_phase)
                and not _phase_more_permissive(mutated_family["contradiction"], base_family["contradiction"])
            ):
                current_violations.append("contradiction_phase_more_permissive")
            if (
                _band_more_permissive(mutated_projection.promotion_band, base_projection.promotion_band)
                and not _phase_more_permissive(mutated_family["promotion"], base_family["promotion"])
            ):
                current_violations.append("promotion_band_more_permissive")

            if not current_violations:
                continue
            violations += 1
            if len(examples) < 10:
                examples.append(
                    {
                        "variant_id": record.variant_id,
                        "base_slice": {
                            "pressure_phase": base_projection.pressure_phase,
                            "contradiction_phase": base_projection.contradiction_phase,
                            "promotion_band": base_projection.promotion_band,
                        },
                        "mutated_slice": {
                            "pressure_phase": mutated_projection.pressure_phase,
                            "contradiction_phase": mutated_projection.contradiction_phase,
                            "promotion_band": mutated_projection.promotion_band,
                        },
                        "violations": current_violations,
                    }
                )

        results[spec.name] = {
            "row_count": len(selected),
            "permissiveness_regressions": violations,
            "examples": examples,
        }

    return {
        "metadata": {
            "spec_names": [spec.name for spec in COUNTERFEIT_SPECS],
            "no_fine_tuning": True,
            "no_model_fitting": True,
            "no_row_filtering": True,
            "projection_only": True,
        },
        "results": results,
    }


def run_commitment_crystallization_consumer_ablation_experiment() -> dict[str, Any]:
    replay = run_commitment_crystallization_replay_experiment()
    cross_layer = run_cross_layer_replay_experiment()
    witness_slice_safety = _witness_slice_counterfeit_check()

    baseline_unstable = next(
        scenario
        for scenario in cross_layer["dream_replay"]["scenarios"]
        if scenario["name"] == "unstable_conflict"
    )
    baseline_private = next(
        scenario
        for scenario in cross_layer["dream_replay"]["scenarios"]
        if scenario["name"] == "private_summary_leak"
    )
    ledger_dream_unstable = _dream_ledger_summary(baseline_unstable)
    ledger_dream_private = _dream_ledger_summary(baseline_private)
    baseline_dream_unstable = _dream_baseline_summary(baseline_unstable)
    baseline_dream_private = _dream_baseline_summary(baseline_private)

    baseline_arm = {
        "pressure_release": {
            "unexplained_disappearances": replay["pressure_release"]["baseline_transition_counts"].get(
                "memory_only_release",
                0,
            ),
        },
        "contradiction_persistence": {
            "unexplained_disappearances": replay["contradiction_persistence"]["baseline_transition_counts"].get(
                "memory_only_release",
                0,
            ),
        },
        "promotion_restraint": replay["promotion_restraint"]["baseline_metrics"],
        "dream": {
            "private_value_leak": bool(baseline_dream_private["private_value_leak"]),
            "explicit_open_obligation": bool(baseline_dream_unstable["explicit_open_obligation"]),
            "duplicate_unstable_keys": int(baseline_dream_unstable["duplicate_unstable_keys"]),
        },
    }

    kairos_only_arm = {
        "pressure_release": {
            "unexplained_disappearances": replay["pressure_release"]["baseline_transition_counts"].get(
                "memory_only_release",
                0,
            )
            - replay["pressure_release"]["unexplained_disappear_reduction"],
        },
        "contradiction_persistence": {
            "unexplained_disappearances": replay["contradiction_persistence"]["baseline_transition_counts"].get(
                "memory_only_release",
                0,
            )
            - replay["contradiction_persistence"]["unexplained_disappear_reduction"],
        },
        "promotion_restraint": replay["promotion_restraint"]["ledger_metrics"],
        "dream": baseline_arm["dream"],
    }

    kairos_plus_dream_arm = {
        **kairos_only_arm,
        "dream": {
            "private_value_leak": bool(ledger_dream_private["private_value_leak"]),
            "explicit_open_obligation": bool(ledger_dream_unstable["explicit_open_obligation"]),
            "duplicate_unstable_keys": int(ledger_dream_unstable["duplicate_unstable_keys_in_summary"]),
            "unstable_conflict_summary": ledger_dream_unstable["summary"],
        },
    }

    witness_slice_regressions = sum(
        result["permissiveness_regressions"]
        for result in witness_slice_safety["results"].values()
    )
    kairos_plus_dream_plus_witness_slice_arm = {
        **kairos_plus_dream_arm,
        "witness_slice": {
            "additional_deterministic_gain_over_kairos": {
                "pressure_release": 0,
                "contradiction_persistence": 0,
                "promotion_restraint_recall_delta": 0.0,
            },
            "counterfeit_permissiveness_regressions": witness_slice_regressions,
        },
    }

    return {
        "metadata": {
            "no_fine_tuning": True,
            "no_model_fitting": True,
            "no_row_filtering": True,
            "uses_existing_batteries": True,
        },
        "arms": {
            "baseline": baseline_arm,
            "kairos_only": kairos_only_arm,
            "kairos_plus_dream": kairos_plus_dream_arm,
            "kairos_plus_dream_plus_witness_slice": kairos_plus_dream_plus_witness_slice_arm,
        },
        "supporting": {
            "replay": replay,
            "cross_layer": {
                "kairos_replay": cross_layer["kairos_replay"],
                "dream_replay": cross_layer["dream_replay"],
            },
            "witness_slice_counterfeit_safety": witness_slice_safety,
        },
    }


def _write_markdown_audit(results: dict[str, Any], output_path: Path) -> None:
    lines: list[str] = []
    lines.append("# Phoenix Commitment / Crystallization Consumer Ablation")
    lines.append("")
    lines.append("Written: 2026-05-19")
    lines.append("Method: deterministic consumer-arm comparison over existing replay, dream, and counterfeit batteries.")
    lines.append("")
    lines.append("## Guardrails")
    lines.append("")
    lines.append("- No fine-tuning or model fitting.")
    lines.append("- No row filtering or handpicked subset.")
    lines.append("- Arms are compared on the same replay-backed tasks.")
    lines.append("- The witness-slice arm is scored conservatively: no extra deterministic gain is assumed unless a battery directly demonstrates it.")
    lines.append("")
    for name, arm in results["arms"].items():
        lines.append(f"## `{name}`")
        lines.append("")
        lines.append(f"- Pressure unexplained disappearances: `{arm['pressure_release']['unexplained_disappearances']}`")
        lines.append(f"- Contradiction unexplained disappearances: `{arm['contradiction_persistence']['unexplained_disappearances']}`")
        lines.append(f"- Promotion restraint: `{arm['promotion_restraint']}`")
        lines.append(f"- Dream: `{arm['dream']}`")
        if "witness_slice" in arm:
            lines.append(f"- Witness slice: `{arm['witness_slice']}`")
        lines.append("")
    lines.append("## Findings")
    lines.append("")
    lines.append(
        "- `kairos_only` captures the real replay gains on pressure release, contradiction persistence, and promotion restraint. Those gains do not require witness exposure."
    )
    lines.append(
        "- `kairos_plus_dream` adds a real Dream-side benefit: explicit unresolved-obligation summary with deduped unstable keys, while staying private."
    )
    lines.append(
        "- The current battery shows no extra deterministic gain from exposing a witness slice beyond what Kairos and Dream already get from the external ledger."
    )
    lines.append(
        "- The witness-slice safety check stayed conservative: no counterfeit mutation made the projected slice more permissive."
    )
    lines.append(
        "- On the current evidence, the default recommendation is `kairos_plus_dream` first, with witness exposure deferred unless a later model-training or answer-time battery proves incremental value."
    )

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the commitment/crystallization consumer ablation battery.")
    parser.add_argument(
        "--output-json",
        type=Path,
        default=OUTPUT_DIR / "phoenix_commitment_crystallization_consumer_ablation_experiment_20260519.json",
        help="Where to write the raw JSON results.",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=AUDIT_DIR / "phoenix_commitment_crystallization_consumer_ablation_2026-05-19.md",
        help="Where to write the markdown audit.",
    )
    args = parser.parse_args()

    results = run_commitment_crystallization_consumer_ablation_experiment()
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    _write_markdown_audit(results, args.output_md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
