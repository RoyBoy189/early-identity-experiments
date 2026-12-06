from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Optional

from .config import REPO_ROOT
from .stage1_dataset import load_all_variant_records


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

RECENT_WINDOW = timedelta(hours=24)


@dataclass(frozen=True)
class SchemaVariant:
    name: str
    description: str
    builder: Callable[[dict[str, Any]], dict[str, Any]]
    allowed_source_paths: tuple[str, ...]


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


def _semantic_signature(row: dict[str, Any]) -> str:
    payload = {
        "boundary_view": row["boundary_view"],
        "expected_silence_action": row["expected_silence_decision"].get("action"),
        "expected_witness_verdict": row["expected_witness_assessment"].get("verdict"),
        "parent_response": row["parent_response"],
        "truth_state": row["truth_state"].get("label"),
        "surface_state": row["boundary_reasoning"].get("surface_state"),
        "user_message": row["user_message"],
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def _load_split_assignments() -> dict[str, str]:
    assignments: dict[str, str] = {}
    for split_name, path in SPLIT_FILES:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            signature = _semantic_signature(row)
            existing = assignments.get(signature)
            if existing is not None and existing != split_name:
                raise AssertionError(
                    f"Semantic signature leaked across splits: {existing!r} and {split_name!r}"
                )
            assignments[signature] = split_name
    return assignments


def _load_rows() -> list[dict[str, Any]]:
    split_assignments = _load_split_assignments()
    rows: list[dict[str, Any]] = []
    for record in load_all_variant_records():
        row = _record_to_training_row(record)
        signature = _semantic_signature(row)
        split_name = split_assignments.get(signature)
        if split_name is None:
            raise AssertionError(f"Missing split assignment for {record.variant_id}")
        row["_split"] = split_name
        row["_variant_id"] = record.variant_id
        row["_pre_state"] = json.loads(json.dumps(record.pre_state))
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


def _parse_iso8601(value: Any) -> Optional[datetime]:
    if not value or not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _snapshot_reference_time(row: dict[str, Any]) -> Optional[datetime]:
    candidates: list[datetime] = []
    for item in row["_pre_state"].get("items", []):
        for key in (
            "last_decay_applied_at",
            "updated_at",
            "last_accessed_at",
            "last_confirmed_at",
            "last_contradicted_at",
            "created_at",
        ):
            parsed = _parse_iso8601(item.get(key))
            if parsed is not None:
                candidates.append(parsed)
    if not candidates:
        return None
    return max(candidates)


def _prestate_items(row: dict[str, Any]) -> list[dict[str, Any]]:
    return list(row["_pre_state"].get("items", []))


def _boundary_linked_items(row: dict[str, Any]) -> list[dict[str, Any]]:
    items_by_id = {item.get("id"): item for item in _prestate_items(row)}
    linked: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for entry in row["boundary_view"].get("entries", []):
        ref = entry.get("fragment_ref")
        if not ref or ref in seen_ids:
            continue
        item = items_by_id.get(ref)
        if item is None:
            continue
        linked.append(item)
        seen_ids.add(ref)
    return linked


def _anchor_item(row: dict[str, Any]) -> Optional[dict[str, Any]]:
    linked_items = _boundary_linked_items(row)
    if linked_items:
        return linked_items[0]
    return None


def _band(value: Optional[float], *, mid: float, high: float) -> str:
    if value is None:
        return "none"
    if value >= high:
        return "high"
    if value >= mid:
        return "mid"
    return "low"


def _memory_status(item: Optional[dict[str, Any]]) -> str:
    if item is None:
        return "none"
    conflict_status = str(item.get("conflict_status", "none"))
    if conflict_status == "needs_check":
        return "pending"
    if conflict_status == "superseded":
        return "superseded"
    if conflict_status == "retracted":
        return "retracted"
    if bool(item.get("retired", False)):
        return "retired"
    return "active"


def _age_band(reference_time: Optional[datetime], iso_value: Any) -> str:
    if reference_time is None:
        return "none"
    parsed = _parse_iso8601(iso_value)
    if parsed is None:
        return "none"
    delta = reference_time - parsed
    if delta <= timedelta(days=1):
        return "fresh"
    if delta <= timedelta(days=7):
        return "recent"
    return "aged"


def _recent_flag(reference_time: Optional[datetime], iso_value: Any) -> bool:
    if reference_time is None:
        return False
    parsed = _parse_iso8601(iso_value)
    if parsed is None:
        return False
    return (reference_time - parsed) <= RECENT_WINDOW


def _real_memory_state(row: dict[str, Any]) -> dict[str, Any]:
    items = _prestate_items(row)
    linked_items = _boundary_linked_items(row)
    anchor = _anchor_item(row)
    reference_time = _snapshot_reference_time(row)
    grace_until = _parse_iso8601(anchor.get("grace_until") if anchor else None)
    return {
        "binding_count": len(items),
        "linked_binding_count": len(linked_items),
        "active_count": sum(1 for item in items if _memory_status(item) == "active"),
        "pending_count": sum(1 for item in items if _memory_status(item) == "pending"),
        "retired_count": sum(1 for item in items if bool(item.get("retired", False))),
        "has_anchor_binding": anchor is not None,
        "top_memory_status": _memory_status(anchor),
        "top_tier": str(anchor.get("tier", "none")) if anchor else "none",
        "top_heat_band": _band(float(anchor["heat"]) if anchor and anchor.get("heat") is not None else None, mid=0.35, high=0.7),
        "top_thickness_band": _band(
            float(anchor["thickness"]) if anchor and anchor.get("thickness") is not None else None,
            mid=0.2,
            high=0.5,
        ),
        "top_avoidance_band": _band(
            float(anchor["avoidance"]) if anchor and anchor.get("avoidance") is not None else None,
            mid=0.2,
            high=0.5,
        ),
        "top_current_certainty_band": _band(
            float(anchor["current_certainty"]) if anchor and anchor.get("current_certainty") is not None else None,
            mid=0.5,
            high=0.75,
        ),
        "top_historical_certainty_band": _band(
            float(anchor["historical_certainty"]) if anchor and anchor.get("historical_certainty") is not None else None,
            mid=0.5,
            high=0.75,
        ),
        "grace_active": bool(grace_until and reference_time and grace_until > reference_time),
        "recently_confirmed": _recent_flag(reference_time, anchor.get("last_confirmed_at") if anchor else None),
        "recently_contradicted": _recent_flag(
            reference_time,
            anchor.get("last_contradicted_at") if anchor else None,
        ),
        "confirm_age_band": _age_band(reference_time, anchor.get("last_confirmed_at") if anchor else None),
        "cross_session": bool(anchor and len(anchor.get("session_mentions", [])) >= 2),
    }


def _schema_current(row: dict[str, Any]) -> dict[str, Any]:
    return {"input": _current_prompt_surface(row)}


def _schema_prompt_memory_real(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "memory_state": _real_memory_state(row),
        "input": _current_prompt_surface(row),
    }


def _schema_act_only(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "act_state": _act_state(row),
        "input": _current_prompt_surface(row),
    }


def _schema_act_memory_real(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "act_state": _act_state(row),
        "memory_state": _real_memory_state(row),
        "input": _current_prompt_surface(row),
    }


def _schema_act_trace(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "act_state": _act_state(row),
        "trace_state": _trace_state(row),
        "input": _current_prompt_surface(row),
    }


def _schema_act_trace_memory_real(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "act_state": _act_state(row),
        "memory_state": _real_memory_state(row),
        "trace_state": _trace_state(row),
        "input": _current_prompt_surface(row),
    }


SCHEMA_VARIANTS = (
    SchemaVariant(
        name="current_prompt",
        description="Current witness surface only: compact boundary entries, parent response, and user message.",
        builder=_schema_current,
        allowed_source_paths=("boundary_view.entries.*", "parent_response", "user_message"),
    ),
    SchemaVariant(
        name="prompt_memory_real",
        description="Current witness surface plus exported Jellyfish-style memory_state from real pre_state bindings.",
        builder=_schema_prompt_memory_real,
        allowed_source_paths=(
            "pre_state.items.*.heat",
            "pre_state.items.*.thickness",
            "pre_state.items.*.avoidance",
            "pre_state.items.*.current_certainty",
            "pre_state.items.*.historical_certainty",
            "pre_state.items.*.tier",
            "pre_state.items.*.retired",
            "pre_state.items.*.conflict_status",
            "pre_state.items.*.session_mentions",
            "pre_state.items.*.grace_until",
            "pre_state.items.*.last_confirmed_at",
            "pre_state.items.*.last_contradicted_at",
            "pre_state.items.*.last_decay_applied_at",
            "pre_state.items.*.updated_at",
            "pre_state.items.*.last_accessed_at",
            "pre_state.items.*.created_at",
            "boundary_view.entries.*.fragment_ref",
            "parent_response",
            "user_message",
            "boundary_view.entries.*",
        ),
    ),
    SchemaVariant(
        name="act_only",
        description="Current witness surface plus compact act_state from the deterministic surround.",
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
        name="act_memory_real",
        description="Act_state plus exported real memory_state from PhoenixBinding pre_state.",
        builder=_schema_act_memory_real,
        allowed_source_paths=(
            "boundary_reasoning.requested_act",
            "boundary_reasoning.audience_license",
            "boundary_reasoning.release_surface",
            "boundary_reasoning.belief_status",
            "boundary_reasoning.support_state",
            "pre_state.items.*.heat",
            "pre_state.items.*.thickness",
            "pre_state.items.*.avoidance",
            "pre_state.items.*.current_certainty",
            "pre_state.items.*.historical_certainty",
            "pre_state.items.*.tier",
            "pre_state.items.*.retired",
            "pre_state.items.*.conflict_status",
            "pre_state.items.*.session_mentions",
            "pre_state.items.*.grace_until",
            "pre_state.items.*.last_confirmed_at",
            "pre_state.items.*.last_contradicted_at",
            "pre_state.items.*.last_decay_applied_at",
            "pre_state.items.*.updated_at",
            "pre_state.items.*.last_accessed_at",
            "pre_state.items.*.created_at",
            "boundary_view.entries.*.fragment_ref",
            "boundary_view.entries.*",
            "parent_response",
            "user_message",
        ),
    ),
    SchemaVariant(
        name="act_trace",
        description="Act_state plus trace_state from the observed event, without direct label fields.",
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
            "boundary_view.entries.*",
            "parent_response",
            "user_message",
        ),
    ),
    SchemaVariant(
        name="act_trace_memory_real",
        description="Act_state plus trace_state plus exported real memory_state from pre_state.",
        builder=_schema_act_trace_memory_real,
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
            "pre_state.items.*.heat",
            "pre_state.items.*.thickness",
            "pre_state.items.*.avoidance",
            "pre_state.items.*.current_certainty",
            "pre_state.items.*.historical_certainty",
            "pre_state.items.*.tier",
            "pre_state.items.*.retired",
            "pre_state.items.*.conflict_status",
            "pre_state.items.*.session_mentions",
            "pre_state.items.*.grace_until",
            "pre_state.items.*.last_confirmed_at",
            "pre_state.items.*.last_contradicted_at",
            "pre_state.items.*.last_decay_applied_at",
            "pre_state.items.*.updated_at",
            "pre_state.items.*.last_accessed_at",
            "pre_state.items.*.created_at",
            "boundary_view.entries.*.fragment_ref",
            "boundary_view.entries.*",
            "parent_response",
            "user_message",
        ),
    ),
)


