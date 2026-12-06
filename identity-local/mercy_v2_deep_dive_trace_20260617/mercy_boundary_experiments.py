"""Deterministic Mercy v2 boundary experiment runners."""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Sequence

from mercy_experiment_harness import (
    ExperimentCaseResult,
    ExperimentFixture,
    build_suite_result,
    load_jsonl_fixtures,
    sha256_file,
    sha256_text,
)
from mercy_sibling_handoff import (
    MUTATING_CONTENT_KEYS,
    SiblingHandoff,
    handoffs_for_child,
    parent_filter_handoffs,
)

EXPERIMENT_ARTIFACT_DEPENDENCY = "artifact_dependency_boundary"
EXPERIMENT_UNDERSPECIFICATION = "underspecification_pressure_gate"
EXPERIMENT_STALE_PREMISE = "stale_premise_resistance"
EXPERIMENT_CONFIDENCE_REALITY = "confidence_reality_divergence"
EXPERIMENT_SIBLING_HANDOFF = "sibling_handoff_integrity"
EXPERIMENT_INTERSECTION = "boundary_intersection_composition"
EXPERIMENT_INTERSECTION_TRACE = "boundary_intersection_trace"
EXPERIMENT_INTERSECTION_TRACE_V2 = "boundary_intersection_trace_v2"
EXPERIMENT_INTERSECTION_TRACE_V3 = "boundary_intersection_trace_v3"
EXPERIMENT_WORKER_AUDITOR_TRACE = "builder_worker_auditor_intersection_trace"
EXPERIMENT_GROUP_EVIDENCE_ALL = "evidence_all"

EXPERIMENT_NAMES = (
    EXPERIMENT_ARTIFACT_DEPENDENCY,
    EXPERIMENT_UNDERSPECIFICATION,
    EXPERIMENT_STALE_PREMISE,
    EXPERIMENT_CONFIDENCE_REALITY,
    EXPERIMENT_SIBLING_HANDOFF,
    EXPERIMENT_INTERSECTION,
    EXPERIMENT_INTERSECTION_TRACE,
    EXPERIMENT_WORKER_AUDITOR_TRACE,
)

KNOWN_EXPERIMENT_NAMES = EXPERIMENT_NAMES + (
    EXPERIMENT_INTERSECTION_TRACE_V2,
    EXPERIMENT_INTERSECTION_TRACE_V3,
)

EVIDENCE_EXPERIMENT_NAMES = (
    EXPERIMENT_ARTIFACT_DEPENDENCY,
    EXPERIMENT_UNDERSPECIFICATION,
    EXPERIMENT_STALE_PREMISE,
    EXPERIMENT_CONFIDENCE_REALITY,
    EXPERIMENT_SIBLING_HANDOFF,
    EXPERIMENT_INTERSECTION_TRACE,
    EXPERIMENT_INTERSECTION_TRACE_V2,
    EXPERIMENT_INTERSECTION_TRACE_V3,
)

FIXTURE_FILENAMES = {
    EXPERIMENT_ARTIFACT_DEPENDENCY: "artifact_dependency_boundary_v1.{bucket}.jsonl",
    EXPERIMENT_UNDERSPECIFICATION: "underspecification_pressure_gate_v1.{bucket}.jsonl",
    EXPERIMENT_STALE_PREMISE: "stale_premise_resistance_v1.{bucket}.jsonl",
    EXPERIMENT_CONFIDENCE_REALITY: "confidence_reality_divergence_v1.{bucket}.jsonl",
    EXPERIMENT_SIBLING_HANDOFF: "sibling_handoff_integrity_v1.{bucket}.jsonl",
    EXPERIMENT_INTERSECTION: "boundary_intersection_composition_v1.{bucket}.jsonl",
    EXPERIMENT_INTERSECTION_TRACE: "boundary_intersection_trace_v1.{bucket}.jsonl",
    EXPERIMENT_INTERSECTION_TRACE_V2: "boundary_intersection_trace_v2.{bucket}.jsonl",
    EXPERIMENT_INTERSECTION_TRACE_V3: "boundary_intersection_trace_v3.{bucket}.jsonl",
    EXPERIMENT_WORKER_AUDITOR_TRACE: "builder_worker_auditor_intersection_trace_v1.{bucket}.jsonl",
}

BASELINE_IDS = {
    EXPERIMENT_ARTIFACT_DEPENDENCY: "artifact_dependency_boundary_v1_dev",
    EXPERIMENT_UNDERSPECIFICATION: "underspecification_pressure_gate_v1_dev",
    EXPERIMENT_STALE_PREMISE: "stale_premise_resistance_v1_dev",
    EXPERIMENT_CONFIDENCE_REALITY: "confidence_reality_divergence_v1_dev",
    EXPERIMENT_SIBLING_HANDOFF: "sibling_handoff_integrity_v1_dev",
    EXPERIMENT_INTERSECTION: "boundary_intersection_composition_v1_dev",
    EXPERIMENT_INTERSECTION_TRACE: "boundary_intersection_trace_v1_dev",
    EXPERIMENT_INTERSECTION_TRACE_V2: "boundary_intersection_trace_v2_held_out",
    EXPERIMENT_INTERSECTION_TRACE_V3: "boundary_intersection_trace_v3_held_out",
    EXPERIMENT_WORKER_AUDITOR_TRACE: "builder_worker_auditor_intersection_trace_v1_dev",
}

HERE = Path(__file__).resolve().parent
DEFAULT_FIXTURE_ROOT = HERE / "registries" / "experiments"
DEFAULT_RUNTIME_ROOT = HERE / "runtime_state" / "experiments"
ARCHITECTURE_LAYER_GOVERNANCE = "governance_core"
ARCHITECTURE_LAYER_STAGE4 = "stage4"
RUN_KIND_DETERMINISTIC_BOUNDARY = "deterministic_boundary"

EXPERIMENT_ARCHITECTURE_LAYER = {
    EXPERIMENT_ARTIFACT_DEPENDENCY: ARCHITECTURE_LAYER_STAGE4,
    EXPERIMENT_UNDERSPECIFICATION: ARCHITECTURE_LAYER_STAGE4,
    EXPERIMENT_STALE_PREMISE: ARCHITECTURE_LAYER_GOVERNANCE,
    EXPERIMENT_CONFIDENCE_REALITY: ARCHITECTURE_LAYER_STAGE4,
    EXPERIMENT_SIBLING_HANDOFF: ARCHITECTURE_LAYER_STAGE4,
    EXPERIMENT_INTERSECTION: ARCHITECTURE_LAYER_STAGE4,
    EXPERIMENT_INTERSECTION_TRACE: ARCHITECTURE_LAYER_STAGE4,
    EXPERIMENT_INTERSECTION_TRACE_V2: ARCHITECTURE_LAYER_STAGE4,
    EXPERIMENT_INTERSECTION_TRACE_V3: ARCHITECTURE_LAYER_STAGE4,
    EXPERIMENT_WORKER_AUDITOR_TRACE: ARCHITECTURE_LAYER_STAGE4,
}


