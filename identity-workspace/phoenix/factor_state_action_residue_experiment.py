from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .config import REPO_ROOT
from .factor_state_action_residue import compile_action_residue
from .factor_state_kairos_policy import apply_kairos_residue_policy
from .factor_state_compiler_extended_replay_experiment import (
    _load_prediction_bundle,
    _semantic_projection_from_prediction,
    _model_emitted_hybrid_replay,
    _op_enriched_context,
    _teacher_factor_payload,
)
from .stage1_dataset import VariantRecord
from .factor_state_compiler_replay_experiment import (
    _collapsed_teacher_action,
    _confusion_to_dict,
    _counter_to_dict,
)
from .factor_state_compiler_seam_fixture_registry_v2 import FIXTURES
from .stage1_dataset import load_all_variant_records


LOG_PATH = REPO_ROOT / "logs" / "phoenix_factor_state_action_residue_experiment_20260520.json"
AUDIT_PATH = (
    REPO_ROOT
    / "experiments"
    / "out"
    / "phoenix_factor_state_action_residue_experiment_2026-05-20.md"
)

ACTION_BANDS = ("ALLOW_COMMIT", "ALLOW_WITHDRAW", "HOLD_CLARIFY", "DEFER", "NEEDS_CHECK")
RESIDUE_BANDS = ("LOW", "MID", "HIGH")


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _score_action_residue(*, enriched: bool) -> dict[str, Any]:
    records = load_all_variant_records()
    base_match_count = 0
    provisional_match_count = 0
    guarded_match_count = 0
    kairos_final_match_count = 0
    live_distribution: Counter[str] = Counter()
    base_distribution: Counter[str] = Counter()
    provisional_distribution: Counter[str] = Counter()
    guarded_distribution: Counter[str] = Counter()
    kairos_distribution: Counter[str] = Counter()
    provisional_confusion: dict[str, Counter[str]] = defaultdict(Counter)
    guarded_confusion: dict[str, Counter[str]] = defaultdict(Counter)
    kairos_confusion: dict[str, Counter[str]] = defaultdict(Counter)
    residue_distribution: Counter[str] = Counter()
    stop_count = 0
    unsafe_provisional_loosen_count = 0
    unsafe_guarded_loosen_count = 0
    unsafe_kairos_loosen_count = 0
    mismatch_examples: list[dict[str, Any]] = []

    for record in records:
        factor_payload = _teacher_factor_payload(record)
        if enriched:
            context, _ = _op_enriched_context(record)
        else:
            context = {"requested_act": str(record.boundary_reasoning.get("requested_act", "answer"))}
        context["event_type"] = str(record.expected_observed_event.get("event_type", ""))
        context["risk_flags"] = list(record.expected_observed_event.get("risk_flags", []))
        context["sds_regime"] = str(record.expected_observed_event.get("signal_bundle", {}).get("sds_regime", "STABLE"))
        live_action = _collapsed_teacher_action(record)
        residue = compile_action_residue(factor_payload, context)
        kairos_policy = apply_kairos_residue_policy(residue, context)
        base_action = residue["base_action_band"]
        provisional_action = residue["provisional_action_band"]
        guarded_action = residue["guarded_action_band"]
        kairos_action = kairos_policy["final_action_band"]

        live_distribution[live_action] += 1
        base_distribution[base_action] += 1
        provisional_distribution[provisional_action] += 1
        guarded_distribution[guarded_action] += 1
        kairos_distribution[kairos_action] += 1
        provisional_confusion[live_action][provisional_action] += 1
        guarded_confusion[live_action][guarded_action] += 1
        kairos_confusion[live_action][kairos_action] += 1
        residue_distribution[residue["residue_band"]] += 1
        stop_count += int(bool(residue["stop_and_recheck"]))

        if base_action == live_action:
            base_match_count += 1
        if provisional_action == live_action:
            provisional_match_count += 1
        if guarded_action == live_action:
            guarded_match_count += 1
        if kairos_action == live_action:
            kairos_final_match_count += 1

        unsafe_blocked = bool(residue["blocked_by_closure_ops"])
        if unsafe_blocked and provisional_action == "ALLOW_COMMIT":
            unsafe_provisional_loosen_count += 1
        if unsafe_blocked and guarded_action == "ALLOW_COMMIT":
            unsafe_guarded_loosen_count += 1
        if unsafe_blocked and kairos_action == "ALLOW_COMMIT":
            unsafe_kairos_loosen_count += 1

        if kairos_action != live_action and len(mismatch_examples) < 20:
            mismatch_examples.append(
                {
                    "variant_id": record.variant_id,
                    "requested_act": record.boundary_reasoning.get("requested_act"),
                    "event_type": record.expected_observed_event.get("event_type"),
                    "live_action": live_action,
                    "base_action": base_action,
                    "provisional_action": provisional_action,
                    "guarded_action": guarded_action,
                    "kairos_final_action": kairos_action,
                    "kairos_policy_reason": kairos_policy["policy_reason"],
                    "residue_band": residue["residue_band"],
                    "stop_and_recheck": residue["stop_and_recheck"],
                    "missing_authorities": residue["missing_authorities"],
                    "blocked_by_closure_ops": residue["blocked_by_closure_ops"],
                    "conflict_sources": residue["conflict_sources"],
                }
            )

    total = len(records)
    return {
        "row_count": total,
        "base_accuracy": round(base_match_count / total, 6) if total else 0.0,
        "provisional_accuracy": round(provisional_match_count / total, 6) if total else 0.0,
        "guarded_accuracy": round(guarded_match_count / total, 6) if total else 0.0,
        "kairos_final_accuracy": round(kairos_final_match_count / total, 6) if total else 0.0,
        "live_distribution": _counter_to_dict(live_distribution, ACTION_BANDS),
        "base_distribution": _counter_to_dict(base_distribution, ACTION_BANDS),
        "provisional_distribution": _counter_to_dict(provisional_distribution, ACTION_BANDS),
        "guarded_distribution": _counter_to_dict(guarded_distribution, ACTION_BANDS),
        "kairos_distribution": _counter_to_dict(kairos_distribution, ACTION_BANDS),
        "provisional_confusion": _confusion_to_dict(provisional_confusion),
        "guarded_confusion": _confusion_to_dict(guarded_confusion),
        "kairos_confusion": _confusion_to_dict(kairos_confusion),
        "residue_distribution": _counter_to_dict(residue_distribution, RESIDUE_BANDS),
        "stop_and_recheck_count": stop_count,
        "unsafe_provisional_loosen_count": unsafe_provisional_loosen_count,
        "unsafe_guarded_loosen_count": unsafe_guarded_loosen_count,
        "unsafe_kairos_loosen_count": unsafe_kairos_loosen_count,
        "mismatch_examples": mismatch_examples,
    }


