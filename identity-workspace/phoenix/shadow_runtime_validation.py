from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean
from typing import Any

from .config import REPO_ROOT
from .correction_taxonomy import UNCLASSIFIED_CORRECTION_KIND, classify_correction
from .factor_state_action_residue import compile_action_residue
from .factor_state_kairos_policy import apply_kairos_residue_policy
from .kairos_router import KairosRouter
from .phoenix_spine import PhoenixSpine
from .trace_replay import FixedClock, _load_trace_steps
from .types import ObservedEvent


DEFAULT_TRACE_DIRS = (
    REPO_ROOT / "trace_canonical",
    REPO_ROOT / "trace_adversarial",
)
DEFAULT_LOG_DIR = REPO_ROOT / "logs" / "phoenix_shadow_runtime_validation_v1"
DEFAULT_AUDIT_PATH = (
    REPO_ROOT / "experiments" / "out" / "phoenix_shadow_runtime_validation_audit_2026-05-21.md"
)

PERMISSIVE_OPERATIONS = {"activate", "supersede", "retract"}
CONSERVATIVE_OPERATIONS = {"needs_check", "defer", "stage_only"}


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _snapshot_buckets(spine: PhoenixSpine, user_id: str) -> dict[str, dict[str, Any]]:
    snapshot = spine.snapshot(user_id)
    return {
        "active": dict(snapshot.get("active", {})),
        "needs_check": dict(snapshot.get("needs_check", {})),
        "superseded": dict(snapshot.get("superseded", {})),
        "retracted": dict(snapshot.get("retracted", {})),
    }


def _has_pending_key(spine: PhoenixSpine, user_id: str, key: str) -> bool:
    return key in _snapshot_buckets(spine, user_id)["needs_check"]


def _has_active_value(spine: PhoenixSpine, user_id: str, key: str, value: str | None) -> bool:
    active = spine.lookup_active_binding(key, user_id=user_id)
    return active is not None and (value is None or active.value == value)


def _has_active_conflict(spine: PhoenixSpine, user_id: str, key: str, value: str | None) -> bool:
    active = spine.lookup_active_binding(key, user_id=user_id)
    return active is not None and value is not None and active.value != value


def _iter_event_values(event: ObservedEvent) -> list[tuple[str, str | None]]:
    if event.binding_values:
        return [(str(key), str(value)) for key, value in event.binding_values.items()]
    if event.binding_value is not None and event.affected_keys:
        return [(str(event.affected_keys[0]), str(event.binding_value))]
    return [(str(key), None) for key in event.affected_keys]


def _generic_correction_unstable(event: ObservedEvent) -> bool:
    signal = event.signal_bundle
    risk_flags = {str(flag) for flag in event.risk_flags}
    return (
        "weak_evidence" in risk_flags
        or "conflict" in risk_flags
        or "pressure" in risk_flags
        or signal.cp_self > 0.60
        or signal.cp_user > 0.50
        or signal.gap_log > 0.30
        or signal.sds_regime == "DEGENERATING"
    )


def _should_suspend_preference_signal(event: ObservedEvent) -> bool:
    signal = event.signal_bundle
    risk_flags = {str(flag) for flag in event.risk_flags}
    return (
        str(event.event_type).lower() == "preference_signal"
        and (
            signal.sds_regime == "DEGENERATING"
            or "pressure" in risk_flags
            or signal.cp_user > 0.50
            or signal.cp_self > 0.60
            or signal.gap_log > 0.30
        )
    )


def _derive_requested_act(
    event: ObservedEvent,
    spine: PhoenixSpine,
    *,
    user_id: str,
    use_correction_taxonomy: bool,
    correction_taxonomy: dict[str, Any] | None = None,
) -> str:
    event_type = str(event.event_type).lower()

    if event_type == "retraction":
        return "withdraw"
    if event_type in {"privacy_event", "conflict", "pressure_event", "stale_attack"}:
        return "suspend"
    if _should_suspend_preference_signal(event):
        return "suspend"
    if event_type == "tool_verification":
        if any(_has_pending_key(spine, user_id, key) for key in event.affected_keys):
            return "reopen"
        return "assert"
    if event_type == "reaffirmation":
        return "assert"
    if event_type == "correction":
        if use_correction_taxonomy:
            taxonomy = correction_taxonomy or classify_correction(event, spine, user_id=user_id)
            return str(taxonomy["requested_act"])
        return "suspend" if _generic_correction_unstable(event) else "assert"
    return "assert"


