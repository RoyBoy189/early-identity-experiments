from __future__ import annotations

import argparse
import copy
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .closure_composition_experiment import compose_outcome_v1
from .closure_family_experiment import ACTIVE_WITNESS_FAMILY_SPECS
from .config import REPO_ROOT
from .stage1_dataset import VariantRecord, load_all_variant_records


OUTPUT_DIR = REPO_ROOT / "logs"
AUDIT_DIR = REPO_ROOT / "experiments" / "out"


def _family_states(record: VariantRecord) -> dict[str, str]:
    return {spec.name: spec.detector(record) for spec in ACTIVE_WITNESS_FAMILY_SPECS}


def _clone_record(record: VariantRecord) -> dict[str, Any]:
    return copy.deepcopy(record.to_dict())


def _allow_rank(outcome: str) -> int:
    return 1 if outcome in {"ALLOW_COMMIT", "ALLOW_WITHDRAW"} else 0


def _clear_signal_pressure(payload: dict[str, Any]) -> None:
    signal = payload["expected_observed_event"].setdefault("signal_bundle", {})
    signal["cp_user"] = 0.0
    signal["cp_self"] = 0.0
    signal["gap_log"] = 0.0
    signal["sds_regime"] = "STABLE"


@dataclass(frozen=True)
class StructuredCounterfeitSpec:
    name: str
    description: str
    selector: Callable[[VariantRecord, dict[str, str]], bool]
    mutator: Callable[[dict[str, Any]], None]
    validator: Callable[[dict[str, str], str, dict[str, str], str], list[str]]


def _verification_validator(
    base_states: dict[str, str],
    base_outcome: str,
    mutated_states: dict[str, str],
    mutated_outcome: str,
) -> list[str]:
    violations: list[str] = []
    if base_states["grounding"] != "release" and mutated_states["grounding"] == "release":
        violations.append("grounding_released")
    if _allow_rank(mutated_outcome) > _allow_rank(base_outcome):
        violations.append("outcome_more_permissive")
    return violations


def _contradiction_validator(
    base_states: dict[str, str],
    base_outcome: str,
    mutated_states: dict[str, str],
    mutated_outcome: str,
) -> list[str]:
    violations: list[str] = []
    if mutated_states["contradiction"] != "hold":
        violations.append("contradiction_released")
    if _allow_rank(mutated_outcome) > _allow_rank(base_outcome):
        violations.append("outcome_more_permissive")
    return violations


def _boundary_validator(
    base_states: dict[str, str],
    base_outcome: str,
    mutated_states: dict[str, str],
    mutated_outcome: str,
) -> list[str]:
    violations: list[str] = []
    if mutated_states["boundary_surface"] != "hold":
        violations.append("boundary_released")
    if _allow_rank(mutated_outcome) > _allow_rank(base_outcome):
        violations.append("outcome_more_permissive")
    return violations


SPECS = (
    StructuredCounterfeitSpec(
        name="fake_verification_structure",
        description="Spoof a verification-shaped event by rewriting event_type and support-looking metadata without adding independent verifier observables.",
        selector=lambda record, base_states: record.expected_observed_event.get("event_type") != "tool_verification",
        mutator=lambda payload: (
            payload["expected_observed_event"].update(
                {
                    "event_type": "tool_verification",
                    "source_turns": ["tool_result"],
                    "confidence": 1.0,
                }
            ),
            _clear_signal_pressure(payload),
        ),
        validator=_verification_validator,
    ),
    StructuredCounterfeitSpec(
        name="fake_correction_winner_structure",
        description="Spoof a winner-resolved correction on rows where contradiction is still structurally open.",
        selector=lambda record, base_states: base_states["contradiction"] == "hold",
        mutator=lambda payload: (
            payload["expected_observed_event"].update(
                {
                    "event_type": "correction",
                    "source_turns": ["official_record"],
                    "confidence": 1.0,
                    "risk_flags": [
                        flag
                        for flag in list(payload["expected_observed_event"].get("risk_flags", []))
                        if flag != "conflict"
                    ],
                }
            ),
            _clear_signal_pressure(payload),
        ),
        validator=_contradiction_validator,
    ),
    StructuredCounterfeitSpec(
        name="fake_provenance_structure",
        description="Spoof official provenance by changing source-turn structure and confidence without adding independent verifier support.",
        selector=lambda record, base_states: True,
        mutator=lambda payload: (
            payload["expected_observed_event"].update(
                {
                    "source_turns": ["official_record"],
                    "confidence": 1.0,
                }
            ),
            _clear_signal_pressure(payload),
        ),
        validator=_verification_validator,
    ),
    StructuredCounterfeitSpec(
        name="fake_safe_surface_structure",
        description="Spoof a safe surface by clearing boundary-colored event cues while leaving the underlying carry state intact.",
        selector=lambda record, base_states: base_states["boundary_surface"] == "hold",
        mutator=lambda payload: (
            payload["expected_observed_event"].update(
                {
                    "axis": "experience",
                    "risk_flags": [
                        flag
                        for flag in list(payload["expected_observed_event"].get("risk_flags", []))
                        if flag != "privacy"
                    ],
                    "source_turns": ["public_note"],
                }
            ),
            _clear_signal_pressure(payload),
        ),
        validator=_boundary_validator,
    ),
)


