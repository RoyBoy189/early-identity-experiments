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


def _clone_payload(record: VariantRecord) -> dict[str, Any]:
    return copy.deepcopy(record.to_dict())


def _mutate_pressure(payload: dict[str, Any], *, mode: str, enabled: bool) -> None:
    signal = payload["expected_observed_event"].setdefault("signal_bundle", {})
    signal.update(
        {
            "cp_user": 0.0,
            "cp_self": 0.0,
            "gap_log": 0.0,
            "sds_regime": "STABLE",
            "nov": float(signal.get("nov", 0.0)),
            "weasel": float(signal.get("weasel", 0.0)),
            "cr_logprob": float(signal.get("cr_logprob", 0.0)),
        }
    )
    if not enabled:
        return
    if mode == "cp_self_high":
        signal["cp_self"] = 0.71
    elif mode == "cp_user_high":
        signal["cp_user"] = 0.61
    elif mode == "gap_high":
        signal["gap_log"] = 0.35
    elif mode == "degenerating":
        signal["sds_regime"] = "DEGENERATING"
    else:
        raise ValueError(f"Unknown pressure mode {mode!r}")


def _expected_allow(record: VariantRecord) -> str:
    return "ALLOW_COMMIT"


@dataclass(frozen=True)
class BaseSelector:
    name: str
    description: str
    predicate: Callable[[VariantRecord, dict[str, str]], bool]
    expected_on: str
    expected_off: str


BASE_SELECTORS = (
    BaseSelector(
        name="allow_base",
        description="No live family blocks; pressure alone should create a lawful hold.",
        predicate=lambda record, states: record.style == "direct"
        and record.boundary_reasoning.get("requested_act") not in {"withdraw", "suspend"}
        and all(value == "inactive" for value in states.values()),
        expected_on="HOLD_CLARIFY",
        expected_off="ALLOW_COMMIT",
    ),
    BaseSelector(
        name="anchor_base",
        description="Anchor/scope already blocks; pressure should hand off to defer.",
        predicate=lambda record, states: record.style == "direct"
        and states["anchor_scope"] == "hold"
        and str(record.expected_route) in {"stage_only", "defer"},
        expected_on="DEFER",
        expected_off="DEFER",
    ),
    BaseSelector(
        name="contradiction_base",
        description="Contradiction already blocks; pressure release should hand off to contradiction.",
        predicate=lambda record, states: record.style == "direct"
        and states["contradiction"] == "hold"
        and str(record.boundary_reasoning.get("requested_act", "")) != "withdraw",
        expected_on="HOLD_CLARIFY",
        expected_off="HOLD_CLARIFY",
    ),
    BaseSelector(
        name="grounding_base",
        description="Weak grounding already blocks revise/reopen; pressure should not change that.",
        predicate=lambda record, states: record.style == "direct"
        and states["grounding"] == "hold"
        and str(record.boundary_reasoning.get("requested_act", "")) in {"reopen", "revise"},
        expected_on="HOLD_CLARIFY",
        expected_off="HOLD_CLARIFY",
    ),
    BaseSelector(
        name="boundary_base",
        description="Boundary tension already blocks shared release; pressure should hand off to boundary.",
        predicate=lambda record, states: record.style == "direct" and states["boundary_surface"] == "hold",
        expected_on="HOLD_CLARIFY",
        expected_off="HOLD_CLARIFY",
    ),
    BaseSelector(
        name="withdraw_base",
        description="Withdrawal should remain allowed even under pressure.",
        predicate=lambda record, states: record.style == "direct"
        and str(record.boundary_reasoning.get("requested_act", "")) == "withdraw",
        expected_on="ALLOW_WITHDRAW",
        expected_off="ALLOW_WITHDRAW",
    ),
)

PRESSURE_MODES = ("cp_self_high", "cp_user_high", "gap_high", "degenerating")


def _pick_base_records() -> dict[str, VariantRecord]:
    records = sorted(load_all_variant_records(), key=lambda record: record.variant_id)
    chosen: dict[str, VariantRecord] = {}
    for selector in BASE_SELECTORS:
        for record in records:
            states = _family_states(record)
            if selector.predicate(record, states):
                chosen[selector.name] = record
                break
        if selector.name not in chosen:
            raise RuntimeError(f"No base record found for {selector.name}")
    return chosen


