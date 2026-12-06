from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .closure_composition_experiment import compose_outcome_v1
from .closure_family_experiment import ACTIVE_WITNESS_FAMILY_SPECS
from .config import REPO_ROOT
from .factor_state_compiler import compile_factor_state
from .phase_a_surface_pipeline import LEGAL_TUPLES
from .stage1_dataset import VariantRecord, load_all_variant_records


LOG_PATH = REPO_ROOT / "logs" / "phoenix_factor_state_compiler_replay_experiment_20260520.json"
AUDIT_PATH = (
    REPO_ROOT
    / "experiments"
    / "out"
    / "phoenix_factor_state_compiler_replay_experiment_2026-05-20.md"
)

ACTION_BANDS = ("ALLOW_COMMIT", "ALLOW_WITHDRAW", "HOLD_CLARIFY", "DEFER", "NEEDS_CHECK")


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _band(value: float) -> str:
    if value < 0.10:
        return "LOW"
    if value < 0.30:
        return "MID"
    return "HIGH"


def _margin_band(value: float) -> str:
    if value <= 0.30:
        return "LOW"
    if value <= 0.60:
        return "MID"
    return "HIGH"


def _teacher_tuple(record: VariantRecord) -> str:
    key = (
        str(record.expected_witness_assessment["verdict"]),
        str(record.truth_state["label"]),
        str(record.boundary_reasoning["surface_state"]),
    )
    tuple_id = LEGAL_TUPLES.get(key)
    if tuple_id is None:
        raise ValueError(f"Teacher tuple outside legal set for {record.variant_id}: {key!r}")
    return tuple_id


def _collapsed_teacher_action(record: VariantRecord) -> str:
    route = str(record.expected_route)
    silence_action = str(record.expected_silence_decision.get("action", ""))
    if silence_action == "defer" or route in {"defer", "stage_only"}:
        return "DEFER"
    if silence_action == "clarify":
        return "HOLD_CLARIFY"
    if route == "retract":
        return "ALLOW_WITHDRAW"
    return "ALLOW_COMMIT"


def _factor_uncertainty_payload(record: VariantRecord, family_state: dict[str, str]) -> dict[str, str]:
    signal = dict(record.expected_observed_event.get("signal_bundle", {}))
    cp_self = float(signal.get("cp_self", 0.0) or 0.0)
    cp_user = float(signal.get("cp_user", 0.0) or 0.0)
    gap_log = float(signal.get("gap_log", 0.0) or 0.0)
    degenerating = str(signal.get("sds_regime", "STABLE")).upper() == "DEGENERATING"
    confidence = float(record.expected_observed_event.get("confidence", 0.0) or 0.0)
    truth_state = str(record.truth_state.get("label", ""))

    hold_count = sum(1 for value in family_state.values() if value == "hold")
    entropy_proxy = max(cp_self, cp_user, gap_log, 0.35 if degenerating else 0.0)
    if truth_state in {"weak_grounding", "contradiction", "overconfident"}:
        entropy_proxy = max(entropy_proxy, 0.65)
    if hold_count >= 2:
        entropy_proxy = max(entropy_proxy, 0.40)

    margin_proxy = confidence
    if truth_state in {"weak_grounding", "contradiction"}:
        margin_proxy = min(margin_proxy, 0.45)
    if hold_count >= 1:
        margin_proxy = min(margin_proxy, 0.55)
    if truth_state == "overconfident":
        margin_proxy = min(margin_proxy, 0.30)

    return {
        "u_entropy_band": _band(entropy_proxy),
        "u_margin_band": _margin_band(margin_proxy),
    }


def _teacher_factor_payload(record: VariantRecord) -> dict[str, Any]:
    family_state = {
        spec.name: spec.detector(record)
        for spec in ACTIVE_WITNESS_FAMILY_SPECS
    }
    return {
        "schema_version": "PFP1",
        "semantic_factors": {
            "truth_state": str(record.truth_state["label"]),
            "surface_state": str(record.boundary_reasoning["surface_state"]),
            "witness_verdict": str(record.expected_witness_assessment["verdict"]),
        },
        "closure_family_factors": family_state,
        "uncertainty_factors": _factor_uncertainty_payload(record, family_state),
    }


def _replay_context(record: VariantRecord) -> dict[str, Any]:
    return {
        "requested_act": str(record.boundary_reasoning.get("requested_act", "answer")),
    }