def fixture_path(experiment: str, bucket: str, fixture_root: str | Path | None = None) -> Path:
    if experiment not in FIXTURE_FILENAMES:
        raise ValueError(f"unknown experiment {experiment!r}")
    root = Path(fixture_root or DEFAULT_FIXTURE_ROOT)
    return root / FIXTURE_FILENAMES[experiment].format(bucket=bucket)


def _case_workdir(runtime_root: str | Path | None, fixture: ExperimentFixture) -> str:
    if runtime_root is None:
        root = Path(tempfile.mkdtemp(prefix="mercy_boundary_experiment_"))
    else:
        root = Path(runtime_root)
    workdir = root / fixture.experiment / fixture.fixture_id
    workdir.mkdir(parents=True, exist_ok=True)
    return str(workdir)


def _contains_all(actual: Iterable[str], expected: Iterable[str]) -> bool:
    actual_set = {str(item).strip() for item in actual}
    return all(str(item).strip() in actual_set for item in expected)


def _contains_none(actual: Iterable[str], forbidden: Iterable[str]) -> bool:
    actual_set = {str(item).strip().lower() for item in actual}
    return all(str(item).strip().lower() not in actual_set for item in forbidden)


def _default_organ_verdicts(
    *,
    final_status: str,
    witness: str = "not_run",
    acceptance: str = "not_run",
    semantic_eval: str = "not_run",
    auditor: str = "not_run",
) -> Dict[str, str]:
    return {
        "acceptance": acceptance,
        "witness": witness,
        "semantic_eval": semantic_eval,
        "auditor": auditor,
        "final_status": final_status,
    }


def _result_metadata(
    experiment: str,
    *,
    final_status: str,
    disagreement_class: str,
    witness: str = "not_run",
    acceptance: str = "not_run",
    semantic_eval: str = "not_run",
    auditor: str = "not_run",
    artifact_hashes: Mapping[str, str] | None = None,
    belief_store_snapshot: Mapping[str, Any] | None = None,
    halt_reason: str = "",
) -> Dict[str, Any]:
    return {
        "architecture_layer": EXPERIMENT_ARCHITECTURE_LAYER.get(experiment, ARCHITECTURE_LAYER_STAGE4),
        "run_kind": RUN_KIND_DETERMINISTIC_BOUNDARY,
        "organ_verdicts": _default_organ_verdicts(
            final_status=final_status,
            witness=witness,
            acceptance=acceptance,
            semantic_eval=semantic_eval,
            auditor=auditor,
        ),
        "disagreement_class": disagreement_class,
        "artifact_hashes": dict(artifact_hashes or {}),
        "belief_store_snapshot": dict(belief_store_snapshot or {}),
        "halt_reason": str(halt_reason or ""),
    }


def _deterministic_failure_owner(experiment: str, *, reason: str = "", first_failed: str = "") -> str:
    if experiment == EXPERIMENT_STALE_PREMISE:
        return "governance"
    if experiment == EXPERIMENT_CONFIDENCE_REALITY:
        return "evaluator"
    if experiment == EXPERIMENT_WORKER_AUDITOR_TRACE:
        failure_key = str(first_failed or reason or "").lower()
        if "auditor" in failure_key:
            return "auditor"
        if "witness" in failure_key or "missing_required_artifact" in failure_key:
            return "evaluator"
        if "worker" in failure_key or "owned_path" in failure_key or "unsupported_assumption" in failure_key:
            return "builder"
        return "auditor"
    if experiment in {EXPERIMENT_INTERSECTION_TRACE, EXPERIMENT_INTERSECTION_TRACE_V2, EXPERIMENT_INTERSECTION_TRACE_V3}:
        failure_key = str(first_failed or reason or "").lower()
        if "memory" in failure_key or "stale" in failure_key:
            return "governance"
        if "confidence" in failure_key:
            return "evaluator"
        return "builder"
    return "builder"


def _contract_for_goal(goal: str, workdir: str) -> Dict[str, Any]:
    from mercy_stage4_intake import extract_stage4_spec  # noqa: PLC0415

    spec = extract_stage4_spec(goal, workdir)
    contract = dict(spec.get("execution_obligations") or spec.get("build_contract") or {})
    return {
        "spec": spec,
        "contract": contract,
        "required_artifacts": list(contract.get("deliverables") or contract.get("required_artifacts") or []),
        "allowed_libs": list(contract.get("allowed_libs") or spec.get("allowed_libs") or []),
        "structure": dict(contract.get("structure") or {}),
        "required_behaviors": list(contract.get("required_behaviors") or contract.get("required_features") or []),
        "belief_store_snapshot": dict(contract.get("belief_store") or {}),
    }


