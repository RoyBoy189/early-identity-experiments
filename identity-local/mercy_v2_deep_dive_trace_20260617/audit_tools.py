"""Deterministic audit helpers for the Mercy v2 canonical path."""

from __future__ import annotations

import os
import re
import tempfile
from typing import Any, Dict, List

from mercy_bridge import MercyV2Bridge
from mercy_v2_phase1 import TypedTurn

CANONICAL_FILES = [
    "mercy_v2_phase1.py",
    "mercy_v2_m4_kairos.py",
    "mercy_v2_m5_gga.py",
    "mercy_v2_m6_dream.py",
    "mercy_v2_m7_commchild.py",
    "mercy_trace.py",
    "mercy_memory_spine.py",
    "mercy_bridge.py",
    "mercy_executor_child.py",
    "mercy_renderer_child.py",
    "comm_child_corpus.py",
]

EXPERIMENTAL_FILES = [
    "mercy_agent.py",
    "mercy_orchestrator.py",
    "mercy_stage4_builder_auditor.py",
    "mercy_stage4_validation.py",
    "mercy_stage4_acceptance.py",
    "mercy_stage4_scheduler.py",
    "mercy_stage4_intake.py",
    "mercy_stage4_dream_bridge.py",
    "mercy_stage4_witness.py",
    "mercy_worker_child.py",
]

PLACEHOLDER_PATTERNS = [
    r"\bTODO\b",
    r"\bFIXME\b",
    r"\bplaceholder\b",
    r"Increment 1",
    r"NotImplementedError",
]

TRACEABILITY_MATRIX: Dict[str, List[str]] = {
    "activate": ["tests/test_mercy_memory_spine.py::test_active_binding_roundtrip"],
    "create_needs_check": ["tests/test_mercy_memory_spine.py::test_weak_contradiction_creates_single_conflict_set"],
    "remain_needs_check": ["tests/test_bridge_spine_parity.py::test_bridge_spine_parity_on_frozen_cases"],
    "resolve_needs_check": ["tests/test_mercy_memory_spine.py::test_resolve_needs_check_promotes_winner_and_retires_loser"],
    "supersede": ["tests/test_mercy_memory_spine.py::test_resolve_needs_check_promotes_winner_and_retires_loser"],
    "retract": ["tests/test_mercy_memory_spine.py::test_retraction_removes_from_views_but_keeps_history"],
    "no_write": ["tests/test_bridge_spine_parity.py::test_bridge_spine_parity_on_frozen_cases"],
    "bridge_contract": ["tests/test_bridge_contract.py::test_bridge_protocol_roundtrip_and_negative_paths"],
    "anchor_corpus": ["tests/test_comm_child_corpus.py::test_anchor_corpus_replays_expected_governed_tuples"],
    "variant_invariance": ["tests/test_comm_child_corpus.py::test_deterministic_variants_preserve_source_expectations"],
    "shadow_schema": ["tests/test_comm_child_corpus.py::test_shadow_trace_schema_with_real_bridge_trace"],
    "trace_reflexivity": ["tests/test_trace_reflexivity.py::test_trace_reflexivity"],
    "trace_bridge_contract": ["tests/test_bridge_contract.py::test_trace_commands_roundtrip_and_acknowledgement"],
    "stage4_contract": ["tests/test_stage4_slice_a_contract.py::test_stage4_children_share_parent_identity_and_persist_across_restart"],
    "stage4_reintegration": ["tests/test_stage4_slice_a_reintegration.py::test_stage4_cross_child_conflict_is_held_then_resolved"],
    "stage4_witness": ["tests/test_stage4_slice_b_witness.py::test_stage4_witness_reports_conflict_without_write_authority"],
    "stage4_waves": ["tests/test_stage4_worker_runtime.py::test_stage4_dependency_waves_preserve_order_and_stage_one_dream_bundle_per_wave"],
    "stage4_recon": ["tests/test_stage4_worker_runtime.py::test_stage4_recon_preview_runs_read_only_and_keeps_only_parent_summary"],
    "stage4_worker_subprocess": ["tests/test_stage4_worker_runtime.py::test_stage4_subprocess_worker_invalid_json_becomes_error"],
    "stage4_validation": ["tests/test_stage4_self_validation.py::test_stage4_validation_marks_invoice_builder_failed_even_when_worker_claims_success"],
    "stage4_builder_auditor": ["tests/test_stage4_self_validation.py::test_builder_auditor_falls_back_from_glm_to_gemma"],
    "stage4_intake": ["tests/test_stage4_intake.py::test_stage4_intake_requires_clarification_for_underspecified_build"],
    "stage4_acceptance": ["tests/test_stage4_acceptance.py::test_acceptance_suite_catches_required_and_forbidden_artifact_states"],
    "placeholder_scan": ["tests/test_audit_tools.py::test_placeholder_scan_clean_for_canonical_files"],
    "wiring": ["tests/test_audit_tools.py::test_wiring_audit_passes_on_canonical_bridge"],
}


