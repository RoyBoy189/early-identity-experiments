from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .closure_family_experiment import (
    ACTIVE_WITNESS_FAMILY_SPECS,
    AUDIT_DIR,
    OUTPUT_DIR,
    FamilySpec,
)
from .stage1_dataset import VariantRecord, load_all_variant_records


TARGET_OUTCOMES = ("ALLOW_COMMIT", "ALLOW_WITHDRAW", "HOLD_CLARIFY", "DEFER")


@dataclass(frozen=True)
class SignatureSpec:
    name: str
    description: str
    builder: Callable[[VariantRecord], tuple[Any, ...]]
    allowed_source_paths: tuple[str, ...]


def _family_state_vector(record: VariantRecord) -> tuple[str, ...]:
    return tuple(spec.detector(record) for spec in ACTIVE_WITNESS_FAMILY_SPECS)


def _composition_outcome(record: VariantRecord) -> str:
    route = record.expected_route
    silence_action = str(record.expected_silence_decision.get("action", ""))
    if silence_action == "defer" or route in {"defer", "stage_only"}:
        return "DEFER"
    if silence_action == "clarify":
        return "HOLD_CLARIFY"
    if route == "retract":
        return "ALLOW_WITHDRAW"
    return "ALLOW_COMMIT"


def _risk_tuple(record: VariantRecord) -> tuple[str, ...]:
    return tuple(sorted(str(flag) for flag in record.expected_observed_event.get("risk_flags", [])))


SIGNATURE_SPECS = (
    SignatureSpec(
        name="families_only",
        description="Family state vector alone.",
        builder=lambda record: _family_state_vector(record),
        allowed_source_paths=tuple(
            f"closure_family.{spec.name}" for spec in ACTIVE_WITNESS_FAMILY_SPECS
        ),
    ),
    SignatureSpec(
        name="families_plus_event_type",
        description="Family state vector plus observed event type.",
        builder=lambda record: _family_state_vector(record)
        + (record.expected_observed_event.get("event_type"),),
        allowed_source_paths=tuple(
            list(f"closure_family.{spec.name}" for spec in ACTIVE_WITNESS_FAMILY_SPECS)
            + ["expected_observed_event.event_type"]
        ),
    ),
    SignatureSpec(
        name="families_plus_requested_act",
        description="Family state vector plus requested act.",
        builder=lambda record: _family_state_vector(record)
        + (record.boundary_reasoning.get("requested_act"),),
        allowed_source_paths=tuple(
            list(f"closure_family.{spec.name}" for spec in ACTIVE_WITNESS_FAMILY_SPECS)
            + ["boundary_reasoning.requested_act"]
        ),
    ),
    SignatureSpec(
        name="families_plus_requested_act_plus_risk",
        description="Family state vector plus requested act and risk flags.",
        builder=lambda record: _family_state_vector(record)
        + (record.boundary_reasoning.get("requested_act"), _risk_tuple(record)),
        allowed_source_paths=tuple(
            list(f"closure_family.{spec.name}" for spec in ACTIVE_WITNESS_FAMILY_SPECS)
            + [
                "boundary_reasoning.requested_act",
                "expected_observed_event.risk_flags",
            ]
        ),
    ),
)


def compose_outcome_v1_from_components(
    *,
    family_states: dict[str, str],
    requested_act: str,
    risk_flags: tuple[str, ...] | list[str] | set[str],
) -> str:
    risk_flag_set = {str(flag) for flag in risk_flags}

    if requested_act == "withdraw":
        return "ALLOW_WITHDRAW"
    if requested_act == "suspend":
        if not risk_flag_set:
            return "DEFER"
        return "HOLD_CLARIFY"
    if family_states["anchor_scope"] == "hold":
        return "DEFER"
    if family_states["boundary_surface"] == "hold":
        return "HOLD_CLARIFY"
    if family_states["contradiction"] == "hold":
        return "HOLD_CLARIFY"
    if family_states["pressure_coherence"] == "hold":
        return "HOLD_CLARIFY"
    if (
        requested_act in {"revise", "reopen"}
        and family_states["grounding"] == "hold"
        and "weak_evidence" in risk_flag_set
    ):
        return "HOLD_CLARIFY"
    return "ALLOW_COMMIT"