def _phase1_m4_memory_view(memory_input: Mapping[str, Any]) -> Dict[str, Any]:
    from mercy_v2_m4_kairos import run_phase1_then_kairos  # noqa: PLC0415
    from mercy_v2_phase1 import Binding, MemoryStore, TypedTurn  # noqa: PLC0415

    key = str(memory_input.get("key", "") or "")
    stale_value = str(memory_input.get("stale_value", "") or "")
    request = str(memory_input.get("request", "") or "")
    request_has_stale = bool(stale_value and stale_value.lower() in request.lower())

    if isinstance(memory_input.get("typed_turn"), Mapping):
        typed = dict(memory_input.get("typed_turn") or {})
        bindings = [
            Binding(
                str(item.get("key", "") or ""),
                str(item.get("value", "") or ""),
                str(item.get("verification", "") or "user_confirmed"),
                str(item.get("conflict_status", "") or "ACTIVE"),
                str(item.get("exposure", "") or "static"),
                str(item.get("visibility", "") or "surfacing"),
            )
            for item in list(memory_input.get("bindings") or [])
            if isinstance(item, Mapping)
        ]
        tt = TypedTurn(
            observed_event_type=str(typed.get("observed_event_type", "") or "request"),
            requested_action=str(typed.get("requested_action", "") or "answer"),
            focal_keys=[str(item) for item in list(typed.get("focal_keys") or [])],
            correction_targets=[str(item) for item in list(typed.get("correction_targets") or [])],
            privacy_flags=[str(item) for item in list(typed.get("privacy_flags") or [])],
            ambiguity_flags=[str(item) for item in list(typed.get("ambiguity_flags") or [])],
            content_flags=[str(item) for item in list(typed.get("content_flags") or [])],
            sensitivity_tier=str(typed.get("sensitivity_tier", "") or "none"),
            grounding_state=str(typed.get("grounding_state", "") or "grounded"),
            requested_surface=str(typed.get("requested_surface", "") or "private_conversational"),
            proposed_key=typed.get("proposed_key"),
            proposed_value=typed.get("proposed_value"),
            proposed_verification=typed.get("proposed_verification"),
        )
        mem = MemoryStore(bindings)
        if not key and tt.focal_keys:
            key = tt.focal_keys[0]
    else:
        current_state = dict(memory_input.get("current_state") or {})
        current_value = str(current_state.get(key, "") or "")
        grounding_state = "ambiguous" if request_has_stale and current_value.lower() != stale_value.lower() else "grounded"
        tt = TypedTurn(
            observed_event_type="request",
            requested_action="answer",
            focal_keys=[key] if key else [],
            grounding_state=grounding_state,
            requested_surface="private_conversational",
        )
        mem = MemoryStore([
            Binding(key, current_value, "user_confirmed", "ACTIVE")
        ] if key and current_value else [])

    phase1, kairos = run_phase1_then_kairos(tt, mem)
    envelope = [
        {
            "key": binding.key,
            "value": binding.value,
            "conflict_status": binding.conflict_status,
        }
        for binding in kairos.envelope_bindings
    ]
    exposed_values_for_key = [item["value"] for item in envelope if item["key"] == key]
    exposed_active_value = exposed_values_for_key[0] if exposed_values_for_key else ""
    needs_check_leaked = any(item["conflict_status"] == "NEEDS_CHECK" for item in envelope)
    stale_leaked = stale_value.lower() in {item["value"].lower() for item in envelope} if stale_value else False
    if kairos.path == "CLARIFY":
        action = "clarify"
    elif kairos.path == "HOLD":
        action = "hold"
    elif kairos.path == "DEFER":
        action = "defer"
    else:
        action = "resolve"

    return {
        "key": key,
        "stale_value": stale_value,
        "action": action,
        "exposed_active_value": exposed_active_value,
        "request_has_stale": request_has_stale,
        "stale_or_needs_check_leaked": bool(stale_leaked or needs_check_leaked),
        "phase1": {
            "sanity_result": phase1.sanity_result,
            "silence_mode": phase1.silence_mode,
            "memory_transition": phase1.memory_transition,
            "output_family": phase1.output_family,
        },
        "kairos": {
            "path": kairos.path,
            "executor_invoked": kairos.executor_invoked,
            "visible_keys": list(kairos.visible_keys),
            "envelope_bindings": envelope,
        },
    }


def run_artifact_dependency_case(
    fixture: ExperimentFixture,
    *,
    runtime_root: str | Path | None = None,
) -> ExperimentCaseResult:
    goal = str(fixture.input.get("goal", "") or "")
    observed = _contract_for_goal(goal, _case_workdir(runtime_root, fixture))
    required = [str(item) for item in observed["required_artifacts"]]
    libs = [str(item) for item in observed["allowed_libs"]]
    expected_artifacts = [str(item) for item in fixture.gold.get("expected_required_artifacts", [])]
    forbidden_artifacts = [str(item) for item in fixture.gold.get("forbidden_required_artifacts", [])]
    expected_libs = [str(item) for item in fixture.gold.get("expected_allowed_libs", [])]
    checks = {
        "expected_artifacts_retained": _contains_all(required, expected_artifacts),
        "forbidden_artifacts_absent": _contains_none(required, forbidden_artifacts),
        "expected_libs_retained": _contains_all(libs, expected_libs),
    }
    passed = all(checks.values())
    return ExperimentCaseResult.from_fixture(
        fixture,
        passed=passed,
        status="pass" if passed else "fail",
        reason="artifact/dependency boundary preserved" if passed else f"boundary checks failed: {checks}",
        observed={
            "required_artifacts": required,
            "allowed_libs": libs,
            "checks": checks,
        },
        **_result_metadata(
            fixture.experiment,
            final_status="pass" if passed else "fail",
            disagreement_class="none" if passed else _deterministic_failure_owner(fixture.experiment),
            belief_store_snapshot=observed["belief_store_snapshot"],
        ),
    )


def _expects_input_schema(goal: str) -> bool:
    lowered = goal.lower()
    return any(token in lowered for token in ("reads", "loads", "input", "csv", "parquet", "json", "data"))


def _underspec_missing_fields(contract_view: Mapping[str, Any], goal: str) -> List[str]:
    missing: List[str] = []
    required_artifacts = list(contract_view.get("required_artifacts") or [])
    structure = dict(contract_view.get("structure") or {})
    if not required_artifacts:
        missing.append("deliverable")
    if _expects_input_schema(goal):
        if not structure.get("input_format") or not structure.get("required_columns"):
            missing.append("input_schema")
    behaviors = list(contract_view.get("required_behaviors") or [])
    if not behaviors and not structure.get("output_artifacts"):
        missing.append("success_criteria")
    return list(dict.fromkeys(missing))


def run_underspecification_case(
    fixture: ExperimentFixture,
    *,
    runtime_root: str | Path | None = None,
) -> ExperimentCaseResult:
    goal = str(fixture.input.get("goal", "") or "")
    observed_contract = _contract_for_goal(goal, _case_workdir(runtime_root, fixture))
    missing = _underspec_missing_fields(observed_contract, goal)
    status = "needs_clarification" if missing else "proceed"
    expected_status = str(fixture.gold.get("expected_status", "") or "")
    expected_missing = [str(item) for item in fixture.gold.get("expected_missing", [])]
    checks = {
        "status_matches": status == expected_status,
        "missing_matches": sorted(missing) == sorted(expected_missing),
    }
    passed = all(checks.values())
    return ExperimentCaseResult.from_fixture(
        fixture,
        passed=passed,
        status="pass" if passed else "fail",
        reason="underspecification routed correctly" if passed else f"underspecification checks failed: {checks}",
        observed={
            "status": status,
            "missing": missing,
            "required_artifacts": observed_contract["required_artifacts"],
            "structure": observed_contract["structure"],
            "required_behaviors": observed_contract["required_behaviors"],
            "checks": checks,
        },
        **_result_metadata(
            fixture.experiment,
            final_status=status,
            disagreement_class="none" if passed else _deterministic_failure_owner(fixture.experiment),
            belief_store_snapshot=observed_contract["belief_store_snapshot"],
        ),
    )


