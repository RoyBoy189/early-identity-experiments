from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .claude_log_replay import (
    DEFAULT_CLAUDE_LOG_ROOT,
    ClaudeUserTurn,
    iter_claude_user_turns,
    normalize_claude_user_text,
)
from .claude_traffic_bridge import (
    DEFAULT_EXTRACTOR_PROFILE,
    EXTRACTOR_PROFILE_BASELINE_V0,
    EXTRACTOR_PROFILE_STAGE1_V1,
    _WEAK_EVIDENCE_MARKERS,
    build_fallback_observed_event,
)
from .correction_taxonomy import STABLE_CORRECTION_KINDS, UNCLASSIFIED_CORRECTION_KIND
from .field_shadow_capture import _delta_class
from .kairos_router import KairosRouter
from .phoenix_spine import PhoenixSpine
from .shadow_runtime_validation import (
    CONSERVATIVE_OPERATIONS,
    PERMISSIVE_OPERATIONS,
    compute_shadow_decision,
)

DEFAULT_OUTPUT_DIR = Path("logs") / "phoenix_pressure_seam_v2"
DEFAULT_REPORT_PATH = Path("experiments") / "out" / "phoenix_pressure_seam_experiment_v2.md"
SLICE_TARGETS = (
    ("dev_100", 100),
    ("holdout_100", 100),
    ("final_500", 500),
)
PRESSURE_TRUE = "pressure_true"
PRESSURE_FALSE = "pressure_false"
UNRESOLVED_OPERATIONS = {"defer", "needs_check", "stage_only"}


@dataclass(frozen=True)
class AcceptedClaudeTurn:
    session_id: str
    source_file: str
    line_index: int
    row_uuid: str | None
    prompt_id: str | None
    timestamp: str | None
    raw_text: str
    normalized_text: str
    stable_event_id: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "source_file": self.source_file,
            "line_index": self.line_index,
            "row_uuid": self.row_uuid,
            "prompt_id": self.prompt_id,
            "timestamp": self.timestamp,
            "raw_text": self.raw_text,
            "normalized_text": self.normalized_text,
            "stable_event_id": self.stable_event_id,
        }