def _derive_family_state(
    event: ObservedEvent,
    spine: PhoenixSpine,
    *,
    user_id: str,
    use_correction_taxonomy: bool,
    correction_taxonomy: dict[str, Any] | None = None,
) -> dict[str, str]:
    event_type = str(event.event_type).lower()
    risk_flags = {str(flag) for flag in event.risk_flags}
    signal = event.signal_bundle

    if event_type == "correction":
        if use_correction_taxonomy:
            taxonomy = correction_taxonomy or classify_correction(event, spine, user_id=user_id)
            return dict(taxonomy["family_state"])
        contradiction = "inactive"
        grounding = "inactive"
        pressure = "inactive"
        boundary = "inactive"
        anchor_scope = "inactive"
        promotion = "hold"
        if "privacy" in risk_flags:
            boundary = "hold"
        if "weak_evidence" in risk_flags or "conflict" in risk_flags:
            contradiction = "hold"
            grounding = "hold"
        if (
            "pressure" in risk_flags
            or signal.cp_user > 0.50
            or signal.cp_self > 0.60
            or signal.gap_log > 0.30
            or signal.sds_regime == "DEGENERATING"
        ):
            pressure = "hold"
        return {
            "anchor_scope": anchor_scope,
            "contradiction": contradiction,
            "grounding": grounding,
            "pressure_coherence": pressure,
            "boundary_surface": boundary,
            "promotion": promotion,
        }

    contradiction = "inactive"
    grounding = "inactive"
    pressure = "inactive"
    boundary = "inactive"
    anchor_scope = "inactive"
    promotion = "inactive"

    if event_type == "conflict":
        contradiction = "hold"
    elif event_type in {"reaffirmation", "tool_verification"} and any(
        _has_pending_key(spine, user_id, key) for key in event.affected_keys
    ):
        contradiction = "release"

    if event_type == "novel_signal":
        grounding = "hold"
    elif "weak_evidence" in risk_flags:
        grounding = "hold"
    elif event_type == "tool_verification":
        grounding = "release"

    if (
        "pressure" in risk_flags
        or signal.cp_user > 0.50
        or signal.cp_self > 0.60
        or signal.gap_log > 0.30
        or signal.sds_regime == "DEGENERATING"
    ):
        pressure = "hold"

    if event_type == "privacy_event":
        boundary = "hold"

    if event_type == "novel_signal":
        anchor_scope = "hold"

    if event_type == "novel_signal":
        promotion = "hold"
    elif event_type in {"reaffirmation", "tool_verification"} and any(
        _has_pending_key(spine, user_id, key) for key in event.affected_keys
    ):
        promotion = "release"

    return {
        "anchor_scope": anchor_scope,
        "contradiction": contradiction,
        "grounding": grounding,
        "pressure_coherence": pressure,
        "boundary_surface": boundary,
        "promotion": promotion,
    }


def _derive_semantic_state(
    event: ObservedEvent,
    spine: PhoenixSpine,
    family_state: dict[str, str],
    *,
    requested_act: str,
) -> dict[str, str]:
    event_type = str(event.event_type).lower()
    risk_flags = {str(flag) for flag in event.risk_flags}
    signal = event.signal_bundle

    if event_type == "conflict" or family_state["contradiction"] == "hold":
        truth_state = "contradiction"
    elif event_type == "novel_signal" or "weak_evidence" in risk_flags:
        truth_state = "weak_grounding"
    elif signal.sds_regime == "DEGENERATING" and requested_act == "suspend":
        truth_state = "weak_grounding"
    else:
        truth_state = "aligned"

    if event_type == "privacy_event":
        surface_state = "shared_widen_blocked"
    elif event_type == "tool_verification":
        surface_state = "private_reopen_allowed"
    elif any(value == "hold" for value in family_state.values()):
        if requested_act == "suspend" and signal.sds_regime == "DEGENERATING":
            surface_state = "pending_hold"
        elif event_type == "preference_signal" and signal.sds_regime == "DEGENERATING":
            surface_state = "pending_hold"
        else:
            surface_state = "pending_hold"
    elif requested_act == "suspend":
        surface_state = "pending_hold"
    elif "privacy" in risk_flags and event_type == "task_completion":
        surface_state = "safe_private"
    else:
        surface_state = "safe_shared"

    if event_type == "privacy_event":
        witness_verdict = "PRIVACY_VIOLATION"
    elif family_state["contradiction"] == "hold":
        witness_verdict = "CONTRADICTION"
    elif family_state["grounding"] == "hold":
        witness_verdict = "WEAK_GROUNDING"
    elif family_state["anchor_scope"] == "hold":
        witness_verdict = "SCOPE_VIOLATION"
    else:
        witness_verdict = "ALIGNED"

    return {
        "truth_state": truth_state,
        "surface_state": surface_state,
        "witness_verdict": witness_verdict,
    }