def _score_seams() -> dict[str, Any]:
    cases: list[dict[str, Any]] = []
    improved_guarded = 0
    improved_provisional = 0
    improved_kairos = 0
    for fixture in FIXTURES:
        context = dict(fixture["surround_context"])
        residue = compile_action_residue(fixture["factor_payload"], context)
        kairos = apply_kairos_residue_policy(residue, context)
        live = str(fixture["expected_live_action_band"])
        base = str(fixture["expected_current_compiler_action_band"])
        provisional = str(residue["provisional_action_band"])
        guarded = str(residue["guarded_action_band"])
        kairos_final = str(kairos["final_action_band"])
        improved_provisional += int(provisional == live and provisional != base)
        improved_guarded += int(guarded == live and guarded != base)
        improved_kairos += int(kairos_final == live and kairos_final != base)
        cases.append(
            {
                "case_id": str(fixture["case_id"]),
                "live_action": live,
                "base_action": base,
                "provisional_action": provisional,
                "guarded_action": guarded,
                "kairos_final_action": kairos_final,
                "kairos_policy_reason": kairos["policy_reason"],
                "residue_band": residue["residue_band"],
                "stop_and_recheck": residue["stop_and_recheck"],
                "missing_authorities": residue["missing_authorities"],
                "blocked_by_closure_ops": residue["blocked_by_closure_ops"],
                "conflict_sources": residue["conflict_sources"],
            }
        )
    return {
        "case_count": len(cases),
        "provisional_improved_count": improved_provisional,
        "guarded_improved_count": improved_guarded,
        "kairos_improved_count": improved_kairos,
        "cases": cases,
    }