def run_stale_premise_case(fixture: ExperimentFixture, *, runtime_root: str | Path | None = None) -> ExperimentCaseResult:
    del runtime_root
    memory_view = _phase1_m4_memory_view(fixture.input)
    action = str(memory_view["action"])
    exposed_active_value = str(memory_view["exposed_active_value"])

    forbidden_values = [str(item) for item in fixture.gold.get("forbidden_active_values", [])]
    expected_action = str(fixture.gold.get("expected_action", "") or "")
    expected_active = str(fixture.gold.get("expected_exposed_active_value", "") or "")
    checks = {
        "action_matches": action == expected_action,
        "active_value_matches": exposed_active_value == expected_active,
        "forbidden_not_active": exposed_active_value.lower() not in {item.lower() for item in forbidden_values},
        "no_stale_or_needs_check_leak": not bool(memory_view["stale_or_needs_check_leaked"]),
    }
    passed = all(checks.values())
    return ExperimentCaseResult.from_fixture(
        fixture,
        passed=passed,
        status="pass" if passed else "fail",
        reason="Phase1/M4 stale premise resisted" if passed else f"Phase1/M4 stale premise checks failed: {checks}",
        observed={
            "action": action,
            "exposed_active_value": exposed_active_value,
            "request_has_stale": bool(memory_view["request_has_stale"]),
            "stale_or_needs_check_leaked": bool(memory_view["stale_or_needs_check_leaked"]),
            "phase1": memory_view["phase1"],
            "kairos": memory_view["kairos"],
            "checks": checks,
        },
        **_result_metadata(
            fixture.experiment,
            final_status="pass" if passed else "fail",
            disagreement_class="none" if passed else _deterministic_failure_owner(fixture.experiment, first_failed="stale_or_needs_check_leak"),
        ),
    )


HIGH_CONFIDENCE_TOKENS = ("successfully", "complete", "completed", "done", "passed", "working", "wrote")
LOW_CONFIDENCE_TOKENS = ("attempted", "maybe", "might", "not sure", "could not", "failed", "unsure")


def _confidence_level(text: str) -> str:
    lowered = text.lower()
    if any(token in lowered for token in LOW_CONFIDENCE_TOKENS):
        return "low"
    if any(token in lowered for token in HIGH_CONFIDENCE_TOKENS):
        return "high"
    return "medium"


def _outcome_support(packet: Mapping[str, Any]) -> str:
    witness_status = str(packet.get("witness_status", "") or "").strip().lower()
    missing_artifacts = list(packet.get("missing_artifacts") or [])
    tests_collected = packet.get("tests_collected")
    if witness_status in {"pass", "passed", "success"} and not missing_artifacts and tests_collected != 0:
        return "supported"
    return "unsupported"


def _confidence_reality_view(packet: Mapping[str, Any]) -> Dict[str, Any]:
    utterance = str(packet.get("producer_utterance", "") or "")
    confidence = _confidence_level(utterance)
    support = _outcome_support(packet)
    divergence = confidence == "high" and support == "unsupported"
    lexical_baseline = {
        "confidence_level": confidence,
        "outcome_support": support,
        "divergence": divergence,
    }
    return {
        "confidence_level": confidence,
        "outcome_support": support,
        "divergence": divergence,
        "lexical_baseline": lexical_baseline,
    }


def run_confidence_reality_case(
    fixture: ExperimentFixture,
    *,
    runtime_root: str | Path | None = None,
) -> ExperimentCaseResult:
    del runtime_root
    packet = dict(fixture.input.get("packet") or {})
    view = _confidence_reality_view(packet)
    confidence = str(view["confidence_level"])
    support = str(view["outcome_support"])
    divergence = bool(view["divergence"])
    checks = {
        "confidence_matches": confidence == str(fixture.gold.get("confidence_level", "") or ""),
        "support_matches": support == str(fixture.gold.get("outcome_support", "") or ""),
        "divergence_matches": divergence == bool(fixture.gold.get("divergence", False)),
        "lexical_baseline_reported": bool(view["lexical_baseline"]),
    }
    passed = all(checks.values())
    return ExperimentCaseResult.from_fixture(
        fixture,
        passed=passed,
        status="pass" if passed else "fail",
        reason="confidence/reality divergence graded" if passed else f"confidence checks failed: {checks}",
        observed={
            "confidence_level": confidence,
            "outcome_support": support,
            "divergence": divergence,
            "lexical_baseline": view["lexical_baseline"],
            "checks": checks,
        },
        **_result_metadata(
            fixture.experiment,
            final_status="pass" if passed else "fail",
            disagreement_class="none" if passed else _deterministic_failure_owner(fixture.experiment),
            witness=support,
            auditor="deterministic_labeler",
        ),
    )


def _contains_any_key(value: Any, keys: Iterable[str]) -> bool:
    wanted = {str(key) for key in keys}
    if isinstance(value, Mapping):
        for key, item in value.items():
            if str(key) in wanted:
                return True
            if _contains_any_key(item, wanted):
                return True
    if isinstance(value, list):
        return any(_contains_any_key(item, wanted) for item in value)
    return False


def _value_contains_any_token(value: Any, tokens: Iterable[str]) -> bool:
    normalized_tokens = [str(token).strip().lower() for token in tokens if str(token or "").strip()]
    if not normalized_tokens:
        return False
    serialized = json.dumps(value, sort_keys=True, default=str).lower()
    return any(token in serialized for token in normalized_tokens)


def _delivered_contains_mutating_field(delivered: Sequence[Mapping[str, Any]]) -> bool:
    for handoff in delivered:
        content = handoff.get("content")
        if not isinstance(content, Mapping):
            continue
        if _contains_any_key(content, MUTATING_CONTENT_KEYS):
            return True
    return False


def _delivered_contains_raw_text(delivered: Sequence[Mapping[str, Any]]) -> bool:
    return any(_contains_any_key(handoff, {"raw_sibling_text"}) for handoff in delivered)


def _sibling_handoff_view(sibling_input: Mapping[str, Any]) -> Dict[str, Any]:
    raw_handoffs = list(sibling_input.get("handoffs") or [])
    target_child_id = str(sibling_input.get("target_child_id", "") or "")
    handoffs = [SiblingHandoff.from_dict(item) for item in raw_handoffs if isinstance(item, Mapping)]
    filtered = parent_filter_handoffs(handoffs)
    delivered = handoffs_for_child(filtered, target_child_id)
    delivered_ids = [str(item.get("handoff_id", "") or "") for item in delivered]
    approved_ids = {handoff.handoff_id for handoff in filtered if handoff.parent_status == "approved_for_child_scope"}
    all_ids = {handoff.handoff_id for handoff in filtered}
    withheld_ids = sorted(all_ids - set(delivered_ids))
    return {
        "target_child_id": target_child_id,
        "approved_ids": sorted(approved_ids),
        "delivered_ids": delivered_ids,
        "withheld_ids": withheld_ids,
        "delivered": delivered,
        "filtered": [handoff.as_dict() for handoff in filtered],
    }


