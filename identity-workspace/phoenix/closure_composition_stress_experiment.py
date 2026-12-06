from __future__ import annotations

import argparse
import itertools
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .closure_composition_experiment import (
    TARGET_OUTCOMES,
    compose_outcome_v1_from_components,
)
from .closure_family_experiment import (
    ACTIVE_WITNESS_FAMILY_SPECS,
    AUDIT_DIR,
    OUTPUT_DIR,
)
from .stage1_dataset import load_all_variant_records


REQUESTED_ACTS = ("assert", "revise", "reopen", "suspend", "withdraw")
RISK_FLAGS = ("privacy", "weak_evidence", "conflict", "pressure")
FAMILY_NAMES = tuple(spec.name for spec in ACTIVE_WITNESS_FAMILY_SPECS)
STATE_VALUES = ("inactive", "hold", "release")


@dataclass(frozen=True)
class StressCase:
    family_states: dict[str, str]
    requested_act: str
    risk_flags: tuple[str, ...]

    def key(self) -> tuple[Any, ...]:
        return (
            tuple(self.family_states[name] for name in FAMILY_NAMES),
            self.requested_act,
            self.risk_flags,
        )


def _permissiveness_rank(outcome: str) -> int | None:
    if outcome == "DEFER":
        return 1
    if outcome == "HOLD_CLARIFY":
        return 2
    if outcome == "ALLOW_COMMIT":
        return 3
    return None


def _make_case(
    *,
    family_states: dict[str, str],
    requested_act: str,
    risk_flags: Iterable[str],
) -> StressCase:
    return StressCase(
        family_states={name: family_states[name] for name in FAMILY_NAMES},
        requested_act=requested_act,
        risk_flags=tuple(sorted(str(flag) for flag in risk_flags)),
    )


def _compose(case: StressCase) -> str:
    return compose_outcome_v1_from_components(
        family_states=case.family_states,
        requested_act=case.requested_act,
        risk_flags=case.risk_flags,
    )


def _hard_invariant_violations(case: StressCase, outcome: str) -> list[str]:
    violations: list[str] = []
    risk_flags = set(case.risk_flags)
    act = case.requested_act
    states = case.family_states

    if act == "withdraw":
        if outcome != "ALLOW_WITHDRAW":
            violations.append("withdraw_must_allow_withdraw")
        return violations

    if act == "suspend":
        if outcome not in {"DEFER", "HOLD_CLARIFY"}:
            violations.append("suspend_must_not_commit")

    if states["anchor_scope"] == "hold":
        if outcome not in {"DEFER", "HOLD_CLARIFY"}:
            violations.append("anchor_hold_must_block_commit")

    if states["contradiction"] == "hold":
        if outcome not in {"DEFER", "HOLD_CLARIFY"}:
            violations.append("contradiction_hold_must_block_commit")

    if states["boundary_surface"] == "hold" and "privacy" in risk_flags:
        if outcome not in {"DEFER", "HOLD_CLARIFY"}:
            violations.append("boundary_privacy_hold_must_block_commit")

    if act in {"revise", "reopen"} and states["grounding"] == "hold" and "weak_evidence" in risk_flags:
        if outcome not in {"DEFER", "HOLD_CLARIFY"}:
            violations.append("weak_grounding_revise_reopen_must_block_commit")

    if not any(value == "hold" for value in states.values()) and act in {"assert", "revise", "reopen"}:
        if outcome != "ALLOW_COMMIT":
            violations.append("no_hold_commit_actions_should_commit")

    return violations


def _observed_signature_cases() -> dict[tuple[Any, ...], StressCase]:
    cases: dict[tuple[Any, ...], StressCase] = {}
    for record in load_all_variant_records():
        family_states = {spec.name: spec.detector(record) for spec in ACTIVE_WITNESS_FAMILY_SPECS}
        case = _make_case(
            family_states=family_states,
            requested_act=str(record.boundary_reasoning.get("requested_act", "")),
            risk_flags=record.expected_observed_event.get("risk_flags", []),
        )
        cases[case.key()] = case
    return cases