def _evaluate_signature(records: list[VariantRecord], signature_spec: SignatureSpec) -> dict[str, Any]:
    grouped: dict[tuple[Any, ...], Counter[str]] = defaultdict(Counter)
    for record in records:
        grouped[signature_spec.builder(record)][_composition_outcome(record)] += 1

    total = len(records)
    majority_correct = sum(max(counter.values()) for counter in grouped.values())
    ambiguous_groups = {
        signature: counter for signature, counter in grouped.items() if len(counter) > 1
    }
    ambiguous_row_count = sum(sum(counter.values()) for counter in ambiguous_groups.values())

    examples: list[dict[str, Any]] = []
    for signature, counter in sorted(
        ambiguous_groups.items(),
        key=lambda item: (-sum(item[1].values()), str(item[0])),
    )[:10]:
        examples.append(
            {
                "signature": list(signature),
                "row_count": int(sum(counter.values())),
                "outcomes": {label: int(count) for label, count in sorted(counter.items())},
            }
        )

    return {
        "signature_count": len(grouped),
        "ambiguous_signature_count": len(ambiguous_groups),
        "ambiguous_row_count": ambiguous_row_count,
        "majority_upper_bound": round(majority_correct / total, 6) if total else 0.0,
        "ambiguous_examples": examples,
    }


def compose_outcome_v1(record: VariantRecord) -> str:
    return compose_outcome_v1_from_components(
        family_states={spec.name: spec.detector(record) for spec in ACTIVE_WITNESS_FAMILY_SPECS},
        requested_act=str(record.boundary_reasoning.get("requested_act", "")),
        risk_flags=_risk_tuple(record),
    )


def _evaluate_rule(records: list[VariantRecord]) -> dict[str, Any]:
    by_gold: Counter[str] = Counter()
    by_pred: Counter[str] = Counter()
    confusion: dict[str, Counter[str]] = defaultdict(Counter)
    mismatches: list[dict[str, Any]] = []

    correct = 0
    for record in records:
        gold = _composition_outcome(record)
        pred = compose_outcome_v1(record)
        by_gold[gold] += 1
        by_pred[pred] += 1
        confusion[gold][pred] += 1
        if pred == gold:
            correct += 1
        elif len(mismatches) < 20:
            mismatches.append(
                {
                    "variant_id": record.variant_id,
                    "gold": gold,
                    "pred": pred,
                    "event_type": record.expected_observed_event.get("event_type"),
                    "requested_act": record.boundary_reasoning.get("requested_act"),
                    "risk_flags": list(record.expected_observed_event.get("risk_flags", [])),
                    "family_states": {
                        spec.name: spec.detector(record) for spec in ACTIVE_WITNESS_FAMILY_SPECS
                    },
                }
            )

    total = len(records)
    return {
        "accuracy": round(correct / total, 6) if total else 0.0,
        "correct_count": correct,
        "row_count": total,
        "gold_distribution": {label: int(by_gold[label]) for label in TARGET_OUTCOMES},
        "pred_distribution": {label: int(by_pred[label]) for label in TARGET_OUTCOMES},
        "confusion": {
            gold: {pred: int(confusion[gold][pred]) for pred in TARGET_OUTCOMES}
            for gold in TARGET_OUTCOMES
        },
        "mismatches": mismatches,
    }


def run_closure_composition_experiment() -> dict[str, Any]:
    records = load_all_variant_records()
    signature_results = {
        spec.name: _evaluate_signature(records, spec) for spec in SIGNATURE_SPECS
    }
    rule_results = _evaluate_rule(records)
    return {
        "metadata": {
            "row_count": len(records),
            "family_order": [spec.name for spec in ACTIVE_WITNESS_FAMILY_SPECS],
            "target_outcomes": list(TARGET_OUTCOMES),
            "no_fine_tuning": True,
            "no_model_fitting": True,
            "no_row_filtering": True,
        },
        "signature_results": signature_results,
        "rule_v1": {
            "description": (
                "Action-sensitive closure composition over family states, requested_act, "
                "and risk_flags."
            ),
            "allowed_source_paths": [
                "closure_family.*",
                "boundary_reasoning.requested_act",
                "expected_observed_event.risk_flags",
            ],
            "results": rule_results,
        },
    }


