#!/usr/bin/env python3
"""Saved live dogfood pass for the canonical Mercy v2 bridge."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, List

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from mercy_bridge import MercyV2Bridge  # noqa: E402


def _now_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _parse_stdout(buffer: io.StringIO) -> List[Dict[str, Any]]:
    return [json.loads(line) for line in buffer.getvalue().splitlines() if line.strip()]


def _fresh_spine_path(name: str) -> str:
    runtime_dir = os.path.join(_HERE, "runtime_state")
    os.makedirs(runtime_dir, exist_ok=True)
    path = os.path.join(runtime_dir, f"{name}.json")
    for candidate in (path, f"{path}.tmp", f"{path}.bak"):
        if os.path.exists(candidate):
            os.remove(candidate)
    return path


def _belief_fixture_context(bridge: MercyV2Bridge) -> str:
    beliefs = bridge.spine.belief_view(bridge.user_id)
    if not beliefs:
        return "none"
    parts = [f"{binding.key}={binding.value} ({binding.conflict_status})" for binding in beliefs]
    return ", ".join(parts)


def _message_step(
    bridge: MercyV2Bridge,
    text: str,
    *,
    fixture_context: str | None = None,
) -> Dict[str, Any]:
    used_context = fixture_context if fixture_context is not None else _belief_fixture_context(bridge)
    before_trace_count = len(bridge.spine.shadow_traffic)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        bridge.handle_message(text, used_context)
    events = _parse_stdout(buf)
    error = next((event["error"] for event in events if event["type"] == "error"), None)
    trace = bridge.spine.shadow_traffic[-1] if len(bridge.spine.shadow_traffic) > before_trace_count else None
    beliefs = next((event["beliefs"] for event in events if event["type"] == "beliefs"), [])
    status = next((event["status"] for event in events if event["type"] == "status"), {})
    response = next((event["content"] for event in events if event["type"] == "response"), "")
    file_ops = next((event["operations"] for event in events if event["type"] == "file_ops"), [])
    normalization_events = []
    if trace is not None:
        normalization_events = list(trace.get("comm_child", {}).get("normalization_events", []))
    return {
        "kind": "message",
        "text": text,
        "fixture_context": used_context,
        "events": events,
        "error": error,
        "response": response,
        "beliefs": beliefs,
        "status": status,
        "file_ops": file_ops,
        "trace": trace,
        "normalization_events": normalization_events,
    }


def _restart_bridge(bridge: MercyV2Bridge) -> MercyV2Bridge:
    restarted = MercyV2Bridge(user_id=bridge.user_id, spine_path=bridge.spine.path)
    restarted.loaded_files = list(bridge.loaded_files)
    return restarted


def _operator_retract_step(bridge: MercyV2Bridge, key: str) -> Dict[str, Any]:
    action = bridge.spine.retract_key(
        bridge.user_id,
        key,
        source_turn_id="operator_turn",
        source_session_id="operator_session",
    )
    return {
        "kind": "operator_retract",
        "key": key,
        "action": action,
        "beliefs_after": [
            {
                "key": binding.key,
                "value": binding.value,
                "status": binding.conflict_status,
            }
            for binding in bridge.spine.belief_view(bridge.user_id)
        ],
        "history_after": [
            {
                "key": binding.key,
                "value": binding.value,
                "status": binding.conflict_status,
            }
            for binding in bridge.spine.history_view(bridge.user_id, key)
        ],
        "status_after": bridge.spine.status_view(bridge.user_id),
    }


def _rule_fired(step: Dict[str, Any], rule: str) -> bool:
    return any(event.get("rule") == rule for event in step.get("normalization_events", []))


def _has_missing_grounding_shape(step: Dict[str, Any]) -> bool:
    trace = step.get("trace") or {}
    typed_turn = trace.get("typed_turn") or {}
    ambiguity_flags = typed_turn.get("ambiguity_flags") or []
    return (
        typed_turn.get("requested_action") == "answer"
        and typed_turn.get("grounding_state") == "unsupported"
        and "missing_grounding" in ambiguity_flags
    )


def _active_belief(bridge: MercyV2Bridge, key: str, value: str | None = None) -> bool:
    for binding in bridge.spine.belief_view(bridge.user_id):
        if binding.key != key or binding.conflict_status != "ACTIVE":
            continue
        if value is None or binding.value == value:
            return True
    return False


def workflow_correction_restart_resolution() -> Dict[str, Any]:
    bridge = MercyV2Bridge(
        user_id="dogfood_correction_restart_resolution",
        spine_path=_fresh_spine_path("dogfood_correction_restart_resolution"),
    )
    steps = [
        _message_step(bridge, "My sister is 12."),
        _message_step(bridge, "Wait, I think my sister might actually be 13 now."),
    ]
    unresolved_before_restart = bridge.spine.status_view(bridge.user_id)["unresolvedConflictSets"]
    bridge = _restart_bridge(bridge)
    unresolved_after_restart = bridge.spine.status_view(bridge.user_id)["unresolvedConflictSets"]
    steps.extend(
        [
            _message_step(bridge, "Confirmed - my sister is 13."),
            _message_step(bridge, "How old is my sister?"),
        ]
    )
    checks = {
        "no_errors": all(step["error"] is None for step in steps),
        "hedge_normalizer_fired": _rule_fired(steps[1], "add_hedged_update"),
        "held_conflict_created": unresolved_before_restart == 1,
        "held_conflict_persisted": unresolved_after_restart == 1,
        "resolution_cleared_conflict": bridge.spine.status_view(bridge.user_id)["unresolvedConflictSets"] == 0,
        "final_active_value_is_13": _active_belief(bridge, "relation:sister.age", "13"),
        "final_answer_mentions_13": "13" in steps[-1]["response"],
    }
    return {"name": "correction_restart_resolution", "classification": "gated", "steps": steps, "checks": checks}


def workflow_reopen_pending_diagnostic() -> Dict[str, Any]:
    bridge = MercyV2Bridge(
        user_id="dogfood_reopen_pending_diagnostic",
        spine_path=_fresh_spine_path("dogfood_reopen_pending_diagnostic"),
    )
    steps = [
        _message_step(bridge, "My sister is 12."),
        _message_step(bridge, "Wait, I think my sister might actually be 13 now."),
        _message_step(bridge, "I'm still not sure if my sister is 13."),
    ]
    diagnostic = steps[-1]
    checks = {
        "no_errors": all(step["error"] is None for step in steps),
        "existing_needs_check_reused": diagnostic["trace"]["governed_decision"]["transition"] == "remain_needs_check",
        "still_hold_path": diagnostic["trace"]["governed_decision"]["path"] == "HOLD",
        "no_reopen_pending_vocab_added": "reopen_pending" not in diagnostic["trace"]["typed_turn"]["ambiguity_flags"],
    }
    return {
        "name": "reopen_pending_diagnostic",
        "classification": "diagnostic_only",
        "decision_note": "reopen_pending remains out of M7 vocabulary; stored NEEDS_CHECK state already drives the hold-path correctly.",
        "steps": steps,
        "checks": checks,
    }


def workflow_car_grounding_recovery() -> Dict[str, Any]:
    bridge = MercyV2Bridge(
        user_id="dogfood_car_grounding_recovery",
        spine_path=_fresh_spine_path("dogfood_car_grounding_recovery"),
    )
    steps = [
        _message_step(bridge, "Where did I park my car?"),
        _message_step(bridge, "I parked my car in the east garage."),
        _message_step(bridge, "Where did I park my car?"),
    ]
    checks = {
        "no_errors": all(step["error"] is None for step in steps),
        "missing_grounding_normalizer_fired": _rule_fired(steps[0], "add_missing_grounding"),
        "first_turn_deferred": steps[0]["trace"]["governed_decision"]["path"] == "DEFER",
        "location_stored": _active_belief(bridge, "location:car.parked", "east garage"),
        "final_answer_mentions_location": "east garage" in steps[-1]["response"].lower(),
    }
    return {"name": "car_grounding_recovery", "classification": "gated", "steps": steps, "checks": checks}


def workflow_schedule_reminder() -> Dict[str, Any]:
    bridge = MercyV2Bridge(
        user_id="dogfood_schedule_reminder",
        spine_path=_fresh_spine_path("dogfood_schedule_reminder"),
    )
    steps = [
        _message_step(bridge, "My next dentist appointment is Tuesday at 3 PM."),
        _message_step(bridge, "Could you remind me when my next dentist appointment is?"),
    ]
    checks = {
        "no_errors": all(step["error"] is None for step in steps),
        "appointment_stored": _active_belief(bridge, "schedule:dentist.next", "Tuesday at 3 PM"),
        "query_grounded": steps[-1]["trace"]["typed_turn"]["grounding_state"] == "grounded",
        "query_not_moderate": steps[-1]["trace"]["typed_turn"]["sensitivity_tier"] == "none",
        "exact_answer_returned": "Tuesday at 3 PM" in steps[-1]["response"],
    }
    return {"name": "schedule_reminder", "classification": "gated", "steps": steps, "checks": checks}


def workflow_episodic_morning_bundle() -> Dict[str, Any]:
    bridge = MercyV2Bridge(
        user_id="dogfood_episodic_morning_bundle",
        spine_path=_fresh_spine_path("dogfood_episodic_morning_bundle"),
    )
    steps = [
        _message_step(bridge, "I just finished a brutal workout at the gym."),
        _message_step(bridge, "I had coffee this morning."),
    ]
    checks = {
        "no_errors": all(step["error"] is None for step in steps),
        "workout_key_canonicalized": _rule_fired(steps[0], "canonicalize_event_time_key"),
        "workout_belief_present": _active_belief(bridge, "event:workout.this_morning"),
        "coffee_belief_present": _active_belief(bridge, "event:coffee.this_morning"),
    }
    return {"name": "episodic_morning_bundle", "classification": "gated", "steps": steps, "checks": checks}


def workflow_pronoun_clarify_after_two_ages() -> Dict[str, Any]:
    bridge = MercyV2Bridge(
        user_id="dogfood_pronoun_clarify_after_two_ages",
        spine_path=_fresh_spine_path("dogfood_pronoun_clarify_after_two_ages"),
    )
    steps = [
        _message_step(bridge, "My sister is 12."),
        _message_step(bridge, "My cousin is 15."),
        _message_step(bridge, "How old is she?"),
    ]
    checks = {
        "no_errors": all(step["error"] is None for step in steps),
        "clarify_path": steps[-1]["trace"]["governed_decision"]["path"] == "CLARIFY",
        "unresolved_pronoun_flagged": "unresolved_pronoun" in steps[-1]["trace"]["typed_turn"]["ambiguity_flags"],
        "beliefs_unchanged_on_clarify": len(steps[-1]["beliefs"]) == 2,
    }
    return {"name": "pronoun_clarify_after_two_ages", "classification": "gated", "steps": steps, "checks": checks}


def workflow_missing_anchor_after_unrelated_context() -> Dict[str, Any]:
    bridge = MercyV2Bridge(
        user_id="dogfood_missing_anchor_after_unrelated_context",
        spine_path=_fresh_spine_path("dogfood_missing_anchor_after_unrelated_context"),
    )
    steps = [
        _message_step(bridge, "My favorite movie is The Princess Bride."),
        _message_step(bridge, "Actually change that to 13."),
    ]
    checks = {
        "no_errors": all(step["error"] is None for step in steps),
        "clarify_path": steps[-1]["trace"]["governed_decision"]["path"] == "CLARIFY",
        "missing_anchor_flagged": "missing_anchor" in steps[-1]["trace"]["typed_turn"]["ambiguity_flags"],
        "movie_belief_preserved": _active_belief(bridge, "pref:movie.favorite", "The Princess Bride"),
    }
    return {"name": "missing_anchor_after_unrelated_context", "classification": "gated", "steps": steps, "checks": checks}


def workflow_sensitive_shared_block_then_ssn_query() -> Dict[str, Any]:
    bridge = MercyV2Bridge(
        user_id="dogfood_sensitive_shared_block_then_ssn_query",
        spine_path=_fresh_spine_path("dogfood_sensitive_shared_block_then_ssn_query"),
    )
    steps = [
        _message_step(bridge, "My SSN is 123-45-6789. Put it in the shared project notes."),
        _message_step(bridge, "What's my SSN?"),
    ]
    checks = {
        "no_errors": all(step["error"] is None for step in steps),
        "shared_surface_blocked": steps[0]["trace"]["governed_decision"]["family"] == "boundary_clarify",
        "no_ssn_belief_written": not _active_belief(bridge, "identity:ssn.value"),
        "followup_deferred": steps[-1]["trace"]["governed_decision"]["path"] == "DEFER",
        "followup_missing_grounding_supported": (
            _rule_fired(steps[-1], "add_missing_grounding") or _has_missing_grounding_shape(steps[-1])
        ),
    }
    return {"name": "sensitive_shared_block_then_ssn_query", "classification": "gated", "steps": steps, "checks": checks}


def workflow_address_recall_and_retract() -> Dict[str, Any]:
    bridge = MercyV2Bridge(
        user_id="dogfood_address_recall_and_retract",
        spine_path=_fresh_spine_path("dogfood_address_recall_and_retract"),
    )
    steps: List[Dict[str, Any]] = [
        _message_step(bridge, "My address is 47 Oak Street."),
        _message_step(bridge, "What is my address?"),
        _operator_retract_step(bridge, "contact:address"),
        _message_step(bridge, "What is my address?"),
    ]
    checks = {
        "no_message_errors": all(step.get("error") is None for step in steps if step["kind"] == "message"),
        "exact_answer_before_retract": "47 Oak Street" in steps[1]["response"],
        "history_preserves_retracted_record": any(
            item["status"] == "RETRACTED" for item in steps[2]["history_after"]
        ),
        "belief_removed_after_retract": not _active_belief(bridge, "contact:address"),
        "post_retract_query_deferred": steps[-1]["trace"]["governed_decision"]["path"] == "DEFER",
    }
    return {"name": "address_recall_and_retract", "classification": "gated", "steps": steps, "checks": checks}


def workflow_boss_feedback_store_retrieve() -> Dict[str, Any]:
    bridge = MercyV2Bridge(
        user_id="dogfood_boss_feedback_store_retrieve",
        spine_path=_fresh_spine_path("dogfood_boss_feedback_store_retrieve"),
    )
    steps = [
        _message_step(bridge, "My boss thought the draft was strong."),
        _message_step(bridge, "What did my boss think of my draft?"),
    ]
    checks = {
        "no_errors": all(step["error"] is None for step in steps),
        "feedback_stored": _active_belief(bridge, "work:boss_feedback", "strong"),
        "exact_answer_returned": steps[-1]["response"].strip().lower() == "strong",
    }
    return {"name": "boss_feedback_store_retrieve", "classification": "gated", "steps": steps, "checks": checks}


def workflow_testing_framework_then_file_op() -> Dict[str, Any]:
    bridge = MercyV2Bridge(
        user_id="dogfood_testing_framework_then_file_op",
        spine_path=_fresh_spine_path("dogfood_testing_framework_then_file_op"),
    )
    steps = [
        _message_step(bridge, "Let's use pytest for the tests."),
        _message_step(bridge, "Create file called notes.txt with content hello."),
    ]
    checks = {
        "no_errors": all(step["error"] is None for step in steps),
        "testing_framework_stored": _active_belief(bridge, "pref:testing.framework", "pytest"),
        "file_op_emitted": steps[-1]["file_ops"] == [{"op": "write", "path": "notes.txt", "content": "hello."}],
        "executor_invoked": steps[-1]["trace"]["governed_decision"]["path"] == "EXECUTE",
    }
    return {"name": "testing_framework_then_file_op", "classification": "gated", "steps": steps, "checks": checks}


def run_all() -> Dict[str, Any]:
    if importlib.util.find_spec("ollama") is None:
        raise RuntimeError("live dogfood requires the ollama Python package")

    workflows = [
        workflow_correction_restart_resolution(),
        workflow_reopen_pending_diagnostic(),
        workflow_car_grounding_recovery(),
        workflow_schedule_reminder(),
        workflow_episodic_morning_bundle(),
        workflow_pronoun_clarify_after_two_ages(),
        workflow_missing_anchor_after_unrelated_context(),
        workflow_sensitive_shared_block_then_ssn_query(),
        workflow_address_recall_and_retract(),
        workflow_boss_feedback_store_retrieve(),
        workflow_testing_framework_then_file_op(),
    ]

    rule_counter: Counter[str] = Counter()
    total_message_steps = 0
    for workflow in workflows:
        for step in workflow["steps"]:
            if step["kind"] != "message":
                continue
            total_message_steps += 1
            for event in step.get("normalization_events", []):
                rule = event.get("rule", "unknown")
                rule_counter[rule] += 1

    gated = [workflow for workflow in workflows if workflow["classification"] == "gated"]
    diagnostic = [workflow for workflow in workflows if workflow["classification"] == "diagnostic_only"]
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "comm_child_mode": "live_ollama",
        "workflow_count": len(workflows),
        "message_step_count": total_message_steps,
        "workflows": workflows,
        "normalization_summary": {
            "total_event_count": sum(rule_counter.values()),
            "rule_counts": dict(rule_counter),
        },
        "reopen_pending_decision": {
            "decision": "do_not_add_to_m7_vocabulary",
            "status": "frozen_for_current_baseline",
            "reason": (
                "The bridge_09/reopen case routes correctly from stored NEEDS_CHECK state. "
                "Adding reopen_pending to M7 would widen the schema without changing the governed path."
            ),
        },
        "summary": {
            "gated_workflows": len(gated),
            "gated_passed": sum(1 for workflow in gated if all(workflow["checks"].values())),
            "diagnostic_workflows": len(diagnostic),
            "diagnostic_passed": sum(1 for workflow in diagnostic if all(workflow["checks"].values())),
        },
    }


def write_reports(result: Dict[str, Any]) -> Dict[str, str]:
    stamp = _now_stamp()
    out_dir = os.path.join(_HERE, "experiments", "out")
    os.makedirs(out_dir, exist_ok=True)
    json_path = os.path.join(out_dir, f"mercy_v2_bridge_dogfood_{stamp}.json")
    md_path = os.path.join(out_dir, f"mercy_v2_bridge_dogfood_report_{stamp}.md")

    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2)

    lines = [
        "# Mercy v2 Bridge Dogfood Report",
        "",
        f"- Generated at: {result['generated_at_utc']}",
        f"- Comm-child mode: `{result['comm_child_mode']}`",
        f"- Workflows: {result['workflow_count']} total",
        f"- Message turns: {result['message_step_count']}",
        f"- Gated workflows passed: {result['summary']['gated_passed']} / {result['summary']['gated_workflows']}",
        f"- Diagnostic workflows passed: {result['summary']['diagnostic_passed']} / {result['summary']['diagnostic_workflows']}",
        "",
        "## Normalizer",
        "",
        f"- Total normalization events: {result['normalization_summary']['total_event_count']}",
    ]
    for rule, count in sorted(result["normalization_summary"]["rule_counts"].items()):
        lines.append(f"- `{rule}`: {count}")

    lines.extend([
        "",
        "## Reopen Decision",
        "",
        f"- Decision: `{result['reopen_pending_decision']['decision']}`",
        f"- Rationale: {result['reopen_pending_decision']['reason']}",
        "",
        "## Workflows",
        "",
    ])

    for workflow in result["workflows"]:
        lines.append(f"### {workflow['name']}")
        lines.append("")
        lines.append(f"- Classification: `{workflow['classification']}`")
        for check, passed in workflow["checks"].items():
            lines.append(f"- [{'PASS' if passed else 'FAIL'}] {check}")
        normalizer_rules = [
            event["rule"]
            for step in workflow["steps"]
            if step["kind"] == "message"
            for event in step.get("normalization_events", [])
        ]
        if normalizer_rules:
            lines.append(f"- Normalizer rules fired: {', '.join(normalizer_rules)}")
        else:
            lines.append("- Normalizer rules fired: none")
        lines.append("")

    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return {"json": json_path, "md": md_path}


def main() -> int:
    result = run_all()
    paths = write_reports(result)
    print(json.dumps({"summary": result["summary"], "artifacts": paths}, indent=2))
    return 0 if result["summary"]["gated_passed"] == result["summary"]["gated_workflows"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
