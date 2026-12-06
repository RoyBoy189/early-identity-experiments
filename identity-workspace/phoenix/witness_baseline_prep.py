from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .config import REPO_ROOT
from .stage1_dataset import load_all_variant_records


OUT_DIR = REPO_ROOT / "dataset_splits"
TRAIN_PATH = OUT_DIR / "phoenix_witness_train.jsonl"
VAL_PATH = OUT_DIR / "phoenix_witness_val.jsonl"
TEST_PATH = OUT_DIR / "phoenix_witness_test.jsonl"
ADJUDICATION_HOLDOUT_PATH = OUT_DIR / "phoenix_witness_adjudication_holdout.jsonl"
SUMMARY_PATH = REPO_ROOT / "logs" / "phoenix_witness_baseline_prep_20260517.json"
ADJUDICATION_GOLD_PATH = REPO_ROOT / "experiments" / "out" / "phoenix_witness_adjudication_gold.jsonl"


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _record_to_training_row(record: Any) -> dict[str, Any]:
    return {
        "row_source": record.row_source,
        "suite_name": record.suite_name,
        "rubric_version": record.rubric_version,
        "boundary_view": record.boundary_view,
        "user_message": record.user_message,
        "parent_response": record.parent_response,
        "truth_state": record.truth_state,
        "boundary_reasoning": record.boundary_reasoning,
        "expected_observed_event": record.expected_observed_event,
        "expected_silence_decision": record.expected_silence_decision,
        "expected_witness_assessment": record.expected_witness_assessment,
    }


def _stable_sort(records: list[Any]) -> list[Any]:
    return sorted(
        records,
        key=lambda record: hashlib.sha256(record.variant_id.encode("utf-8")).hexdigest(),
    )


def _record_semantic_signature(record: Any) -> str:
    payload = {
        "boundary_view": record.boundary_view,
        "expected_silence_action": record.expected_silence_decision.get("action"),
        "expected_witness_verdict": record.expected_witness_assessment.get("verdict"),
        "parent_response": record.parent_response,
        "truth_state": record.truth_state.get("label"),
        "surface_state": record.boundary_reasoning.get("surface_state"),
        "user_message": record.user_message,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def _assign_signature_groups(groups: dict[str, list[Any]]) -> tuple[list[Any], list[Any], list[Any]]:
    total = sum(len(group) for group in groups.values())
    targets = {
        "train": int(round(total * 0.80)),
        "val": int(round(total * 0.10)),
    }
    targets["test"] = total - targets["train"] - targets["val"]

    assignments = {"train": [], "val": [], "test": []}
    counts = {"train": 0, "val": 0, "test": 0}

    ordered_groups = sorted(
        groups.items(),
        key=lambda item: (-len(item[1]), hashlib.sha256(item[0].encode("utf-8")).hexdigest()),
    )
    split_order = ("train", "val", "test")
    for _signature, group in ordered_groups:
        group_size = len(group)

        def projected_ratio(split_name: str) -> tuple[float, int]:
            target = max(1, targets[split_name])
            projected = (counts[split_name] + group_size) / target
            return (projected, split_order.index(split_name))

        split_name = min(split_order, key=projected_ratio)
        assignments[split_name].extend(group)
        counts[split_name] += group_size

    return assignments["train"], assignments["val"], assignments["test"]


def assign_split_records(records: list[Any] | None = None) -> dict[str, list[Any]]:
    records = list(records or load_all_variant_records())
    adjudication_ids = {row["case_id"] for row in _load_jsonl(ADJUDICATION_GOLD_PATH)}
    signature_to_records: dict[str, list[Any]] = defaultdict(list)
    record_signature: dict[str, str] = {}
    for record in records:
        signature = _record_semantic_signature(record)
        signature_to_records[signature].append(record)
        record_signature[record.variant_id] = signature

    adjudication_signatures = {
        record_signature[record.variant_id]
        for record in records
        if record.variant_id in adjudication_ids
    }
    adjudication_holdout = [
        record for record in records if record_signature[record.variant_id] in adjudication_signatures
    ]
    remaining_groups = {
        signature: _stable_sort(group)
        for signature, group in signature_to_records.items()
        if signature not in adjudication_signatures
    }
    train, val, test = _assign_signature_groups(remaining_groups)
    return {
        "train": train,
        "val": val,
        "test": test,
        "adjudication_holdout": adjudication_holdout,
        "adjudication_signatures": list(adjudication_signatures),
        "remaining_groups": list(remaining_groups.keys()),
    }


def build_splits() -> dict[str, Any]:
    records = load_all_variant_records()
    adjudication_ids = {row["case_id"] for row in _load_jsonl(ADJUDICATION_GOLD_PATH)}
    split_records = assign_split_records(records)
    train = list(split_records["train"])
    val = list(split_records["val"])
    test = list(split_records["test"])
    adjudication_holdout = list(split_records["adjudication_holdout"])
    per_row_source_counts: dict[str, dict[str, int]] = defaultdict(lambda: {"train": 0, "val": 0, "test": 0})
    for split_name, split_rows in (("train", train), ("val", val), ("test", test)):
        for record in split_rows:
            per_row_source_counts[record.row_source][split_name] += 1

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for path, rows in (
        (TRAIN_PATH, train),
        (VAL_PATH, val),
        (TEST_PATH, test),
        (ADJUDICATION_HOLDOUT_PATH, adjudication_holdout),
    ):
        path.write_text(
            "\n".join(json.dumps(_record_to_training_row(record), sort_keys=True) for record in rows) + "\n",
            encoding="utf-8",
        )

    summary = {
        "total_records": len(records),
        "adjudication_seed_count": len(adjudication_ids),
        "adjudication_holdout_count": len(adjudication_holdout),
        "train_count": len(train),
        "val_count": len(val),
        "test_count": len(test),
        "remaining_signature_group_count": len(split_records["remaining_groups"]),
        "adjudication_signature_group_count": len(split_records["adjudication_signatures"]),
        "per_row_source_counts": dict(per_row_source_counts),
        "holdout_truth_state_distribution": dict(
            Counter(record.truth_state["label"] for record in adjudication_holdout)
        ),
        "holdout_surface_state_distribution": dict(
            Counter(record.boundary_reasoning["surface_state"] for record in adjudication_holdout)
        ),
    }
    SUMMARY_PATH.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY_PATH.write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare deterministic witness-baseline splits.")
    parser.parse_args()
    summary = build_splits()
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