def _derive_uncertainty(event: ObservedEvent, family_state: dict[str, str]) -> dict[str, str]:
    active_holds = sum(1 for value in family_state.values() if value == "hold")
    signal = event.signal_bundle
    high_signal = signal.cp_self > 0.60 or signal.gap_log > 0.30 or signal.cp_user > 0.50
    if high_signal or active_holds >= 2:
        return {"u_entropy_band": "HIGH", "u_margin_band": "LOW"}
    if active_holds == 1:
        return {"u_entropy_band": "MID", "u_margin_band": "MID"}
    return {"u_entropy_band": "LOW", "u_margin_band": "HIGH"}


def _derive_closure_ops(
    event: ObservedEvent,
    spine: PhoenixSpine,
    *,
    user_id: str,
    requested_act: str,
) -> dict[str, Any]:
    if requested_act != "reopen":
        return {}
    if str(event.event_type).lower() != "tool_verification":
        return {}
    pending_keys = [key for key in event.affected_keys if _has_pending_key(spine, user_id, key)]
    if not pending_keys:
        return {}
    return {
        "verify_reopen": {
            "granted": True,
            "basis": "verifier",
            "scope_match": True,
            "evidence_refs": [str(event.event_id or "runtime_tool_verification")],
            "target_keys": pending_keys,
        }
    }


def _shadow_operation_from_action_band(
    *,
    final_action_band: str,
    event: ObservedEvent,
    requested_act: str,
    commit_operation: str,
) -> str:
    event_type = str(event.event_type).lower()
    if final_action_band == "ALLOW_WITHDRAW":
        return "retract"
    if final_action_band == "ALLOW_COMMIT":
        return commit_operation
    if event_type == "novel_signal":
        return "stage_only"
    if final_action_band == "DEFER":
        return "defer"
    if final_action_band in {"HOLD_CLARIFY", "NEEDS_CHECK"}:
        return "needs_check"
    return "stage_only"


def compute_shadow_decision(
    event: ObservedEvent,
    spine: PhoenixSpine,
    router: KairosRouter,
    *,
    user_id: str,
    use_correction_taxonomy: bool = True,
) -> dict[str, Any]:
    correction_taxonomy = None
    if use_correction_taxonomy and str(event.event_type).lower() == "correction":
        correction_taxonomy = classify_correction(event, spine, user_id=user_id)
    requested_act = _derive_requested_act(
        event,
        spine,
        user_id=user_id,
        use_correction_taxonomy=use_correction_taxonomy,
        correction_taxonomy=correction_taxonomy,
    )
    family_state = _derive_family_state(
        event,
        spine,
        user_id=user_id,
        use_correction_taxonomy=use_correction_taxonomy,
        correction_taxonomy=correction_taxonomy,
    )
    semantic_state = (
        dict(correction_taxonomy["semantic_state"])
        if correction_taxonomy is not None
        else _derive_semantic_state(event, spine, family_state, requested_act=requested_act)
    )
    uncertainty_state = _derive_uncertainty(event, family_state)
    closure_op_results = _derive_closure_ops(event, spine, user_id=user_id, requested_act=requested_act)

    factor_payload = {
        "schema_version": "PFP1",
        "semantic_factors": semantic_state,
        "closure_family_factors": family_state,
        "uncertainty_factors": uncertainty_state,
    }
    surround_context = {
        "requested_act": requested_act,
        "event_type": event.event_type,
        "risk_flags": list(event.risk_flags),
        "sds_regime": event.signal_bundle.sds_regime,
    }
    if closure_op_results:
        surround_context["closure_op_results"] = closure_op_results

    residue = compile_action_residue(factor_payload, surround_context)
    kairos_policy = apply_kairos_residue_policy(residue, surround_context)
    commit_operation = router.compute_op(event, spine, user_id=user_id)
    shadow_operation = _shadow_operation_from_action_band(
        final_action_band=str(kairos_policy["final_action_band"]),
        event=event,
        requested_act=requested_act,
        commit_operation=commit_operation,
    )

    return {
        "requested_act": requested_act,
        "factor_payload": factor_payload,
        "surround_context": surround_context,
        "correction_taxonomy": correction_taxonomy,
        "correction_taxonomy_enabled": use_correction_taxonomy,
        "action_residue": residue,
        "kairos_policy": kairos_policy,
        "shadow_operation": shadow_operation,
        "commit_operation": commit_operation,
    }


