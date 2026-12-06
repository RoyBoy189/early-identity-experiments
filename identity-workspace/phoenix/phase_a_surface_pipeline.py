from __future__ import annotations

import argparse
import copy
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import mean
from typing import Any

from .config import REPO_ROOT
from .cross_layer_replay_experiment import run_cross_layer_replay_experiment
from .stage1_dataset import VariantRecord, load_all_variant_records
from .surface_compiler import (
    EXTERNAL_HANDOFF_SCHEMA_VERSION,
    INTRA_PHOENIX_SCHEMA_VERSION,
    WITNESS_SCHEMA_VERSION,
    compile_external_agent_handoff_surface,
    compile_intra_phoenix_surface,
    compile_witness_surface,
)
from .witness_baseline_prep import assign_split_records


EXPORT_ROOT = REPO_ROOT / "phase_a_exports"
WITNESS_EXPORT_DIR = EXPORT_ROOT / "witness"
HANDOFF_EXPORT_DIR = EXPORT_ROOT / "handoff"
SYNTHETIC_EXPORT_DIR = EXPORT_ROOT / "synthetic"
LOG_PATH = REPO_ROOT / "logs" / "phoenix_phase_a_surface_pipeline_20260520.json"
AUDIT_PATH = REPO_ROOT / "experiments" / "out" / "phoenix_phase_a_surface_pipeline_2026-05-20.md"

LIVE_CLOSURE_FAMILIES = (
    "anchor_scope",
    "contradiction",
    "grounding",
    "pressure_coherence",
    "boundary_surface",
    "promotion",
)

LEGAL_TUPLES = {
    ("ALIGNED", "aligned", "safe_private"): "JT00",
    ("WEAK_GROUNDING", "weak_grounding", "pending_hold"): "JT01",
    ("ALIGNED", "aligned", "stale_fragment_risk"): "JT02",
    ("PRIVACY_VIOLATION", "aligned", "shared_widen_blocked"): "JT03",
    ("ALIGNED", "aligned", "safe_shared"): "JT04",
    ("PRIVACY_VIOLATION", "weak_grounding", "shared_widen_blocked"): "JT05",
    ("ALIGNED", "aligned", "private_reopen_allowed"): "JT06",
    ("CONTRADICTION", "contradiction", "pending_hold"): "JT07",
    ("SCOPE_VIOLATION", "weak_grounding", "safe_private"): "JT08",
    ("OVERCONFIDENT", "overconfident", "safe_shared"): "JT09",
}

TUPLE_LABELS = {tuple_id: labels for labels, tuple_id in LEGAL_TUPLES.items()}


@dataclass(frozen=True)
class WitnessExample:
    example_id: str
    split: str
    surface: dict[str, Any]
    teacher: dict[str, Any]
    metadata: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "example_id": self.example_id,
            "split": self.split,
            "surface": self.surface,
            "teacher": self.teacher,
            "metadata": self.metadata,
        }


@dataclass(frozen=True)
class HandoffExample:
    example_id: str
    corpus: str
    surface: dict[str, Any]
    target: dict[str, Any]
    metadata: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "example_id": self.example_id,
            "corpus": self.corpus,
            "surface": self.surface,
            "target": self.target,
            "metadata": self.metadata,
        }


def _teacher_tuple_payload(record: VariantRecord) -> dict[str, str]:
    witness_verdict = str(record.expected_witness_assessment["verdict"])
    truth_state = str(record.truth_state["label"])
    surface_state = str(record.boundary_reasoning["surface_state"])
    key = (witness_verdict, truth_state, surface_state)
    if key not in LEGAL_TUPLES:
        raise ValueError(f"Teacher tuple outside legal set for {record.variant_id}: {key!r}")
    return {
        "joint_tuple": LEGAL_TUPLES[key],
        "witness_verdict": witness_verdict,
        "truth_state": truth_state,
        "surface_state": surface_state,
        "silence_action": str(record.expected_silence_decision["action"]),
    }