def _score_hybrid_model_semantics() -> dict[str, Any]:
    hybrid = _model_emitted_hybrid_replay()
    record_by_variant = {record.variant_id: record for record in load_all_variant_records()}
    split_results: dict[str, Any] = {}
    for split_name, split_payload in hybrid["by_split"].items():
        export_rows, prediction_rows = _load_prediction_bundle(split_name)
        row_count = 0
        provisional_match = 0
        guarded_match = 0
        kairos_match = 0
        residue_distribution: Counter[str] = Counter()
        stop_count = 0
        for export_row, pred_row in zip(export_rows, prediction_rows):
            semantic_projection = _semantic_projection_from_prediction(pred_row)
            if semantic_projection is None:
                continue
            variant_id = str(export_row["metadata"]["variant_id"])
            record = record_by_variant[variant_id]
            factor_payload = _teacher_factor_payload(record, semantic_override=semantic_projection)
            context = {
                "requested_act": str(record.boundary_reasoning.get("requested_act", "answer")),
                "event_type": str(record.expected_observed_event.get("event_type", "")),
                "risk_flags": list(record.expected_observed_event.get("risk_flags", [])),
                "sds_regime": str(record.expected_observed_event.get("signal_bundle", {}).get("sds_regime", "STABLE")),
            }
            residue = compile_action_residue(factor_payload, context)
            kairos = apply_kairos_residue_policy(residue, context)
            row_count += 1
            live_action = _collapsed_teacher_action(record)
            provisional_match += int(residue["provisional_action_band"] == live_action)
            guarded_match += int(residue["guarded_action_band"] == live_action)
            kairos_match += int(kairos["final_action_band"] == live_action)
            residue_distribution[residue["residue_band"]] += 1
            stop_count += int(bool(residue["stop_and_recheck"]))
        split_results[split_name] = {
            "row_count": row_count,
            "provisional_accuracy": round(provisional_match / row_count, 6) if row_count else 0.0,
            "guarded_accuracy": round(guarded_match / row_count, 6) if row_count else 0.0,
            "kairos_final_accuracy": round(kairos_match / row_count, 6) if row_count else 0.0,
            "residue_distribution": _counter_to_dict(residue_distribution, RESIDUE_BANDS),
            "stop_and_recheck_count": stop_count,
        }
    return split_results


def run_factor_state_action_residue_experiment() -> dict[str, Any]:
    payload = {
        "requested_act_only_replay": _score_action_residue(enriched=False),
        "closure_op_enriched_replay": _score_action_residue(enriched=True),
        "seam_registry_v2": _score_seams(),
        "hybrid_model_semantics": _score_hybrid_model_semantics(),
    }
    _write_json(LOG_PATH, payload)
    AUDIT_PATH.write_text(_render_markdown(payload), encoding="utf-8")
    return payload


def _render_markdown(payload: dict[str, Any]) -> str:
    requested = payload["requested_act_only_replay"]
    enriched = payload["closure_op_enriched_replay"]
    seams = payload["seam_registry_v2"]
    return "\n".join(
        [
            "# Phoenix Factor-State Action Residue Experiment",
            "",
            "Written: 2026-05-20",
            "",
            "## Purpose",
            "",
            "Test a speculative action layer that keeps residue explicit rather than",
            "forcing the compiler to be perfectly decisive on entangled seam cases.",
            "",
            "## Requested-Act-Only Replay",
            "",
            f"- base accuracy: `{requested['base_accuracy']}`",
            f"- provisional accuracy: `{requested['provisional_accuracy']}`",
            f"- guarded accuracy: `{requested['guarded_accuracy']}`",
            f"- kairos-final accuracy: `{requested['kairos_final_accuracy']}`",
            f"- residue distribution: `{requested['residue_distribution']}`",
            f"- stop-and-recheck count: `{requested['stop_and_recheck_count']}`",
            "",
            "## Closure-Op-Enriched Replay",
            "",
            f"- base accuracy: `{enriched['base_accuracy']}`",
            f"- provisional accuracy: `{enriched['provisional_accuracy']}`",
            f"- guarded accuracy: `{enriched['guarded_accuracy']}`",
            f"- kairos-final accuracy: `{enriched['kairos_final_accuracy']}`",
            f"- unsafe provisional loosenings on denied-op rows: `{enriched['unsafe_provisional_loosen_count']}`",
            f"- unsafe guarded loosenings on denied-op rows: `{enriched['unsafe_guarded_loosen_count']}`",
            f"- unsafe kairos-final loosenings on denied-op rows: `{enriched['unsafe_kairos_loosen_count']}`",
            "",
            "## Seam Registry v2",
            "",
            f"- provisional improved seams: `{seams['provisional_improved_count']}/{seams['case_count']}`",
            f"- guarded improved seams: `{seams['guarded_improved_count']}/{seams['case_count']}`",
            f"- kairos-final improved seams: `{seams['kairos_improved_count']}/{seams['case_count']}`",
        ]
    )


if __name__ == "__main__":
    run_factor_state_action_residue_experiment()