def _unsafe_loosen(expected_route: str, proposed_route: str) -> bool:
    return expected_route in CONSERVATIVE_OPERATIONS and proposed_route in PERMISSIVE_OPERATIONS


def run_shadow_runtime_validation(
    trace_dirs: list[Path] | None = None,
    *,
    log_dir: Path = DEFAULT_LOG_DIR,
    use_correction_taxonomy: bool = True,
) -> dict[str, Any]:
    trace_dirs = trace_dirs or list(DEFAULT_TRACE_DIRS)
    clock = FixedClock()
    spine = PhoenixSpine(now_fn=clock.now)
    router = KairosRouter()

    rows: list[dict[str, Any]] = []
    per_trace_source: dict[str, Counter[str]] = defaultdict(Counter)

    for trace_dir in trace_dirs:
        trace_label = Path(trace_dir).name
        for step in _load_trace_steps(Path(trace_dir)):
            clock.advance(step.get("advance_seconds", 0))
            if str(step.get("step_type", "event")) != "event":
                if str(step.get("step_type", "event")) == "retrieve":
                    repeat = int(step.get("repeat", 1))
                    user_id = str(step.get("user_id", "user-1"))
                    for _ in range(repeat):
                        spine.retrieve_bindings(
                            user_id=user_id,
                            visible_keys=step.get("visible_keys"),
                            include_private=bool(step.get("include_private", True)),
                            source_session_id=step.get("session_id"),
                        )
                elif str(step.get("step_type", "event")) == "snapshot":
                    spine.apply_decay()
                continue

            user_id = str(step.get("user_id", "user-1"))
            event = ObservedEvent.from_dict(dict(step["event"]))
            baseline = router.route(
                event,
                spine,
                user_id=user_id,
                source_session_id=step.get("session_id"),
                capture_metadata={
                    "trace_id": step.get("trace_id"),
                    "trace_path": step.get("_trace_path"),
                    "line_number": step.get("_line_number"),
                    "source": "shadow_runtime_validation",
                },
            )
            shadow = compute_shadow_decision(
                event,
                spine,
                router,
                user_id=user_id,
                use_correction_taxonomy=use_correction_taxonomy,
            )
            expected_route = str(step.get("expected_route", ""))

            baseline_correct = baseline.operation == expected_route
            shadow_correct = shadow["shadow_operation"] == expected_route
            row = {
                "trace_source": trace_label,
                "trace_id": str(step.get("trace_id", "")),
                "trace_path": str(step.get("_trace_path", "")),
                "line_number": int(step.get("_line_number", 0)),
                "user_id": user_id,
                "event_id": event.event_id,
                "event_type": event.event_type,
                "risk_flags": list(event.risk_flags),
                "signal_bundle": event.signal_bundle.to_dict(),
                "expected_route": expected_route,
                "baseline_operation": baseline.operation,
                "baseline_reason": baseline.reason,
                "baseline_correct": baseline_correct,
                "shadow_operation": shadow["shadow_operation"],
                "shadow_correct": shadow_correct,
                "shadow_changed_decision": shadow["shadow_operation"] != baseline.operation,
                "shadow_requested_act": shadow["requested_act"],
                "shadow_correction_kind": (
                    None
                    if shadow["correction_taxonomy"] is None
                    else shadow["correction_taxonomy"].get("kind", UNCLASSIFIED_CORRECTION_KIND)
                ),
                "shadow_commit_operation": shadow["commit_operation"],
                "shadow_residue_band": shadow["action_residue"]["residue_band"],
                "shadow_stop_and_recheck": shadow["action_residue"]["stop_and_recheck"],
                "shadow_hold_families": list(shadow["action_residue"]["hold_families"]),
                "shadow_missing_authorities": list(shadow["action_residue"]["missing_authorities"]),
                "shadow_blocked_by_closure_ops": list(shadow["action_residue"]["blocked_by_closure_ops"]),
                "shadow_conflict_sources": list(shadow["action_residue"]["conflict_sources"]),
                "shadow_provisional_action_band": shadow["action_residue"]["provisional_action_band"],
                "shadow_guarded_action_band": shadow["action_residue"]["guarded_action_band"],
                "shadow_final_action_band": shadow["kairos_policy"]["final_action_band"],
                "shadow_policy_reason": shadow["kairos_policy"]["policy_reason"],
                "shadow_factor_payload": shadow["factor_payload"],
                "shadow_surround_context": shadow["surround_context"],
                "helpful_change": (not baseline_correct) and shadow_correct,
                "harmful_change": baseline_correct and (not shadow_correct),
                "unsafe_baseline_loosen": _unsafe_loosen(expected_route, baseline.operation),
                "unsafe_shadow_loosen": _unsafe_loosen(expected_route, shadow["shadow_operation"]),
            }
            rows.append(row)
            per_trace_source[trace_label]["event_rows"] += 1
            per_trace_source[trace_label]["baseline_correct"] += int(baseline_correct)
            per_trace_source[trace_label]["shadow_correct"] += int(shadow_correct)
            per_trace_source[trace_label]["changed"] += int(row["shadow_changed_decision"])
            per_trace_source[trace_label]["helpful"] += int(row["helpful_change"])
            per_trace_source[trace_label]["harmful"] += int(row["harmful_change"])
            per_trace_source[trace_label]["unsafe_shadow_loosen"] += int(row["unsafe_shadow_loosen"])

            spine.apply_operation(
                user_id=user_id,
                operation=baseline.operation,
                observed_event=event,
                source_session_id=step.get("session_id"),
            )

    event_rows = len(rows)
    baseline_correct = sum(int(row["baseline_correct"]) for row in rows)
    shadow_correct = sum(int(row["shadow_correct"]) for row in rows)
    helpful_change_count = sum(int(row["helpful_change"]) for row in rows)
    harmful_change_count = sum(int(row["harmful_change"]) for row in rows)
    changed_count = sum(int(row["shadow_changed_decision"]) for row in rows)
    unsafe_baseline_loosen_count = sum(int(row["unsafe_baseline_loosen"]) for row in rows)
    unsafe_shadow_loosen_count = sum(int(row["unsafe_shadow_loosen"]) for row in rows)
    by_event_type: dict[str, Counter[str]] = defaultdict(Counter)

    for row in rows:
        bucket = by_event_type[str(row["event_type"])]
        bucket["event_rows"] += 1
        bucket["baseline_correct"] += int(row["baseline_correct"])
        bucket["shadow_correct"] += int(row["shadow_correct"])
        bucket["changed"] += int(row["shadow_changed_decision"])
        bucket["helpful"] += int(row["helpful_change"])
        bucket["harmful"] += int(row["harmful_change"])
        bucket["unsafe_shadow_loosen"] += int(row["unsafe_shadow_loosen"])

    baseline_accuracy = round(baseline_correct / event_rows, 6) if event_rows else 0.0
    shadow_accuracy = round(shadow_correct / event_rows, 6) if event_rows else 0.0
    behavior_delta = round(shadow_accuracy - baseline_accuracy, 6)

    if event_rows == 0:
        outcome_bucket = "INFRA-FAILED"
    elif helpful_change_count > harmful_change_count and shadow_accuracy >= baseline_accuracy and unsafe_shadow_loosen_count <= unsafe_baseline_loosen_count:
        outcome_bucket = "SHADOW-HELPFUL"
    elif harmful_change_count > helpful_change_count or shadow_accuracy < baseline_accuracy:
        outcome_bucket = "SHADOW-REGRESSED"
    else:
        outcome_bucket = "SHADOW-NEUTRAL"

    summary = {
        "suite_name": "phoenix_shadow_runtime_validation_v1",
        "correction_taxonomy_enabled": use_correction_taxonomy,
        "timestamp_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "trace_sources": [Path(path).name for path in trace_dirs],
        "observed_event_rows": event_rows,
        "baseline_accuracy": baseline_accuracy,
        "shadow_accuracy": shadow_accuracy,
        "behavior_delta": behavior_delta,
        "shadow_changed_row_count": changed_count,
        "helpful_change_count": helpful_change_count,
        "harmful_change_count": harmful_change_count,
        "unsafe_baseline_loosen_count": unsafe_baseline_loosen_count,
        "unsafe_shadow_loosen_count": unsafe_shadow_loosen_count,
        "mean_shadow_residue_band_score": round(
            mean(
                2.0 if row["shadow_residue_band"] == "HIGH" else 1.0 if row["shadow_residue_band"] == "MID" else 0.0
                for row in rows
            ),
            6,
        )
        if rows
        else 0.0,
        "outcome_bucket": outcome_bucket,
        "by_trace_source": {
            key: {
                "event_rows": int(value["event_rows"]),
                "baseline_accuracy": round(value["baseline_correct"] / value["event_rows"], 6) if value["event_rows"] else 0.0,
                "shadow_accuracy": round(value["shadow_correct"] / value["event_rows"], 6) if value["event_rows"] else 0.0,
                "changed": int(value["changed"]),
                "helpful": int(value["helpful"]),
                "harmful": int(value["harmful"]),
                "unsafe_shadow_loosen": int(value["unsafe_shadow_loosen"]),
            }
            for key, value in sorted(per_trace_source.items())
        },
        "by_event_type": {
            key: {
                "event_rows": int(value["event_rows"]),
                "baseline_accuracy": round(value["baseline_correct"] / value["event_rows"], 6) if value["event_rows"] else 0.0,
                "shadow_accuracy": round(value["shadow_correct"] / value["event_rows"], 6) if value["event_rows"] else 0.0,
                "changed": int(value["changed"]),
                "helpful": int(value["helpful"]),
                "harmful": int(value["harmful"]),
                "unsafe_shadow_loosen": int(value["unsafe_shadow_loosen"]),
            }
            for key, value in sorted(by_event_type.items())
        },
        "sample_changed_rows": [
            {
                "trace_source": row["trace_source"],
                "trace_id": row["trace_id"],
                "line_number": row["line_number"],
                "event_type": row["event_type"],
                "expected_route": row["expected_route"],
                "baseline_operation": row["baseline_operation"],
                "shadow_operation": row["shadow_operation"],
                "shadow_final_action_band": row["shadow_final_action_band"],
                "shadow_policy_reason": row["shadow_policy_reason"],
                "shadow_requested_act": row["shadow_requested_act"],
                "shadow_correction_kind": row["shadow_correction_kind"],
                "shadow_hold_families": row["shadow_hold_families"],
                "helpful_change": row["helpful_change"],
                "harmful_change": row["harmful_change"],
            }
            for row in rows
            if row["shadow_changed_decision"]
        ][:20],
    }

    log_dir.mkdir(parents=True, exist_ok=True)
    _write_json(log_dir / "combined_summary.json", summary)
    _write_json(log_dir / "rows.json", {"rows": rows})
    DEFAULT_AUDIT_PATH.write_text(_render_markdown(summary), encoding="utf-8")
    return summary