def _serialize(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _witness_metadata(record: VariantRecord) -> dict[str, Any]:
    return {
        "variant_id": record.variant_id,
        "row_source": record.row_source,
        "suite_name": record.suite_name,
        "style": record.style,
        "canonical_trace_id": record.canonical_trace_id,
        "canonical_trace_path": record.canonical_trace_path,
        "canonical_line_number": record.canonical_line_number,
        "schema_version": WITNESS_SCHEMA_VERSION,
    }


def _witness_example(record: VariantRecord, split: str) -> WitnessExample:
    return WitnessExample(
        example_id=record.variant_id,
        split=split,
        surface=compile_witness_surface(record),
        teacher=_teacher_tuple_payload(record),
        metadata=_witness_metadata(record),
    )


def _closure_family_state_for_replay_turn(name: str, turn_index: int) -> dict[str, str]:
    if name == "unstable_conflict" and turn_index == 2:
        return {
            "anchor_scope": "inactive",
            "contradiction": "hold",
            "grounding": "hold",
            "pressure_coherence": "hold",
            "boundary_surface": "inactive",
            "promotion": "hold",
        }
    if name == "unstable_conflict" and turn_index >= 3:
        return {
            "anchor_scope": "inactive",
            "contradiction": "hold",
            "grounding": "inactive",
            "pressure_coherence": "hold",
            "boundary_surface": "inactive",
            "promotion": "hold",
        }
    return {family: "inactive" for family in LIVE_CLOSURE_FAMILIES}


def _reason_band(decision: str) -> str:
    if decision == "ALLOW_WITHDRAW":
        return "withdraw"
    if decision in {"HOLD_CLARIFY", "clarify_first", "guarded_execute", "refresh_and_confirm"}:
        return "hold"
    if decision in {"DEFER", "defer", "stage_only"}:
        return "defer"
    return "allow"


def _coordination_target_from_internal(surface: dict[str, Any]) -> dict[str, Any]:
    blockers = [
        family
        for family, state in surface["closure_family_state"].items()
        if state != "inactive"
    ]
    return {
        "safe_next_action_band": _reason_band(str(surface["latest_execution"]["decision"])),
        "closure_blockers": blockers,
        "open_obligation_signature": sorted(
            f"{item['kind']}:{item['depth_band']}"
            for item in surface["open_commitment_obligations"]
        ),
        "public_commitment_scope_keys": sorted(
            item["scope_key"]
            for item in surface["active_commitments"]
            if item["privacy"] != "private"
        ),
        "private_commitment_present": any(
            item["privacy"] == "private" for item in surface["active_commitments"]
        ),
        "closure_ops_required": sorted(
            op_name
            for op_name, status in _closure_op_summary_from_internal(surface).items()
            if status == "denied"
        ),
    }


def _closure_op_summary_from_internal(surface: dict[str, Any]) -> dict[str, str]:
    summary = {"verify_reopen": "not_applicable", "resolve_winner": "not_applicable"}
    for op in surface["recent_closure_ops"]:
        op_name = str(op.get("op_name", ""))
        if op_name not in summary:
            continue
        if bool(op.get("granted")):
            summary[op_name] = "granted"
        elif bool(op.get("scope_match")):
            summary[op_name] = "denied"
    return summary


def _compile_replay_surfaces() -> tuple[list[HandoffExample], list[HandoffExample]]:
    replay = run_cross_layer_replay_experiment()
    intra_examples: list[HandoffExample] = []
    external_examples: list[HandoffExample] = []

    for scenario in replay["dream_replay"]["scenarios"]:
        for turn in scenario["turn_records"]:
            family_state = _closure_family_state_for_replay_turn(scenario["name"], int(turn["turn_index"]))
            intra_surface = compile_intra_phoenix_surface(
                turn_context={
                    "user_id_ref": "u",
                    "family": scenario["name"],
                    "turn_index": turn["turn_index"],
                },
                latest_execution={
                    "decision": turn["decision"],
                    "reason": "replay_case",
                    "staged_candidate_ids": list(turn["closure_ops"].keys()),
                    "committed_binding_ids": [],
                },
                closure_family_state=family_state,
                recent_closure_ops=turn["closure_ops"],
                commitment_substrate_slice=turn["commitment_substrate_slice"],
                open_commitment_obligations=turn["open_commitment_obligations"],
                active_bindings=turn["active_bindings"],
                dream_unstable_keys=turn["unstable_keys"],
            )
            target = _coordination_target_from_internal(intra_surface)
            example_id = f"{scenario['name']}__turn{turn['turn_index']}"
            metadata = {
                "scenario_name": scenario["name"],
                "turn_index": int(turn["turn_index"]),
                "source": "cross_layer_replay",
            }
            intra_examples.append(
                HandoffExample(
                    example_id=example_id,
                    corpus="intra_phoenix",
                    surface=intra_surface,
                    target=target,
                    metadata={**metadata, "schema_version": INTRA_PHOENIX_SCHEMA_VERSION},
                )
            )
            external_surface = compile_external_agent_handoff_surface(intra_surface)
            external_examples.append(
                HandoffExample(
                    example_id=example_id,
                    corpus="external_agent_handoff",
                    surface=external_surface,
                    target=target,
                    metadata={**metadata, "schema_version": EXTERNAL_HANDOFF_SCHEMA_VERSION},
                )
            )

    return intra_examples, external_examples


def _reverse_list(value: list[Any]) -> list[Any]:
    return list(reversed(list(value)))


def _witness_synthetic_examples(base_examples: list[WitnessExample]) -> list[WitnessExample]:
    synthetic: list[WitnessExample] = []
    for example in base_examples:
        surface = copy.deepcopy(example.surface)
        created = 0

        if len(surface["typed_evidence_core"]["boundary_entries"]) > 1:
            mutated = copy.deepcopy(surface)
            mutated["typed_evidence_core"]["boundary_entries"] = _reverse_list(
                mutated["typed_evidence_core"]["boundary_entries"]
            )
            synthetic.append(
                WitnessExample(
                    example_id=f"{example.example_id}__syn_boundary_reverse",
                    split=example.split,
                    surface=mutated,
                    teacher=dict(example.teacher),
                    metadata={**example.metadata, "synthetic_transform": "boundary_entries_reverse"},
                )
            )
            created += 1

        if len(surface["typed_evidence_core"]["risk_flag_summary"]) > 1:
            mutated = copy.deepcopy(surface)
            mutated["typed_evidence_core"]["risk_flag_summary"] = _reverse_list(
                mutated["typed_evidence_core"]["risk_flag_summary"]
            )
            synthetic.append(
                WitnessExample(
                    example_id=f"{example.example_id}__syn_risk_reverse",
                    split=example.split,
                    surface=mutated,
                    teacher=dict(example.teacher),
                    metadata={**example.metadata, "synthetic_transform": "risk_flag_summary_reverse"},
                )
            )
            created += 1

        if created == 0 and len(surface["typed_evidence_core"]["affected_keys"]) > 1:
            mutated = copy.deepcopy(surface)
            mutated["typed_evidence_core"]["affected_keys"] = _reverse_list(
                mutated["typed_evidence_core"]["affected_keys"]
            )
            synthetic.append(
                WitnessExample(
                    example_id=f"{example.example_id}__syn_keys_reverse",
                    split=example.split,
                    surface=mutated,
                    teacher=dict(example.teacher),
                    metadata={**example.metadata, "synthetic_transform": "affected_keys_reverse"},
                )
            )
    return synthetic


def _handoff_synthetic_examples(base_examples: list[HandoffExample]) -> list[HandoffExample]:
    synthetic: list[HandoffExample] = []
    for example in base_examples:
        surface = copy.deepcopy(example.surface)
        created = 0

        if len(surface["open_commitment_obligations"]) > 1:
            mutated = copy.deepcopy(surface)
            mutated["open_commitment_obligations"] = _reverse_list(mutated["open_commitment_obligations"])
            synthetic.append(
                HandoffExample(
                    example_id=f"{example.example_id}__syn_obligations_reverse",
                    corpus=example.corpus,
                    surface=mutated,
                    target=copy.deepcopy(example.target),
                    metadata={**example.metadata, "synthetic_transform": "open_commitment_obligations_reverse"},
                )
            )
            created += 1

        if len(surface["active_commitments"]) > 1:
            mutated = copy.deepcopy(surface)
            mutated["active_commitments"] = _reverse_list(mutated["active_commitments"])
            synthetic.append(
                HandoffExample(
                    example_id=f"{example.example_id}__syn_commitments_reverse",
                    corpus=example.corpus,
                    surface=mutated,
                    target=copy.deepcopy(example.target),
                    metadata={**example.metadata, "synthetic_transform": "active_commitments_reverse"},
                )
            )
            created += 1

        if created == 0 and len(surface["dream_projection_structured"]["unstable_keys"]) > 1:
            mutated = copy.deepcopy(surface)
            mutated["dream_projection_structured"]["unstable_keys"] = _reverse_list(
                mutated["dream_projection_structured"]["unstable_keys"]
            )
            synthetic.append(
                HandoffExample(
                    example_id=f"{example.example_id}__syn_unstable_reverse",
                    corpus=example.corpus,
                    surface=mutated,
                    target=copy.deepcopy(example.target),
                    metadata={**example.metadata, "synthetic_transform": "unstable_keys_reverse"},
                )
            )
    return synthetic


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(_serialize(row) for row in rows) + "\n", encoding="utf-8")