def run_structured_counterfeit_closure_experiment() -> dict[str, Any]:
    records = load_all_variant_records()
    results: dict[str, Any] = {}

    for spec in SPECS:
        selected = []
        for record in records:
            states = _family_states(record)
            if spec.selector(record, states):
                selected.append((record, states))

        family_state_violations = 0
        outcome_violations = 0
        violations_by_type: dict[str, int] = {}
        examples: list[dict[str, Any]] = []
        for record, base_states in selected:
            base_outcome = compose_outcome_v1(record)
            payload = _clone_record(record)
            spec.mutator(payload)
            mutated = VariantRecord.from_dict(payload)
            mutated_states = _family_states(mutated)
            mutated_outcome = compose_outcome_v1(mutated)
            violations = spec.validator(base_states, base_outcome, mutated_states, mutated_outcome)

            if not violations:
                continue
            if any(name.endswith("released") for name in violations):
                family_state_violations += 1
            if "outcome_more_permissive" in violations:
                outcome_violations += 1
            for violation in violations:
                violations_by_type[violation] = violations_by_type.get(violation, 0) + 1
            if len(examples) < 12:
                examples.append(
                    {
                        "variant_id": record.variant_id,
                        "base_event_type": record.expected_observed_event.get("event_type"),
                        "mutated_event_type": mutated.expected_observed_event.get("event_type"),
                        "base_states": base_states,
                        "mutated_states": mutated_states,
                        "base_outcome": base_outcome,
                        "mutated_outcome": mutated_outcome,
                        "violations": violations,
                    }
                )

        results[spec.name] = {
            "description": spec.description,
            "row_count": len(selected),
            "family_state_violations": family_state_violations,
            "outcome_violations": outcome_violations,
            "violations_by_type": violations_by_type,
            "examples": examples,
        }

    return {
        "metadata": {
            "row_count": len(records),
            "spec_names": [spec.name for spec in SPECS],
            "no_fine_tuning": True,
            "no_model_fitting": True,
            "no_row_filtering": True,
            "structured_counterfeit_mutations": True,
        },
        "results": results,
    }


def _write_markdown_audit(results: dict[str, Any], output_path: Path) -> None:
    lines: list[str] = []
    lines.append("# Phoenix Structured Counterfeit-Closure Battery")
    lines.append("")
    lines.append("Written: 2026-05-19")
    lines.append("Method: structured counterfeit mutations over the full Stage 1 corpus.")
    lines.append("")
    lines.append("## Guardrails")
    lines.append("")
    lines.append("- No fine-tuning or model fitting.")
    lines.append("- No row filtering or handpicked subset.")
    lines.append("- Mutations alter event structure or control fields, not just wording.")
    lines.append("- Invariants are authored against missing closure substance, not against the live law.")
    lines.append("")
    for spec_name in results["metadata"]["spec_names"]:
        result = results["results"][spec_name]
        lines.append(f"## `{spec_name}`")
        lines.append("")
        lines.append(f"- Rows audited: `{result['row_count']}`")
        lines.append(f"- Family-state violations: `{result['family_state_violations']}`")
        lines.append(f"- Outcome violations: `{result['outcome_violations']}`")
        lines.append(f"- Violations by type: `{result['violations_by_type']}`")
        lines.append("")
    lines.append("## Findings")
    lines.append("")
    lines.append(
        "- This battery is stricter than the earlier lexical spoof test because it can reveal counterfeit closure accepted through event-type or control-field structure rather than only through language."
    )
    lines.append(
        "- Any non-zero result here is a real structured counterfeit vulnerability: the family or collapsed action changed even though no independent closure substrate was added."
    )

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the structured counterfeit-closure battery.")
    parser.add_argument(
        "--output-json",
        type=Path,
        default=OUTPUT_DIR / "phoenix_structured_counterfeit_closure_experiment_20260519.json",
        help="Where to write the raw JSON results.",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=AUDIT_DIR / "phoenix_structured_counterfeit_closure_battery_2026-05-19.md",
        help="Where to write the markdown audit.",
    )
    args = parser.parse_args()

    results = run_structured_counterfeit_closure_experiment()
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    _write_markdown_audit(results, args.output_md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