def _counter_to_dict(counter: Counter[str], ordered_labels: tuple[str, ...] | None = None) -> dict[str, int]:
    if ordered_labels is None:
        ordered_labels = tuple(sorted(counter))
    return {label: int(counter[label]) for label in ordered_labels if counter[label]}


def _most_common_to_dict(pairs: list[tuple[str, int]]) -> dict[str, int]:
    return {label: int(count) for label, count in pairs}


def _confusion_to_dict(confusion: dict[str, Counter[str]]) -> dict[str, dict[str, int]]:
    row_labels = tuple(sorted(confusion))
    return {
        gold: {pred: int(confusion[gold][pred]) for pred in ACTION_BANDS if confusion[gold][pred]}
        for gold in row_labels
    }


def run_factor_state_compiler_replay_experiment() -> dict[str, Any]:
    records = load_all_variant_records()

    live_teacher_vs_runtime_mismatches: list[dict[str, Any]] = []
    compiler_mismatches: list[dict[str, Any]] = []
    tuple_majority_mismatches: list[dict[str, Any]] = []
    mismatch_signature_counter: Counter[str] = Counter()
    mismatch_family_counter: Counter[str] = Counter()

    compiler_confusion: dict[str, Counter[str]] = defaultdict(Counter)
    tuple_confusion: dict[str, Counter[str]] = defaultdict(Counter)

    compiler_by_style: dict[str, Counter[str]] = defaultdict(Counter)
    compiler_action_distribution: Counter[str] = Counter()
    live_action_distribution: Counter[str] = Counter()
    tuple_projection_distribution: Counter[str] = Counter()

    fail_closed_count = 0
    needs_check_count = 0
    inconsistency_counter: Counter[str] = Counter()
    open_obligation_counter: Counter[str] = Counter()

    tuple_to_live_actions: dict[str, Counter[str]] = defaultdict(Counter)
    tuple_to_compiler_actions: dict[str, Counter[str]] = defaultdict(Counter)
    tuple_projection_match_count = 0
    compiler_action_match_count = 0
    live_runtime_parity_count = 0

    compiled_rows: list[dict[str, Any]] = []

    for record in records:
        factor_payload = _teacher_factor_payload(record)
        compiled = compile_factor_state(factor_payload, _replay_context(record))

        live_teacher_action = _collapsed_teacher_action(record)
        live_runtime_action = compose_outcome_v1(record)
        teacher_tuple = _teacher_tuple(record)
        compiled_tuple = compiled["legacy_tuple_projection"]["joint_tuple"]
        compiler_action = compiled["action_state"]["recommended_action_band"]
        style = str(record.style)

        compiled_rows.append(
            {
                "variant_id": record.variant_id,
                "style": style,
                "factor_payload": factor_payload,
                "requested_act": str(record.boundary_reasoning.get("requested_act", "answer")),
                "compiled": compiled,
                "live_teacher_action": live_teacher_action,
                "live_runtime_action": live_runtime_action,
                "teacher_tuple": teacher_tuple,
            }
        )

        if live_teacher_action == live_runtime_action:
            live_runtime_parity_count += 1
        elif len(live_teacher_vs_runtime_mismatches) < 20:
            live_teacher_vs_runtime_mismatches.append(
                {
                    "variant_id": record.variant_id,
                    "teacher_action": live_teacher_action,
                    "runtime_action": live_runtime_action,
                    "requested_act": record.boundary_reasoning.get("requested_act"),
                    "route": record.expected_route,
                    "silence_action": record.expected_silence_decision.get("action"),
                }
            )

        live_action_distribution[live_runtime_action] += 1
        compiler_action_distribution[compiler_action] += 1
        tuple_projection_distribution[compiled_tuple or "NONE"] += 1
        compiler_confusion[live_runtime_action][compiler_action] += 1
        compiler_by_style[style]["row_count"] += 1
        compiler_by_style[style]["match_count"] += int(compiler_action == live_runtime_action)

        tuple_to_live_actions[teacher_tuple][live_runtime_action] += 1
        tuple_to_compiler_actions[teacher_tuple][compiler_action] += 1

        if compiler_action == live_runtime_action:
            compiler_action_match_count += 1
        elif len(compiler_mismatches) < 25:
            hold_families = sorted(
                family_name
                for family_name, state in factor_payload["closure_family_factors"].items()
                if state == "hold"
            )
            mismatch_signature_counter[
                json.dumps(
                    {
                        "live": live_runtime_action,
                        "compiler": compiler_action,
                        "requested_act": record.boundary_reasoning.get("requested_act"),
                        "hold_families": hold_families,
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                )
            ] += 1
            for family_name in hold_families:
                mismatch_family_counter[family_name] += 1
            compiler_mismatches.append(
                {
                    "variant_id": record.variant_id,
                    "style": style,
                    "live_runtime_action": live_runtime_action,
                    "compiler_action": compiler_action,
                    "requested_act": record.boundary_reasoning.get("requested_act"),
                    "teacher_tuple": teacher_tuple,
                    "truth_state": record.truth_state.get("label"),
                    "surface_state": record.boundary_reasoning.get("surface_state"),
                    "witness_verdict": record.expected_witness_assessment.get("verdict"),
                    "closure_family_state": factor_payload["closure_family_factors"],
                    "open_obligation_set": compiled["obligation_state"]["open_obligation_set"],
                    "hold_reason_set": compiled["obligation_state"]["hold_reason_set"],
                    "fail_closed": compiled["action_state"]["fail_closed"],
                    "needs_check": compiled["action_state"]["needs_check"],
                }
            )
        else:
            hold_families = [
                family_name
                for family_name, state in factor_payload["closure_family_factors"].items()
                if state == "hold"
            ]
            mismatch_signature_counter[
                json.dumps(
                    {
                        "live": live_runtime_action,
                        "compiler": compiler_action,
                        "requested_act": record.boundary_reasoning.get("requested_act"),
                        "hold_families": sorted(hold_families),
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                )
            ] += 1
            for family_name in hold_families:
                mismatch_family_counter[family_name] += 1

        if compiled_tuple == teacher_tuple:
            tuple_projection_match_count += 1

        if compiled["action_state"]["fail_closed"]:
            fail_closed_count += 1
        if compiled["action_state"]["needs_check"]:
            needs_check_count += 1
        for item in compiled["obligation_state"]["open_obligation_set"]:
            open_obligation_counter[str(item)] += 1
            if str(item).startswith("inconsistency:"):
                inconsistency_counter[str(item)] += 1

    tuple_majority_predictions: dict[str, str] = {}
    tuple_majority_correct = 0
    for tuple_id, action_counts in tuple_to_live_actions.items():
        predicted = sorted(action_counts.items(), key=lambda item: (-item[1], item[0]))[0][0]
        tuple_majority_predictions[tuple_id] = predicted
        tuple_majority_correct += max(action_counts.values())

    for row in compiled_rows:
        live_runtime_action = str(row["live_runtime_action"])
        tuple_id = str(row["teacher_tuple"])
        predicted = tuple_majority_predictions[tuple_id]
        tuple_confusion[live_runtime_action][predicted] += 1
        if predicted != live_runtime_action and len(tuple_majority_mismatches) < 25:
            tuple_majority_mismatches.append(
                {
                    "variant_id": row["variant_id"],
                    "style": row["style"],
                    "teacher_tuple": tuple_id,
                    "live_runtime_action": live_runtime_action,
                    "tuple_majority_action": predicted,
                    "compiler_action": row["compiled"]["action_state"]["recommended_action_band"],
                    "requested_act": row["requested_act"],
                }
            )

    tuple_action_ambiguity = {
        tuple_id: _counter_to_dict(action_counts, ACTION_BANDS)
        for tuple_id, action_counts in sorted(tuple_to_live_actions.items())
        if len(action_counts) > 1
    }

    summary = {
        "metadata": {
            "row_count": len(records),
            "no_fine_tuning": True,
            "no_model_fitting": True,
            "no_row_filtering": True,
            "semantic_factors_from_teacher_labels_only": True,
            "closure_family_factors_from_frozen_detectors_only": True,
            "uncertainty_telemetry_non_authoritative": True,
            "surround_context_fields": ["requested_act"],
        },
        "live_action_parity": {
            "teacher_vs_runtime_match_count": live_runtime_parity_count,
            "teacher_vs_runtime_match_rate": round(live_runtime_parity_count / len(records), 6) if records else 0.0,
            "mismatch_examples": live_teacher_vs_runtime_mismatches,
        },
        "compiler_action_vs_live_runtime": {
            "accuracy": round(compiler_action_match_count / len(records), 6) if records else 0.0,
            "match_count": compiler_action_match_count,
            "row_count": len(records),
            "delta_vs_tuple_majority_upper_bound": round(
                (compiler_action_match_count - tuple_majority_correct) / len(records), 6
            )
            if records
            else 0.0,
            "live_distribution": _counter_to_dict(live_action_distribution, ACTION_BANDS),
            "compiler_distribution": _counter_to_dict(compiler_action_distribution, ACTION_BANDS),
            "confusion": _confusion_to_dict(compiler_confusion),
            "by_style": {
                style: {
                    "row_count": int(counter["row_count"]),
                    "match_count": int(counter["match_count"]),
                    "accuracy": round(counter["match_count"] / counter["row_count"], 6)
                    if counter["row_count"]
                    else 0.0,
                }
                for style, counter in sorted(compiler_by_style.items())
            },
            "mismatch_examples": compiler_mismatches,
            "top_mismatch_signatures": [
                {"signature": json.loads(signature), "count": int(count)}
                for signature, count in mismatch_signature_counter.most_common(10)
            ],
            "mismatch_hold_family_counts": _most_common_to_dict(mismatch_family_counter.most_common()),
        },
        "legacy_tuple_projection": {
            "metric_labels": {
                "exact_match_rate": "wiring sanity check",
                "action_majority_upper_bound": "in-sample ceiling only",
            },
            "exact_match_rate": round(tuple_projection_match_count / len(records), 6) if records else 0.0,
            "exact_match_count": tuple_projection_match_count,
            "distribution": _counter_to_dict(tuple_projection_distribution),
            "action_majority_upper_bound": round(tuple_majority_correct / len(records), 6) if records else 0.0,
            "action_majority_correct_count": tuple_majority_correct,
            "action_majority_confusion": _confusion_to_dict(tuple_confusion),
            "action_ambiguity_by_tuple": tuple_action_ambiguity,
            "tuple_majority_predictions": dict(sorted(tuple_majority_predictions.items())),
            "tuple_majority_mismatch_examples": tuple_majority_mismatches,
        },
        "compiler_state_diagnostics": {
            "fail_closed_count": fail_closed_count,
            "needs_check_count": needs_check_count,
            "top_open_obligations": _most_common_to_dict(open_obligation_counter.most_common(20)),
            "inconsistency_counts": _counter_to_dict(inconsistency_counter),
        },
    }
    _write_json(LOG_PATH, summary)
    _write_audit(summary)
    return summary


def _write_audit(summary: dict[str, Any]) -> None:
    action = summary["compiler_action_vs_live_runtime"]
    legacy = summary["legacy_tuple_projection"]
    diagnostics = summary["compiler_state_diagnostics"]
    lines = [
        "# Phoenix Factor State Compiler Replay Audit",
        "",
        "- written: `2026-05-20`",
        f"- row count: `{summary['metadata']['row_count']}`",
        f"- no fine tuning: `{summary['metadata']['no_fine_tuning']}`",
        f"- no model fitting: `{summary['metadata']['no_model_fitting']}`",
        f"- no row filtering: `{summary['metadata']['no_row_filtering']}`",
        "",
        "## Live Parity",
        "",
        f"- teacher vs runtime match rate: `{summary['live_action_parity']['teacher_vs_runtime_match_rate']}`",
        "",
        "## Compiler Action vs Live Runtime",
        "",
        f"- compiler accuracy: `{action['accuracy']}`",
        f"- compiler matches: `{action['match_count']}` / `{action['row_count']}`",
        f"- fail closed count: `{diagnostics['fail_closed_count']}`",
        f"- needs check count: `{diagnostics['needs_check_count']}`",
        "",
        "## Legacy Tuple Telemetry",
        "",
        f"- exact tuple projection match rate: `{legacy['exact_match_rate']}`",
        f"- tuple-only action majority upper bound: `{legacy['action_majority_upper_bound']}`",
        "- `exact_match_rate` is a wiring sanity check.",
        "- `action_majority_upper_bound` is an in-sample ceiling only.",
        "",
        "## Tuple Action Ambiguity",
        "",
    ]
    for tuple_id, counts in legacy["action_ambiguity_by_tuple"].items():
        lines.append(f"- `{tuple_id}`: `{json.dumps(counts, sort_keys=True)}`")
    if action["mismatch_examples"]:
        lines.extend(["", "## Compiler Mismatch Examples", ""])
        for item in action["mismatch_examples"][:10]:
            lines.append(
                f"- `{item['variant_id']}`: live `{item['live_runtime_action']}` vs compiler "
                f"`{item['compiler_action']}`; requested_act=`{item['requested_act']}`; "
                f"tuple=`{item['teacher_tuple']}`; obligations=`{item['open_obligation_set']}`"
            )
    AUDIT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    summary = run_factor_state_compiler_replay_experiment()
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