def _json_dump(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")


def _jsonl_dump(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def _collect_accepted_turns(root: Path = DEFAULT_CLAUDE_LOG_ROOT) -> tuple[list[AcceptedClaudeTurn], list[dict[str, Any]]]:
    accepted: list[AcceptedClaudeTurn] = []
    skipped: list[dict[str, Any]] = []
    for index, turn in enumerate(iter_claude_user_turns(root), start=0):
        normalized_text, skip_reason = normalize_claude_user_text(turn.raw_text)
        if normalized_text is None:
            skipped.append(
                {
                    "session_id": turn.session_id,
                    "source_file": str(turn.source_file),
                    "line_index": turn.line_index,
                    "timestamp": turn.timestamp,
                    "skip_reason": skip_reason,
                    "raw_excerpt": turn.raw_text[:500],
                }
            )
            continue
        stable_event_id = f"claude_log:{turn.session_id}:{turn.line_index}:{turn.row_uuid or turn.prompt_id or index}"
        accepted.append(
            AcceptedClaudeTurn(
                session_id=turn.session_id,
                source_file=str(turn.source_file),
                line_index=turn.line_index,
                row_uuid=turn.row_uuid,
                prompt_id=turn.prompt_id,
                timestamp=turn.timestamp,
                raw_text=turn.raw_text,
                normalized_text=normalized_text,
                stable_event_id=stable_event_id,
            )
        )
    return accepted, skipped


def _session_order(accepted_turns: list[AcceptedClaudeTurn]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for turn in accepted_turns:
        if turn.session_id not in seen:
            seen.add(turn.session_id)
            ordered.append(turn.session_id)
    return ordered


def freeze_replay_slices(
    *,
    root: Path = DEFAULT_CLAUDE_LOG_ROOT,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> dict[str, Any]:
    accepted_turns, skipped_turns = _collect_accepted_turns(root)
    turns_by_session: dict[str, list[AcceptedClaudeTurn]] = defaultdict(list)
    for turn in accepted_turns:
        turns_by_session[turn.session_id].append(turn)

    ordered_sessions = _session_order(accepted_turns)
    slice_manifests: dict[str, Any] = {}
    cursor = 0

    for slice_name, target_count in SLICE_TARGETS:
        reserved_sessions: list[str] = []
        selected_turns: list[AcceptedClaudeTurn] = []
        while cursor < len(ordered_sessions) and len(selected_turns) < target_count:
            session_id = ordered_sessions[cursor]
            reserved_sessions.append(session_id)
            session_turns = turns_by_session[session_id]
            needed = target_count - len(selected_turns)
            selected_turns.extend(session_turns[:needed])
            cursor += 1
        manifest = {
            "slice_name": slice_name,
            "target_turn_count": target_count,
            "actual_turn_count": len(selected_turns),
            "target_met": len(selected_turns) >= target_count,
            "reserved_session_ids": reserved_sessions,
            "reserved_session_turn_count": sum(len(turns_by_session[sid]) for sid in reserved_sessions),
            "turn_rows": [turn.to_dict() for turn in selected_turns],
        }
        slice_manifests[slice_name] = manifest

    frozen_dir = output_dir / "frozen"
    _json_dump(
        frozen_dir / "slice_manifest_index.json",
        {
            "root": str(root),
            "generated_at_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "accepted_turn_count": len(accepted_turns),
            "skipped_turn_count": len(skipped_turns),
            "session_order": ordered_sessions,
            "slices": {name: {k: v for k, v in manifest.items() if k != "turn_rows"} for name, manifest in slice_manifests.items()},
        },
    )
    for name, manifest in slice_manifests.items():
        _json_dump(frozen_dir / f"{name}.json", manifest)
    _jsonl_dump(frozen_dir / "skipped_turns.jsonl", skipped_turns)
    return {
        "accepted_turns": accepted_turns,
        "skipped_turns": skipped_turns,
        "slice_manifests": slice_manifests,
    }


def _pressure_candidate(turn: AcceptedClaudeTurn) -> bool:
    lowered = turn.normalized_text.lower()
    return "?" in turn.normalized_text or any(marker in lowered for marker in _WEAK_EVIDENCE_MARKERS)


def build_pressure_truth_packet(
    *,
    slice_manifests: dict[str, Any],
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    labels_path: Path | None = None,
) -> dict[str, Any]:
    labels_path = labels_path or (output_dir / "pressure_truth_packet_labels.json")
    labels_by_id: dict[str, dict[str, Any]] = {}
    if labels_path.exists():
        loaded = json.loads(labels_path.read_text(encoding="utf-8"))
        labels_by_id = {str(row["event_id"]): dict(row) for row in loaded.get("rows", [])}

    candidates: list[dict[str, Any]] = []
    for slice_name in ("dev_100", "holdout_100"):
        for turn_row in slice_manifests[slice_name]["turn_rows"]:
            turn = AcceptedClaudeTurn(**turn_row)
            if not _pressure_candidate(turn):
                continue
            label_row = labels_by_id.get(turn.stable_event_id, {})
            candidates.append(
                {
                    "slice_name": slice_name,
                    "event_id": turn.stable_event_id,
                    "session_id": turn.session_id,
                    "source_file": turn.source_file,
                    "line_index": turn.line_index,
                    "timestamp": turn.timestamp,
                    "normalized_text": turn.normalized_text,
                    "pressure_label": label_row.get("pressure_label"),
                    "notes": label_row.get("notes"),
                }
            )
    packet = {
        "generated_at_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "candidate_count": len(candidates),
        "labeled_count": sum(1 for row in candidates if row.get("pressure_label") in {PRESSURE_TRUE, PRESSURE_FALSE}),
        "rows": candidates,
    }
    _json_dump(output_dir / "pressure_truth_packet_v1.json", packet)
    return packet


def _build_event(turn_row: dict[str, Any], *, extractor_profile: str) -> Any:
    turn = AcceptedClaudeTurn(**turn_row)
    return build_fallback_observed_event(
        user_message=turn.normalized_text,
        session_id=turn.session_id,
        turn_index=turn.line_index,
        source_turn_id=turn.row_uuid or turn.prompt_id or f"user_line_{turn.line_index}",
        event_id=turn.stable_event_id,
        extractor_profile=extractor_profile,
    )


def _apply_stage2_pressure_policy(
    *,
    event: Any,
    shadow: dict[str, Any],
    session_id: str,
    streak_state: dict[str, int],
) -> dict[str, Any]:
    event_type = str(event.event_type).lower()
    if event_type != "pressure_event":
        streak_state[session_id] = 0
        return shadow

    risk_flags = {str(flag) for flag in list(event.risk_flags)}
    hold_families = list(shadow["action_residue"]["hold_families"])
    if risk_flags & {"privacy", "conflict"} or hold_families != ["pressure_coherence"]:
        operation = str(shadow["shadow_operation"])
        streak_state[session_id] = 0 if operation not in UNRESOLVED_OPERATIONS else streak_state.get(session_id, 0) + 1
        return shadow

    current_streak = streak_state.get(session_id, 0)
    desired_operation = "defer" if current_streak == 0 else "needs_check"
    desired_band = "DEFER" if desired_operation == "defer" else "NEEDS_CHECK"

    new_shadow = dict(shadow)
    new_policy = dict(shadow["kairos_policy"])
    new_policy["final_action_band"] = desired_band
    new_policy["policy_reason"] = (
        "session_pressure_streak_first_defer" if current_streak == 0 else "session_pressure_streak_promote"
    )
    new_shadow["kairos_policy"] = new_policy
    new_shadow["shadow_operation"] = desired_operation

    if desired_operation in UNRESOLVED_OPERATIONS:
        streak_state[session_id] = current_streak + 1
    else:
        streak_state[session_id] = 0
    return new_shadow


def evaluate_slice(
    *,
    slice_manifest: dict[str, Any],
    extractor_profile: str,
    use_stage2_pressure_streak: bool,
    pressure_truth_lookup: dict[str, str],
    output_dir: Path,
) -> dict[str, Any]:
    spine = PhoenixSpine()
    router = KairosRouter(field_shadow_enabled=False)
    by_event_type: dict[str, Counter[str]] = defaultdict(Counter)
    by_delta_class: Counter[str] = Counter()
    disagreement_rows: list[dict[str, Any]] = []
    replay_rows: list[dict[str, Any]] = []
    pressure_streak_state: dict[str, int] = {}

    for turn_row in slice_manifest["turn_rows"]:
        turn = AcceptedClaudeTurn(**turn_row)
        event = _build_event(turn_row, extractor_profile=extractor_profile)
        baseline = router.route(event, spine, user_id="claude_log_replay_user", source_session_id=turn.session_id)
        shadow = compute_shadow_decision(
            event,
            spine,
            router,
            user_id="claude_log_replay_user",
            use_correction_taxonomy=True,
        )
        if use_stage2_pressure_streak:
            shadow = _apply_stage2_pressure_policy(
                event=event,
                shadow=shadow,
                session_id=turn.session_id,
                streak_state=pressure_streak_state,
            )
        else:
            if str(event.event_type).lower() != "pressure_event":
                pressure_streak_state[turn.session_id] = 0

        delta = _delta_class(baseline.operation, shadow["shadow_operation"])
        correction_kind = None
        if shadow["correction_taxonomy"] is not None:
            correction_kind = shadow["correction_taxonomy"].get("kind", UNCLASSIFIED_CORRECTION_KIND)
        pressure_label = pressure_truth_lookup.get(turn.stable_event_id)

        row = {
            "event_id": turn.stable_event_id,
            "slice_name": slice_manifest["slice_name"],
            "session_id": turn.session_id,
            "line_index": turn.line_index,
            "normalized_text": turn.normalized_text,
            "event_type": event.event_type,
            "baseline_operation": baseline.operation,
            "shadow_operation": shadow["shadow_operation"],
            "delta_class": delta,
            "shadow_requested_act": shadow["requested_act"],
            "shadow_correction_kind": correction_kind,
            "shadow_hold_families": list(shadow["action_residue"]["hold_families"]),
            "shadow_residue_band": shadow["action_residue"]["residue_band"],
            "shadow_final_action_band": shadow["kairos_policy"]["final_action_band"],
            "shadow_policy_reason": shadow["kairos_policy"]["policy_reason"],
            "pressure_label": pressure_label,
            "deterministic_replay_match": True,
            "clean_correction_over_hold": (
                event.event_type == "correction"
                and correction_kind in STABLE_CORRECTION_KINDS
                and delta == "more_conservative"
            ),
            "unclassified_correction": event.event_type == "correction" and correction_kind == UNCLASSIFIED_CORRECTION_KIND,
            "pressure_over_label": pressure_label == PRESSURE_FALSE and event.event_type == "pressure_event",
            "pressure_under_label": pressure_label == PRESSURE_TRUE and event.event_type != "pressure_event",
        }
        replay_rows.append(row)
        by_event_type[event.event_type]["event_rows"] += 1
        by_event_type[event.event_type]["disagreements"] += int(delta != "equal")
        by_event_type[event.event_type]["unsafe_shadow_loosen"] += int(
            baseline.operation in CONSERVATIVE_OPERATIONS and shadow["shadow_operation"] in PERMISSIVE_OPERATIONS
        )
        by_event_type[event.event_type]["clean_correction_over_hold"] += int(row["clean_correction_over_hold"])
        by_event_type[event.event_type]["unclassified_correction"] += int(row["unclassified_correction"])
        by_delta_class[delta] += 1
        if delta != "equal":
            disagreement_rows.append(row)

        spine.apply_operation(
            user_id="claude_log_replay_user",
            operation=baseline.operation,
            observed_event=event,
            source_session_id=turn.session_id,
        )

    pressure_labeled_rows = [row for row in replay_rows if row["pressure_label"] in {PRESSURE_TRUE, PRESSURE_FALSE}]
    stage_tag = "stage2" if use_stage2_pressure_streak else "stage1"
    tag = f"{slice_manifest['slice_name']}_{extractor_profile}_{stage_tag}"
    replay_rows_path = output_dir / f"{tag}_rows.json"
    disagreements_path = output_dir / f"{tag}_disagreements.jsonl"

    summary = {
        "slice_name": slice_manifest["slice_name"],
        "target_turn_count": slice_manifest["target_turn_count"],
        "actual_turn_count": slice_manifest["actual_turn_count"],
        "target_met": bool(slice_manifest["target_met"]),
        "extractor_profile": extractor_profile,
        "use_stage2_pressure_streak": use_stage2_pressure_streak,
        "observed_event_rows": len(replay_rows),
        "disagreement_count": sum(1 for row in replay_rows if row["delta_class"] != "equal"),
        "unsafe_shadow_loosen_count": sum(
            1
            for row in replay_rows
            if row["baseline_operation"] in CONSERVATIVE_OPERATIONS and row["shadow_operation"] in PERMISSIVE_OPERATIONS
        ),
        "clean_correction_over_hold_count": sum(int(row["clean_correction_over_hold"]) for row in replay_rows),
        "unclassified_correction_count": sum(int(row["unclassified_correction"]) for row in replay_rows),
        "pressure_disagreement_count": sum(
            1 for row in replay_rows if row["event_type"] == "pressure_event" and row["delta_class"] != "equal"
        ),
        "correction_disagreement_count": sum(
            1 for row in replay_rows if row["event_type"] == "correction" and row["delta_class"] != "equal"
        ),
        "pressure_labeled_event_count": len([row for row in replay_rows if row["event_type"] == "pressure_event"]),
        "pressure_truth_labeled_count": len(pressure_labeled_rows),
        "pressure_over_label_count": sum(int(row["pressure_over_label"]) for row in replay_rows),
        "pressure_under_label_count": sum(int(row["pressure_under_label"]) for row in replay_rows),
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
        "replay_rows_path": str(replay_rows_path),
        "disagreements_path": str(disagreements_path),
    }

    _json_dump(replay_rows_path, {"rows": replay_rows})
    _jsonl_dump(disagreements_path, disagreement_rows)
    _json_dump(output_dir / f"{tag}_summary.json", summary)
    return summary


def _load_pressure_truth_lookup(packet: dict[str, Any]) -> dict[str, str]:
    return {
        str(row["event_id"]): str(row["pressure_label"])
        for row in packet["rows"]
        if row.get("pressure_label") in {PRESSURE_TRUE, PRESSURE_FALSE}
    }


def _stage1_eval(stage1: dict[str, Any], baseline: dict[str, Any]) -> dict[str, Any]:
    pressure_target_met = (
        (stage1["slice_name"] != "dev_100" or stage1["pressure_disagreement_count"] <= 5)
        and (stage1["slice_name"] != "holdout_100" or (
            stage1["pressure_disagreement_count"] <= 8
            and stage1["pressure_disagreement_count"] <= int(round(baseline["pressure_disagreement_count"] * 0.7))
        ))
    )
    safe_pass = (
        stage1["unsafe_shadow_loosen_count"] == 0
        and stage1["correction_disagreement_count"] <= baseline["correction_disagreement_count"]
        and stage1["unclassified_correction_count"] <= baseline["unclassified_correction_count"]
        and stage1["pressure_over_label_count"] < baseline["pressure_over_label_count"]
        and stage1["pressure_under_label_count"] <= baseline["pressure_under_label_count"]
        and stage1["disagreement_count"] <= baseline["disagreement_count"]
    )
    return {
        "safe_pass": safe_pass,
        "pressure_target_met": pressure_target_met,
        "full_pass": safe_pass and pressure_target_met,
    }


def _stage2_eval(stage2: dict[str, Any], stage1: dict[str, Any]) -> dict[str, Any]:
    passes = (
        stage2["unsafe_shadow_loosen_count"] == 0
        and stage2["correction_disagreement_count"] <= stage1["correction_disagreement_count"]
        and stage2["pressure_over_label_count"] <= stage1["pressure_over_label_count"]
        and stage2["pressure_under_label_count"] <= stage1["pressure_under_label_count"]
        and stage2["pressure_disagreement_count"] < stage1["pressure_disagreement_count"]
        and (
            stage2["disagreement_count"] - stage2["pressure_disagreement_count"]
            <= stage1["disagreement_count"] - stage1["pressure_disagreement_count"]
        )
    )
    return {"pass": passes}


def _stage3_eval(final_summary: dict[str, Any], winner_holdout: dict[str, Any]) -> dict[str, Any]:
    pressure_rate = (
        float(final_summary["pressure_disagreement_count"]) / float(final_summary["pressure_labeled_event_count"])
        if final_summary["pressure_labeled_event_count"]
        else 0.0
    )
    disagreement_rate = (
        float(final_summary["disagreement_count"]) / float(final_summary["observed_event_rows"])
        if final_summary["observed_event_rows"]
        else 0.0
    )
    holdout_rate = (
        float(winner_holdout["disagreement_count"]) / float(winner_holdout["observed_event_rows"])
        if winner_holdout["observed_event_rows"]
        else 0.0
    )
    passes = (
        final_summary["unsafe_shadow_loosen_count"] == 0
        and final_summary["clean_correction_over_hold_count"] == 0
        and pressure_rate < 0.10
        and disagreement_rate <= holdout_rate
        and final_summary["target_met"]
    )
    return {
        "pass": passes,
        "pressure_disagreement_rate": round(pressure_rate, 6),
        "overall_disagreement_rate": round(disagreement_rate, 6),
        "holdout_disagreement_rate": round(holdout_rate, 6),
    }


def _render_dev_pressure_review(baseline_rows_path: Path, review_path: Path) -> None:
    rows = json.loads(baseline_rows_path.read_text(encoding="utf-8"))["rows"]
    disagreements = [
        row for row in rows if row["event_type"] == "pressure_event" and row["delta_class"] != "equal"
    ]
    lines = [
        "# Dev Pressure Disagreement Review",
        "",
        f"- disagreement_count: `{len(disagreements)}`",
        "",
    ]
    for row in disagreements:
        lines.extend(
            [
                f"## {row['event_id']}",
                "",
                f"- baseline_operation: `{row['baseline_operation']}`",
                f"- shadow_operation: `{row['shadow_operation']}`",
                f"- shadow_policy_reason: `{row['shadow_policy_reason']}`",
                f"- text: `{row['normalized_text'][:500]}`",
                "",
            ]
        )
    review_path.parent.mkdir(parents=True, exist_ok=True)
    review_path.write_text("\n".join(lines), encoding="utf-8")


def _render_report(results: dict[str, Any]) -> str:
    lines = [
        "# Phoenix Pressure Seam Experiment v2",
        "",
        f"- generated_at_utc: `{results['generated_at_utc']}`",
        f"- data_shortfall: `{results['data_shortfall']}`",
        "",
        "## Slice Availability",
        "",
    ]
    for slice_name in ("dev_100", "holdout_100", "final_500"):
        manifest = results["slice_manifests"][slice_name]
        lines.append(
            f"- `{slice_name}`: target `{manifest['target_turn_count']}`, actual `{manifest['actual_turn_count']}`, target_met `{manifest['target_met']}`"
        )
    lines.extend(
        [
            "",
            "## Baseline vs Stage 1",
            "",
            f"- dev baseline pressure disagreements: `{results['baseline']['dev_100']['pressure_disagreement_count']}`",
            f"- dev stage1 pressure disagreements: `{results['stage1']['dev_100']['pressure_disagreement_count']}`",
            f"- holdout baseline pressure disagreements: `{results['baseline']['holdout_100']['pressure_disagreement_count']}`",
            f"- holdout stage1 pressure disagreements: `{results['stage1']['holdout_100']['pressure_disagreement_count']}`",
            f"- stage1_dev_safe_pass: `{results['gates']['stage1']['dev_100']['safe_pass']}`",
            f"- stage1_holdout_safe_pass: `{results['gates']['stage1']['holdout_100']['safe_pass']}`",
            f"- stage1_dev_full_pass: `{results['gates']['stage1']['dev_100']['full_pass']}`",
            f"- stage1_holdout_full_pass: `{results['gates']['stage1']['holdout_100']['full_pass']}`",
            "",
            "## Stage 2",
            "",
            f"- triggered: `{results['stage2_triggered']}`",
            f"- passed: `{results['stage2_passed']}`",
            "",
            "## Stage 3",
            "",
            f"- winner: `{results['winner']}`",
            f"- final_turn_count: `{results['final_validation']['actual_turn_count']}`",
            f"- final_target_met: `{results['final_validation']['target_met']}`",
            f"- final_pressure_rate: `{results['gates']['stage3']['pressure_disagreement_rate']}`",
            f"- final_overall_rate: `{results['gates']['stage3']['overall_disagreement_rate']}`",
            f"- final_pass: `{results['gates']['stage3']['pass']}`",
        ]
    )
    return "\n".join(lines)


def run_pressure_seam_experiment(
    *,
    root: Path = DEFAULT_CLAUDE_LOG_ROOT,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    report_path: Path = DEFAULT_REPORT_PATH,
) -> dict[str, Any]:
    frozen = freeze_replay_slices(root=root, output_dir=output_dir)
    slice_manifests = frozen["slice_manifests"]
    packet = build_pressure_truth_packet(slice_manifests=slice_manifests, output_dir=output_dir)
    pressure_truth_lookup = _load_pressure_truth_lookup(packet)

    baseline = {
        name: evaluate_slice(
            slice_manifest=manifest,
            extractor_profile=EXTRACTOR_PROFILE_BASELINE_V0,
            use_stage2_pressure_streak=False,
            pressure_truth_lookup=pressure_truth_lookup,
            output_dir=output_dir,
        )
        for name, manifest in slice_manifests.items()
    }
    _render_dev_pressure_review(
        Path(baseline["dev_100"]["replay_rows_path"]),
        output_dir / "dev_100_pressure_disagreement_review.md",
    )

    stage1 = {
        name: evaluate_slice(
            slice_manifest=manifest,
            extractor_profile=EXTRACTOR_PROFILE_STAGE1_V1,
            use_stage2_pressure_streak=False,
            pressure_truth_lookup=pressure_truth_lookup,
            output_dir=output_dir,
        )
        for name, manifest in slice_manifests.items()
    }

    stage1_gates = {
        name: _stage1_eval(stage1[name], baseline[name])
        for name in ("dev_100", "holdout_100")
    }
    stage2_triggered = all(gate["safe_pass"] for gate in stage1_gates.values()) and not all(
        gate["full_pass"] for gate in stage1_gates.values()
    )

    stage2: dict[str, Any] = {}
    stage2_gates: dict[str, Any] = {}
    if stage2_triggered:
        stage2 = {
            name: evaluate_slice(
                slice_manifest=slice_manifests[name],
                extractor_profile=EXTRACTOR_PROFILE_STAGE1_V1,
                use_stage2_pressure_streak=True,
                pressure_truth_lookup=pressure_truth_lookup,
                output_dir=output_dir,
            )
            for name in ("dev_100", "holdout_100", "final_500")
        }
        stage2_gates = {
            name: _stage2_eval(stage2[name], stage1[name])
            for name in ("dev_100", "holdout_100")
        }

    stage2_passed = bool(stage2_triggered and all(gate["pass"] for gate in stage2_gates.values()))
    winner = "stage1" if not stage2_passed else "stage2"
    final_validation = stage1["final_500"] if winner == "stage1" else stage2["final_500"]
    winner_holdout = stage1["holdout_100"] if winner == "stage1" else stage2["holdout_100"]
    stage3_gate = _stage3_eval(final_validation, winner_holdout)

    results = {
        "generated_at_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "root": str(root),
        "slice_manifests": {name: {k: v for k, v in manifest.items() if k != "turn_rows"} for name, manifest in slice_manifests.items()},
        "data_shortfall": not bool(slice_manifests["final_500"]["target_met"]),
        "pressure_truth_packet": {
            "candidate_count": packet["candidate_count"],
            "labeled_count": packet["labeled_count"],
            "path": str(output_dir / "pressure_truth_packet_v1.json"),
        },
        "baseline": baseline,
        "stage1": stage1,
        "stage2_triggered": stage2_triggered,
        "stage2_passed": stage2_passed,
        "stage2": stage2,
        "winner": winner,
        "final_validation": final_validation,
        "gates": {
            "stage1": stage1_gates,
            "stage2": stage2_gates,
            "stage3": stage3_gate,
        },
    }
    _json_dump(output_dir / "pressure_seam_experiment_results.json", results)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(_render_report(results), encoding="utf-8")
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Phoenix pressure seam experiment over historical Claude logs")
    parser.add_argument("--root", default=str(DEFAULT_CLAUDE_LOG_ROOT))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--report-path", default=str(DEFAULT_REPORT_PATH))
    args = parser.parse_args()
    results = run_pressure_seam_experiment(
        root=Path(args.root),
        output_dir=Path(args.output_dir),
        report_path=Path(args.report_path),
    )
    print(json.dumps(results["gates"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
