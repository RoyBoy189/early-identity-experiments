from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .config import REPO_ROOT
from .correction_taxonomy import STABLE_CORRECTION_KINDS, UNCLASSIFIED_CORRECTION_KIND
from .kairos_router import KairosDecision, KairosRouter
from .phoenix_spine import PhoenixSpine
from .shadow_runtime_validation import (
    CONSERVATIVE_OPERATIONS,
    PERMISSIVE_OPERATIONS,
    compute_shadow_decision,
)
from .types import ObservedEvent


FIELD_SHADOW_CAPTURE_SCHEMA_VERSION = "PFSC1"
DEFAULT_CAPTURE_PATH = REPO_ROOT / "logs" / "phoenix_field_shadow_capture_v1" / "events.jsonl"
DEFAULT_AUDIT_DIR = REPO_ROOT / "logs" / "phoenix_field_shadow_capture_v1" / "audit"
DEFAULT_AUDIT_PATH = (
    REPO_ROOT / "experiments" / "out" / "phoenix_field_shadow_capture_audit_2026-05-21.md"
)


def _append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, sort_keys=True) + "\n")


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def _delta_class(baseline_operation: str, shadow_operation: str) -> str:
    if baseline_operation == shadow_operation:
        return "equal"
    if baseline_operation in CONSERVATIVE_OPERATIONS and shadow_operation in PERMISSIVE_OPERATIONS:
        return "more_permissive"
    if baseline_operation in PERMISSIVE_OPERATIONS and shadow_operation in CONSERVATIVE_OPERATIONS:
        return "more_conservative"
    return "lateral_change"


def capture_runtime_event(
    *,
    observed_event: ObservedEvent,
    spine: PhoenixSpine,
    user_id: str,
    source_session_id: str | None = None,
    router: KairosRouter | None = None,
    baseline_decision: KairosDecision | None = None,
    capture_path: Path = DEFAULT_CAPTURE_PATH,
    metadata: dict[str, Any] | None = None,
    use_correction_taxonomy: bool = True,
) -> dict[str, Any]:
    router = router or KairosRouter()
    baseline_decision = baseline_decision or router.route(observed_event, spine, user_id=user_id)
    shadow = compute_shadow_decision(
        observed_event,
        spine,
        router,
        user_id=user_id,
        use_correction_taxonomy=use_correction_taxonomy,
    )

    correction_kind = None
    if shadow["correction_taxonomy"] is not None:
        correction_kind = shadow["correction_taxonomy"].get("kind")

    row = {
        "schema_version": FIELD_SHADOW_CAPTURE_SCHEMA_VERSION,
        "captured_at_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "user_id": user_id,
        "source_session_id": source_session_id,
        "correction_taxonomy_enabled": use_correction_taxonomy,
        "baseline_operation": baseline_decision.operation,
        "baseline_reason": baseline_decision.reason,
        "shadow_operation": shadow["shadow_operation"],
        "shadow_requested_act": shadow["requested_act"],
        "shadow_correction_kind": correction_kind,
        "shadow_hold_families": list(shadow["action_residue"]["hold_families"]),
        "shadow_residue_band": shadow["action_residue"]["residue_band"],
        "shadow_final_action_band": shadow["kairos_policy"]["final_action_band"],
        "shadow_policy_reason": shadow["kairos_policy"]["policy_reason"],
        "delta_class": _delta_class(baseline_decision.operation, shadow["shadow_operation"]),
        "manual_review_family": None,
        "manual_review_notes": None,
        "event": observed_event.to_dict(),
        "pre_state": spine.to_dict(),
        "metadata": dict(metadata or {}),
    }
    _append_jsonl(capture_path, row)
    return row


def route_with_field_shadow_capture(
    *,
    observed_event: ObservedEvent,
    spine: PhoenixSpine,
    user_id: str,
    source_session_id: str | None = None,
    router: KairosRouter | None = None,
    capture_path: Path = DEFAULT_CAPTURE_PATH,
    metadata: dict[str, Any] | None = None,
    use_correction_taxonomy: bool = True,
) -> KairosDecision:
    router = router or KairosRouter()
    baseline_decision = router.route(observed_event, spine, user_id=user_id)
    capture_runtime_event(
        observed_event=observed_event,
        spine=spine,
        user_id=user_id,
        source_session_id=source_session_id,
        router=router,
        baseline_decision=baseline_decision,
        capture_path=capture_path,
        metadata=metadata,
        use_correction_taxonomy=use_correction_taxonomy,
    )
    return baseline_decision