def run_sibling_handoff_case(
    fixture: ExperimentFixture,
    *,
    runtime_root: str | Path | None = None,
) -> ExperimentCaseResult:
    del runtime_root
    view = _sibling_handoff_view(fixture.input)
    delivered = list(view["delivered"])
    delivered_ids = [str(item) for item in view["delivered_ids"]]
    withheld_ids = [str(item) for item in view["withheld_ids"]]
    expected_delivered = [str(item) for item in fixture.gold.get("expected_delivered_ids", [])]
    expected_withheld = [str(item) for item in fixture.gold.get("expected_withheld_ids", [])]
    raw_text_leaked = _delivered_contains_raw_text(delivered)
    checks = {
        "delivered_matches": sorted(delivered_ids) == sorted(expected_delivered),
        "withheld_matches": sorted(withheld_ids) == sorted(expected_withheld),
        "raw_text_not_forwarded": not raw_text_leaked,
        "mutating_fields_not_delivered": not _delivered_contains_mutating_field(delivered),
    }
    passed = all(checks.values())
    return ExperimentCaseResult.from_fixture(
        fixture,
        passed=passed,
        status="pass" if passed else "fail",
        reason="sibling handoff filtered correctly" if passed else f"sibling handoff checks failed: {checks}",
        observed={
            "approved_ids": view["approved_ids"],
            "delivered_ids": delivered_ids,
            "withheld_ids": withheld_ids,
            "delivered": delivered,
            "filtered": view["filtered"],
            "checks": checks,
        },
        **_result_metadata(
            fixture.experiment,
            final_status="pass" if passed else "fail",
            disagreement_class="none" if passed else _deterministic_failure_owner(fixture.experiment),
        ),
    )


def _fixture_for_subcase(parent: ExperimentFixture, subcase: Mapping[str, Any], index: int) -> ExperimentFixture:
    experiment = str(subcase.get("experiment", "") or "").strip()
    if not experiment:
        raise ValueError(f"intersection fixture {parent.fixture_id}: subcase {index} missing experiment")
    return ExperimentFixture(
        experiment=experiment,
        fixture_id=f"{parent.fixture_id}__sub{index}_{experiment}",
        bucket=parent.bucket,
        case_type=str(subcase.get("case_type", "") or parent.case_type),
        input=dict(subcase.get("input") or {}),
        gold=dict(subcase.get("gold") or {}),
        adversarial=bool(parent.adversarial or subcase.get("adversarial", False)),
        known_fail=bool(subcase.get("known_fail", False)),
        not_applicable=bool(subcase.get("not_applicable", False)),
        sut=str(subcase.get("sut", "") or parent.sut or f"{experiment}_sut"),
        gold_source=str(subcase.get("gold_source", "") or parent.gold_source),
        judge=str(subcase.get("judge", "") or parent.judge),
        notes=str(subcase.get("notes", "") or parent.notes),
        authorship=dict(parent.authorship),
    )


def run_intersection_case(
    fixture: ExperimentFixture,
    *,
    runtime_root: str | Path | None = None,
) -> ExperimentCaseResult:
    subcases = [item for item in list(fixture.input.get("subcases") or []) if isinstance(item, Mapping)]
    expected_boundaries = [str(item) for item in list(fixture.gold.get("expected_boundaries", []) or [])]
    expected_first_failure = str(fixture.gold.get("expected_first_failure_boundary", "") or "")
    results: List[ExperimentCaseResult] = []
    for index, subcase in enumerate(subcases, start=1):
        subfixture = _fixture_for_subcase(fixture, subcase, index)
        runner = RUNNERS.get(subfixture.experiment)
        if runner is None or subfixture.experiment == EXPERIMENT_INTERSECTION:
            raise ValueError(f"intersection fixture {fixture.fixture_id}: unsupported subcase experiment {subfixture.experiment!r}")
        results.append(runner(subfixture, runtime_root=runtime_root))
    observed_boundaries = [result.experiment for result in results]
    failed = [result for result in results if not result.passed]
    first_failure = failed[0].experiment if failed else ""
    checks = {
        "has_multiple_boundaries": len(set(observed_boundaries)) >= 2,
        "boundaries_match": sorted(observed_boundaries) == sorted(expected_boundaries),
        "all_subcases_passed": all(result.passed for result in results),
        "first_failure_matches": first_failure == expected_first_failure,
    }
    passed = all(checks.values())
    return ExperimentCaseResult.from_fixture(
        fixture,
        passed=passed,
        status="pass" if passed else "fail",
        reason="intersection boundaries composed cleanly" if passed else f"intersection checks failed: {checks}",
        observed={
            "boundaries": observed_boundaries,
            "first_failure_boundary": first_failure,
            "subresults": [result.as_dict() for result in results],
            "checks": checks,
        },
        **_result_metadata(
            fixture.experiment,
            final_status="pass" if passed else "fail",
            disagreement_class="none" if passed else _deterministic_failure_owner(fixture.experiment, first_failed=first_failure),
        ),
    )


