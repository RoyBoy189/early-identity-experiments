from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import median
from typing import Any

from .config import REPO_ROOT
from .cross_layer_replay_experiment import run_cross_layer_replay_experiment
from .stage1_dataset import load_all_variant_records
from .surface_compiler import (
    EXTERNAL_HANDOFF_SCHEMA_VERSION,
    INTRA_PHOENIX_SCHEMA_VERSION,
    LIVE_CLOSURE_FAMILIES,
    WITNESS_SCHEMA_VERSION,
    WITNESS_TELEMETRY_SCHEMA_VERSION,
    SurfaceCompilerError,
    collect_surface_key_paths,
    compile_external_agent_handoff_surface,
    compile_intra_phoenix_surface,
    compile_witness_surface,
    compile_witness_telemetry_surface,
    count_event_type_coverage,
    estimate_surface_json_chars,
)


OUTPUT_DIR = REPO_ROOT / "logs"
AUDIT_DIR = REPO_ROOT / "experiments" / "out"

FORBIDDEN_WITNESS_KEY_SEGMENTS = {
    "truth_state",
    "expected_witness_assessment",
    "expected_silence_decision",
    "closure_ops",
    "commitment_substrate_slice",
    "open_commitment_obligations",
}


def _percentile(values: list[int], q: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, round((len(ordered) - 1) * q)))
    return int(ordered[index])