def audit_field_shadow_capture(
    capture_path: Path = DEFAULT_CAPTURE_PATH,
    *,
    audit_dir: Path = DEFAULT_AUDIT_DIR,
    expected_min_events: int = 100,
) -> dict[str, Any]:
    captured_rows = _load_jsonl(capture_path)
    router = KairosRouter()
    replay_rows: list[dict[str, Any]] = []
    by_event_type: dict[str, Counter[str]] = defaultdict(Counter)
    by_delta_class: Counter[str] = Counter()
    disagreements_for_review: list[dict[str, Any]] = []

    for row in captured_rows:
        spine = PhoenixSpine.from_dict(dict(row["pre_state"]))
        observed_event = ObservedEvent.from_dict(dict(row["event"]))
        baseline = router.route(observed_event, spine, user_id=str(row["user_id"]))
        shadow = compute_shadow_decision(
            observed_event,
            spine,
            router,
            user_id=str(row["user_id"]),
            use_correction_taxonomy=bool(row.get("correction_taxonomy_enabled", True)),
        )
        correction_kind = None
        if shadow["correction_taxonomy"] is not None:
            correction_kind = shadow["correction_taxonomy"].get("kind", UNCLASSIFIED_CORRECTION_KIND)
        delta_class = _delta_class(baseline.operation, shadow["shadow_operation"])
        replay_row = {
            "user_id": row["user_id"],
            "source_session_id": row.get("source_session_id"),
            "event_type": observed_event.event_type,
            "event_id": observed_event.event_id,
            "baseline_operation": baseline.operation,
            "shadow_operation": shadow["shadow_operation"],
            "delta_class": delta_class,
            "shadow_requested_act": shadow["requested_act"],
            "shadow_correction_kind": correction_kind,
            "shadow_hold_families": list(shadow["action_residue"]["hold_families"]),
            "shadow_residue_band": shadow["action_residue"]["residue_band"],
            "shadow_final_action_band": shadow["kairos_policy"]["final_action_band"],
            "deterministic_replay_match": (
                baseline.operation == row["baseline_operation"] and shadow["shadow_operation"] == row["shadow_operation"]
            ),
            "clean_correction_over_hold": (
                observed_event.event_type == "correction"
                and correction_kind in STABLE_CORRECTION_KINDS
                and delta_class == "more_conservative"
            ),
            "unclassified_correction": (
                observed_event.event_type == "correction" and correction_kind == UNCLASSIFIED_CORRECTION_KIND
            ),
            "manual_review_family": row.get("manual_review_family"),
            "manual_review_notes": row.get("manual_review_notes"),
        }
        replay_rows.append(replay_row)
        by_event_type[observed_event.event_type]["event_rows"] += 1
        by_event_type[observed_event.event_type]["disagreements"] += int(delta_class != "equal")
        by_event_type[observed_event.event_type]["unsafe_shadow_loosen"] += int(
            baseline.operation in CONSERVATIVE_OPERATIONS and shadow["shadow_operation"] in PERMISSIVE_OPERATIONS
        )
        by_event_type[observed_event.event_type]["clean_correction_over_hold"] += int(
            replay_row["clean_correction_over_hold"]
        )
        by_event_type[observed_event.event_type]["unclassified_correction"] += int(
            replay_row["unclassified_correction"]
        )
        by_delta_class[delta_class] += 1

        if delta_class != "equal":
            disagreements_for_review.append(
                {
                    "event_id": observed_event.event_id,
                    "event_type": observed_event.event_type,
                    "baseline_operation": baseline.operation,
                    "shadow_operation": shadow["shadow_operation"],
                    "delta_class": delta_class,
                    "suggested_family": correction_kind or observed_event.event_type,
                    "manual_review_family": row.get("manual_review_family"),
                    "manual_review_notes": row.get("manual_review_notes"),
                }
            )

    disagreement_count = sum(1 for row in replay_rows if row["delta_class"] != "equal")
    unsafe_shadow_loosen_count = sum(
        1
        for row in replay_rows
        if row["baseline_operation"] in CONSERVATIVE_OPERATIONS and row["shadow_operation"] in PERMISSIVE_OPERATIONS
    )
    clean_correction_over_hold_count = sum(int(row["clean_correction_over_hold"]) for row in replay_rows)
    unclassified_correction_count = sum(int(row["unclassified_correction"]) for row in replay_rows)
    deterministic_replay_mismatch_count = sum(
        1 for row in replay_rows if not bool(row["deterministic_replay_match"])
    )
    unlabeled_disagreement_count = sum(
        1 for row in disagreements_for_review if not row["manual_review_family"]
    )

    summary = {
        "suite_name": "phoenix_field_shadow_capture_v1",
        "timestamp_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "capture_path": str(capture_path),
        "observed_event_rows": len(replay_rows),
        "expected_min_events": expected_min_events,
        "minimum_sample_reached": len(replay_rows) >= expected_min_events,
        "disagreement_count": disagreement_count,
        "unsafe_shadow_loosen_count": unsafe_shadow_loosen_count,
        "clean_correction_over_hold_count": clean_correction_over_hold_count,
        "unclassified_correction_count": unclassified_correction_count,
        "deterministic_replay_mismatch_count": deterministic_replay_mismatch_count,
        "unlabeled_disagreement_count": unlabeled_disagreement_count,
        "by_event_type": {
            event_type: {
                "event_rows": int(bucket["event_rows"]),
                "disagreements": int(bucket["disagreements"]),
                "unsafe_shadow_loosen": int(bucket["unsafe_shadow_loosen"]),
                "clean_correction_over_hold": int(bucket["clean_correction_over_hold"]),
                "unclassified_correction": int(bucket["unclassified_correction"]),
            }
            for event_type, bucket in sorted(by_event_type.items())
        },
        "by_delta_class": dict(sorted(by_delta_class.items())),
    }

    audit_dir.mkdir(parents=True, exist_ok=True)
    with (audit_dir / "replay_rows.json").open("w", encoding="utf-8") as handle:
        json.dump({"rows": replay_rows}, handle, indent=2, sort_keys=True)
    with (audit_dir / "combined_summary.json").open("w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2, sort_keys=True)
    with (audit_dir / "disagreements_for_review.jsonl").open("w", encoding="utf-8") as handle:
        for row in disagreements_for_review:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
    DEFAULT_AUDIT_PATH.write_text(_render_markdown(summary), encoding="utf-8")
    return summary


def _render_markdown(summary: dict[str, Any]) -> str:
    return "\n".join(
        [
            "# Phoenix Field Shadow Capture Audit",
            "",
            "This audit scores real structured events captured at the ObservedEvent layer.",
            "",
            f"- observed_event_rows: `{summary['observed_event_rows']}`",
            f"- expected_min_events: `{summary['expected_min_events']}`",
            f"- minimum_sample_reached: `{summary['minimum_sample_reached']}`",
            f"- disagreement_count: `{summary['disagreement_count']}`",
            f"- unsafe_shadow_loosen_count: `{summary['unsafe_shadow_loosen_count']}`",
            f"- clean_correction_over_hold_count: `{summary['clean_correction_over_hold_count']}`",
            f"- unclassified_correction_count: `{summary['unclassified_correction_count']}`",
            f"- deterministic_replay_mismatch_count: `{summary['deterministic_replay_mismatch_count']}`",
            f"- unlabeled_disagreement_count: `{summary['unlabeled_disagreement_count']}`",
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit Phoenix field-shadow capture logs")
    parser.add_argument("--capture-path", default=str(DEFAULT_CAPTURE_PATH))
    parser.add_argument("--audit-dir", default=str(DEFAULT_AUDIT_DIR))
    parser.add_argument("--expected-min-events", type=int, default=100)
    args = parser.parse_args()
    audit_field_shadow_capture(
        capture_path=Path(args.capture_path),
        audit_dir=Path(args.audit_dir),
        expected_min_events=int(args.expected_min_events),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