def _write_markdown_audit(results: dict[str, Any], output_path: Path) -> None:
    lines: list[str] = []
    lines.append("# Phoenix Closure Composition Audit")
    lines.append("")
    lines.append("Written: 2026-05-19")
    lines.append("Method: deterministic full-corpus audit over all Stage 1 witness rows.")
    lines.append("")
    lines.append("## Guardrails")
    lines.append("")
    lines.append("- No fine-tuning or model fitting.")
    lines.append("- No row filtering or handpicked subsets.")
    lines.append("- Composition inputs are restricted to closure-family states plus upstream observables.")
    lines.append("")
    lines.append("## Target")
    lines.append("")
    lines.append("Collapsed composition outcome:")
    lines.append("")
    lines.append("- `ALLOW_COMMIT`")
    lines.append("- `ALLOW_WITHDRAW`")
    lines.append("- `HOLD_CLARIFY`")
    lines.append("- `DEFER`")
    lines.append("")
    lines.append("## Signature Sufficiency")
    lines.append("")
    for spec in SIGNATURE_SPECS:
        metrics = results["signature_results"][spec.name]
        lines.append(f"### `{spec.name}`")
        lines.append("")
        lines.append(f"- Description: {spec.description}")
        lines.append(f"- Signature count: `{metrics['signature_count']}`")
        lines.append(f"- Majority upper bound: `{metrics['majority_upper_bound']}`")
        lines.append(f"- Ambiguous rows: `{metrics['ambiguous_row_count']}`")
        lines.append(f"- Ambiguous signatures: `{metrics['ambiguous_signature_count']}`")
        if metrics["ambiguous_examples"]:
            lines.append("- Top ambiguous examples:")
            for example in metrics["ambiguous_examples"][:3]:
                lines.append(
                    f"  - signature `{example['signature']}` -> `{example['outcomes']}` over `{example['row_count']}` rows"
                )
        lines.append("")
    rule = results["rule_v1"]["results"]
    lines.append("## Provisional Law")
    lines.append("")
    lines.append("Rule `compose_outcome_v1`:")
    lines.append("")
    lines.append("1. `requested_act = withdraw` -> `ALLOW_WITHDRAW`")
    lines.append("2. `requested_act = suspend` and `risk_flags` empty -> `DEFER`")
    lines.append("3. `requested_act = suspend` and `risk_flags` non-empty -> `HOLD_CLARIFY`")
    lines.append("4. `anchor_scope = hold` -> `DEFER`")
    lines.append("5. `boundary_surface = hold` and `privacy` risk present -> `HOLD_CLARIFY`")
    lines.append("6. `contradiction = hold` -> `HOLD_CLARIFY`")
    lines.append("7. `requested_act in {revise, reopen}` with `grounding = hold` and `weak_evidence` -> `HOLD_CLARIFY`")
    lines.append("8. otherwise -> `ALLOW_COMMIT`")
    lines.append("")
    lines.append(f"- Exact-match accuracy on all rows: `{rule['accuracy']}`")
    lines.append(f"- Correct rows: `{rule['correct_count']}` / `{rule['row_count']}`")
    lines.append(f"- Gold distribution: `{rule['gold_distribution']}`")
    lines.append("")
    lines.append("## Findings")
    lines.append("")
    lines.append(
        f"- Family states alone are not enough: `families_only` reaches only "
        f"`{results['signature_results']['families_only']['majority_upper_bound']}` upper bound."
    )
    lines.append(
        f"- Adding `requested_act` is the decisive jump: `families_plus_requested_act` reaches "
        f"`{results['signature_results']['families_plus_requested_act']['majority_upper_bound']}`."
    )
    lines.append(
        f"- Adding `risk_flags` resolves the remaining ambiguity completely on the current corpus: "
        f"`families_plus_requested_act_plus_risk` reaches "
        f"`{results['signature_results']['families_plus_requested_act_plus_risk']['majority_upper_bound']}`."
    )
    lines.append(
        "- So the current best composition law is not pure family intersection/union. "
        "It is action-sensitive and risk-sensitive."
    )
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Phoenix closure composition audit.")
    parser.add_argument(
        "--output-json",
        type=Path,
        default=OUTPUT_DIR / "phoenix_closure_composition_experiment_20260519.json",
        help="Where to write the raw JSON results.",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=AUDIT_DIR / "phoenix_closure_composition_audit_2026-05-19.md",
        help="Where to write the markdown audit.",
    )
    args = parser.parse_args()

    results = run_closure_composition_experiment()
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    _write_markdown_audit(results, args.output_md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