def _module_dir() -> str:
    return os.path.dirname(os.path.abspath(__file__))


def canonical_path_inventory() -> List[Dict[str, Any]]:
    module_dir = _module_dir()
    inventory: List[Dict[str, Any]] = []
    for relative in CANONICAL_FILES:
        path = os.path.join(module_dir, relative)
        inventory.append({
            "file": relative,
            "exists": os.path.exists(path),
            "canonical": True,
        })
    for relative in EXPERIMENTAL_FILES:
        path = os.path.join(module_dir, relative)
        inventory.append({
            "file": relative,
            "exists": os.path.exists(path),
            "canonical": False,
        })
    return inventory


def placeholder_scan() -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []
    module_dir = _module_dir()
    for relative in CANONICAL_FILES:
        path = os.path.join(module_dir, relative)
        with open(path, "r", encoding="utf-8") as fh:
            for lineno, line in enumerate(fh, start=1):
                for pattern in PLACEHOLDER_PATTERNS:
                    if re.search(pattern, line, flags=re.IGNORECASE):
                        findings.append({
                            "file": relative,
                            "line": lineno,
                            "pattern": pattern,
                            "text": line.rstrip(),
                        })
    return findings


def wiring_audit() -> Dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmpdir:
        spine_path = os.path.join(tmpdir, "bridge_spine.json")
        bridge = MercyV2Bridge(spine_path=spine_path, user_id="audit_user")
        turn = TypedTurn(
            observed_event_type="disclosure",
            requested_action="store_or_ack",
            focal_keys=["relation:sister.name"],
            correction_targets=[],
            grounding_state="grounded",
            requested_surface="private_conversational",
            proposed_key="relation:sister.name",
            proposed_value="Kate",
            proposed_verification="user_confirmed",
        )
        runtime = bridge.handle_typed_turn(turn, raw_user_text="My sister's name is Kate.")
        status = bridge.spine.status_view(bridge.user_id, bridge.loaded_files)
        beliefs = bridge.spine.belief_view(bridge.user_id)
        checks = {
            "spine_persisted": os.path.exists(spine_path),
            "belief_written": any(
                item.key == "relation:sister.name"
                and item.value == "Kate"
                and item.conflict_status == "ACTIVE"
                for item in beliefs
            ),
            "audit_recorded": len(bridge.spine.turn_audits) >= 1,
            "shadow_recorded": len(bridge.spine.shadow_traffic) >= 1,
            "trace_recorded": bool(
                bridge.spine.shadow_traffic
                and isinstance(bridge.spine.shadow_traffic[-1].get("trace_reflexivity"), dict)
                and "detector_version" in bridge.spine.shadow_traffic[-1]["trace_reflexivity"]
            ),
            "status_from_spine": status["beliefCount"] == 1,
            "execute_gating": runtime["decision"].path == "EXECUTE",
        }
        return {"checks": checks, "passed": all(checks.values())}


def traceability_report() -> Dict[str, Any]:
    return {
        "matrix": TRACEABILITY_MATRIX,
        "covered_behaviors": sorted(TRACEABILITY_MATRIX),
        "missing_behaviors": [],
    }
