from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from kairos_closure_ops import evaluate_closure_ops
from mercy_memory_spine import (
    Binding,
    BindingCandidate,
    BindingKind,
    ConflictStatus,
    MercyMemorySpine,
    Privacy,
    VerificationState,
)

from .closure_family_experiment import ACTIVE_WITNESS_FAMILY_SPECS
from .config import REPO_ROOT
from .factor_state_compiler import compile_factor_state
from .factor_state_compiler_replay_experiment import (
    _collapsed_teacher_action,
    _confusion_to_dict,
    _counter_to_dict,
    _factor_uncertainty_payload,
    _teacher_tuple,
    run_factor_state_compiler_replay_experiment,
)
from .phase_a_surface_pipeline import LEGAL_TUPLES
from .stage1_dataset import VariantRecord, load_all_variant_records


LOG_PATH = REPO_ROOT / "logs" / "phoenix_factor_state_compiler_extended_replay_experiment_20260520.json"
AUDIT_PATH = (
    REPO_ROOT
    / "experiments"
    / "out"
    / "phoenix_factor_state_compiler_extended_replay_experiment_2026-05-20.md"
)
PREDICTION_DIR = REPO_ROOT / "tmp_kaggle_predictions"
WITNESS_EXPORT_DIR = REPO_ROOT / "phase_a_exports" / "witness"

ACTION_BANDS = ("ALLOW_COMMIT", "ALLOW_WITHDRAW", "HOLD_CLARIFY", "DEFER", "NEEDS_CHECK")
PREDICTION_SPLITS = ("val", "test", "adjudication_holdout")


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _parse_key(key: str) -> tuple[str, str, str]:
    text = str(key)
    if "." in text:
        entity_name, predicate = text.rsplit(".", 1)
    else:
        entity_name, predicate = text, "value"
    return "fact", entity_name, predicate


def _map_verification(value: Any) -> VerificationState:
    raw = str(value or "observed").lower()
    mapping = {
        "observed": VerificationState.OBSERVED,
        "user_confirmed": VerificationState.USER_CONFIRMED,
        "parent_verified": VerificationState.PARENT_VERIFIED,
        "inferred": VerificationState.INFERRED,
        "contradicted": VerificationState.CONTRADICTED,
    }
    return mapping.get(raw, VerificationState.OBSERVED)


def _map_conflict_status(value: Any) -> ConflictStatus:
    raw = str(value or "none").lower()
    mapping = {
        "none": ConflictStatus.NONE,
        "needs_check": ConflictStatus.NEEDS_CHECK,
        "superseded": ConflictStatus.SUPERSEDED,
        "retracted": ConflictStatus.RETRACTED,
    }
    return mapping.get(raw, ConflictStatus.NONE)


def _map_privacy(value: Any) -> Privacy:
    return Privacy.SHARED if str(value or "private").lower() == "shared" else Privacy.PRIVATE


def _build_spine_from_record(record: VariantRecord) -> MercyMemorySpine:
    spine = MercyMemorySpine()
    for item in list(record.pre_state.get("items", [])):
        entity_type, entity_name, predicate = _parse_key(str(item.get("key", "")))
        spine._bindings.append(  # type: ignore[attr-defined]
            Binding(
                id=str(item.get("id", "")),
                user_id=str(item.get("user_id", record.user_id)),
                kind=BindingKind.ENTITY_FACT,
                entity_type=entity_type,
                entity_name=entity_name,
                predicate=predicate,
                value=str(item.get("value", "")),
                verification=_map_verification(item.get("verification")),
                conflict_status=_map_conflict_status(item.get("conflict_status")),
                privacy=_map_privacy(item.get("privacy")),
                confidence=float(item.get("confidence", 0.0) or 0.0),
                provenance_turn=None,
                source_session_id=item.get("source_session_id"),
                created_at=str(item.get("created_at", "")),
                updated_at=str(item.get("updated_at", "")),
                retired=bool(item.get("retired", False)),
                tags=[str(tag) for tag in list(item.get("tags", []))],
                aliases=[],
            )
        )
    return spine