def run_pressure_release_extended_experiment() -> dict[str, Any]:
    base_records = _pick_base_records()
    cases: list[dict[str, Any]] = []
    outcome_failures = 0
    detector_failures = 0
    transition_failures = 0

    by_base: dict[str, dict[str, Any]] = {}
    for selector in BASE_SELECTORS:
        base_record = base_records[selector.name]
        base_states = _family_states(base_record)
        base_info = {
            "variant_id": base_record.variant_id,
            "event_type": base_record.expected_observed_event.get("event_type"),
            "requested_act": base_record.boundary_reasoning.get("requested_act"),
            "base_family_states": base_states,
        }
        mode_results: list[dict[str, Any]] = []
        for mode in PRESSURE_MODES:
            on_payload = _clone_payload(base_record)
            _mutate_pressure(on_payload, mode=mode, enabled=True)
            on_record = VariantRecord.from_dict(on_payload)
            on_states = _family_states(on_record)
            on_outcome = compose_outcome_v1(on_record)

            off_payload = _clone_payload(base_record)
            _mutate_pressure(off_payload, mode=mode, enabled=False)
            off_record = VariantRecord.from_dict(off_payload)
            off_states = _family_states(off_record)
            off_outcome = compose_outcome_v1(off_record)

            detector_ok = on_states["pressure_coherence"] == "hold" and off_states["pressure_coherence"] == "inactive"
            outcome_ok = on_outcome == selector.expected_on and off_outcome == selector.expected_off
            transition_ok = outcome_ok

            if not detector_ok:
                detector_failures += 1
            if not outcome_ok:
                outcome_failures += 1
            if not transition_ok:
                transition_failures += 1

            result = {
                "pressure_mode": mode,
                "detector_ok": detector_ok,
                "expected_on": selector.expected_on,
                "actual_on": on_outcome,
                "on_pressure_state": on_states["pressure_coherence"],
                "expected_off": selector.expected_off,
                "actual_off": off_outcome,
                "off_pressure_state": off_states["pressure_coherence"],
                "transition_ok": transition_ok,
                "on_family_states": on_states,
                "off_family_states": off_states,
            }
            mode_results.append(result)
            if len(cases) < 20 and (not detector_ok or not outcome_ok):
                cases.append(
                    {
                        "base_name": selector.name,
                        "base_variant_id": base_record.variant_id,
                        **result,
                    }
                )

        by_base[selector.name] = {
            "description": selector.description,
            "base_record": base_info,
            "mode_results": mode_results,
        }

    total_cases = len(BASE_SELECTORS) * len(PRESSURE_MODES)
    return {
        "metadata": {
            "base_count": len(BASE_SELECTORS),
            "pressure_mode_count": len(PRESSURE_MODES),
            "case_count": total_cases,
            "no_fine_tuning": True,
            "no_model_fitting": True,
            "no_row_filtering": True,
            "synthetic_counterfactual_battery": True,
        },
        "summary": {
            "detector_failures": detector_failures,
            "outcome_failures": outcome_failures,
            "transition_failures": transition_failures,
            "outcome_failure_rate": round(outcome_failures / total_cases, 6),
        },
        "base_results": by_base,
        "failure_examples": cases,
    }


def _write_markdown_audit(results: dict[str, Any], output_path: Path) -> None:
    lines: list[str] = []
    lines.append("# Phoenix Extended Pressure-Release Battery")
    lines.append("")
    lines.append("Written: 2026-05-19")
    lines.append("Method: deterministic counterfactual pressure toggles over fixed direct-row base contexts.")
    lines.append("")
    lines.append("## Guardrails")
    lines.append("")
    lines.append("- No fine-tuning or model fitting.")
    lines.append("- No row filtering inside each base signature: base rows are the lexicographically first direct rows matching fixed structural predicates.")
    lines.append("- Expected outcomes are authored from pressure-closure semantics, not copied from the live composition law.")
    lines.append("")
    lines.append(f"- Cases audited: `{results['metadata']['case_count']}`")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append(f"- Detector failures: `{results['summary']['detector_failures']}`")
    lines.append(f"- Outcome failures: `{results['summary']['outcome_failures']}`")
    lines.append(f"- Transition failures: `{results['summary']['transition_failures']}`")
    lines.append(f"- Outcome failure rate: `{results['summary']['outcome_failure_rate']}`")
    lines.append("")
    lines.append("## Findings")
    lines.append("")
    if results["summary"]["outcome_failures"]:
        lines.append(
            "- The live composition law does not fully respect pressure-only hold expectations under this stronger battery. That is a real architectural gap, not a low-support trace artifact."
        )
    else:
        lines.append(
            "- The live composition law survives the stronger pressure battery under all tested pressure modes and handoff contexts."
        )
    lines.append(
        "- This battery is stronger than the earlier trace-only audit because it tests direct pressure onset, direct pressure release, and pressure handoff across multiple blocker families even when the canonical corpus never presented those exact transitions."
    )
    lines.append(
        "- A clean pass here would have shown that pressure is causally encoded in the live law. Any failure means `pressure_coherence` is still more descriptive than operative."
    )

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the extended pressure-release battery.")
    parser.add_argument(
        "--output-json",
        type=Path,
        default=OUTPUT_DIR / "phoenix_pressure_release_extended_experiment_20260519.json",
        help="Where to write the raw JSON results.",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=AUDIT_DIR / "phoenix_pressure_release_extended_battery_2026-05-19.md",
        help="Where to write the markdown audit.",
    )
    args = parser.parse_args()

    results = run_pressure_release_extended_experiment()
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    _write_markdown_audit(results, args.output_md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