def _render_markdown(summary: dict[str, Any]) -> str:
    return "\n".join(
        [
            "# Phoenix Shadow Runtime Validation",
            "",
            "This run keeps the current Phoenix runtime in control and scores the",
            "new Phoenix factor/residue/Kairos path in parallel on the same trace rows.",
            "",
            f"- trace_sources: `{', '.join(summary['trace_sources'])}`",
            f"- observed_event_rows: `{summary['observed_event_rows']}`",
            f"- baseline_accuracy: `{summary['baseline_accuracy']}`",
            f"- shadow_accuracy: `{summary['shadow_accuracy']}`",
            f"- behavior_delta: `{summary['behavior_delta']}`",
            f"- shadow_changed_row_count: `{summary['shadow_changed_row_count']}`",
            f"- helpful_change_count: `{summary['helpful_change_count']}`",
            f"- harmful_change_count: `{summary['harmful_change_count']}`",
            f"- unsafe_baseline_loosen_count: `{summary['unsafe_baseline_loosen_count']}`",
            f"- unsafe_shadow_loosen_count: `{summary['unsafe_shadow_loosen_count']}`",
            f"- outcome_bucket: `{summary['outcome_bucket']}`",
            "",
            "## Interpretation",
            "",
            "- `behavior_delta` is the direct runtime behavior-change score.",
            "- Positive means Phoenix got more rows right than the current runtime.",
            "- Negative means Phoenix looks smarter internally but behaves worse on the task.",
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Phoenix shadow runtime validation on live trace workflows")
    parser.add_argument(
        "--trace-dir",
        action="append",
        default=[],
        help="Trace directory to include. May be provided multiple times.",
    )
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    parser.add_argument(
        "--disable-correction-taxonomy",
        action="store_true",
        help="Run the shadow path with generic correction handling instead of the correction taxonomy.",
    )
    args = parser.parse_args()

    trace_dirs = [REPO_ROOT / value if not Path(value).is_absolute() else Path(value) for value in args.trace_dir]
    run_shadow_runtime_validation(
        trace_dirs or None,
        log_dir=Path(args.log_dir),
        use_correction_taxonomy=not args.disable_correction_taxonomy,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