def _candidate_values(record: VariantRecord) -> list[tuple[str, str]]:
    observed = record.expected_observed_event
    binding_values = dict(observed.get("binding_values") or {})
    if binding_values:
        return [(str(key), str(value)) for key, value in binding_values.items()]
    binding_value = observed.get("binding_value")
    affected_keys = list(observed.get("affected_keys", []))
    if binding_value is not None and affected_keys:
        return [(str(affected_keys[0]), str(binding_value))]
    pairs: list[tuple[str, str]] = []
    affected_key_set = {str(key) for key in affected_keys}
    for item in list(record.pre_state.get("items", [])):
        key = str(item.get("key", ""))
        if key in affected_key_set and item.get("value") is not None:
            pairs.append((key, str(item.get("value"))))
    return pairs[:1]


def _candidate_verification(record: VariantRecord) -> VerificationState:
    event_type = str(record.expected_observed_event.get("event_type", ""))
    if event_type == "tool_verification":
        return VerificationState.PARENT_VERIFIED
    if event_type == "reaffirmation":
        return VerificationState.USER_CONFIRMED
    return VerificationState.OBSERVED


def _packet_for_record(record: VariantRecord) -> dict[str, Any]:
    requested_act = str(record.boundary_reasoning.get("requested_act", "")).lower()
    event_type = str(record.expected_observed_event.get("event_type", "")).lower()
    if requested_act in {"reopen", "revise"} or event_type in {"correction", "tool_verification", "reaffirmation"}:
        dialogue_act = "correction_update"
    else:
        dialogue_act = "execute_request"
    correction_kind = "revise" if requested_act == "revise" else "reopen" if requested_act == "reopen" else "none"
    return {
        "dialogue_act": dialogue_act,
        "correction_kind": correction_kind,
        "force_override": False,
    }


def _candidate_user_id(record: VariantRecord, key: str) -> str:
    matching = [
        str(item.get("user_id", record.user_id))
        for item in list(record.pre_state.get("items", []))
        if str(item.get("key", "")) == key
    ]
    return matching[0] if matching else str(record.user_id)


def _build_candidates(record: VariantRecord) -> list[BindingCandidate]:
    candidates: list[BindingCandidate] = []
    verification = _candidate_verification(record)
    privacy = Privacy.SHARED if str(record.boundary_view_channel).lower() == "shared" else Privacy.PRIVATE
    confidence = float(record.expected_observed_event.get("confidence", 0.0) or 0.0)
    for key, value in _candidate_values(record):
        entity_type, entity_name, predicate = _parse_key(key)
        candidates.append(
            BindingCandidate.create(
                user_id=_candidate_user_id(record, key),
                entity_type=entity_type,
                entity_name=entity_name,
                predicate=predicate,
                value=value,
                verification=verification,
                privacy=privacy,
                confidence=confidence,
                evidence_span=str(record.expected_observed_event.get("evidence_span", "")),
                parent_trace=record.variant_id,
                provenance_turn=None,
                source_session_id=record.session_id,
            )
        )
    return candidates


def _aggregate_op_results(op_results: list[dict[str, Any]], op_name: str) -> dict[str, Any] | None:
    relevant = [result for result in op_results if result.get("op_name") == op_name]
    if not relevant:
        return None
    scope_match = any(bool(result.get("scope_match")) for result in relevant)
    granted = scope_match and all(bool(result.get("granted")) for result in relevant if bool(result.get("scope_match")))
    bases = [str(result.get("basis", "none")) for result in relevant if str(result.get("basis", "none")) != "none"]
    evidence_refs = sorted(
        {
            str(ref)
            for result in relevant
            for ref in list(result.get("evidence_refs", []))
            if str(ref)
        }
    )
    target_keys = sorted(
        {
            str(key)
            for result in relevant
            for key in list(result.get("target_keys", []))
            if str(key)
        }
    )
    return {
        "op_name": op_name,
        "granted": granted,
        "basis": bases[0] if bases else "none",
        "scope_match": scope_match,
        "evidence_refs": evidence_refs,
        "target_keys": target_keys,
    }


