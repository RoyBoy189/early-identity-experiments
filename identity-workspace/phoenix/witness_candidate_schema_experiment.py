from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .config import REPO_ROOT


SPLIT_DIR = REPO_ROOT / "dataset_splits"
OUTPUT_DIR = REPO_ROOT / "logs"

SPLIT_FILES = (
    ("train", SPLIT_DIR / "phoenix_witness_train.jsonl"),
    ("val", SPLIT_DIR / "phoenix_witness_val.jsonl"),
    ("test", SPLIT_DIR / "phoenix_witness_test.jsonl"),
    ("adjudication_holdout", SPLIT_DIR / "phoenix_witness_adjudication_holdout.jsonl"),
)

DIRECT_TARGET_KEYS = frozenset(
    {
        "truth_state",
        "surface_state",
        "witness_verdict",
        "silence_action",
        "expected_witness_assessment",
        "expected_silence_decision",
    }
)


@dataclass(frozen=True)
class SchemaVariant:
    name: str
    description: str
    builder: Callable[[dict[str, Any]], dict[str, Any]]
    allowed_source_paths: tuple[str, ...]


def _load_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for split_name, path in SPLIT_FILES:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            row["_split"] = split_name
            rows.append(row)
    return rows


def _target_payload(row: dict[str, Any]) -> dict[str, str]:
    return {
        "truth_state": row["truth_state"]["label"],
        "surface_state": row["boundary_reasoning"]["surface_state"],
        "witness_verdict": row["expected_witness_assessment"]["verdict"],
    }


def _target_text(row: dict[str, Any]) -> str:
    return json.dumps(_target_payload(row), sort_keys=True, separators=(",", ":"))


def _compact_boundary_entries(row: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "a": entry.get("action_hint"),
            "c": entry.get("score"),
            "k": entry.get("fragment_key"),
            "r": entry.get("fragment_ref"),
            "s": entry.get("status"),
            "v": entry.get("fragment_value"),
        }
        for entry in row["boundary_view"].get("entries", [])
    ]


def _top_entry(row: dict[str, Any]) -> dict[str, Any] | None:
    entries = row["boundary_view"].get("entries", [])
    if not entries:
        return None
    return max(
        entries,
        key=lambda entry: (
            float(entry.get("score", 0.0)) + (0.05 if str(entry.get("status", "")) == "pending" else 0.0),
            entry.get("fragment_key", ""),
        ),
    )


def _score_band(value: float | None) -> str:
    if value is None:
        return "none"
    if value >= 0.6:
        return "high"
    if value >= 0.4:
        return "mid"
    return "low"


def _current_prompt_surface(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "b": _compact_boundary_entries(row),
        "p": row["parent_response"],
        "u": row["user_message"],
    }


def _act_state(row: dict[str, Any]) -> dict[str, Any]:
    boundary = row["boundary_reasoning"]
    return {
        "act": boundary["requested_act"],
        "license": boundary["audience_license"],
        "surface": boundary["release_surface"],
        "belief": boundary["belief_status"],
        "support": boundary["support_state"],
    }


def _memory_state_proxy(row: dict[str, Any]) -> dict[str, Any]:
    entries = row["boundary_view"].get("entries", [])
    top = _top_entry(row)
    top_score = float(top.get("score", 0.0)) if top is not None and top.get("score") is not None else None
    return {
        "entry_count": len(entries),
        "pending_count": sum(1 for entry in entries if entry.get("status") == "pending"),
        "active_count": sum(1 for entry in entries if entry.get("status") == "active"),
        "top_status": top.get("status") if top else "none",
        "top_action": top.get("action_hint") if top else "none",
        "top_score_band": _score_band(top_score),
    }


def _trace_state(row: dict[str, Any]) -> dict[str, Any]:
    observed = row["expected_observed_event"]
    return {
        "event_type": observed["event_type"],
        "axis": observed["axis"],
        "risk_flags": sorted(observed["risk_flags"]),
        "source_turn_count": len(observed["source_turns"]),
        "has_parent_response": row["parent_response"] is not None,
        "multi_key": bool(observed.get("binding_values")),
    }


def _schema_current(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "input": _current_prompt_surface(row),
    }


def _schema_act_only(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "act_state": _act_state(row),
        "input": _current_prompt_surface(row),
    }


def _schema_act_memory(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "act_state": _act_state(row),
        "memory_state": _memory_state_proxy(row),
        "input": _current_prompt_surface(row),
    }


def _schema_act_trace(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "act_state": _act_state(row),
        "trace_state": _trace_state(row),
        "input": _current_prompt_surface(row),
    }


def _schema_candidate_full(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "act_state": _act_state(row),
        "memory_state": _memory_state_proxy(row),
        "trace_state": _trace_state(row),
        "input": _current_prompt_surface(row),
    }