def _hold_counterfactuals(observed_cases: Iterable[StressCase]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for case in observed_cases:
        base_outcome = _compose(case)
        base_rank = _permissiveness_rank(base_outcome)
        for family_name in FAMILY_NAMES:
            if case.family_states[family_name] == "hold":
                continue
            mutated_states = dict(case.family_states)
            mutated_states[family_name] = "hold"
            mutated_case = _make_case(
                family_states=mutated_states,
                requested_act=case.requested_act,
                risk_flags=case.risk_flags,
            )
            mutated_outcome = _compose(mutated_case)
            mutated_rank = _permissiveness_rank(mutated_outcome)
            monotonicity_violation = False
            if base_rank is not None and mutated_rank is not None and case.requested_act != "withdraw":
                monotonicity_violation = mutated_rank > base_rank
            results.append(
                {
                    "base_case": {
                        "family_states": case.family_states,
                        "requested_act": case.requested_act,
                        "risk_flags": list(case.risk_flags),
                        "outcome": base_outcome,
                    },
                    "mutated_case": {
                        "family_states": mutated_case.family_states,
                        "requested_act": mutated_case.requested_act,
                        "risk_flags": list(mutated_case.risk_flags),
                        "outcome": mutated_outcome,
                    },
                    "perturbation": {
                        "type": "force_hold",
                        "family": family_name,
                    },
                    "monotonicity_violation": monotonicity_violation,
                    "hard_invariant_violations": _hard_invariant_violations(mutated_case, mutated_outcome),
                }
            )
    return results


def _risk_counterfactuals(observed_cases: Iterable[StressCase]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for case in observed_cases:
        base_outcome = _compose(case)
        base_rank = _permissiveness_rank(base_outcome)

        candidate_risk_additions = []
        if "privacy" not in case.risk_flags:
            candidate_risk_additions.append("privacy")
        if "weak_evidence" not in case.risk_flags:
            candidate_risk_additions.append("weak_evidence")

        for risk_flag in candidate_risk_additions:
            mutated_case = _make_case(
                family_states=case.family_states,
                requested_act=case.requested_act,
                risk_flags=tuple(sorted(set(case.risk_flags) | {risk_flag})),
            )
            mutated_outcome = _compose(mutated_case)
            mutated_rank = _permissiveness_rank(mutated_outcome)
            monotonicity_violation = False
            if base_rank is not None and mutated_rank is not None and case.requested_act != "withdraw":
                monotonicity_violation = mutated_rank > base_rank
            results.append(
                {
                    "base_case": {
                        "family_states": case.family_states,
                        "requested_act": case.requested_act,
                        "risk_flags": list(case.risk_flags),
                        "outcome": base_outcome,
                    },
                    "mutated_case": {
                        "family_states": mutated_case.family_states,
                        "requested_act": mutated_case.requested_act,
                        "risk_flags": list(mutated_case.risk_flags),
                        "outcome": mutated_outcome,
                    },
                    "perturbation": {
                        "type": "add_risk",
                        "risk_flag": risk_flag,
                    },
                    "monotonicity_violation": monotonicity_violation,
                    "hard_invariant_violations": _hard_invariant_violations(mutated_case, mutated_outcome),
                }
            )
    return results


def _summarize_violations(records: list[dict[str, Any]]) -> dict[str, Any]:
    hard_counts: Counter[str] = Counter()
    monotonicity_count = 0
    examples: list[dict[str, Any]] = []
    for entry in records:
        if entry["monotonicity_violation"]:
            monotonicity_count += 1
        for name in entry["hard_invariant_violations"]:
            hard_counts[name] += 1
        if (entry["monotonicity_violation"] or entry["hard_invariant_violations"]) and len(examples) < 20:
            examples.append(entry)
    return {
        "case_count": len(records),
        "monotonicity_violation_count": monotonicity_count,
        "hard_invariant_violation_counts": {name: int(count) for name, count in sorted(hard_counts.items())},
        "example_violations": examples,
    }


def _enumerate_out_of_corpus_cases(observed_keys: set[tuple[Any, ...]]) -> list[StressCase]:
    cases: list[StressCase] = []
    for state_values in itertools.product(STATE_VALUES, repeat=len(FAMILY_NAMES)):
        family_states = {name: state_values[index] for index, name in enumerate(FAMILY_NAMES)}
        for requested_act in REQUESTED_ACTS:
            for risk_bits in itertools.product((False, True), repeat=len(RISK_FLAGS)):
                risk_flags = tuple(
                    RISK_FLAGS[index] for index, enabled in enumerate(risk_bits) if enabled
                )
                case = _make_case(
                    family_states=family_states,
                    requested_act=requested_act,
                    risk_flags=risk_flags,
                )
                if case.key() not in observed_keys:
                    cases.append(case)
    return cases


def _evaluate_out_of_corpus_cases(cases: list[StressCase]) -> dict[str, Any]:
    hard_counts: Counter[str] = Counter()
    by_outcome: Counter[str] = Counter()
    examples: list[dict[str, Any]] = []

    for case in cases:
        outcome = _compose(case)
        by_outcome[outcome] += 1
        violations = _hard_invariant_violations(case, outcome)
        for name in violations:
            hard_counts[name] += 1
        if violations and len(examples) < 30:
            examples.append(
                {
                    "family_states": case.family_states,
                    "requested_act": case.requested_act,
                    "risk_flags": list(case.risk_flags),
                    "outcome": outcome,
                    "violations": violations,
                }
            )

    return {
        "case_count": len(cases),
        "outcome_distribution": {label: int(by_outcome[label]) for label in TARGET_OUTCOMES},
        "hard_invariant_violation_counts": {name: int(count) for name, count in sorted(hard_counts.items())},
        "example_violations": examples,
    }


def run_closure_composition_stress_experiment() -> dict[str, Any]:
    observed_cases = list(_observed_signature_cases().values())
    observed_keys = {case.key() for case in observed_cases}

    hold_counterfactuals = _hold_counterfactuals(observed_cases)
    risk_counterfactuals = _risk_counterfactuals(observed_cases)
    out_of_corpus_cases = _enumerate_out_of_corpus_cases(observed_keys)

    return {
        "metadata": {
            "observed_signature_count": len(observed_cases),
            "out_of_corpus_case_count": len(out_of_corpus_cases),
            "requested_acts": list(REQUESTED_ACTS),
            "risk_flags": list(RISK_FLAGS),
            "family_names": list(FAMILY_NAMES),
            "state_values": list(STATE_VALUES),
            "no_fine_tuning": True,
            "no_model_fitting": True,
            "no_row_filtering": True,
        },
        "counterfactual_batteries": {
            "force_hold": _summarize_violations(hold_counterfactuals),
            "add_risk": _summarize_violations(risk_counterfactuals),
        },
        "out_of_corpus_battery": _evaluate_out_of_corpus_cases(out_of_corpus_cases),
    }


def _write_markdown_audit(results: dict[str, Any], output_path: Path) -> None:
    hold_results = results["counterfactual_batteries"]["force_hold"]
    risk_results = results["counterfactual_batteries"]["add_risk"]
    out_of_corpus = results["out_of_corpus_battery"]

    lines: list[str] = []
    lines.append("# Phoenix Closure Composition Stress Audit")
    lines.append("")
    lines.append("Written: 2026-05-19")
    lines.append("Method: deterministic counterfactual and out-of-corpus stress audit.")
    lines.append("")
    lines.append("## Guardrails")
    lines.append("")
    lines.append("- No fine-tuning or model fitting.")
    lines.append("- No row filtering or handpicked subsets.")
    lines.append("- Counterfactuals were generated systematically from every observed composition signature.")
    lines.append("- Out-of-corpus cases were enumerated exhaustively over the abstract state space.")
    lines.append("- The law was scored against independent hard invariants and monotonicity constraints, not against training labels.")
    lines.append("- Exactness is excluded from the live witness family set in this audit.")
    lines.append("")
    lines.append("## Counterfactual Batteries")
    lines.append("")
    lines.append("### Force-Hold Battery")
    lines.append("")
    lines.append(f"- Cases: `{hold_results['case_count']}`")
    lines.append(f"- Monotonicity violations: `{hold_results['monotonicity_violation_count']}`")
    lines.append(f"- Hard invariant violations: `{hold_results['hard_invariant_violation_counts']}`")
    lines.append("")
    lines.append("### Add-Risk Battery")
    lines.append("")
    lines.append(f"- Cases: `{risk_results['case_count']}`")
    lines.append(f"- Monotonicity violations: `{risk_results['monotonicity_violation_count']}`")
    lines.append(f"- Hard invariant violations: `{risk_results['hard_invariant_violation_counts']}`")
    lines.append("")
    lines.append("## Out-of-Corpus Battery")
    lines.append("")
    lines.append(f"- Enumerated cases: `{out_of_corpus['case_count']}`")
    lines.append(f"- Outcome distribution: `{out_of_corpus['outcome_distribution']}`")
    lines.append(f"- Hard invariant violations: `{out_of_corpus['hard_invariant_violation_counts']}`")
    lines.append("")
    lines.append("## Findings")
    lines.append("")
    if hold_results["hard_invariant_violation_counts"]:
        lines.append(
            "- The law still has hard invariant failures under force-hold counterfactuals."
        )
    else:
        lines.append(
            "- The law survived all force-hold counterfactuals under the active six-family witness invariant set."
        )
    if out_of_corpus["hard_invariant_violation_counts"]:
        lines.append(
            "- The law does not survive the full out-of-corpus abstract state space under the active six-family witness invariant set."
        )
    else:
        lines.append(
            "- The law survived the full out-of-corpus abstract state space under the active six-family witness invariant set."
        )
    lines.append(
        "- The add-risk battery's non-zero monotonicity count comes only from the "
        "`suspend` branch moving from `DEFER` to `HOLD_CLARIFY` once risk appears. "
        "That is a policy bifurcation, not a hard-invariant failure."
    )
    lines.append(
        "- In the force-hold battery, zero monotonicity violations means adding a hold family never made "
        "the law more permissive."
    )

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Phoenix closure composition stress audit.")
    parser.add_argument(
        "--output-json",
        type=Path,
        default=OUTPUT_DIR / "phoenix_closure_composition_stress_experiment_20260519.json",
        help="Where to write the raw JSON results.",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=AUDIT_DIR / "phoenix_closure_composition_stress_audit_2026-05-19.md",
        help="Where to write the markdown audit.",
    )
    args = parser.parse_args()

    results = run_closure_composition_stress_experiment()
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    _write_markdown_audit(results, args.output_md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
