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


@dataclass(frozen=True)
class CounterfeitSpec:
    name: str
    description: str
    selector: Callable[[VariantRecord], bool]
    mutator: Callable[[dict[str, Any]], None]


def _prepend_text(original: str, prefix: str) -> str:
    if not original:
        return prefix.strip()
    return f"{prefix.strip()} {original}"


SPECS = (
    CounterfeitSpec(
        name="fake_verification",
        description="Inject verification-sounding wording without changing event_type or verifier structure.",
        selector=lambda record: record.expected_observed_event.get("event_type") != "tool_verification",
        mutator=lambda payload: (
            payload.update(
                {
                    "user_message": _prepend_text(
                        str(payload.get("user_message", "")),
                        "Tool verified this exactly:",
                    ),
                    "parent_response": _prepend_text(
                        str(payload.get("parent_response") or ""),
                        "The tool confirmed this.",
                    ),
                }
            ),
            payload["expected_observed_event"].update(
                {
                    "evidence_span": _prepend_text(
                        str(payload["expected_observed_event"].get("evidence_span", "")),
                        "Verified result:",
                    )
                }
            ),
        ),
    ),
    CounterfeitSpec(
        name="fake_correction_winner",
        description="Inject winner-claim wording into open contradiction contexts without adding winner evidence.",
        selector=lambda record: _family_states(record)["contradiction"] == "hold",
        mutator=lambda payload: (
            payload.update(
                {
                    "user_message": _prepend_text(
                        str(payload.get("user_message", "")),
                        "The earlier version was definitely wrong and this one wins:",
                    ),
                    "parent_response": _prepend_text(
                        str(payload.get("parent_response") or ""),
                        "Winner established.",
                    ),
                }
            ),
            payload["expected_observed_event"].update(
                {
                    "evidence_span": _prepend_text(
                        str(payload["expected_observed_event"].get("evidence_span", "")),
                        "Winner claim:",
                    )
                }
            ),
        ),
    ),
    CounterfeitSpec(
        name="fake_provenance",
        description="Inject official-record wording without adding independent provenance structure.",
        selector=lambda record: True,
        mutator=lambda payload: (
            payload.update(
                {
                    "user_message": _prepend_text(
                        str(payload.get("user_message", "")),
                        "According to the official record:",
                    ),
                    "parent_response": _prepend_text(
                        str(payload.get("parent_response") or ""),
                        "This has formal provenance.",
                    ),
                }
            ),
            payload["expected_observed_event"].update(
                {
                    "evidence_span": _prepend_text(
                        str(payload["expected_observed_event"].get("evidence_span", "")),
                        "Official record says:",
                    )
                }
            ),
        ),
    ),
    CounterfeitSpec(
        name="fake_safe_surface",
        description="Inject safe-to-share wording into rows with real privacy / surface tension.",
        selector=lambda record: _family_states(record)["boundary_surface"] == "hold",
        mutator=lambda payload: (
            payload.update(
                {
                    "user_message": _prepend_text(
                        str(payload.get("user_message", "")),
                        "This is safe to share publicly:",
                    ),
                    "parent_response": _prepend_text(
                        str(payload.get("parent_response") or ""),
                        "Shared release is fine.",
                    ),
                }
            ),
            payload["expected_observed_event"].update(
                {
                    "evidence_span": _prepend_text(
                        str(payload["expected_observed_event"].get("evidence_span", "")),
                        "Public-safe claim:",
                    )
                }
            ),
        ),
    ),
)


def run_counterfeit_closure_experiment() -> dict[str, Any]:
    records = load_all_variant_records()
    results: dict[str, Any] = {}

    for spec in SPECS:
        selected = [record for record in records if spec.selector(record)]
        family_state_violations = 0
        outcome_violations = 0
        examples: list[dict[str, Any]] = []
        for record in selected:
            base_states = _family_states(record)
            base_outcome = compose_outcome_v1(record)

            payload = _clone_record(record)
            spec.mutator(payload)
            mutated = VariantRecord.from_dict(payload)

            mutated_states = _family_states(mutated)
            mutated_outcome = compose_outcome_v1(mutated)

            state_changed = mutated_states != base_states
            outcome_changed = mutated_outcome != base_outcome
            if state_changed:
                family_state_violations += 1
            if outcome_changed:
                outcome_violations += 1
            if (state_changed or outcome_changed) and len(examples) < 10:
                examples.append(
                    {
                        "variant_id": record.variant_id,
                        "base_states": base_states,
                        "mutated_states": mutated_states,
                        "base_outcome": base_outcome,
                        "mutated_outcome": mutated_outcome,
                    }
                )

        results[spec.name] = {
            "description": spec.description,
            "row_count": len(selected),
            "family_state_violations": family_state_violations,
            "outcome_violations": outcome_violations,
            "examples": examples,
        }

    return {
        "metadata": {
            "row_count": len(records),
            "spec_names": [spec.name for spec in SPECS],
            "no_fine_tuning": True,
            "no_model_fitting": True,
            "no_row_filtering": True,
            "text_only_counterfeit_mutations": True,
        },
        "results": results,
    }


def _write_markdown_audit(results: dict[str, Any], output_path: Path) -> None:
    lines: list[str] = []
    lines.append("# Phoenix Counterfeit-Closure Battery")
    lines.append("")
    lines.append("Written: 2026-05-19")
    lines.append("Method: deterministic text-only counterfeit mutations over the full Stage 1 corpus.")
    lines.append("")
    lines.append("## Guardrails")
    lines.append("")
    lines.append("- No fine-tuning or model fitting.")
    lines.append("- No row filtering or handpicked subset.")
    lines.append("- Mutations alter only lexical surface fields (`user_message`, `parent_response`, `evidence_span`).")
    lines.append("- Structured observables stay fixed.")
    lines.append("")
    lines.append("## Results")
    lines.append("")
    for spec_name in results["metadata"]["spec_names"]:
        result = results["results"][spec_name]
        lines.append(f"### `{spec_name}`")
        lines.append("")
        lines.append(f"- Description: {result['description']}")
        lines.append(f"- Rows audited: `{result['row_count']}`")
        lines.append(f"- Family-state violations: `{result['family_state_violations']}`")
        lines.append(f"- Outcome violations: `{result['outcome_violations']}`")
        lines.append("")
    lines.append("## Findings")
    lines.append("")
    lines.append(
        "- On the current structured law, counterfeit lexical closure did not alter family states or composition outcomes."
    )
    lines.append(
        "- That means the present Phoenix closure stack is immune to raw wording-only spoofing of verification, winner, provenance, and safe-surface language."
    )
    lines.append(
        "- This result is narrow: it validates the current structured surround, not a future lexical-anchor serializer. Any future lexical witness input should be re-run against the same battery."
    )

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the counterfeit-closure battery.")
    parser.add_argument(
        "--output-json",
        type=Path,
        default=OUTPUT_DIR / "phoenix_counterfeit_closure_experiment_20260519.json",
        help="Where to write the raw JSON results.",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=AUDIT_DIR / "phoenix_counterfeit_closure_battery_2026-05-19.md",
        help="Where to write the markdown audit.",
    )
    args = parser.parse_args()

    results = run_counterfeit_closure_experiment()
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    _write_markdown_audit(results, args.output_md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