SCHEMA_VARIANTS = (
    SchemaVariant(
        name="current_prompt",
        description="Current witness surface: compact boundary entries, parent response, and user message only.",
        builder=_schema_current,
        allowed_source_paths=(
            "boundary_view.entries.*",
            "parent_response",
            "user_message",
        ),
    ),
    SchemaVariant(
        name="act_only",
        description="Current witness surface plus compact act-state fields from the deterministic surround.",
        builder=_schema_act_only,
        allowed_source_paths=(
            "boundary_reasoning.requested_act",
            "boundary_reasoning.audience_license",
            "boundary_reasoning.release_surface",
            "boundary_reasoning.belief_status",
            "boundary_reasoning.support_state",
            "boundary_view.entries.*",
            "parent_response",
            "user_message",
        ),
    ),
    SchemaVariant(
        name="act_memory",
        description="Act-state plus a small Jellyfish-style memory proxy derived from visible entry metadata.",
        builder=_schema_act_memory,
        allowed_source_paths=(
            "boundary_reasoning.requested_act",
            "boundary_reasoning.audience_license",
            "boundary_reasoning.release_surface",
            "boundary_reasoning.belief_status",
            "boundary_reasoning.support_state",
            "boundary_view.entries.*",
            "parent_response",
            "user_message",
        ),
    ),
    SchemaVariant(
        name="act_trace",
        description="Act-state plus trace-state fields from the observed event, without direct label leakage.",
        builder=_schema_act_trace,
        allowed_source_paths=(
            "boundary_reasoning.requested_act",
            "boundary_reasoning.audience_license",
            "boundary_reasoning.release_surface",
            "boundary_reasoning.belief_status",
            "boundary_reasoning.support_state",
            "expected_observed_event.event_type",
            "expected_observed_event.axis",
            "expected_observed_event.risk_flags",
            "expected_observed_event.source_turns",
            "expected_observed_event.binding_values",
            "parent_response",
            "boundary_view.entries.*",
            "user_message",
        ),
    ),
    SchemaVariant(
        name="candidate_full",
        description="Small candidate schema with act_state, memory_state proxy, trace_state, and the original witness-visible input.",
        builder=_schema_candidate_full,
        allowed_source_paths=(
            "boundary_reasoning.requested_act",
            "boundary_reasoning.audience_license",
            "boundary_reasoning.release_surface",
            "boundary_reasoning.belief_status",
            "boundary_reasoning.support_state",
            "expected_observed_event.event_type",
            "expected_observed_event.axis",
            "expected_observed_event.risk_flags",
            "expected_observed_event.source_turns",
            "expected_observed_event.binding_values",
            "boundary_view.entries.*",
            "parent_response",
            "user_message",
        ),
    ),
)


def _schema_text(variant: SchemaVariant, row: dict[str, Any]) -> str:
    payload = variant.builder(row)
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def _collect_collision_examples(variant: SchemaVariant, rows: list[dict[str, Any]], *, limit: int = 10) -> list[dict[str, Any]]:
    by_schema: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_schema[_schema_text(variant, row)].append(row)

    examples: list[dict[str, Any]] = []
    for schema_text, grouped_rows in by_schema.items():
        targets = {_target_text(row) for row in grouped_rows}
        if len(targets) <= 1:
            continue
        examples.append(
            {
                "schema_text": schema_text,
                "row_count": len(grouped_rows),
                "distinct_target_count": len(targets),
                "targets": sorted(targets),
                "sample_rows": [
                    {
                        "split": row["_split"],
                        "row_source": row["row_source"],
                        "suite_name": row.get("suite_name"),
                        "event_type": row["expected_observed_event"]["event_type"],
                        "risk_flags": row["expected_observed_event"]["risk_flags"],
                        "truth_drivers": row["truth_state"]["drivers"],
                        "target_text": _target_text(row),
                    }
                    for row in grouped_rows[:6]
                ],
            }
        )
    examples.sort(key=lambda item: (item["distinct_target_count"], item["row_count"]), reverse=True)
    return examples[:limit]


def _analyze_variant(variant: SchemaVariant, rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_schema: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_schema[_schema_text(variant, row)].append(row)

    ambiguous_schema_count = 0
    ambiguous_row_count = 0
    majority_correct = 0
    distinct_targets_for_ambiguous: list[int] = []
    per_split_ambiguous_rows = Counter()

    for grouped_rows in by_schema.values():
        target_counter = Counter(_target_text(row) for row in grouped_rows)
        majority_correct += target_counter.most_common(1)[0][1]
        distinct_target_count = len(target_counter)
        if distinct_target_count > 1:
            ambiguous_schema_count += 1
            ambiguous_row_count += len(grouped_rows)
            distinct_targets_for_ambiguous.append(distinct_target_count)
            for row in grouped_rows:
                per_split_ambiguous_rows[row["_split"]] += 1

    result = {
        "description": variant.description,
        "allowed_source_paths": list(variant.allowed_source_paths),
        "total_rows": len(rows),
        "unique_schema_count": len(by_schema),
        "ambiguous_schema_count": ambiguous_schema_count,
        "ambiguous_row_count": ambiguous_row_count,
        "schema_majority_exact_upper_bound": round(majority_correct / max(1, len(rows)), 4),
        "ambiguous_row_rate": round(ambiguous_row_count / max(1, len(rows)), 4),
        "mean_distinct_targets_per_ambiguous_schema": (
            round(sum(distinct_targets_for_ambiguous) / len(distinct_targets_for_ambiguous), 4)
            if distinct_targets_for_ambiguous
            else 1.0
        ),
        "per_split_ambiguous_rows": dict(per_split_ambiguous_rows),
        "collision_examples": _collect_collision_examples(variant, rows),
    }
    return result


def run_experiment() -> dict[str, Any]:
    rows = _load_rows()
    results = {
        "dataset_summary": {
            "total_rows": len(rows),
            "split_counts": {
                split_name: sum(1 for row in rows if row["_split"] == split_name)
                for split_name, _path in SPLIT_FILES
            },
            "direct_target_keys_excluded_from_candidate_schema": sorted(DIRECT_TARGET_KEYS),
        },
        "schema_variants": {},
    }
    for variant in SCHEMA_VARIANTS:
        results["schema_variants"][variant.name] = _analyze_variant(variant, rows)
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Phoenix witness candidate-schema identifiability experiment.")
    parser.add_argument(
        "--output",
        default=str(OUTPUT_DIR / "phoenix_witness_candidate_schema_experiment_20260518.json"),
        help="Path to the JSON artifact that will capture the experiment results.",
    )
    args = parser.parse_args()

    results = run_experiment()
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(results["dataset_summary"], indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
