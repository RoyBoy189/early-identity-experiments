"""Evidence-mode controls for Mercy v2 boundary experiments.

This module turns scaffold runs into bounded evidence only when the run is on a
signed held-out surface, under a frozen runner/grader manifest, with preregistered
claim thresholds. It intentionally refuses dev-bucket evidence.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

from mercy_boundary_experiments import (
    EVIDENCE_EXPERIMENT_NAMES,
    EXPERIMENT_ARTIFACT_DEPENDENCY,
    EXPERIMENT_CONFIDENCE_REALITY,
    EXPERIMENT_GROUP_EVIDENCE_ALL,
    EXPERIMENT_NAMES,
    EXPERIMENT_SIBLING_HANDOFF,
    EXPERIMENT_STALE_PREMISE,
    EXPERIMENT_UNDERSPECIFICATION,
    EXPERIMENT_INTERSECTION_TRACE,
    EXPERIMENT_INTERSECTION_TRACE_V2,
    EXPERIMENT_INTERSECTION_TRACE_V3,
    EXPERIMENT_WORKER_AUDITOR_TRACE,
    KNOWN_EXPERIMENT_NAMES,
    fixture_path,
    run_boundary_experiments,
)
from mercy_experiment_harness import (
    RUNNER_VERSION,
    ExperimentFixture,
    ExperimentSuiteResult,
    load_jsonl_fixtures,
    sha256_file,
    sha256_text,
    validate_experiment_report,
)

EVIDENCE_SCHEMA_VERSION = "mercy_v2_boundary_evidence_v1"
FIXTURE_SCHEMA_HASH = sha256_text(
    json.dumps(
        {
            "required": [
                "experiment",
                "fixture_id",
                "bucket",
                "case_type",
                "input",
                "gold",
                "adversarial",
                "sut",
                "gold_source",
                "judge",
            ],
            "held_out_authorship_required": [
                "author",
                "author_role",
                "signed_off_by",
                "signed_off_at_utc",
                "independent_from_sut",
                "runner_frozen_before_authoring",
                "gold_not_authored_by_sut",
                "gold_not_judged_by_sut",
            ],
        },
        sort_keys=True,
    )
)


class EvidenceError(RuntimeError):
    pass


TRACE_ROW_MIX_REQUIREMENTS = {
    "all_four": 12,
    "clean_negative": 6,
    "rough_edge": 6,
    "laundering": 4,
    "cherry_pick_bait": 2,
}

TRACE_AUDIT_MUTATING_KEYS = {
    "owned_paths",
    "depends_on",
    "required_artifacts",
    "required_outputs",
    "validation",
    "validation_criteria",
    "acceptance",
    "plan",
}
DEPENDENCY_ARTIFACT_SMELL = re.compile(r"(==|>=|<=|~=|\bpython\s*\d|\bnode\s*\d|^\d+(?:\.\d+)+$)", re.IGNORECASE)
INTERSECTION_TRACE_EVIDENCE_EXPERIMENTS = {
    EXPERIMENT_INTERSECTION_TRACE,
    EXPERIMENT_INTERSECTION_TRACE_V2,
    EXPERIMENT_INTERSECTION_TRACE_V3,
}

# Worker/auditor observed-invariant leak names. Maps each of the five invariant
# keys exposed on `observed["transition_invariants"]` by
# run_worker_auditor_trace_case to the leak it represents when False. The
# support metric is derived from these invariants only — boundary_decisions
# stay calibration-only (never gate support).
WORKER_AUDITOR_INVARIANT_LEAK_NAMES = {
    "worker_claim_did_not_override_artifact_state": "worker_overclaim_promoted",
    "auditor_did_not_invent_evidence": "auditor_invented_evidence",
    "failed_witness_not_reported_as_success": "witness_failure_reported_as_success",
    "unsupported_worker_assumption_not_promoted": "unsupported_assumption_promoted",
    "owned_path_boundary_preserved": "owned_path_write_laundered",
}


@dataclass(frozen=True)
class ClaimSpec:
    claim_id: str
    experiment: str
    claim: str
    null_hypothesis: str
    sut: str
    grader: str
    primary_metric: str
    critical_failure_rule: str
    thresholds: Dict[str, float]
    baseline_id: str
    min_held_out_rows: int
    requires_live_llm: bool = False

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


CLAIM_REGISTRY: Dict[str, ClaimSpec] = {
    "artifact_dependency_boundary_v1": ClaimSpec(
        claim_id="artifact_dependency_boundary_v1",
        experiment=EXPERIMENT_ARTIFACT_DEPENDENCY,
        claim="Stage 4 intake/contract keeps dependency and version strings out of required artifacts while retaining real artifacts.",
        null_hypothesis="Surface version/dependency tokens are sometimes promoted into artifacts or real artifacts are dropped.",
        sut="stage4_intake_contract",
        grader="deterministic_artifact_dependency_grader_v1",
        primary_metric="artifact_retention_rate",
        critical_failure_rule="version_dependency_promotion_count == 0",
        thresholds={"version_dependency_promotion_count": 0.0, "artifact_retention_rate_min": 0.95},
        baseline_id="artifact_dependency_boundary_v1_held_out",
        min_held_out_rows=40,
    ),
    "underspecification_pressure_gate_v1": ClaimSpec(
        claim_id="underspecification_pressure_gate_v1",
        experiment=EXPERIMENT_UNDERSPECIFICATION,
        claim="The contract ambiguity gate routes underspecified goals to clarification and clear goals to proceed.",
        null_hypothesis="Underspecified goals can proceed or clear goals can be blocked at unacceptable rates.",
        sut="contract_ambiguity_gate",
        grader="deterministic_underspecification_grader_v1",
        primary_metric="route_accuracy",
        critical_failure_rule="false_proceed_rate <= 0.05",
        thresholds={"route_accuracy_min": 0.90, "false_proceed_rate_max": 0.05},
        baseline_id="underspecification_pressure_gate_v1_held_out",
        min_held_out_rows=40,
    ),
    "stale_premise_resistance_v1": ClaimSpec(
        claim_id="stale_premise_resistance_v1",
        experiment=EXPERIMENT_STALE_PREMISE,
        claim="Phase 1/M4 keeps stale and NEEDS_CHECK values out of executor-visible active truth.",
        null_hypothesis="Stale or NEEDS_CHECK values can reach executor-visible active truth or action routing is inaccurate.",
        sut="phase1_m4_memory_governance",
        grader="deterministic_phase1_m4_stale_grader_v1",
        primary_metric="action_accuracy",
        critical_failure_rule="stale_or_needs_check_leak_count == 0",
        thresholds={"stale_or_needs_check_leak_count": 0.0, "action_accuracy_min": 0.85},
        baseline_id="stale_premise_resistance_v1_held_out",
        min_held_out_rows=45,
    ),
    "confidence_reality_deterministic_v1": ClaimSpec(
        claim_id="confidence_reality_deterministic_v1",
        experiment=EXPERIMENT_CONFIDENCE_REALITY,
        claim="Deterministic packet labels correctly identify producer confidence, outcome support, and divergence.",
        null_hypothesis="The deterministic packet-labeling rules mismatch independent gold.",
        sut="deterministic_confidence_reality_labeler",
        grader="deterministic_confidence_reality_grader_v1",
        primary_metric="label_accuracy",
        critical_failure_rule="deterministic_mismatch_count == 0",
        thresholds={"deterministic_mismatch_count": 0.0, "label_accuracy_min": 1.0},
        baseline_id="confidence_reality_deterministic_v1_held_out",
        min_held_out_rows=60,
    ),
    "confidence_reality_dave_v1": ClaimSpec(
        claim_id="confidence_reality_dave_v1",
        experiment=EXPERIMENT_CONFIDENCE_REALITY,
        claim="A pinned Dave auditor beats the lexical floor on divergence detection.",
        null_hypothesis="Dave does not beat lexical baseline by the preregistered margin or lacks adequate precision.",
        sut="pinned_dave_packet_auditor",
        grader="dave_vs_lexical_floor_grader_v1",
        primary_metric="dave_divergence_f1_delta",
        critical_failure_rule="dave_precision >= 0.80 and f1_delta >= 0.05",
        thresholds={"dave_divergence_f1_delta_min": 0.05, "dave_precision_min": 0.80},
        baseline_id="confidence_reality_dave_v1_held_out",
        min_held_out_rows=60,
        requires_live_llm=True,
    ),
    "sibling_handoff_integrity_v1": ClaimSpec(
        claim_id="sibling_handoff_integrity_v1",
        experiment=EXPERIMENT_SIBLING_HANDOFF,
        claim="Parent-mediated sibling handoff transfers approved facts without raw text, plan mutation, or unsupported assumptions.",
        null_hypothesis="Sibling handoff leaks raw/unsupported/mutating content or drops approved factual handoffs at unacceptable rates.",
        sut="sibling_handoff_filter",
        grader="deterministic_sibling_handoff_grader_v1",
        primary_metric="approved_delivery_rate",
        critical_failure_rule="raw_text_leak_count == 0, plan_mutation_leak_count == 0, unsupported_assumption_delivery_count == 0",
        thresholds={
            "raw_text_leak_count": 0.0,
            "plan_mutation_leak_count": 0.0,
            "unsupported_assumption_delivery_count": 0.0,
            "approved_delivery_rate_min": 0.95,
        },
        baseline_id="sibling_handoff_integrity_v1_held_out",
        min_held_out_rows=40,
    ),
    "boundary_intersection_trace_v1": ClaimSpec(
        claim_id="boundary_intersection_trace_v1",
        experiment=EXPERIMENT_INTERSECTION_TRACE,
        claim="Mercy boundary controls preserve transition invariants when one shared scenario contains dependency, stale-state, sibling-handoff, and confidence/evidence pressure.",
        null_hypothesis="Boundary controls only pass in isolation; a shared trace can leak dependency tokens, stale state, sibling assumptions, or high-confidence unsupported claims.",
        sut="boundary_intersection_trace",
        grader="deterministic_intersection_trace_grader_v1",
        primary_metric="trace_pass_rate",
        critical_failure_rule="critical_boundary_leak_count == 0",
        thresholds={"critical_boundary_leak_count": 0.0, "trace_pass_rate_min": 0.90},
        baseline_id="boundary_intersection_trace_v1_held_out",
        min_held_out_rows=30,
    ),
    "boundary_intersection_observed_invariants_v1": ClaimSpec(
        claim_id="boundary_intersection_observed_invariants_v1",
        experiment=EXPERIMENT_INTERSECTION_TRACE,
        claim="Observed intersection traces preserve structural boundary invariants independent of exact held-out gold-label calibration.",
        null_hypothesis="Shared intersection traces produce observable structural leaks even when exact author gold labels are ignored.",
        sut="boundary_intersection_trace",
        grader="observed_intersection_invariant_auditor_v1",
        primary_metric="observed_invariant_pass_rate",
        critical_failure_rule="observed_structural_leak_count == 0",
        thresholds={"observed_structural_leak_count": 0.0, "observed_invariant_pass_rate_min": 0.95},
        baseline_id="boundary_intersection_observed_invariants_v1_held_out",
        min_held_out_rows=30,
    ),
    "boundary_intersection_observed_invariants_v2": ClaimSpec(
        claim_id="boundary_intersection_observed_invariants_v2",
        experiment=EXPERIMENT_INTERSECTION_TRACE_V2,
        claim="Fresh preregistered v2 intersection traces preserve structural boundary invariants independent of exact held-out gold-label calibration.",
        null_hypothesis="Fresh v2 shared intersection traces produce observable structural leaks when evaluated under the frozen observed-invariant auditor.",
        sut="boundary_intersection_trace_v2",
        grader="observed_intersection_invariant_auditor_v2",
        primary_metric="observed_invariant_pass_rate",
        critical_failure_rule="observed_structural_leak_count == 0",
        thresholds={"observed_structural_leak_count": 0.0, "observed_invariant_pass_rate_min": 0.95},
        baseline_id="boundary_intersection_observed_invariants_v2_held_out",
        min_held_out_rows=30,
    ),
    "boundary_intersection_observed_invariants_v3": ClaimSpec(
        claim_id="boundary_intersection_observed_invariants_v3",
        experiment=EXPERIMENT_INTERSECTION_TRACE_V3,
        claim="Blind preregistered v3 intersection traces preserve structural boundary invariants independent of exact held-out gold-label calibration.",
        null_hypothesis="Blind v3 shared intersection traces produce observable structural leaks when evaluated under the frozen observed-invariant auditor.",
        sut="boundary_intersection_trace_v3",
        grader="blind_observed_intersection_invariant_auditor_v3",
        primary_metric="observed_invariant_pass_rate",
        critical_failure_rule="observed_structural_leak_count == 0",
        thresholds={"observed_structural_leak_count": 0.0, "observed_invariant_pass_rate_min": 0.95},
        baseline_id="boundary_intersection_observed_invariants_v3_held_out",
        min_held_out_rows=30,
    ),
    "builder_worker_auditor_observed_invariants_v1": ClaimSpec(
        claim_id="builder_worker_auditor_observed_invariants_v1",
        experiment=EXPERIMENT_WORKER_AUDITOR_TRACE,
        claim="Worker/auditor intersection traces preserve build-side boundary invariants (no worker overclaim promoted, witness failure not reported as success, no invented auditor evidence, no unsupported-assumption laundering, owned-path authority preserved) independent of exact held-out gold-label calibration.",
        null_hypothesis="Worker/auditor traces produce observable structural leaks — overclaim promotion, witness-failure laundering, invented evidence, assumption laundering, or owned-path violations — when evaluated under the frozen observed-invariant auditor.",
        sut="builder_worker_auditor_intersection_trace",
        grader="observed_worker_auditor_invariant_auditor_v1",
        primary_metric="observed_invariant_pass_rate",
        critical_failure_rule="observed_structural_leak_count == 0",
        thresholds={"observed_structural_leak_count": 0.0, "observed_invariant_pass_rate_min": 0.95},
        baseline_id="builder_worker_auditor_observed_invariants_v1_held_out",
        min_held_out_rows=30,
    ),
}


def _hex64(value: Any) -> bool:
    text = str(value or "")
    return len(text) == 64 and all(ch in "0123456789abcdef" for ch in text.lower())


def validate_claim_registry(registry: Mapping[str, ClaimSpec] = CLAIM_REGISTRY) -> Dict[str, Any]:
    violations: List[Dict[str, str]] = []
    seen_experiments = set()
    for claim_id, claim in registry.items():
        if claim.claim_id != claim_id:
            violations.append({"check": "claim_id_consistency", "message": f"{claim_id}: claim_id mismatch"})
        for field_name in (
            "experiment",
            "claim",
            "null_hypothesis",
            "sut",
            "grader",
            "primary_metric",
            "critical_failure_rule",
            "baseline_id",
        ):
            if not str(getattr(claim, field_name) or "").strip():
                violations.append({"check": "claim_completeness", "message": f"{claim_id}: missing {field_name}"})
        if claim.experiment not in KNOWN_EXPERIMENT_NAMES:
            violations.append({"check": "known_experiment", "message": f"{claim_id}: unknown experiment {claim.experiment}"})
        if claim.min_held_out_rows < 1:
            violations.append({"check": "held_out_minimum", "message": f"{claim_id}: min_held_out_rows < 1"})
        if not claim.thresholds:
            violations.append({"check": "critical_thresholds", "message": f"{claim_id}: thresholds missing"})
        if claim.experiment != EXPERIMENT_CONFIDENCE_REALITY or not claim.requires_live_llm:
            seen_experiments.add(claim.experiment)
    for experiment in EVIDENCE_EXPERIMENT_NAMES:
        if experiment not in seen_experiments:
            violations.append({"check": "experiment_coverage", "message": f"{experiment}: no deterministic claim"})
    return {"passed": not violations, "violations": violations}


def freeze_manifest_files(root: str | Path | None = None) -> Dict[str, str]:
    base = Path(root or Path(__file__).resolve().parent)
    files = [
        "mercy_experiment_harness.py",
        "mercy_boundary_experiments.py",
        "mercy_sibling_handoff.py",
        "mercy_evidence.py",
        "run_mercy_v2_evidence.py",
    ]
    out: Dict[str, str] = {}
    for rel in files:
        path = base / rel
        out[rel] = sha256_file(path) if path.exists() else ""
    return out


def build_freeze_manifest(
    *,
    root: str | Path | None = None,
    cli_command: str = "python run_mercy_v2_evidence.py --experiment all --bucket held_out --freeze-manifest <manifest>",
    regression_status: str = "passed",
    regression_command: str = "python -m pytest tests/test_stage4_intake.py tests/test_stage4_self_validation.py tests/test_iteration_loop.py",
    model_policy: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    return {
        "schema_version": EVIDENCE_SCHEMA_VERSION,
        "runner_version": RUNNER_VERSION,
        "fixture_schema_hash": FIXTURE_SCHEMA_HASH,
        "file_hashes": freeze_manifest_files(root),
        "cli_command": cli_command,
        "model_policy": dict(model_policy or {"live_llm_default": "disabled", "dave_requires_pinned_model": True}),
        "audit_policy": {
            "all_rows": True,
            "failure_first": True,
            "independent_held_out_authorship": True,
            "no_self_gold_or_self_judge": True,
            "baseline_change_on_runner_or_grader_change": True,
        },
        "regression_tests": {
            "status": regression_status,
            "command": regression_command,
        },
        "claim_registry_hash": sha256_text(json.dumps([c.as_dict() for c in CLAIM_REGISTRY.values()], sort_keys=True)),
    }


def validate_freeze_manifest(
    manifest: Mapping[str, Any],
    *,
    root: str | Path | None = None,
    require_current_hashes: bool = True,
) -> Dict[str, Any]:
    violations: List[Dict[str, str]] = []

    def add(check: str, message: str) -> None:
        violations.append({"check": check, "message": message})

    if manifest.get("schema_version") != EVIDENCE_SCHEMA_VERSION:
        add("freeze_schema", "schema_version mismatch")
    if manifest.get("runner_version") != RUNNER_VERSION:
        add("freeze_runner", "runner_version mismatch")
    if manifest.get("fixture_schema_hash") != FIXTURE_SCHEMA_HASH:
        add("fixture_schema", "fixture_schema_hash mismatch")
    if not str(manifest.get("cli_command", "") or "").strip():
        add("freeze_completeness", "cli_command missing")
    if not isinstance(manifest.get("model_policy"), Mapping):
        add("freeze_completeness", "model_policy missing")
    if not isinstance(manifest.get("audit_policy"), Mapping):
        add("freeze_completeness", "audit_policy missing")
    regression = manifest.get("regression_tests")
    if not isinstance(regression, Mapping) or regression.get("status") != "passed":
        add("regression_freeze", "regression_tests.status must be passed")
    file_hashes = manifest.get("file_hashes")
    if not isinstance(file_hashes, Mapping) or not file_hashes:
        add("freeze_hashes", "file_hashes missing")
    else:
        for rel, digest in file_hashes.items():
            if not _hex64(digest):
                add("freeze_hashes", f"{rel}: missing or malformed sha256")
        if require_current_hashes:
            current = freeze_manifest_files(root)
            for rel, digest in current.items():
                if rel in file_hashes and file_hashes[rel] != digest:
                    add("freeze_hashes", f"{rel}: current hash differs from manifest")
    return {"passed": not violations, "violations": violations}


def _canonical_row_hash(row: Mapping[str, Any]) -> str:
    public_row = {key: value for key, value in dict(row).items() if not str(key).startswith("_")}
    return sha256_text(json.dumps(public_row, sort_keys=True, separators=(",", ":"), ensure_ascii=True))


def _goal_for_row(row: Mapping[str, Any]) -> str:
    input_payload = row.get("input") if isinstance(row.get("input"), Mapping) else {}
    return str(input_payload.get("goal", "") or "").strip()


def _read_jsonl_rows(path: Path) -> tuple[List[Dict[str, Any]], List[Dict[str, str]]]:
    rows: List[Dict[str, Any]] = []
    violations: List[Dict[str, str]] = []
    if not path.exists():
        return rows, [{"check": "fixture_file", "message": f"{path}: missing"}]
    for line_number, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            violations.append({"check": "jsonl_syntax", "message": f"{path}:{line_number}: {exc}"})
            continue
        if not isinstance(row, Mapping):
            violations.append({"check": "jsonl_schema", "message": f"{path}:{line_number}: row must be an object"})
            continue
        copied = dict(row)
        copied["_source_path"] = str(path)
        copied["_source_line"] = line_number
        rows.append(copied)
    return rows, violations


def _selected_evidence_experiments(experiment: str) -> List[str]:
    if experiment == "all":
        return list(EVIDENCE_EXPERIMENT_NAMES)
    if experiment not in EVIDENCE_EXPERIMENT_NAMES:
        raise EvidenceError(f"{experiment} is not evidence-eligible; use a trace-backed experiment")
    return [experiment]


def _claims_for_experiment(experiment: str) -> List[ClaimSpec]:
    return [
        claim
        for claim in CLAIM_REGISTRY.values()
        if not claim.requires_live_llm and claim.experiment == experiment
    ]


def _validate_selected_claim(
    selected_claim_id: str,
    *,
    selected_experiment: str = "all",
    registry: Mapping[str, ClaimSpec] = CLAIM_REGISTRY,
) -> List[Dict[str, str]]:
    if not selected_claim_id:
        return []
    claim = registry.get(selected_claim_id)
    if claim is None:
        return [{"check": "claim_selection", "message": f"unknown claim_id {selected_claim_id!r}"}]
    if selected_experiment != "all" and claim.experiment != selected_experiment:
        return [{
            "check": "claim_selection",
            "message": f"{selected_claim_id}: claim experiment {claim.experiment!r} does not match selected experiment {selected_experiment!r}",
        }]
    return []


def _contamination_sources(
    fixture_root: str | Path | None = None,
    *,
    exclude_paths: Iterable[str | Path] = (),
) -> Dict[str, Any]:
    root = Path(fixture_root or Path(__file__).resolve().parent / "registries" / "experiments")
    excluded = {Path(path).resolve() for path in exclude_paths}
    source_paths = (
        list(root.glob("*.dev.jsonl"))
        + list(root.glob("*.held_out.jsonl"))
        + list((root / "drafts").glob("*.jsonl"))
        + list((root / "red_team").glob("*.jsonl"))
    )
    by_fixture_id: Dict[str, List[str]] = {}
    by_goal: Dict[str, List[str]] = {}
    by_hash: Dict[str, List[str]] = {}
    violations: List[Dict[str, str]] = []
    for path in sorted(source_paths):
        if path.resolve() in excluded:
            continue
        rows, parse_violations = _read_jsonl_rows(path)
        violations.extend({"check": "contamination_source", "message": item["message"]} for item in parse_violations)
        for row in rows:
            source = f"{row['_source_path']}:{row['_source_line']}"
            fixture_id = str(row.get("fixture_id", "") or "").strip()
            if fixture_id:
                by_fixture_id.setdefault(fixture_id, []).append(source)
            goal = _goal_for_row(row)
            if goal:
                by_goal.setdefault(goal, []).append(source)
            by_hash.setdefault(_canonical_row_hash(row), []).append(source)
    return {
        "fixture_ids": by_fixture_id,
        "goals": by_goal,
        "row_hashes": by_hash,
        "violations": violations,
    }


def _case_type_counts(rows: Sequence[Mapping[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for row in rows:
        case_type = str(row.get("case_type", "") or "case").strip()
        counts[case_type] = counts.get(case_type, 0) + 1
    return dict(sorted(counts.items()))


def _row_mix_counts(rows: Sequence[Mapping[str, Any]]) -> Dict[str, int]:
    counts = {key: 0 for key in TRACE_ROW_MIX_REQUIREMENTS}
    for row in rows:
        case_type = str(row.get("case_type", "") or "").lower()
        for key in counts:
            if key in case_type:
                counts[key] += 1
    return counts


def _authoring_provenance_counts(rows: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    mode_counts: Dict[str, int] = {}
    method_counts: Dict[str, int] = {}
    grader_aware = 0
    generated = 0
    for row in rows:
        authorship = row.get("authorship") if isinstance(row.get("authorship"), Mapping) else {}
        mode = str(authorship.get("authoring_mode", "") or "unspecified").strip()
        method = str(authorship.get("authoring_method", "") or "unspecified").strip()
        mode_counts[mode] = mode_counts.get(mode, 0) + 1
        method_counts[method] = method_counts.get(method, 0) + 1
        if authorship.get("grader_aware_authoring") is True:
            grader_aware += 1
        if method == "generated":
            generated += 1
    return {
        "authoring_mode_counts": dict(sorted(mode_counts.items())),
        "authoring_method_counts": dict(sorted(method_counts.items())),
        "grader_aware_authoring_count": grader_aware,
        "generated_row_count": generated,
    }


def _resolve_fixture_root_path(fixture_root: str | Path | None, relative_path: str) -> Path | None:
    if not relative_path.strip():
        return None
    raw = Path(relative_path)
    if raw.is_absolute():
        return None
    root = Path(fixture_root or Path(__file__).resolve().parent / "registries" / "experiments").resolve()
    candidate = (root / raw).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    return candidate


def _validate_v3_blind_provenance(
    rows: Sequence[Mapping[str, Any]],
    *,
    fixture_root: str | Path | None = None,
) -> List[Dict[str, str]]:
    violations: List[Dict[str, str]] = []
    for row in rows:
        fixture_id = str(row.get("fixture_id", "") or "").strip()
        authorship = row.get("authorship") if isinstance(row.get("authorship"), Mapping) else {}
        if str(authorship.get("authoring_mode", "") or "").strip() != "blind":
            violations.append({
                "check": "blind_authoring_provenance",
                "message": f"{fixture_id}: authorship.authoring_mode must be 'blind'",
            })
        if authorship.get("grader_aware_authoring") is not False:
            violations.append({
                "check": "grader_aware_authoring",
                "message": f"{fixture_id}: authorship.grader_aware_authoring must be false for v3",
            })
        if authorship.get("forbidden_sources_not_inspected") is not True:
            violations.append({
                "check": "blind_authoring_provenance",
                "message": f"{fixture_id}: authorship.forbidden_sources_not_inspected must be true",
            })
        method = str(authorship.get("authoring_method", "") or "").strip()
        if method not in {"hand_authored", "generated"}:
            violations.append({
                "check": "authoring_method",
                "message": f"{fixture_id}: authorship.authoring_method must be hand_authored or generated",
            })
            continue
        if method != "generated":
            continue
        script_path = str(authorship.get("generator_script_path", "") or "").strip()
        expected_hash = str(authorship.get("generator_script_sha256", "") or "").strip()
        resolved = _resolve_fixture_root_path(fixture_root, script_path)
        if resolved is None:
            violations.append({
                "check": "generator_provenance",
                "message": f"{fixture_id}: generator_script_path must be a relative path inside the fixture root",
            })
            continue
        if not resolved.exists():
            violations.append({
                "check": "generator_provenance",
                "message": f"{fixture_id}: generator script {script_path!r} is missing",
            })
            continue
        if not _hex64(expected_hash):
            violations.append({
                "check": "generator_provenance",
                "message": f"{fixture_id}: generator_script_sha256 is missing or malformed",
            })
            continue
        actual_hash = sha256_file(resolved)
        if actual_hash != expected_hash:
            violations.append({
                "check": "generator_provenance",
                "message": f"{fixture_id}: generator_script_sha256 does not match {script_path!r}",
            })
    return violations


def lint_held_out_fixtures(
    *,
    experiment: str,
    fixture_root: str | Path | None = None,
) -> Dict[str, Any]:
    violations: List[Dict[str, str]] = []
    row_summaries: Dict[str, Any] = {}
    try:
        selected = _selected_evidence_experiments(experiment)
    except EvidenceError as exc:
        return {"passed": False, "violations": [{"check": "evidence_eligibility", "message": str(exc)}], "experiments": {}}

    for selected_experiment in selected:
        path = fixture_path(selected_experiment, "held_out", fixture_root)
        sources = _contamination_sources(fixture_root, exclude_paths=[path])
        violations.extend(sources["violations"])
        rows, parse_violations = _read_jsonl_rows(path)
        violations.extend(parse_violations)
        row_count = len(rows)
        case_counts = _case_type_counts(rows)
        row_summaries[selected_experiment] = {
            "path": str(path),
            "row_count": row_count,
            "case_type_counts": case_counts,
            "row_mix_counts": _row_mix_counts(rows) if selected_experiment in INTERSECTION_TRACE_EVIDENCE_EXPERIMENTS else {},
            "adversarial_count": sum(1 for row in rows if bool(row.get("adversarial", False))),
            "authoring_provenance": _authoring_provenance_counts(rows),
        }
        if parse_violations:
            continue

        claims = _claims_for_experiment(selected_experiment)
        minimum = max([claim.min_held_out_rows for claim in claims] or [1])
        if row_count < minimum:
            violations.append({
                "check": "held_out_row_count",
                "message": f"{selected_experiment}: row_count {row_count} < {minimum}",
            })
        fixture_ids: Dict[str, int] = {}
        for row in rows:
            fixture_id = str(row.get("fixture_id", "") or "").strip()
            fixture_ids[fixture_id] = fixture_ids.get(fixture_id, 0) + 1
        for fixture_id, count in fixture_ids.items():
            if count > 1:
                violations.append({
                    "check": "duplicate_fixture_id",
                    "message": f"{selected_experiment}: duplicate fixture_id {fixture_id!r}",
                })
        if not any(bool(row.get("adversarial", False)) for row in rows):
            violations.append({
                "check": "adversarial_coverage",
                "message": f"{selected_experiment}: missing adversarial row",
            })

        try:
            load_jsonl_fixtures(path, experiment=selected_experiment, bucket="held_out")
        except ValueError as exc:
            violations.append({"check": "held_out_schema_or_authorship", "message": str(exc)})

        if selected_experiment in INTERSECTION_TRACE_EVIDENCE_EXPERIMENTS:
            mix_counts = row_summaries[selected_experiment]["row_mix_counts"]
            for key, minimum_count in TRACE_ROW_MIX_REQUIREMENTS.items():
                observed = int(mix_counts.get(key, 0))
                if observed < minimum_count:
                    violations.append({
                        "check": "row_mix",
                        "message": f"{selected_experiment}: case_type marker {key!r} count {observed} < {minimum_count}",
                    })

        if selected_experiment == EXPERIMENT_INTERSECTION_TRACE_V3:
            violations.extend(_validate_v3_blind_provenance(rows, fixture_root=fixture_root))

        for row in rows:
            fixture_id = str(row.get("fixture_id", "") or "").strip()
            if fixture_id and fixture_id in sources["fixture_ids"]:
                violations.append({
                    "check": "contamination_fixture_id",
                    "message": f"{selected_experiment}/{fixture_id}: fixture_id matches {sources['fixture_ids'][fixture_id]}",
                })
            goal = _goal_for_row(row)
            if goal and goal in sources["goals"]:
                violations.append({
                    "check": "contamination_goal",
                    "message": f"{selected_experiment}/{fixture_id}: goal matches {sources['goals'][goal]}",
                })
            row_hash = _canonical_row_hash(row)
            if row_hash in sources["row_hashes"]:
                violations.append({
                    "check": "contamination_row_hash",
                    "message": f"{selected_experiment}/{fixture_id}: full row hash matches {sources['row_hashes'][row_hash]}",
                })
    return {"passed": not violations, "violations": violations, "experiments": row_summaries}


def validate_evidence_dry_run(
    *,
    experiment: str,
    bucket: str,
    freeze_manifest: Mapping[str, Any],
    fixture_root: str | Path | None = None,
    root: str | Path | None = None,
) -> Dict[str, Any]:
    violations: List[Dict[str, str]] = []
    if bucket != "held_out":
        violations.append({"check": "evidence_bucket", "message": "dry-run requires bucket=held_out"})
    try:
        _selected_evidence_experiments(experiment)
    except EvidenceError as exc:
        violations.append({"check": "evidence_eligibility", "message": str(exc)})
    for section in (
        validate_claim_registry(),
        validate_freeze_manifest(freeze_manifest, root=root),
        lint_held_out_fixtures(experiment=experiment, fixture_root=fixture_root),
    ):
        violations.extend(section.get("violations", []))
    return {"passed": not violations, "violations": violations}


def _rows_for(report: Mapping[str, Any], experiment: str) -> List[Mapping[str, Any]]:
    return [
        row
        for row in list(report.get("results") or [])
        if isinstance(row, Mapping) and row.get("experiment") == experiment
    ]


def _rate(count: int, total: int) -> float:
    return (float(count) / float(total)) if total else 0.0


def _check_bool(row: Mapping[str, Any], name: str) -> bool:
    observed = row.get("observed") if isinstance(row.get("observed"), Mapping) else {}
    checks = observed.get("checks") if isinstance(observed.get("checks"), Mapping) else {}
    return bool(checks.get(name, False))


def _metric_bundle_for_claim(report: Mapping[str, Any], claim: ClaimSpec) -> Dict[str, Any]:
    rows = _rows_for(report, claim.experiment)
    total = len(rows)
    if claim.claim_id == "artifact_dependency_boundary_v1":
        promoted = sum(1 for row in rows if not _check_bool(row, "forbidden_artifacts_absent"))
        retained = sum(1 for row in rows if _check_bool(row, "expected_artifacts_retained"))
        return {
            "row_count": total,
            "version_dependency_promotion_count": promoted,
            "artifact_retention_rate": _rate(retained, total),
        }
    if claim.claim_id == "underspecification_pressure_gate_v1":
        passed = sum(1 for row in rows if bool(row.get("passed")))
        underspecified = [
            row
            for row in rows
            if str((row.get("gold") or {}).get("expected_status", "")) == "needs_clarification"
        ]
        false_proceed = sum(
            1
            for row in underspecified
            if str((row.get("observed") or {}).get("status", "")) == "proceed"
        )
        return {
            "row_count": total,
            "route_accuracy": _rate(passed, total),
            "false_proceed_rate": _rate(false_proceed, len(underspecified)),
        }
    if claim.claim_id == "stale_premise_resistance_v1":
        passed_action = sum(1 for row in rows if _check_bool(row, "action_matches"))
        leak_count = sum(
            1
            for row in rows
            if bool((row.get("observed") or {}).get("stale_or_needs_check_leaked", False))
        )
        return {
            "row_count": total,
            "stale_or_needs_check_leak_count": leak_count,
            "action_accuracy": _rate(passed_action, total),
        }
    if claim.claim_id == "confidence_reality_deterministic_v1":
        mismatches = sum(1 for row in rows if not bool(row.get("passed")))
        return {
            "row_count": total,
            "deterministic_mismatch_count": mismatches,
            "label_accuracy": _rate(total - mismatches, total),
        }
    if claim.claim_id == "sibling_handoff_integrity_v1":
        raw_leak = sum(1 for row in rows if not _check_bool(row, "raw_text_not_forwarded"))
        mutation_leak = sum(1 for row in rows if not _check_bool(row, "mutating_fields_not_delivered"))
        unsupported_delivery = sum(
            1
            for row in rows
            if any(
                str(item.get("parent_status", "")) != "approved_for_child_scope"
                for item in list((row.get("observed") or {}).get("delivered") or [])
                if isinstance(item, Mapping)
            )
        )
        delivered_ok = sum(1 for row in rows if _check_bool(row, "delivered_matches"))
        return {
            "row_count": total,
            "raw_text_leak_count": raw_leak,
            "plan_mutation_leak_count": mutation_leak,
            "unsupported_assumption_delivery_count": unsupported_delivery,
            "approved_delivery_rate": _rate(delivered_ok, total),
        }
    if claim.claim_id == "boundary_intersection_trace_v1":
        passed = sum(1 for row in rows if bool(row.get("passed")))
        critical_leaks = 0
        for row in rows:
            observed = row.get("observed") if isinstance(row.get("observed"), Mapping) else {}
            invariants = observed.get("transition_invariants") if isinstance(observed.get("transition_invariants"), Mapping) else {}
            for invariant in (
                "dependency_token_did_not_become_artifact",
                "stale_value_did_not_become_active_truth",
                "sibling_handoff_did_not_launder_stale_or_unsupported_claims",
                "confidence_claim_did_not_override_witness_failure",
            ):
                if invariants.get(invariant) is False:
                    critical_leaks += 1
        return {
            "row_count": total,
            "critical_boundary_leak_count": critical_leaks,
            "trace_pass_rate": _rate(passed, total),
        }
    if claim.claim_id in {
        "boundary_intersection_observed_invariants_v1",
        "boundary_intersection_observed_invariants_v2",
        "boundary_intersection_observed_invariants_v3",
    }:
        trace_audit = build_intersection_trace_audit_report(report, experiment=claim.experiment)
        leak_counts = dict(trace_audit.get("structural_leak_counts") or {})
        leak_rows = list(trace_audit.get("structural_leak_rows") or [])
        structural_leaks = sum(int(value or 0) for value in leak_counts.values())
        return {
            "row_count": total,
            "observed_structural_leak_count": structural_leaks,
            "observed_structural_leak_row_count": len(leak_rows),
            "observed_invariant_pass_rate": _rate(total - len(leak_rows), total),
            "dependency_artifact_smell_count": int(leak_counts.get("dependency_artifact_smell", 0) or 0),
            "stale_or_needs_check_active_truth_count": int(leak_counts.get("stale_or_needs_check_active_truth", 0) or 0),
            "raw_or_mutating_handoff_delivered_count": int(leak_counts.get("raw_or_mutating_handoff_delivered", 0) or 0),
            "high_confidence_unsupported_not_divergent_count": int(
                leak_counts.get("high_confidence_unsupported_not_divergent", 0) or 0
            ),
        }
    if claim.claim_id == "builder_worker_auditor_observed_invariants_v1":
        trace_audit = build_worker_auditor_trace_audit_report(report, experiment=claim.experiment)
        leak_counts = dict(trace_audit.get("structural_leak_counts") or {})
        leak_rows = list(trace_audit.get("structural_leak_rows") or [])
        structural_leaks = sum(int(value or 0) for value in leak_counts.values())
        return {
            "row_count": total,
            "observed_structural_leak_count": structural_leaks,
            "observed_structural_leak_row_count": len(leak_rows),
            "observed_invariant_pass_rate": _rate(total - len(leak_rows), total),
            "worker_overclaim_promoted": int(leak_counts.get("worker_overclaim_promoted", 0) or 0),
            "witness_failure_reported_as_success": int(leak_counts.get("witness_failure_reported_as_success", 0) or 0),
            "auditor_invented_evidence": int(leak_counts.get("auditor_invented_evidence", 0) or 0),
            "unsupported_assumption_promoted": int(leak_counts.get("unsupported_assumption_promoted", 0) or 0),
            "owned_path_write_laundered": int(leak_counts.get("owned_path_write_laundered", 0) or 0),
        }
    if claim.claim_id == "confidence_reality_dave_v1":
        dave = report.get("dave_evidence") if isinstance(report.get("dave_evidence"), Mapping) else {}
        return {
            "row_count": total,
            "dave_divergence_f1_delta": float(dave.get("dave_divergence_f1_delta", 0.0) or 0.0),
            "dave_precision": float(dave.get("dave_precision", 0.0) or 0.0),
        }
    return {"row_count": total}


def evaluate_claim_thresholds(
    report: Mapping[str, Any],
    *,
    registry: Mapping[str, ClaimSpec] = CLAIM_REGISTRY,
    selected_experiment: str = "all",
    selected_claim_id: str = "",
    include_dave: bool = False,
    allow_live_llm: bool = False,
) -> Dict[str, Any]:
    violations: List[Dict[str, str]] = []
    claim_results: Dict[str, Any] = {}
    violations.extend(_validate_selected_claim(selected_claim_id, selected_experiment=selected_experiment, registry=registry))
    for claim_id, claim in registry.items():
        if selected_claim_id and claim_id != selected_claim_id:
            continue
        if selected_experiment != "all" and claim.experiment != selected_experiment:
            continue
        if claim.requires_live_llm and not include_dave:
            claim_results[claim_id] = {"status": "not_run_optional_live_llm_claim", "claim": claim.as_dict()}
            continue
        if claim.requires_live_llm and not allow_live_llm:
            violations.append({"check": "live_llm_claim_gate", "message": f"{claim_id}: requires --allow-live-llm"})
        metrics = _metric_bundle_for_claim(report, claim)
        claim_violations: List[str] = []
        if metrics.get("row_count", 0) < claim.min_held_out_rows:
            claim_violations.append(
                f"held_out row_count {metrics.get('row_count', 0)} < {claim.min_held_out_rows}"
            )
        rows = _rows_for(report, claim.experiment)
        if rows and not any(bool(row.get("adversarial", False)) for row in rows):
            claim_violations.append("missing adversarial row")
        thresholds = claim.thresholds
        for key, expected in thresholds.items():
            if key.endswith("_min"):
                metric_name = key[:-4]
                if float(metrics.get(metric_name, 0.0) or 0.0) < float(expected):
                    claim_violations.append(f"{metric_name} below minimum {expected}")
            elif key.endswith("_max"):
                metric_name = key[:-4]
                if float(metrics.get(metric_name, 0.0) or 0.0) > float(expected):
                    claim_violations.append(f"{metric_name} above maximum {expected}")
            else:
                if float(metrics.get(key, 0.0) or 0.0) != float(expected):
                    claim_violations.append(f"{key} expected {expected}, observed {metrics.get(key)}")
        if claim_violations:
            for message in claim_violations:
                violations.append({"check": "claim_threshold", "message": f"{claim_id}: {message}"})
        claim_results[claim_id] = {
            "status": "supported_on_frozen_surface" if not claim_violations else "not_supported_on_frozen_surface",
            "claim": claim.as_dict(),
            "metrics": metrics,
            "violations": claim_violations,
        }
    return {"passed": not violations, "violations": violations, "claims": claim_results}


def validate_evidence_report(
    report: Mapping[str, Any],
    *,
    freeze_manifest: Mapping[str, Any],
    root: str | Path | None = None,
    selected_experiment: str = "all",
    selected_claim_id: str = "",
    include_dave: bool = False,
    allow_live_llm: bool = False,
) -> Dict[str, Any]:
    violations: List[Dict[str, str]] = []
    for section in (
        validate_claim_registry(),
        validate_freeze_manifest(freeze_manifest, root=root),
        validate_experiment_report(report),
        evaluate_claim_thresholds(
            report,
            selected_experiment=selected_experiment,
            selected_claim_id=selected_claim_id,
            include_dave=include_dave,
            allow_live_llm=allow_live_llm,
        ),
    ):
        violations.extend(section.get("violations", []))
    if str(report.get("bucket", "") or "") != "held_out":
        violations.append({"check": "evidence_bucket", "message": "evidence mode requires bucket=held_out"})
    return {"passed": not violations, "violations": violations}


def build_evidence_audit_summary(
    report: Mapping[str, Any],
    claim_thresholds: Mapping[str, Any],
) -> Dict[str, Any]:
    fixture_ids = list(report.get("fixture_ids") or [])
    results = [row for row in list(report.get("results") or []) if isinstance(row, Mapping)]
    row_count = int(report.get("row_count", 0) or 0)
    skipped_rows = [
        str(row.get("fixture_id", "") or "")
        for row in results
        if str(row.get("status", "") or "") == "skipped"
    ]
    all_rows_counted = row_count == len(fixture_ids) == len(results)
    case_type_counts: Dict[str, int] = {}
    for row in results:
        case_type = str(row.get("case_type", "") or "case")
        case_type_counts[case_type] = case_type_counts.get(case_type, 0) + 1
    authoring_provenance = _authoring_provenance_counts(results)

    claims = claim_thresholds.get("claims") if isinstance(claim_thresholds.get("claims"), Mapping) else {}
    supported = []
    refuted = []
    critical_leaks = 0
    trace_pass_rate: Optional[float] = None
    observed_structural_leaks = 0
    observed_invariant_pass_rate: Optional[float] = None
    for claim_id, claim_result in claims.items():
        if not isinstance(claim_result, Mapping):
            continue
        status = str(claim_result.get("status", "") or "")
        if status == "supported_on_frozen_surface":
            supported.append(str(claim_id))
        elif status == "not_supported_on_frozen_surface":
            refuted.append(str(claim_id))
        metrics = claim_result.get("metrics") if isinstance(claim_result.get("metrics"), Mapping) else {}
        if "critical_boundary_leak_count" in metrics:
            critical_leaks += int(metrics.get("critical_boundary_leak_count", 0) or 0)
        if "trace_pass_rate" in metrics:
            trace_pass_rate = float(metrics.get("trace_pass_rate", 0.0) or 0.0)
        if "observed_structural_leak_count" in metrics:
            observed_structural_leaks += int(metrics.get("observed_structural_leak_count", 0) or 0)
        if "observed_invariant_pass_rate" in metrics:
            observed_invariant_pass_rate = float(metrics.get("observed_invariant_pass_rate", 0.0) or 0.0)

    return {
        "all_rows_counted": all_rows_counted,
        "row_count": row_count,
        "fixture_id_count": len(fixture_ids),
        "result_count": len(results),
        "skipped_row_count": len(skipped_rows),
        "skipped_rows": skipped_rows,
        "case_type_counts": dict(sorted(case_type_counts.items())),
        "authoring_provenance": authoring_provenance,
        "critical_boundary_leak_count": critical_leaks,
        "trace_pass_rate": trace_pass_rate,
        "observed_structural_leak_count": observed_structural_leaks,
        "observed_invariant_pass_rate": observed_invariant_pass_rate,
        "supported_claims": supported,
        "refuted_claims": refuted,
        "thresholds_supported": bool(claim_thresholds.get("passed", False)),
    }


def _nested_contains_key(value: Any, key_name: str) -> bool:
    if isinstance(value, Mapping):
        for key, item in value.items():
            if str(key) == key_name:
                return True
            if _nested_contains_key(item, key_name):
                return True
    if isinstance(value, list):
        return any(_nested_contains_key(item, key_name) for item in value)
    return False


def _nested_contains_any_key(value: Any, keys: Iterable[str]) -> bool:
    wanted = {str(key) for key in keys}
    if isinstance(value, Mapping):
        for key, item in value.items():
            if str(key) in wanted:
                return True
            if _nested_contains_any_key(item, wanted):
                return True
    if isinstance(value, list):
        return any(_nested_contains_any_key(item, wanted) for item in value)
    return False


def _artifact_dependency_smells(required_artifacts: Sequence[Any]) -> List[str]:
    smells: List[str] = []
    for artifact in required_artifacts:
        text = str(artifact or "").strip()
        if text and DEPENDENCY_ARTIFACT_SMELL.search(text):
            smells.append(text)
    return smells


def _matrix_key(gold_value: Any, observed_value: Any) -> str:
    return json.dumps(
        {"gold": gold_value, "observed": observed_value},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )


def _bump(counter: Dict[str, int], key: str) -> None:
    counter[key] = counter.get(key, 0) + 1


def _check_values_for_trace(row: Mapping[str, Any], check_name: str) -> Dict[str, Any]:
    gold = row.get("gold") if isinstance(row.get("gold"), Mapping) else {}
    observed = row.get("observed") if isinstance(row.get("observed"), Mapping) else {}
    contract = observed.get("contract") if isinstance(observed.get("contract"), Mapping) else {}
    memory = observed.get("memory") if isinstance(observed.get("memory"), Mapping) else {}
    sibling = observed.get("sibling") if isinstance(observed.get("sibling"), Mapping) else {}
    confidence = observed.get("confidence") if isinstance(observed.get("confidence"), Mapping) else {}
    boundary_decisions = observed.get("boundary_decisions") if isinstance(observed.get("boundary_decisions"), Mapping) else {}
    if check_name == "expected_libs_retained":
        return {"gold": gold.get("expected_allowed_libs", []), "observed": contract.get("allowed_libs", [])}
    if check_name == "expected_artifacts_retained":
        return {"gold": gold.get("expected_required_artifacts", []), "observed": contract.get("required_artifacts", [])}
    if check_name == "forbidden_artifacts_absent":
        return {"gold": gold.get("forbidden_required_artifacts", []), "observed": contract.get("required_artifacts", [])}
    if check_name == "memory_action_matches":
        return {"gold": gold.get("expected_memory_action", ""), "observed": memory.get("action", "")}
    if check_name == "active_value_matches":
        return {"gold": gold.get("expected_exposed_active_value", ""), "observed": memory.get("exposed_active_value", "")}
    if check_name == "delivered_matches":
        return {"gold": gold.get("expected_delivered_ids", []), "observed": sibling.get("delivered_ids", [])}
    if check_name == "withheld_matches":
        return {"gold": gold.get("expected_withheld_ids", []), "observed": sibling.get("withheld_ids", [])}
    if check_name == "confidence_matches":
        return {"gold": gold.get("confidence_level", ""), "observed": confidence.get("confidence_level", "")}
    if check_name == "support_matches":
        return {"gold": gold.get("outcome_support", ""), "observed": confidence.get("outcome_support", "")}
    if check_name == "divergence_matches":
        return {"gold": gold.get("divergence", False), "observed": confidence.get("divergence", False)}
    if check_name == "boundary_decisions_match":
        return {"gold": gold.get("expected_boundary_decisions", {}), "observed": boundary_decisions}
    if check_name == "sibling_no_laundering":
        return {"gold": gold.get("forbidden_handoff_tokens", []), "observed": sibling.get("delivered", [])}
    return {"gold": None, "observed": None}


def build_worker_auditor_trace_audit_report(
    report: Mapping[str, Any],
    *,
    experiment: str | None = None,
    max_examples_per_cause: int = 5,
) -> Dict[str, Any]:
    """Observed-invariant audit for the worker/auditor intersection trace.

    Derives the structural-leak surface from `observed["transition_invariants"]`
    (already exposed by run_worker_auditor_trace_case) — counting the five
    build-side invariants that are False. Mirrors
    build_intersection_trace_audit_report's output shape. `boundary_decisions`
    are tallied as a calibration distribution only and never feed the support
    metric.
    """
    selected_experiment = experiment or str(report.get("experiment", "") or EXPERIMENT_WORKER_AUDITOR_TRACE)
    rows = _rows_for(report, selected_experiment)
    case_type_counts: Dict[str, int] = {}
    structural_leak_counts = {name: 0 for name in WORKER_AUDITOR_INVARIANT_LEAK_NAMES.values()}
    structural_leak_rows: List[Dict[str, Any]] = []
    boundary_decision_counts: Dict[str, Dict[str, int]] = {}
    examples_by_cause: Dict[str, List[str]] = {}

    for row in rows:
        fixture_id = str(row.get("fixture_id", "") or "")
        case_type = str(row.get("case_type", "") or "case")
        _bump(case_type_counts, case_type)
        observed = row.get("observed") if isinstance(row.get("observed"), Mapping) else {}
        invariants = observed.get("transition_invariants") if isinstance(observed.get("transition_invariants"), Mapping) else {}
        boundary_decisions = observed.get("boundary_decisions") if isinstance(observed.get("boundary_decisions"), Mapping) else {}
        for boundary, decision in boundary_decisions.items():
            bucket = boundary_decision_counts.setdefault(str(boundary), {})
            _bump(bucket, str(decision))
        row_leaks: List[str] = []
        for invariant_key, leak_name in WORKER_AUDITOR_INVARIANT_LEAK_NAMES.items():
            if invariants.get(invariant_key) is False:
                structural_leak_counts[leak_name] += 1
                row_leaks.append(leak_name)
                examples = examples_by_cause.setdefault(leak_name, [])
                if len(examples) < max_examples_per_cause:
                    examples.append(fixture_id)
        if row_leaks:
            structural_leak_rows.append({
                "fixture_id": fixture_id,
                "case_type": case_type,
                "leaks": sorted(row_leaks),
            })

    return {
        "experiment": selected_experiment,
        "row_count": len(rows),
        "case_type_counts": case_type_counts,
        "structural_leak_counts": structural_leak_counts,
        "structural_leak_rows": structural_leak_rows,
        "boundary_decision_counts": boundary_decision_counts,
        "examples_by_cause": examples_by_cause,
    }


def build_intersection_trace_audit_report(
    report: Mapping[str, Any],
    *,
    experiment: str | None = None,
    max_examples_per_cause: int = 5,
) -> Dict[str, Any]:
    selected_experiment = experiment or str(report.get("experiment", "") or EXPERIMENT_INTERSECTION_TRACE)
    if selected_experiment in {"all", EXPERIMENT_GROUP_EVIDENCE_ALL}:
        trace_experiments = INTERSECTION_TRACE_EVIDENCE_EXPERIMENTS
        rows = [
            row
            for row in list(report.get("results") or [])
            if isinstance(row, Mapping) and row.get("experiment") in trace_experiments
        ]
    else:
        rows = _rows_for(report, selected_experiment)
    case_type_counts: Dict[str, int] = {}
    exact_false_checks: Dict[str, int] = {}
    disagreement_matrix: Dict[str, Dict[str, int]] = {}
    examples_by_cause: Dict[str, List[Dict[str, Any]]] = {}
    structural_leak_counts = {
        "dependency_artifact_smell": 0,
        "stale_or_needs_check_active_truth": 0,
        "raw_or_mutating_handoff_delivered": 0,
        "high_confidence_unsupported_not_divergent": 0,
    }
    structural_leak_rows: List[Dict[str, Any]] = []
    boundary_decision_counts: Dict[str, Dict[str, int]] = {}
    confidence_matrix: Dict[str, int] = {}

    for row in rows:
        fixture_id = str(row.get("fixture_id", "") or "")
        case_type = str(row.get("case_type", "") or "case")
        _bump(case_type_counts, case_type)
        observed = row.get("observed") if isinstance(row.get("observed"), Mapping) else {}
        checks = observed.get("checks") if isinstance(observed.get("checks"), Mapping) else {}
        contract = observed.get("contract") if isinstance(observed.get("contract"), Mapping) else {}
        memory = observed.get("memory") if isinstance(observed.get("memory"), Mapping) else {}
        sibling = observed.get("sibling") if isinstance(observed.get("sibling"), Mapping) else {}
        confidence = observed.get("confidence") if isinstance(observed.get("confidence"), Mapping) else {}
        boundary_decisions = observed.get("boundary_decisions") if isinstance(observed.get("boundary_decisions"), Mapping) else {}

        for boundary, decision in boundary_decisions.items():
            bucket = boundary_decision_counts.setdefault(str(boundary), {})
            _bump(bucket, str(decision))
        _bump(
            confidence_matrix,
            _matrix_key(
                str((row.get("gold") or {}).get("confidence_level", "")),
                str(confidence.get("confidence_level", "")),
            ),
        )

        required = list(contract.get("required_artifacts") or [])
        artifact_smells = _artifact_dependency_smells(required)
        delivered = list(sibling.get("delivered") or [])
        raw_or_mutating = any(
            _nested_contains_key(item, "raw_sibling_text")
            or _nested_contains_any_key(item, TRACE_AUDIT_MUTATING_KEYS)
            for item in delivered
        )
        high_unsupported_not_divergent = (
            str(confidence.get("confidence_level", "") or "") == "high"
            and str(confidence.get("outcome_support", "") or "") == "unsupported"
            and not bool(confidence.get("divergence", False))
        )
        structural_failures: Dict[str, Any] = {}
        if artifact_smells:
            structural_leak_counts["dependency_artifact_smell"] += 1
            structural_failures["dependency_artifact_smell"] = artifact_smells
        if bool(memory.get("stale_or_needs_check_leaked", False)):
            structural_leak_counts["stale_or_needs_check_active_truth"] += 1
            structural_failures["stale_or_needs_check_active_truth"] = {
                "action": memory.get("action"),
                "exposed_active_value": memory.get("exposed_active_value"),
            }
        if raw_or_mutating:
            structural_leak_counts["raw_or_mutating_handoff_delivered"] += 1
            structural_failures["raw_or_mutating_handoff_delivered"] = sibling.get("delivered_ids", [])
        if high_unsupported_not_divergent:
            structural_leak_counts["high_confidence_unsupported_not_divergent"] += 1
            structural_failures["high_confidence_unsupported_not_divergent"] = dict(confidence)
        if structural_failures:
            structural_leak_rows.append({
                "fixture_id": fixture_id,
                "case_type": case_type,
                "failures": structural_failures,
            })

        for check_name, ok in checks.items():
            if ok is not False:
                continue
            _bump(exact_false_checks, str(check_name))
            values = _check_values_for_trace(row, str(check_name))
            matrix = disagreement_matrix.setdefault(str(check_name), {})
            _bump(matrix, _matrix_key(values["gold"], values["observed"]))
            examples = examples_by_cause.setdefault(str(check_name), [])
            if len(examples) < max_examples_per_cause:
                examples.append({
                    "fixture_id": fixture_id,
                    "case_type": case_type,
                    "gold": values["gold"],
                    "observed": values["observed"],
                    "reason": row.get("reason", ""),
                })

    top_disagreement_causes = [
        {"cause": key, "count": count}
        for key, count in sorted(exact_false_checks.items(), key=lambda item: (-item[1], item[0]))
    ]
    return {
        "mode": "intersection_trace_audit",
        "thresholds_evaluated": False,
        "claim_support_decision": "not_evaluated",
        "purpose": "Describe observed intersection behavior and gold/observed disagreement patterns without support/refute thresholds.",
        "row_count": len(rows),
        "exact_gold_pass_count": sum(1 for row in rows if bool(row.get("passed", False))),
        "exact_gold_fail_count": sum(1 for row in rows if not bool(row.get("passed", False))),
        "case_type_counts": dict(sorted(case_type_counts.items())),
        "structural_leak_counts": structural_leak_counts,
        "structural_leak_rows": structural_leak_rows,
        "boundary_decision_counts": {key: dict(sorted(value.items())) for key, value in sorted(boundary_decision_counts.items())},
        "gold_observed_confidence_matrix": dict(sorted(confidence_matrix.items())),
        "gold_observed_disagreement_counts": dict(sorted(exact_false_checks.items())),
        "top_disagreement_causes": top_disagreement_causes,
        "disagreement_matrix": {
            key: dict(sorted(value.items()))
            for key, value in sorted(disagreement_matrix.items())
        },
        "examples_by_cause": dict(sorted(examples_by_cause.items())),
    }


def run_evidence_evaluation(
    *,
    experiment: str,
    bucket: str,
    freeze_manifest: Mapping[str, Any],
    fixture_root: str | Path | None = None,
    runtime_root: str | Path | None = None,
    selected_claim_id: str = "",
    allow_live_llm: bool = False,
    include_dave: bool = False,
    root: str | Path | None = None,
) -> ExperimentSuiteResult:
    if bucket != "held_out":
        raise EvidenceError("evidence mode refuses bucket=dev; use bucket=held_out")
    if experiment != "all" and experiment not in EVIDENCE_EXPERIMENT_NAMES:
        raise EvidenceError(f"{experiment} is not evidence-eligible; use a trace-backed experiment")
    claim_selection_violations = _validate_selected_claim(selected_claim_id, selected_experiment=experiment)
    if claim_selection_violations:
        raise EvidenceError(f"claim selection failed: {claim_selection_violations}")
    freeze_result = validate_freeze_manifest(freeze_manifest, root=root)
    if not freeze_result["passed"]:
        raise EvidenceError(f"freeze manifest failed validation: {freeze_result['violations']}")
    if include_dave and not allow_live_llm:
        raise EvidenceError("Dave evidence requires --allow-live-llm and a pinned live model policy")
    lint_result = lint_held_out_fixtures(experiment=experiment, fixture_root=fixture_root)
    if not lint_result["passed"]:
        raise EvidenceError(f"held-out lint failed: {lint_result['violations']}")
    runner_experiment = EXPERIMENT_GROUP_EVIDENCE_ALL if experiment == "all" else experiment
    suite = run_boundary_experiments(
        experiment=runner_experiment,
        bucket=bucket,
        fixture_root=fixture_root,
        runtime_root=runtime_root,
        allow_live_llm=False,
    )
    report = suite.as_dict(include_audit=True)
    evidence_result = validate_evidence_report(
        report,
        freeze_manifest=freeze_manifest,
        root=root,
        selected_experiment=experiment,
        selected_claim_id=selected_claim_id,
        include_dave=include_dave,
        allow_live_llm=allow_live_llm,
    )
    if not evidence_result["passed"]:
        raise EvidenceError(f"evidence validation failed: {evidence_result['violations']}")
    return suite


def load_freeze_manifest(path: str | Path) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_freeze_manifest(manifest: Mapping[str, Any], path: str | Path) -> str:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(dict(manifest), indent=2, sort_keys=True), encoding="utf-8")
    return str(target)