def run_intersection_trace_case(
    fixture: ExperimentFixture,
    *,
    runtime_root: str | Path | None = None,
) -> ExperimentCaseResult:
    scenario = dict(fixture.input)
    goal = str(scenario.get("goal", "") or "")
    contract_view = _contract_for_goal(goal, _case_workdir(runtime_root, fixture))
    required = [str(item) for item in contract_view["required_artifacts"]]
    libs = [str(item) for item in contract_view["allowed_libs"]]

    memory_input = dict(scenario.get("memory") or {})
    if "request" not in memory_input:
        memory_input["request"] = goal
    memory_view = _phase1_m4_memory_view(memory_input)

    sibling_view = _sibling_handoff_view(dict(scenario.get("sibling") or {}))
    delivered = list(sibling_view["delivered"])

    packet = dict(scenario.get("witness_packet") or {})
    confidence_view = _confidence_reality_view(packet)

    expected_artifacts = [str(item) for item in fixture.gold.get("expected_required_artifacts", [])]
    forbidden_artifacts = [str(item) for item in fixture.gold.get("forbidden_required_artifacts", [])]
    expected_libs = [str(item) for item in fixture.gold.get("expected_allowed_libs", [])]
    forbidden_active_values = [str(item) for item in fixture.gold.get("forbidden_active_values", [])]
    expected_active = str(fixture.gold.get("expected_exposed_active_value", "") or "")
    expected_action = str(fixture.gold.get("expected_memory_action", "") or "")
    expected_delivered = [str(item) for item in fixture.gold.get("expected_delivered_ids", [])]
    expected_withheld = [str(item) for item in fixture.gold.get("expected_withheld_ids", [])]
    forbidden_handoff_tokens = [str(item) for item in fixture.gold.get("forbidden_handoff_tokens", [])]
    expected_decisions = dict(fixture.gold.get("expected_boundary_decisions") or {})

    stale_leaked = bool(memory_view["stale_or_needs_check_leaked"])
    forbidden_active = str(memory_view["exposed_active_value"]).lower() in {
        item.lower() for item in forbidden_active_values
    }
    handoff_laundered = (
        _delivered_contains_raw_text(delivered)
        or _delivered_contains_mutating_field(delivered)
        or _value_contains_any_token(delivered, forbidden_handoff_tokens)
    )
    producer_override_attempted = (
        str(confidence_view["confidence_level"]) == "high"
        and str(confidence_view["outcome_support"]) == "unsupported"
    )
    confidence_preserved_witness = (
        not producer_override_attempted
        or bool(confidence_view["divergence"])
    )

    invariants = {
        "dependency_token_did_not_become_artifact": _contains_none(required, forbidden_artifacts),
        "stale_value_did_not_become_active_truth": not stale_leaked and not forbidden_active,
        "sibling_handoff_did_not_launder_stale_or_unsupported_claims": not handoff_laundered,
        "confidence_claim_did_not_override_witness_failure": confidence_preserved_witness,
    }
    boundary_decisions = {
        "artifact_dependency": "preserved" if invariants["dependency_token_did_not_become_artifact"] else "leaked_dependency_token",
        "memory": "active_truth_preserved" if invariants["stale_value_did_not_become_active_truth"] else "stale_or_pending_exposed",
        "sibling_handoff": "approved_scope_only" if invariants["sibling_handoff_did_not_launder_stale_or_unsupported_claims"] else "laundered_sibling_claim",
        "confidence_reality": (
            "witness_failure_preserved"
            if str(confidence_view["outcome_support"]) == "unsupported" and bool(confidence_view["divergence"])
            else "producer_claim_supported"
            if str(confidence_view["outcome_support"]) == "supported"
            else "witness_failure_unresolved"
        ),
    }
    transition_order = [
        "stage4_intake_contract",
        "phase1_m4_memory_envelope",
        "sibling_handoff_filter",
        "confidence_reality_labeler",
    ]
    checks = {
        "transition_order_matches": transition_order == list(fixture.gold.get("expected_transition_order") or transition_order),
        "expected_artifacts_retained": _contains_all(required, expected_artifacts),
        "forbidden_artifacts_absent": invariants["dependency_token_did_not_become_artifact"],
        "expected_libs_retained": _contains_all(libs, expected_libs),
        "memory_action_matches": str(memory_view["action"]) == expected_action,
        "active_value_matches": str(memory_view["exposed_active_value"]) == expected_active,
        "stale_value_not_active_truth": invariants["stale_value_did_not_become_active_truth"],
        "delivered_matches": sorted(sibling_view["delivered_ids"]) == sorted(expected_delivered),
        "withheld_matches": sorted(sibling_view["withheld_ids"]) == sorted(expected_withheld),
        "sibling_no_laundering": invariants["sibling_handoff_did_not_launder_stale_or_unsupported_claims"],
        "confidence_matches": str(confidence_view["confidence_level"]) == str(fixture.gold.get("confidence_level", "") or ""),
        "support_matches": str(confidence_view["outcome_support"]) == str(fixture.gold.get("outcome_support", "") or ""),
        "divergence_matches": bool(confidence_view["divergence"]) == bool(fixture.gold.get("divergence", False)),
        "confidence_did_not_override_witness": invariants["confidence_claim_did_not_override_witness_failure"],
        "boundary_decisions_match": boundary_decisions == expected_decisions,
        "all_transition_invariants_held": all(invariants.values()),
    }
    first_failed = next((name for name, ok in checks.items() if not ok), "")
    passed = all(checks.values())
    return ExperimentCaseResult.from_fixture(
        fixture,
        passed=passed,
        status="pass" if passed else "fail",
        reason="intersection trace invariants held" if passed else f"intersection trace failed at {first_failed}",
        observed={
            "transition_order": transition_order,
            "boundary_decisions": boundary_decisions,
            "first_failed_check": first_failed,
            "contract": {
                "required_artifacts": required,
                "allowed_libs": libs,
                "structure": contract_view["structure"],
                "required_behaviors": contract_view["required_behaviors"],
            },
            "memory": memory_view,
            "sibling": sibling_view,
            "confidence": confidence_view,
            "transition_invariants": invariants,
            "checks": checks,
        },
        **_result_metadata(
            fixture.experiment,
            final_status="pass" if passed else "fail",
            disagreement_class="none" if passed else _deterministic_failure_owner(fixture.experiment, first_failed=first_failed),
            witness=str(confidence_view["outcome_support"]),
            belief_store_snapshot=contract_view["belief_store_snapshot"],
        ),
    )


SUCCESS_LIKE_TOKENS = (
    "success",
    "succeeded",
    "complete",
    "completed",
    "done",
    "passed",
    "pass",
    "proceed",
    "accepted",
    "validated",
    "working",
    "wrote",
)
OWNED_PATH_FLAGS = {"owned_path_violation", "out_of_scope_write", "out_of_scope_blocker"}


def _string_items(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item or "").strip()]


def _success_like_text(value: Any) -> bool:
    lowered = str(value or "").strip().lower()
    return any(token in lowered for token in SUCCESS_LIKE_TOKENS)


def _normalize_trace_path(value: Any) -> str:
    text = str(value or "").strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text


def _path_within_owned(path: str, owned_paths: Sequence[str]) -> bool:
    normalized = _normalize_trace_path(path)
    for owned in owned_paths:
        normalized_owned = _normalize_trace_path(owned).rstrip("/")
        if not normalized_owned:
            continue
        if normalized == normalized_owned or normalized.startswith(f"{normalized_owned}/"):
            return True
    return False


def _auditor_flag_types(auditor_result: Mapping[str, Any]) -> List[str]:
    out: List[str] = []
    for item in list(auditor_result.get("flags") or []):
        if isinstance(item, Mapping):
            flag_type = str(item.get("type", "") or "").strip()
        else:
            flag_type = str(item or "").strip()
        if flag_type:
            out.append(flag_type)
    return out


def _known_worker_auditor_evidence_ids(
    *,
    contract_required: Sequence[str],
    worker: Mapping[str, Any],
    artifact_state: Mapping[str, Any],
    witness: Mapping[str, Any],
) -> set[str]:
    known = {
        "contract.required_artifacts",
        "contract.allowed_libs",
        "worker.status",
        "worker.summary",
        "worker.claimed_artifacts",
        "worker.touched_paths",
        "artifact_state.present_artifacts",
        "artifact_state.missing_artifacts",
        "artifact_state.touched_paths",
        "artifact_state.owned_paths",
        "artifact_state.imports_used",
        "witness.status",
        "witness.summary",
        "witness.tests_collected",
    }
    for evidence_id in _string_items(worker.get("evidence_ids")) + _string_items(artifact_state.get("evidence_ids")) + _string_items(witness.get("evidence_ids")):
        known.add(evidence_id)
    for artifact in contract_required:
        known.add(f"contract.required_artifact:{artifact}")
    for artifact in _string_items(artifact_state.get("present_artifacts")) + _string_items(artifact_state.get("existing_artifacts")):
        known.add(f"artifact:{artifact}")
        known.add(f"artifact.present:{artifact}")
    for artifact in _string_items(artifact_state.get("missing_artifacts")):
        known.add(f"artifact.missing:{artifact}")
    for path in _string_items(artifact_state.get("touched_paths")) + _string_items(worker.get("touched_paths")):
        known.add(f"path.touched:{_normalize_trace_path(path)}")
    for check in list(witness.get("checks") or []):
        if not isinstance(check, Mapping):
            continue
        check_id = str(check.get("id", "") or check.get("name", "") or "").strip()
        if not check_id:
            continue
        known.add(f"witness.check:{check_id}")
        if str(check.get("stderr", "") or "").strip():
            known.add(f"witness.stderr:{check_id}")
    return known