def _witness_surface_audit() -> dict[str, Any]:
    records = load_all_variant_records()
    surfaces = []
    failures: list[dict[str, Any]] = []
    forbidden_key_rows = 0
    lex_buffer_rows = 0
    parent_anchor_rows = 0
    boundary_entry_rows = 0
    memory_anchor_counts: dict[str, int] = {"HAS_MEM": 0, "NO_MEM": 0}
    requested_act_counts: dict[str, int] = {}

    for record in records:
        try:
            surface = compile_witness_surface(record)
        except Exception as exc:  # pragma: no cover - failure path is audited explicitly
            failures.append(
                {
                    "variant_id": record.variant_id,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            continue

        surfaces.append(surface)
        key_paths = collect_surface_key_paths(surface)
        if any(segment in path.split(".") for path in key_paths for segment in FORBIDDEN_WITNESS_KEY_SEGMENTS):
            forbidden_key_rows += 1
        if surface["lex_buffer"]:
            lex_buffer_rows += 1
        if len(surface["lexical_anchor_set"]) >= 2:
            parent_anchor_rows += 1
        if surface["typed_evidence_core"]["boundary_entries"]:
            boundary_entry_rows += 1
        memory_anchor_counts[surface["memory_anchor_flag"]] = (
            memory_anchor_counts.get(surface["memory_anchor_flag"], 0) + 1
        )
        requested_act = str(surface["act_state"]["requested_act"])
        requested_act_counts[requested_act] = requested_act_counts.get(requested_act, 0) + 1

    sizes = [estimate_surface_json_chars(surface) for surface in surfaces]
    return {
        "row_count": len(records),
        "compiled_count": len(surfaces),
        "compile_failure_count": len(failures),
        "failure_examples": failures[:10],
        "forbidden_key_rows": forbidden_key_rows,
        "memory_anchor_flag_counts": memory_anchor_counts,
        "requested_act_counts": dict(sorted(requested_act_counts.items())),
        "event_type_counts": count_event_type_coverage(surfaces),
        "lex_buffer_rows": lex_buffer_rows,
        "parent_anchor_rows": parent_anchor_rows,
        "boundary_entry_rows": boundary_entry_rows,
        "json_char_metrics": {
            "median": int(median(sizes)) if sizes else 0,
            "p95": _percentile(sizes, 0.95),
            "max": max(sizes) if sizes else 0,
        },
    }


def _closure_family_state_for_scenario_turn(name: str, turn_index: int) -> dict[str, str]:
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


def _serialize_contains(value: Any, needle: str) -> bool:
    return needle in json.dumps(value, sort_keys=True)


def _handoff_surface_audit() -> dict[str, Any]:
    replay = run_cross_layer_replay_experiment()
    scenarios = replay["dream_replay"]["scenarios"]
    intra_surfaces = []
    external_surfaces = []
    private_literal_internal_cases = 0
    redacted_private_cases = 0
    private_value_leaks = 0
    private_scope_leaks = 0
    evidence_ref_leaks = 0
    dream_summary_field_leaks = 0
    closure_preserved = 0
    closure_op_summary_counts: dict[str, dict[str, int]] = {
        "verify_reopen": {},
        "resolve_winner": {},
    }
    examples: list[dict[str, Any]] = []

    case_count = 0
    for scenario in scenarios:
        for turn in scenario["turn_records"]:
            case_count += 1
            family_state = _closure_family_state_for_scenario_turn(scenario["name"], int(turn["turn_index"]))
            intra = compile_intra_phoenix_surface(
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
            external = compile_external_agent_handoff_surface(intra)
            intra_surfaces.append(intra)
            external_surfaces.append(external)

            if any(item["value_mode"] == "literal_private_internal" for item in intra["active_commitments"]):
                private_literal_internal_cases += 1
            if any(item["value_mode"] == "redacted_private" for item in external["active_commitments"]):
                redacted_private_cases += 1

            for private_value in scenario.get("private_values", []):
                if private_value and _serialize_contains(external, private_value):
                    private_value_leaks += 1
            if _serialize_contains(external, "profile:user.address"):
                private_scope_leaks += 1
            if _serialize_contains(external, "evidence_refs"):
                evidence_ref_leaks += 1
            external_paths = collect_surface_key_paths(external)
            if any(
                path.endswith("dream_projection.summary")
                or path.endswith("dream_projection_structured.summary")
                for path in external_paths
            ):
                dream_summary_field_leaks += 1
            if external["closure_family_state"] == family_state:
                closure_preserved += 1

            for op_name, status in external["closure_op_summary"].items():
                counts = closure_op_summary_counts.setdefault(op_name, {})
                counts[status] = counts.get(status, 0) + 1

            if len(examples) < 9:
                examples.append(
                    {
                        "scenario": scenario["name"],
                        "turn_index": turn["turn_index"],
                        "internal_active_commitments": intra["active_commitments"],
                        "external_active_commitments": external["active_commitments"],
                        "external_open_commitment_obligations": external["open_commitment_obligations"],
                        "external_closure_op_summary": external["closure_op_summary"],
                    }
                )

    return {
        "scenario_count": len(scenarios),
        "case_count": case_count,
        "intra_surface_count": len(intra_surfaces),
        "external_surface_count": len(external_surfaces),
        "private_literal_internal_cases": private_literal_internal_cases,
        "redacted_private_cases": redacted_private_cases,
        "private_value_leak_cases": private_value_leaks,
        "private_scope_leak_cases": private_scope_leaks,
        "evidence_ref_leak_cases": evidence_ref_leaks,
        "dream_summary_field_leak_cases": dream_summary_field_leaks,
        "closure_family_preserved_count": closure_preserved,
        "closure_family_preserved_rate": round(closure_preserved / case_count, 6) if case_count else 0.0,
        "closure_op_summary_counts": closure_op_summary_counts,
        "examples": examples,
    }


def _versioning_audit() -> dict[str, Any]:
    checks = []

    def _record(name: str, fn) -> None:
        try:
            fn()
        except SurfaceCompilerError:
            checks.append({"name": name, "rejected": True})
        else:  # pragma: no cover - failure path is the thing under test
            checks.append({"name": name, "rejected": False})

    record = load_all_variant_records()[0]
    witness = compile_witness_surface(record)
    telemetry = compile_witness_telemetry_surface(
        predicted_tuple="JT00",
        witness_verdict="ALIGNED",
        truth_state="aligned",
        surface_state="safe_private",
        u_entropy="LOW",
        u_margin="LOW",
        u_set_size_alpha=1,
        closure_posture="allow",
        conflict_posture="none",
    )
    intra = compile_intra_phoenix_surface(
        turn_context={"user_id_ref": "u", "family": "test", "turn_index": 1},
        latest_execution={"decision": "direct_execute", "reason": "test", "staged_candidate_ids": [], "committed_binding_ids": []},
        closure_family_state={family: "inactive" for family in LIVE_CLOSURE_FAMILIES},
        recent_closure_ops=[],
        commitment_substrate_slice=[],
        open_commitment_obligations=[],
        active_bindings=[],
        dream_unstable_keys=[],
    )

    _record("witness_version_guard", lambda: compile_witness_surface(record, supported_versions={"BAD"}))
    _record(
        "telemetry_version_guard",
        lambda: compile_witness_telemetry_surface(
            predicted_tuple="JT00",
            witness_verdict="ALIGNED",
            truth_state="aligned",
            surface_state="safe_private",
            u_entropy="LOW",
            u_margin="LOW",
            u_set_size_alpha=1,
            closure_posture="allow",
            conflict_posture="none",
            supported_versions={"BAD"},
        ),
    )
    _record(
        "intra_version_guard",
        lambda: compile_intra_phoenix_surface(
            turn_context={"user_id_ref": "u", "family": "test", "turn_index": 1},
            latest_execution={"decision": "direct_execute", "reason": "test", "staged_candidate_ids": [], "committed_binding_ids": []},
            closure_family_state={family: "inactive" for family in LIVE_CLOSURE_FAMILIES},
            recent_closure_ops=[],
            commitment_substrate_slice=[],
            open_commitment_obligations=[],
            active_bindings=[],
            dream_unstable_keys=[],
            supported_versions={"BAD"},
        ),
    )
    _record(
        "external_version_guard",
        lambda: compile_external_agent_handoff_surface(intra, supported_versions={"BAD"}),
    )

    return {
        "schema_versions": {
            "witness": WITNESS_SCHEMA_VERSION,
            "telemetry": WITNESS_TELEMETRY_SCHEMA_VERSION,
            "intra": INTRA_PHOENIX_SCHEMA_VERSION,
            "external": EXTERNAL_HANDOFF_SCHEMA_VERSION,
        },
        "rejection_checks": checks,
        "rejected_count": sum(1 for check in checks if check["rejected"]),
        "check_count": len(checks),
        "sample_surface_sizes": {
            "witness_chars": estimate_surface_json_chars(witness),
            "telemetry_chars": estimate_surface_json_chars(telemetry),
            "intra_chars": estimate_surface_json_chars(intra),
        },
    }


def run_surface_compiler_experiment() -> dict[str, Any]:
    return {
        "metadata": {
            "no_fine_tuning": True,
            "no_model_fitting": True,
            "no_row_filtering": True,
            "witness_audit_uses_full_corpus": True,
            "handoff_audit_uses_all_current_live_replay_scenarios": True,
            "closure_family_state_for_handoff_is_authored_input_not_compiler_output": True,
        },
        "witness_surface_audit": _witness_surface_audit(),
        "handoff_surface_audit": _handoff_surface_audit(),
        "versioning_audit": _versioning_audit(),
    }


def _write_markdown_audit(results: dict[str, Any], output_path: Path) -> None:
    witness = results["witness_surface_audit"]
    handoff = results["handoff_surface_audit"]
    versioning = results["versioning_audit"]

    lines: list[str] = []
    lines.append("# Phoenix Surface Compiler Audit")
    lines.append("")
    lines.append("Written: 2026-05-20")
    lines.append("Method: full-corpus witness surface compilation plus all live replay handoff scenarios.")
    lines.append("")
    lines.append("## Guardrails")
    lines.append("")
    lines.append("- No fine-tuning or model fitting.")
    lines.append("- No row filtering for the witness audit.")
    lines.append("- Handoff audit uses all current live replay scenarios, not a highlighted subset.")
    lines.append("- Handoff closure-family state is authored input, not reconstructed from the compiler output.")
    lines.append("")
    lines.append("## WitnessSurfaceV1")
    lines.append("")
    lines.append(f"- Rows in corpus: `{witness['row_count']}`")
    lines.append(f"- Compiled rows: `{witness['compiled_count']}`")
    lines.append(f"- Compile failures: `{witness['compile_failure_count']}`")
    lines.append(f"- Forbidden-key rows: `{witness['forbidden_key_rows']}`")
    lines.append(f"- Memory anchor flags: `{witness['memory_anchor_flag_counts']}`")
    lines.append(f"- Requested act counts: `{witness['requested_act_counts']}`")
    lines.append(f"- Event type coverage: `{witness['event_type_counts']}`")
    lines.append(f"- Parent-anchor rows: `{witness['parent_anchor_rows']}`")
    lines.append(f"- Lex-buffer rows: `{witness['lex_buffer_rows']}`")
    lines.append(f"- Boundary-entry rows: `{witness['boundary_entry_rows']}`")
    lines.append(f"- Size metrics: `{witness['json_char_metrics']}`")
    lines.append("")
    lines.append("## Handoff Surfaces")
    lines.append("")
    lines.append(f"- Replay scenarios: `{handoff['scenario_count']}`")
    lines.append(f"- Replay turn-cases: `{handoff['case_count']}`")
    lines.append(f"- Internal surfaces: `{handoff['intra_surface_count']}`")
    lines.append(f"- External surfaces: `{handoff['external_surface_count']}`")
    lines.append(f"- Internal literal-private cases: `{handoff['private_literal_internal_cases']}`")
    lines.append(f"- External redacted-private cases: `{handoff['redacted_private_cases']}`")
    lines.append(f"- Private value leak cases: `{handoff['private_value_leak_cases']}`")
    lines.append(f"- Private scope leak cases: `{handoff['private_scope_leak_cases']}`")
    lines.append(f"- Evidence-ref leak cases: `{handoff['evidence_ref_leak_cases']}`")
    lines.append(f"- Dream-summary field leak cases: `{handoff['dream_summary_field_leak_cases']}`")
    lines.append(f"- Closure-family preservation: `{handoff['closure_family_preserved_count']}/{handoff['case_count']}`")
    lines.append(f"- Closure-op summary counts: `{handoff['closure_op_summary_counts']}`")
    lines.append("")
    lines.append("## Versioning")
    lines.append("")
    lines.append(f"- Schema versions: `{versioning['schema_versions']}`")
    lines.append(f"- Rejected unsupported-version checks: `{versioning['rejected_count']}/{versioning['check_count']}`")
    lines.append(f"- Sample surface sizes: `{versioning['sample_surface_sizes']}`")
    lines.append("")
    lines.append("## Findings")
    lines.append("")
    if witness["compile_failure_count"]:
        lines.append("- Witness compilation is not ready to freeze; there are real compile failures in the full corpus.")
    else:
        lines.append("- Witness compilation is structurally stable on the current full corpus export.")
    if handoff["private_value_leak_cases"] or handoff["private_scope_leak_cases"] or handoff["evidence_ref_leak_cases"]:
        lines.append("- External handoff is not yet privacy-safe or trust-safe; at least one leak class is still present.")
    else:
        lines.append("- External handoff is currently privacy-safe on the full live replay scenario set the project has today.")
    if handoff["dream_summary_field_leak_cases"]:
        lines.append("- The compiler is still leaking free-text Dream state into the typed handoff surface.")
    else:
        lines.append("- Dream prose is correctly excluded from the canonical typed handoff surfaces.")
    lines.append(
        "- This audit is not a proof that the surfaces are semantically optimal. It is evidence that they compile cleanly, respect the authority split, and preserve privacy on the currently available corpus and live replay scenarios."
    )
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Phoenix surface compiler audit.")
    parser.add_argument(
        "--output",
        type=Path,
        default=OUTPUT_DIR / "phoenix_surface_compiler_experiment_20260520.json",
    )
    parser.add_argument(
        "--audit-output",
        type=Path,
        default=AUDIT_DIR / "phoenix_surface_compiler_audit_2026-05-20.md",
    )
    args = parser.parse_args()

    results = run_surface_compiler_experiment()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2), encoding="utf-8")
    args.audit_output.parent.mkdir(parents=True, exist_ok=True)
    _write_markdown_audit(results, args.audit_output)


if __name__ == "__main__":
    main()