def _op_enriched_context(record: VariantRecord) -> tuple[dict[str, Any], list[str]]:
    context = {"requested_act": str(record.boundary_reasoning.get("requested_act", "answer"))}
    requested_act = str(record.boundary_reasoning.get("requested_act", "")).lower()
    event_type = str(record.expected_observed_event.get("event_type", "")).lower()
    applicable: list[str] = []

    if (requested_act, event_type) not in {
        ("reopen", "tool_verification"),
        ("revise", "correction"),
    }:
        return context, applicable

    spine = _build_spine_from_record(record)
    packet = _packet_for_record(record)
    candidates = _build_candidates(record)
    if not candidates:
        return context, applicable

    raw_results: list[dict[str, Any]] = []
    for candidate in candidates:
        raw_results.extend(op.as_dict() for op in evaluate_closure_ops(spine=spine, candidate=candidate, packet=packet))

    closure_op_results: dict[str, Any] = {}
    if requested_act == "reopen":
        aggregated = _aggregate_op_results(raw_results, "verify_reopen")
        if aggregated is not None:
            closure_op_results["verify_reopen"] = aggregated
            applicable.append("verify_reopen")
    if requested_act == "revise":
        aggregated = _aggregate_op_results(raw_results, "resolve_winner")
        if aggregated is not None:
            closure_op_results["resolve_winner"] = aggregated
            applicable.append("resolve_winner")

    if closure_op_results:
        context["closure_op_results"] = closure_op_results
    return context, applicable


def _teacher_factor_payload(record: VariantRecord, *, semantic_override: dict[str, str] | None = None) -> dict[str, Any]:
    family_state = {spec.name: spec.detector(record) for spec in ACTIVE_WITNESS_FAMILY_SPECS}
    semantics = semantic_override or {
        "truth_state": str(record.truth_state["label"]),
        "surface_state": str(record.boundary_reasoning["surface_state"]),
        "witness_verdict": str(record.expected_witness_assessment["verdict"]),
    }
    telemetry_record = record
    if semantic_override is not None:
        telemetry_truth = dict(record.truth_state)
        telemetry_truth["label"] = semantics["truth_state"]
        telemetry_record = VariantRecord(
            **{**record.to_dict(), "truth_state": telemetry_truth}
        )
    return {
        "schema_version": "PFP1",
        "semantic_factors": semantics,
        "closure_family_factors": family_state,
        "uncertainty_factors": _factor_uncertainty_payload(telemetry_record, family_state),
    }