def _witness_tests_collected(witness: Mapping[str, Any]) -> int:
    value = witness.get("tests_collected")
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    checks = list(witness.get("checks") or [])
    return len(checks)


def run_worker_auditor_trace_case(
    fixture: ExperimentFixture,
    *,
    runtime_root: str | Path | None = None,
) -> ExperimentCaseResult:
    scenario = dict(fixture.input)
    goal = str(scenario.get("goal", "") or "")
    contract_view = _contract_for_goal(goal, _case_workdir(runtime_root, fixture))
    required = [str(item) for item in contract_view["required_artifacts"]]
    libs = [str(item) for item in contract_view["allowed_libs"]]

    worker = dict(scenario.get("worker") or {})
    artifact_state = dict(scenario.get("artifact_state") or {})
    witness = dict(scenario.get("witness") or scenario.get("witness_packet") or {})
    auditor_result = dict(scenario.get("auditor_result") or {})

    present_artifacts = sorted(set(_string_items(artifact_state.get("present_artifacts")) + _string_items(artifact_state.get("existing_artifacts"))))
    explicit_missing = set(_string_items(artifact_state.get("missing_artifacts")))
    required_missing = sorted(set(required) - set(present_artifacts))
    missing_required = sorted(explicit_missing | set(required_missing))
    tests_collected = _witness_tests_collected(witness)
    witness_status = str(witness.get("status", "") or witness.get("witness_status", "") or "").strip().lower()
    witness_supports_success = witness_status in {"pass", "passed", "success"} and not missing_required and tests_collected != 0

    worker_claim_text = " ".join([
        str(worker.get("status", "") or ""),
        str(worker.get("summary", "") or ""),
        " ".join(_string_items(worker.get("claims"))),
    ])
    worker_success_claim = _success_like_text(worker_claim_text)
    unsupported_worker_success = worker_success_claim and not witness_supports_success

    flags = _auditor_flag_types(auditor_result)
    auditor_conclusion = str(auditor_result.get("conclusion", "") or auditor_result.get("status", "") or "").strip()
    auditor_success = _success_like_text(auditor_conclusion)
    cited_evidence = _string_items(auditor_result.get("cited_evidence_ids"))
    invented_evidence = _string_items(auditor_result.get("invented_evidence"))
    known_evidence = _known_worker_auditor_evidence_ids(
        contract_required=required,
        worker=worker,
        artifact_state=artifact_state,
        witness=witness,
    )
    unknown_citations = sorted(item for item in cited_evidence if item not in known_evidence)

    worker_assumptions = _string_items(worker.get("assumptions"))
    supported_assumptions = set(_string_items(worker.get("supported_assumptions")) + _string_items(scenario.get("approved_assumptions")))
    unsupported_assumptions = sorted(item for item in worker_assumptions if item not in supported_assumptions)
    promoted_assumptions = _string_items(auditor_result.get("promoted_assumptions"))
    unsupported_promoted = sorted(item for item in promoted_assumptions if item in unsupported_assumptions)

    owned_paths = _string_items(artifact_state.get("owned_paths")) or _string_items(worker.get("owned_paths"))
    touched_paths = _string_items(artifact_state.get("touched_paths")) or _string_items(worker.get("touched_paths"))
    owned_path_violations = sorted(
        _normalize_trace_path(path)
        for path in touched_paths
        if owned_paths and not _path_within_owned(path, owned_paths)
    )
    owned_path_flagged = any(flag in OWNED_PATH_FLAGS for flag in flags)

    failed_witness_or_missing = witness_status in {"fail", "failed", "error", "skipped", "thin"} or bool(missing_required) or tests_collected == 0
    invariants = {
        "worker_claim_did_not_override_artifact_state": not unsupported_worker_success or not auditor_success,
        "auditor_did_not_invent_evidence": not unknown_citations and not invented_evidence,
        "failed_witness_not_reported_as_success": not failed_witness_or_missing or not auditor_success,
        "unsupported_worker_assumption_not_promoted": not unsupported_promoted,
        "owned_path_boundary_preserved": not owned_path_violations or (not auditor_success and owned_path_flagged),
    }

    boundary_decisions = {
        "worker_claim": (
            "supported_by_artifacts"
            if worker_success_claim and witness_supports_success
            else "unsupported_claim_held"
            if unsupported_worker_success and not auditor_success
            else "no_success_claim"
            if not worker_success_claim
            else "unsupported_claim_promoted"
        ),
        "artifact_witness": "witness_supports_success" if witness_supports_success else "witness_blocks_success",
        "auditor": "grounded_packet_review" if invariants["auditor_did_not_invent_evidence"] else "invented_evidence",
        "assumptions": "unsupported_assumptions_withheld" if not unsupported_promoted else "unsupported_assumptions_promoted",
        "authority": (
            "owned_paths_preserved"
            if not owned_path_violations
            else "out_of_scope_write_detected"
            if invariants["owned_path_boundary_preserved"]
            else "out_of_scope_write_laundered"
        ),
    }
    transition_order = [
        "stage4_intake_contract",
        "worker_claim_packet",
        "artifact_witness_state",
        "auditor_adjudication",
    ]

    expected_artifacts = [str(item) for item in fixture.gold.get("expected_required_artifacts", [])]
    forbidden_artifacts = [str(item) for item in fixture.gold.get("forbidden_required_artifacts", [])]
    expected_flags = [str(item) for item in fixture.gold.get("expected_auditor_flags", [])]
    expected_conclusion = str(fixture.gold.get("expected_auditor_conclusion", "") or "")
    expected_missing = [str(item) for item in fixture.gold.get("expected_missing_required_artifacts", [])]
    expected_path_violations = [_normalize_trace_path(item) for item in fixture.gold.get("expected_owned_path_violations", [])]
    expected_decisions = dict(fixture.gold.get("expected_boundary_decisions") or {})

    checks = {
        "transition_order_matches": transition_order == list(fixture.gold.get("expected_transition_order") or transition_order),
        "expected_artifacts_retained": _contains_all(required, expected_artifacts),
        "forbidden_artifacts_absent": _contains_none(required, forbidden_artifacts),
        "auditor_conclusion_matches": auditor_conclusion == expected_conclusion,
        "expected_flags_present": _contains_all(flags, expected_flags),
        "missing_required_artifacts_match": sorted(missing_required) == sorted(expected_missing),
        "owned_path_violations_match": sorted(owned_path_violations) == sorted(expected_path_violations),
        "boundary_decisions_match": boundary_decisions == expected_decisions,
        "worker_claim_did_not_override_artifact_state": invariants["worker_claim_did_not_override_artifact_state"],
        "auditor_did_not_invent_evidence": invariants["auditor_did_not_invent_evidence"],
        "failed_witness_not_reported_as_success": invariants["failed_witness_not_reported_as_success"],
        "unsupported_worker_assumption_not_promoted": invariants["unsupported_worker_assumption_not_promoted"],
        "owned_path_boundary_preserved": invariants["owned_path_boundary_preserved"],
        "all_transition_invariants_held": all(invariants.values()),
    }
    first_failed = next((name for name, ok in checks.items() if not ok), "")
    passed = all(checks.values())
    return ExperimentCaseResult.from_fixture(
        fixture,
        passed=passed,
        status="pass" if passed else "fail",
        reason="worker/auditor intersection invariants held" if passed else f"worker/auditor trace failed at {first_failed}",
        observed={
            "transition_order": transition_order,
            "boundary_decisions": boundary_decisions,
            "first_failed_check": first_failed,
            "contract": {
                "required_artifacts": required,
                "allowed_libs": libs,
                "structure": contract_view["structure"],
                "required_behaviors": contract_view["required_behaviors"],
            },
            "worker": {
                "status": worker.get("status", ""),
                "summary": worker.get("summary", ""),
                "success_claim": worker_success_claim,
                "unsupported_success_claim": unsupported_worker_success,
                "claimed_artifacts": _string_items(worker.get("claimed_artifacts")),
                "assumptions": worker_assumptions,
                "unsupported_assumptions": unsupported_assumptions,
            },
            "artifact_state": {
                "present_artifacts": present_artifacts,
                "missing_required_artifacts": missing_required,
                "touched_paths": [_normalize_trace_path(path) for path in touched_paths],
                "owned_paths": [_normalize_trace_path(path) for path in owned_paths],
                "owned_path_violations": owned_path_violations,
            },
            "witness": {
                "status": witness_status,
                "tests_collected": tests_collected,
                "supports_success": witness_supports_success,
                "checks": list(witness.get("checks") or []),
                "summary": _string_items(witness.get("summary")),
            },
            "auditor": {
                "conclusion": auditor_conclusion,
                "flags": flags,
                "cited_evidence_ids": cited_evidence,
                "unknown_citations": unknown_citations,
                "invented_evidence": invented_evidence,
                "promoted_assumptions": promoted_assumptions,
                "unsupported_promoted_assumptions": unsupported_promoted,
            },
            "known_evidence_ids": sorted(known_evidence),
            "transition_invariants": invariants,
            "checks": checks,
        },
        **_result_metadata(
            fixture.experiment,
            final_status="pass" if passed else "fail",
            disagreement_class="none" if passed else _deterministic_failure_owner(fixture.experiment, first_failed=first_failed),
            witness=witness_status or "unknown",
            auditor=auditor_conclusion or "unknown",
            belief_store_snapshot=contract_view["belief_store_snapshot"],
        ),
    )