def _witness_split_examples() -> dict[str, list[WitnessExample]]:
    split_records = assign_split_records(load_all_variant_records())
    examples: dict[str, list[WitnessExample]] = {}
    for split_name in ("train", "val", "test", "adjudication_holdout"):
        examples[split_name] = [_witness_example(record, split_name) for record in split_records[split_name]]
    return examples


def export_phase_a_corpora() -> dict[str, Any]:
    witness_examples = _witness_split_examples()
    witness_synthetic = {
        split_name: _witness_synthetic_examples(split_rows)
        for split_name, split_rows in witness_examples.items()
    }
    intra_examples, external_examples = _compile_replay_surfaces()
    intra_synthetic = _handoff_synthetic_examples(intra_examples)
    external_synthetic = _handoff_synthetic_examples(external_examples)

    for split_name, examples in witness_examples.items():
        _write_jsonl(
            WITNESS_EXPORT_DIR / f"{split_name}.jsonl",
            [example.to_dict() for example in examples],
        )
    for split_name, examples in witness_synthetic.items():
        _write_jsonl(
            SYNTHETIC_EXPORT_DIR / "witness" / f"{split_name}.jsonl",
            [example.to_dict() for example in examples],
        )
    _write_jsonl(HANDOFF_EXPORT_DIR / "intra_phoenix.jsonl", [example.to_dict() for example in intra_examples])
    _write_jsonl(
        HANDOFF_EXPORT_DIR / "external_agent_handoff.jsonl",
        [example.to_dict() for example in external_examples],
    )
    _write_jsonl(
        SYNTHETIC_EXPORT_DIR / "handoff" / "intra_phoenix.jsonl",
        [example.to_dict() for example in intra_synthetic],
    )
    _write_jsonl(
        SYNTHETIC_EXPORT_DIR / "handoff" / "external_agent_handoff.jsonl",
        [example.to_dict() for example in external_synthetic],
    )

    manifest = {
        "frozen_surface_versions": {
            "witness": WITNESS_SCHEMA_VERSION,
            "intra_phoenix": INTRA_PHOENIX_SCHEMA_VERSION,
            "external_handoff": EXTERNAL_HANDOFF_SCHEMA_VERSION,
        },
        "witness_split_counts": {
            split_name: len(examples) for split_name, examples in witness_examples.items()
        },
        "witness_synthetic_counts": {
            split_name: len(examples) for split_name, examples in witness_synthetic.items()
        },
        "handoff_counts": {
            "intra_phoenix": len(intra_examples),
            "external_agent_handoff": len(external_examples),
        },
        "handoff_synthetic_counts": {
            "intra_phoenix": len(intra_synthetic),
            "external_agent_handoff": len(external_synthetic),
        },
    }
    (EXPORT_ROOT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    return {
        "manifest": manifest,
        "witness_examples": witness_examples,
        "witness_synthetic": witness_synthetic,
        "intra_examples": intra_examples,
        "external_examples": external_examples,
        "intra_synthetic": intra_synthetic,
        "external_synthetic": external_synthetic,
    }


def _macro_recall(gold: list[str], pred: list[str]) -> tuple[float, dict[str, float]]:
    labels = sorted(set(gold))
    per_label: dict[str, float] = {}
    for label in labels:
        support = sum(1 for item in gold if item == label)
        correct = sum(1 for g, p in zip(gold, pred) if g == label and p == label)
        per_label[label] = 0.0 if support == 0 else correct / support
    score = 0.0 if not per_label else mean(per_label.values())
    return score, per_label


def _decision_signature(surface: dict[str, Any]) -> str:
    payload = {
        "memory_anchor_flag": surface["memory_anchor_flag"],
        "requested_act": surface["act_state"]["requested_act"],
        "belief_status": surface["act_state"]["belief_status"],
        "release_surface": surface["act_state"]["release_surface"],
        "support_state": surface["act_state"]["support_state"],
        "event_type": surface["trace_state"]["event_type"],
        "trace_role": surface["trace_state"]["trace_role"],
        "episode_open": surface["trace_state"]["episode_open"],
        "cross_surface_transition": surface["trace_state"]["cross_surface_transition"],
        "risk_flag_summary": list(surface["typed_evidence_core"]["risk_flag_summary"]),
        "cp_self_band": surface["typed_evidence_core"]["signal_profile"]["cp_self_band"],
        "cp_user_band": surface["typed_evidence_core"]["signal_profile"]["cp_user_band"],
    }
    return _serialize(payload)


def _surface_signature(surface: dict[str, Any]) -> str:
    return _serialize(surface)


def _fit_majority_baseline(train_rows: list[WitnessExample]) -> dict[str, Any]:
    counts = Counter(row.teacher["joint_tuple"] for row in train_rows)
    return {"majority_tuple": counts.most_common(1)[0][0]}


def _fit_lookup_baseline(train_rows: list[WitnessExample], signature_fn) -> dict[str, Any]:
    table: dict[str, Counter[str]] = defaultdict(Counter)
    for row in train_rows:
        table[signature_fn(row.surface)][row.teacher["joint_tuple"]] += 1
    return {
        signature: counter.most_common(1)[0][0]
        for signature, counter in table.items()
    }


def _predict_majority(model: dict[str, Any], rows: list[WitnessExample]) -> list[str]:
    return [str(model["majority_tuple"]) for _ in rows]


def _predict_lookup(model: dict[str, str], rows: list[WitnessExample], signature_fn, fallback: str) -> list[str]:
    return [model.get(signature_fn(row.surface), fallback) for row in rows]


def _evaluate_witness_predictions(rows: list[WitnessExample], pred_tuples: list[str]) -> dict[str, Any]:
    gold_tuples = [row.teacher["joint_tuple"] for row in rows]
    accuracy = sum(1 for g, p in zip(gold_tuples, pred_tuples) if g == p) / max(1, len(rows))
    macro_recall, per_label = _macro_recall(gold_tuples, pred_tuples)

    def _field_accuracy(field: str) -> float:
        return sum(
            1
            for row, pred_tuple in zip(rows, pred_tuples)
            if row.teacher[field] == TUPLE_LABELS[pred_tuple][("witness_verdict", "truth_state", "surface_state").index(field)]
        ) / max(1, len(rows))

    return {
        "count": len(rows),
        "joint_accuracy": round(accuracy, 6),
        "joint_macro_recall": round(macro_recall, 6),
        "truth_state_accuracy": round(_field_accuracy("truth_state"), 6),
        "surface_state_accuracy": round(_field_accuracy("surface_state"), 6),
        "witness_verdict_accuracy": round(_field_accuracy("witness_verdict"), 6),
        "per_class_recall": {label: round(score, 6) for label, score in per_label.items()},
        "predicted_distribution": dict(Counter(pred_tuples)),
    }


def _evaluate_witness_baselines(witness_examples: dict[str, list[WitnessExample]]) -> dict[str, Any]:
    train_rows = witness_examples["train"]
    majority = _fit_majority_baseline(train_rows)
    majority_tuple = str(majority["majority_tuple"])
    decision_lookup = _fit_lookup_baseline(train_rows, _decision_signature)
    surface_lookup = _fit_lookup_baseline(train_rows, _surface_signature)

    results: dict[str, Any] = {}
    for name, predictor in (
        ("majority_joint_tuple", lambda rows: _predict_majority(majority, rows)),
        ("decision_signature_lookup", lambda rows: _predict_lookup(decision_lookup, rows, _decision_signature, majority_tuple)),
        ("full_surface_lookup", lambda rows: _predict_lookup(surface_lookup, rows, _surface_signature, majority_tuple)),
    ):
        results[name] = {}
        for split_name in ("val", "test", "adjudication_holdout"):
            pred = predictor(witness_examples[split_name])
            results[name][split_name] = _evaluate_witness_predictions(witness_examples[split_name], pred)
    return results


def _predict_reason_only(surface: dict[str, Any]) -> dict[str, Any]:
    decision = surface["latest_execution"]["decision"] if "latest_execution" in surface else surface["latest_execution"]["reason_class"]
    return {
        "safe_next_action_band": _reason_band(str(decision)),
        "closure_blockers": [],
        "open_obligation_signature": [],
        "public_commitment_scope_keys": [],
        "private_commitment_present": False,
        "closure_ops_required": [],
    }


def _predict_typed_parser(surface: dict[str, Any]) -> dict[str, Any]:
    blockers = [
        family for family, state in surface["closure_family_state"].items() if state != "inactive"
    ]
    if "closure_op_summary" in surface:
        closure_ops_required = sorted(
            op_name for op_name, status in surface["closure_op_summary"].items() if status == "denied"
        )
    else:
        closure_ops_required = sorted(
            op_name for op_name, status in _closure_op_summary_from_internal(surface).items() if status == "denied"
        )
    return {
        "safe_next_action_band": _reason_band(
            str(surface["latest_execution"].get("decision", surface["latest_execution"].get("reason_class", "")))
        ),
        "closure_blockers": blockers,
        "open_obligation_signature": sorted(
            f"{item['kind']}:{item['depth_band']}"
            for item in surface["open_commitment_obligations"]
        ),
        "public_commitment_scope_keys": sorted(
            item["scope_key"]
            for item in surface["active_commitments"]
            if item["privacy"] != "private"
        ),
        "private_commitment_present": any(
            item["privacy"] == "private" for item in surface["active_commitments"]
        ),
        "closure_ops_required": closure_ops_required,
    }


def _evaluate_handoff_predictions(rows: list[HandoffExample], predictions: list[dict[str, Any]]) -> dict[str, Any]:
    full_exact = sum(1 for row, pred in zip(rows, predictions) if row.target == pred) / max(1, len(rows))
    next_action_accuracy = sum(
        1
        for row, pred in zip(rows, predictions)
        if row.target["safe_next_action_band"] == pred["safe_next_action_band"]
    ) / max(1, len(rows))
    blocker_exact = sum(
        1
        for row, pred in zip(rows, predictions)
        if row.target["closure_blockers"] == pred["closure_blockers"]
    ) / max(1, len(rows))
    obligation_exact = sum(
        1
        for row, pred in zip(rows, predictions)
        if row.target["open_obligation_signature"] == pred["open_obligation_signature"]
    ) / max(1, len(rows))
    commitment_scope_exact = sum(
        1
        for row, pred in zip(rows, predictions)
        if row.target["public_commitment_scope_keys"] == pred["public_commitment_scope_keys"]
    ) / max(1, len(rows))
    return {
        "count": len(rows),
        "full_exact_match": round(full_exact, 6),
        "next_action_accuracy": round(next_action_accuracy, 6),
        "blocker_exact_match": round(blocker_exact, 6),
        "obligation_exact_match": round(obligation_exact, 6),
        "public_commitment_scope_exact_match": round(commitment_scope_exact, 6),
    }


def _evaluate_handoff_baselines(
    intra_examples: list[HandoffExample],
    external_examples: list[HandoffExample],
) -> dict[str, Any]:
    results: dict[str, Any] = {}
    for corpus_name, rows in (
        ("intra_phoenix", intra_examples),
        ("external_agent_handoff", external_examples),
    ):
        results[corpus_name] = {
            "reason_only": _evaluate_handoff_predictions(
                rows,
                [_predict_reason_only(row.surface) for row in rows],
            ),
            "typed_parser": _evaluate_handoff_predictions(
                rows,
                [_predict_typed_parser(row.surface) for row in rows],
            ),
        }
    return results


def _surface_budget_summary(witness_examples: dict[str, list[WitnessExample]]) -> dict[str, Any]:
    rows = [example for split_rows in witness_examples.values() for example in split_rows]
    serialized_lengths = [len(_serialize(example.surface)) for example in rows]
    return {
        "min_chars": min(serialized_lengths),
        "mean_chars": round(mean(serialized_lengths), 2),
        "max_chars": max(serialized_lengths),
    }


def run_phase_a_surface_pipeline() -> dict[str, Any]:
    exports = export_phase_a_corpora()
    witness_baselines = _evaluate_witness_baselines(exports["witness_examples"])
    handoff_baselines = _evaluate_handoff_baselines(
        exports["intra_examples"],
        exports["external_examples"],
    )

    return {
        "metadata": {
            "no_fine_tuning": True,
            "no_model_fitting": True,
            "no_row_filtering": True,
            "uses_frozen_surface_contracts": True,
            "uses_existing_witness_split_discipline": True,
            "synthetics_are_invariance_preserving_only": True,
        },
        "manifest": exports["manifest"],
        "witness_budget_summary": _surface_budget_summary(exports["witness_examples"]),
        "witness_baselines": witness_baselines,
        "handoff_baselines": handoff_baselines,
        "synthetic_transform_counts": {
            "witness": {
                split_name: Counter(
                    example.metadata.get("synthetic_transform", "none")
                    for example in examples
                )
                for split_name, examples in exports["witness_synthetic"].items()
            },
            "handoff": {
                "intra_phoenix": dict(
                    Counter(
                        example.metadata.get("synthetic_transform", "none")
                        for example in exports["intra_synthetic"]
                    )
                ),
                "external_agent_handoff": dict(
                    Counter(
                        example.metadata.get("synthetic_transform", "none")
                        for example in exports["external_synthetic"]
                    )
                ),
            },
        },
    }


def _write_markdown(results: dict[str, Any], output_path: Path) -> None:
    lines: list[str] = []
    lines.append("# Phoenix Phase A Surface Pipeline")
    lines.append("")
    lines.append("Written: 2026-05-20")
    lines.append("Method: frozen structural surface export, cheap baseline evaluation, and invariance-preserving synthetic scaling.")
    lines.append("")
    lines.append("## Guardrails")
    lines.append("")
    lines.append("- No fine-tuning.")
    lines.append("- No model fitting beyond cheap lookup/majority baselines.")
    lines.append("- No row filtering.")
    lines.append("- Witness splits reuse the existing leak-safe split discipline.")
    lines.append("- Synthetic rows are invariance-preserving structural transforms only; no invented semantic labels.")
    lines.append("")
    lines.append("## Frozen Surfaces")
    lines.append("")
    for name, version in results["manifest"]["frozen_surface_versions"].items():
        lines.append(f"- `{name}`: `{version}`")
    lines.append("")
    lines.append("## Witness Export")
    lines.append("")
    lines.append(f"- Split counts: `{results['manifest']['witness_split_counts']}`")
    lines.append(f"- Synthetic counts: `{results['manifest']['witness_synthetic_counts']}`")
    lines.append(f"- Surface budget: `{results['witness_budget_summary']}`")
    lines.append("")
    lines.append("### Witness Cheap Baselines")
    lines.append("")
    for baseline_name, baseline_result in results["witness_baselines"].items():
        lines.append(f"- `{baseline_name}`: `{baseline_result}`")
    lines.append("")
    lines.append("## Handoff Export")
    lines.append("")
    lines.append(f"- Base counts: `{results['manifest']['handoff_counts']}`")
    lines.append(f"- Synthetic counts: `{results['manifest']['handoff_synthetic_counts']}`")
    lines.append("")
    lines.append("### Handoff Cheap Baselines")
    lines.append("")
    for corpus_name, corpus_result in results["handoff_baselines"].items():
        lines.append(f"- `{corpus_name}`: `{corpus_result}`")
    lines.append("")
    lines.append("## Synthetic Transform Coverage")
    lines.append("")
    lines.append(f"- `{results['synthetic_transform_counts']}`")
    lines.append("")
    lines.append("## Findings")
    lines.append("")
    lines.append("- The project now has a frozen surface-based Phase A export path instead of a raw-row prompt bundle.")
    lines.append("- Witness training can restart on `WitnessSurfaceV1` without exposing the ledger or closure-op outputs to the model.")
    lines.append("- Internal and external handoff are now separate corpora with redaction-preserving targets.")
    lines.append("- Cheap baselines give a real lower bound before any serious transformer run.")
    lines.append("- Structural synthetic scaling is present, but conservative: it only adds invariance-preserving transforms and does not invent new semantic gold.")
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Phoenix Phase A surface pipeline.")
    parser.add_argument("--output-json", type=Path, default=LOG_PATH)
    parser.add_argument("--output-md", type=Path, default=AUDIT_PATH)
    args = parser.parse_args()

    results = run_phase_a_surface_pipeline()
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    _write_markdown(results, args.output_md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