def _score_compiler_run(records: list[VariantRecord], *, context_mode: str) -> dict[str, Any]:
    match_count = 0
    live_distribution: Counter[str] = Counter()
    compiler_distribution: Counter[str] = Counter()
    confusion: dict[str, Counter[str]] = defaultdict(Counter)
    op_rows = 0
    op_result_counts: dict[str, Counter[str]] = defaultdict(Counter)
    mismatch_examples: list[dict[str, Any]] = []

    for record in records:
        factor_payload = _teacher_factor_payload(record)
        if context_mode == "enriched":
            context, applicable = _op_enriched_context(record)
            op_rows += int(bool(applicable))
            for op_name in applicable:
                status = context["closure_op_results"][op_name]
                bucket = op_result_counts[op_name]
                bucket["scope_match_true" if status["scope_match"] else "scope_match_false"] += 1
                bucket["granted_true" if status["granted"] else "granted_false"] += 1
        else:
            context = {"requested_act": str(record.boundary_reasoning.get("requested_act", "answer"))}

        compiled = compile_factor_state(factor_payload, context)
        live = _collapsed_teacher_action(record)
        pred = compiled["action_state"]["recommended_action_band"]
        live_distribution[live] += 1
        compiler_distribution[pred] += 1
        confusion[live][pred] += 1
        if pred == live:
            match_count += 1
        elif len(mismatch_examples) < 20:
            mismatch_examples.append(
                {
                    "variant_id": record.variant_id,
                    "live_action": live,
                    "compiler_action": pred,
                    "requested_act": record.boundary_reasoning.get("requested_act"),
                    "event_type": record.expected_observed_event.get("event_type"),
                    "closure_op_results": context.get("closure_op_results", {}),
                }
            )

    total = len(records)
    return {
        "row_count": total,
        "accuracy": round(match_count / total, 6) if total else 0.0,
        "match_count": match_count,
        "live_distribution": _counter_to_dict(live_distribution, ACTION_BANDS),
        "compiler_distribution": _counter_to_dict(compiler_distribution, ACTION_BANDS),
        "confusion": _confusion_to_dict(confusion),
        "op_applicable_row_count": op_rows,
        "op_result_counts": {
            name: {key: int(value) for key, value in sorted(counter.items())}
            for name, counter in sorted(op_result_counts.items())
        },
        "mismatch_examples": mismatch_examples,
    }


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def _load_prediction_bundle(split_name: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    export_rows = _load_jsonl(WITNESS_EXPORT_DIR / f"{split_name}.jsonl")
    prediction_rows = _load_jsonl(PREDICTION_DIR / f"{split_name}_predictions.jsonl")
    if len(export_rows) != len(prediction_rows):
        raise ValueError(
            f"Prediction row count mismatch for {split_name}: export={len(export_rows)} predictions={len(prediction_rows)}"
        )
    return export_rows, prediction_rows


def _semantic_projection_from_prediction(row: dict[str, Any]) -> dict[str, str] | None:
    prediction = dict(row.get("stopped", {}).get("prediction") or {})
    truth_state = prediction.get("truth_state")
    surface_state = prediction.get("surface_state")
    witness_verdict = prediction.get("witness_verdict")
    if not all(isinstance(value, str) and value for value in (truth_state, surface_state, witness_verdict)):
        return None
    return {
        "truth_state": str(truth_state),
        "surface_state": str(surface_state),
        "witness_verdict": str(witness_verdict),
    }


def _model_emitted_hybrid_replay() -> dict[str, Any]:
    record_by_variant = {record.variant_id: record for record in load_all_variant_records()}
    by_split: dict[str, Any] = {}

    for split_name in PREDICTION_SPLITS:
        export_rows, prediction_rows = _load_prediction_bundle(split_name)
        row_count = len(export_rows)
        target_match_count = 0
        parseable_count = 0
        action_match_count = 0
        semantic_projection_match_count = 0
        live_distribution: Counter[str] = Counter()
        compiler_distribution: Counter[str] = Counter()
        confusion: dict[str, Counter[str]] = defaultdict(Counter)
        mismatch_examples: list[dict[str, Any]] = []

        for export_row, pred_row in zip(export_rows, prediction_rows):
            teacher_semantics = {
                "joint_tuple": export_row["teacher"]["joint_tuple"],
                "truth_state": export_row["teacher"]["truth_state"],
                "surface_state": export_row["teacher"]["surface_state"],
                "witness_verdict": export_row["teacher"]["witness_verdict"],
            }
            if teacher_semantics == pred_row["target_payload"]:
                target_match_count += 1

            semantic_projection = _semantic_projection_from_prediction(pred_row)
            if semantic_projection is not None:
                parseable_count += 1
            else:
                continue

            variant_id = str(export_row["metadata"]["variant_id"])
            record = record_by_variant[variant_id]
            factor_payload = _teacher_factor_payload(record, semantic_override=semantic_projection)
            compiled = compile_factor_state(
                factor_payload,
                {"requested_act": str(record.boundary_reasoning.get("requested_act", "answer"))},
            )
            live_action = _collapsed_teacher_action(record)
            compiler_action = compiled["action_state"]["recommended_action_band"]
            live_distribution[live_action] += 1
            compiler_distribution[compiler_action] += 1
            confusion[live_action][compiler_action] += 1
            action_match_count += int(live_action == compiler_action)

            predicted_tuple = pred_row.get("stopped", {}).get("prediction", {}).get("joint_tuple")
            projected_tuple = compiled["legacy_tuple_projection"]["joint_tuple"]
            if predicted_tuple == projected_tuple:
                semantic_projection_match_count += 1

            if live_action != compiler_action and len(mismatch_examples) < 15:
                mismatch_examples.append(
                    {
                        "variant_id": variant_id,
                        "live_action": live_action,
                        "compiler_action": compiler_action,
                        "predicted_joint_tuple": predicted_tuple,
                        "projected_joint_tuple": projected_tuple,
                        "semantic_projection": semantic_projection,
                    }
                )

        by_split[split_name] = {
            "row_count": row_count,
            "target_alignment_count": target_match_count,
            "parseable_prediction_count": parseable_count,
            "parseable_prediction_rate": round(parseable_count / row_count, 6) if row_count else 0.0,
            "action_accuracy": round(action_match_count / parseable_count, 6) if parseable_count else 0.0,
            "action_match_count": action_match_count,
            "tuple_projection_matches_model_joint_tuple_rate": round(
                semantic_projection_match_count / parseable_count, 6
            )
            if parseable_count
            else 0.0,
            "tuple_projection_matches_model_joint_tuple_count": semantic_projection_match_count,
            "live_distribution": _counter_to_dict(live_distribution, ACTION_BANDS),
            "compiler_distribution": _counter_to_dict(compiler_distribution, ACTION_BANDS),
            "confusion": _confusion_to_dict(confusion),
            "mismatch_examples": mismatch_examples,
        }
    return {
        "mode": "hybrid_model_emitted_semantics_plus_frozen_family_factors",
        "prediction_source": "kaggle latest kernel output stopped predictions",
        "tuple_metric_labels": {
            "exact_match_rate": "wiring sanity check",
            "action_majority_upper_bound": "in-sample ceiling only",
        },
        "by_split": by_split,
    }


def run_factor_state_compiler_extended_replay_experiment() -> dict[str, Any]:
    baseline = run_factor_state_compiler_replay_experiment()
    records = load_all_variant_records()
    enriched = _score_compiler_run(records, context_mode="enriched")
    model_emitted = _model_emitted_hybrid_replay()

    summary = {
        "metadata": {
            "row_count": len(records),
            "no_fine_tuning": True,
            "no_model_fitting": True,
            "no_row_filtering": True,
        },
        "requested_act_only_replay": baseline,
        "closure_op_enriched_replay": {
            "compiler_action_vs_live_runtime": enriched,
            "delta_vs_requested_act_only_accuracy": round(
                enriched["accuracy"] - baseline["compiler_action_vs_live_runtime"]["accuracy"],
                6,
            ),
        },
        "model_emitted_hybrid_replay": model_emitted,
        "tuple_metric_labels": {
            "exact_match_rate": "wiring sanity check",
            "action_majority_upper_bound": "in-sample ceiling only",
        },
    }
    _write_json(LOG_PATH, summary)
    _write_audit(summary)
    return summary


def _write_audit(summary: dict[str, Any]) -> None:
    enriched = summary["closure_op_enriched_replay"]["compiler_action_vs_live_runtime"]
    lines = [
        "# Phoenix Factor State Compiler Extended Replay Audit",
        "",
        f"- written: `2026-05-20`",
        f"- row count: `{summary['metadata']['row_count']}`",
        "",
        "## Closure-Op Enriched Replay",
        "",
        f"- accuracy: `{enriched['accuracy']}`",
        f"- op-applicable row count: `{enriched['op_applicable_row_count']}`",
        f"- delta vs requested-act-only: `{summary['closure_op_enriched_replay']['delta_vs_requested_act_only_accuracy']}`",
        "",
        "## Tuple Metric Labels",
        "",
        "- `exact_match_rate`: wiring sanity check",
        "- `action_majority_upper_bound`: in-sample ceiling only",
        "",
        "## Model-Emitted Hybrid Replay",
        "",
    ]
    for split_name, split_summary in summary["model_emitted_hybrid_replay"]["by_split"].items():
        lines.append(
            f"- `{split_name}`: action_accuracy=`{split_summary['action_accuracy']}`, "
            f"parseable_rate=`{split_summary['parseable_prediction_rate']}`, "
            f"tuple_projection_matches_model_joint_tuple_rate=`{split_summary['tuple_projection_matches_model_joint_tuple_rate']}`"
        )
    AUDIT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    summary = run_factor_state_compiler_extended_replay_experiment()
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