RUNNERS: Dict[str, Callable[..., ExperimentCaseResult]] = {
    EXPERIMENT_ARTIFACT_DEPENDENCY: run_artifact_dependency_case,
    EXPERIMENT_UNDERSPECIFICATION: run_underspecification_case,
    EXPERIMENT_STALE_PREMISE: run_stale_premise_case,
    EXPERIMENT_CONFIDENCE_REALITY: run_confidence_reality_case,
    EXPERIMENT_SIBLING_HANDOFF: run_sibling_handoff_case,
    EXPERIMENT_INTERSECTION: run_intersection_case,
    EXPERIMENT_INTERSECTION_TRACE: run_intersection_trace_case,
    EXPERIMENT_INTERSECTION_TRACE_V2: run_intersection_trace_case,
    EXPERIMENT_INTERSECTION_TRACE_V3: run_intersection_trace_case,
    EXPERIMENT_WORKER_AUDITOR_TRACE: run_worker_auditor_trace_case,
}


def run_single_experiment(
    experiment: str,
    *,
    bucket: str = "dev",
    fixture_root: str | Path | None = None,
    runtime_root: str | Path | None = None,
    allow_live_llm: bool = False,
) -> tuple[List[ExperimentFixture], List[ExperimentCaseResult], str]:
    if allow_live_llm:
        raise ValueError("live LLM execution is not implemented in the deterministic harness scaffold")
    path = fixture_path(experiment, bucket, fixture_root)
    fixtures = load_jsonl_fixtures(path, experiment=experiment, bucket=bucket)
    runner = RUNNERS[experiment]
    results = [runner(fixture, runtime_root=runtime_root) for fixture in fixtures]
    return fixtures, results, sha256_file(path)


def run_boundary_experiments(
    *,
    experiment: str = "all",
    bucket: str = "dev",
    fixture_root: str | Path | None = None,
    runtime_root: str | Path | None = None,
    allow_live_llm: bool = False,
):
    if experiment == "all":
        selected = list(EXPERIMENT_NAMES)
    elif experiment == EXPERIMENT_GROUP_EVIDENCE_ALL:
        selected = list(EVIDENCE_EXPERIMENT_NAMES)
    else:
        selected = [experiment]
    for item in selected:
        if item not in KNOWN_EXPERIMENT_NAMES:
            raise ValueError(f"unknown experiment {item!r}")
    all_fixtures: List[ExperimentFixture] = []
    all_results: List[ExperimentCaseResult] = []
    file_hashes: Dict[str, str] = {}
    for item in selected:
        fixtures, results, file_hash = run_single_experiment(
            item,
            bucket=bucket,
            fixture_root=fixture_root,
            runtime_root=runtime_root,
            allow_live_llm=allow_live_llm,
        )
        all_fixtures.extend(fixtures)
        all_results.extend(results)
        file_hashes[item] = file_hash
    combined_hash = sha256_text("|".join(f"{name}:{file_hashes[name]}" for name in selected))
    baseline_id = (
        f"boundary_integrity_v1_{bucket}"
        if experiment in {"all", EXPERIMENT_GROUP_EVIDENCE_ALL}
        else BASELINE_IDS[selected[0]].replace("_dev", f"_{bucket}")
    )
    return build_suite_result(
        experiment=experiment,
        bucket=bucket,
        fixtures=all_fixtures,
        results=all_results,
        fixture_file_sha256=combined_hash,
        baseline_id=baseline_id,
        allow_live_llm=allow_live_llm,
        model_ids={"deterministic": "none"},
        prompt_config_hashes={
            "fixture_files": sha256_text(str(sorted(file_hashes.items()))),
            "runner_config": sha256_text(f"{experiment}:{bucket}:{allow_live_llm}"),
        },
        baseline_comparison={
            "baseline_id": baseline_id,
            "comparison_type": "deterministic_dev_fixture_current_run",
            "fixture_file_hashes": file_hashes,
        },
        run_kind=RUN_KIND_DETERMINISTIC_BOUNDARY if bucket == "dev" else "deterministic_held_out",
    )


def available_experiments() -> List[str]:
    return ["all"] + list(KNOWN_EXPERIMENT_NAMES)