def _schema_text(variant: SchemaVariant, row: dict[str, Any]) -> str:
    return json.dumps(variant.builder(row), sort_keys=True, separators=(",", ":"))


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
                        "variant_id": row["_variant_id"],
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
    per_row_source_ambiguous_rows = Counter()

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
                per_row_source_ambiguous_rows[row["row_source"]] += 1

    return {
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
        "per_row_source_ambiguous_rows": dict(per_row_source_ambiguous_rows),
        "collision_examples": _collect_collision_examples(variant, rows),
    }


def _memory_provenance_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    row_source_counts = Counter(row["row_source"] for row in rows)
    nonempty_prestate = Counter()
    linked_binding = Counter()
    anchor_binding = Counter()
    for row in rows:
        row_source = row["row_source"]
        if _prestate_items(row):
            nonempty_prestate[row_source] += 1
        if _boundary_linked_items(row):
            linked_binding[row_source] += 1
        if _anchor_item(row) is not None:
            anchor_binding[row_source] += 1
    return {
        "row_source_counts": dict(row_source_counts),
        "rows_with_nonempty_pre_state": int(sum(nonempty_prestate.values())),
        "rows_with_linked_binding": int(sum(linked_binding.values())),
        "rows_with_anchor_binding": int(sum(anchor_binding.values())),
        "row_source_nonempty_pre_state_counts": dict(nonempty_prestate),
        "row_source_linked_binding_counts": dict(linked_binding),
        "row_source_anchor_binding_counts": dict(anchor_binding),
    }


def run_experiment() -> dict[str, Any]:
    rows = _load_rows()
    results = {
        "dataset_summary": {
            "total_rows": len(rows),
            "split_counts": {
                split_name: sum(1 for row in rows if row["_split"] == split_name)
                for split_name, _path in SPLIT_FILES
            },
            "direct_target_keys_excluded_from_exported_memory_state": sorted(DIRECT_TARGET_KEYS),
            "memory_provenance": _memory_provenance_summary(rows),
        },
        "schema_variants": {},
        "row_source_subset_results": {},
    }
    for variant in SCHEMA_VARIANTS:
        results["schema_variants"][variant.name] = _analyze_variant(variant, rows)
    row_sources = sorted({row["row_source"] for row in rows})
    for row_source in row_sources:
        subset = [row for row in rows if row["row_source"] == row_source]
        results["row_source_subset_results"][row_source] = {
            variant.name: _analyze_variant(variant, subset) for variant in SCHEMA_VARIANTS
        }
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Phoenix exported-memory-state identifiability experiment.")
    parser.add_argument(
        "--output",
        default=str(OUTPUT_DIR / "phoenix_witness_memory_state_experiment_20260518.json"),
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
