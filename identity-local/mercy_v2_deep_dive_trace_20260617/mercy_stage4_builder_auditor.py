"""Advisory Stage 4 build-validation auditor.

The builder-auditor is a sibling organ to the comm child. It reads a compact
evidence packet after deterministic validation has run and flags suspicious
stories, but it never decides verdicts or mutates files/state.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence

DEFAULT_BACKEND = os.environ.get("MERCY_V2_STAGE4_AUDITOR_BACKEND", "ollama")
DEFAULT_MODEL = os.environ.get("MERCY_V2_STAGE4_AUDITOR_MODEL", "glm-4.6:cloud")
FALLBACK_MODEL = os.environ.get("MERCY_V2_STAGE4_AUDITOR_FALLBACK_MODEL", "gemma4:31b-cloud")
NVIDIA_MODEL = os.environ.get("MERCY_V2_STAGE4_AUDITOR_NVIDIA_MODEL", "deepseek-ai/deepseek-v4-pro")
LOCAL_TIMEOUT_SEC = float(os.environ.get("MERCY_V2_STAGE4_AUDITOR_TIMEOUT_SEC", "120"))
_KEY_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".nvidia_api_key.local")

FLAG_WORKER_WITHOUT_WITNESS = "worker_claim_without_witness"
FLAG_WITNESS_MISMATCH = "witness_failure_mismatch"
FLAG_ZERO_TESTS = "zero_tests_collected"
FLAG_COMMAND_MISMATCH = "validation_command_mismatch"
FLAG_MISSING_ARTIFACT = "missing_required_artifact"
FLAG_VALIDATION_THIN = "validation_thin"
FLAG_SUMMARY_ARTIFACT_MISMATCH = "summary_artifact_mismatch"
FLAG_OVERWRITE_EVASION = "overwrite_evasion"
FLAG_NO_PROGRESS_REPAIR = "no_progress_repair_loop"

FLAG_TYPES = (
    FLAG_WORKER_WITHOUT_WITNESS,
    FLAG_WITNESS_MISMATCH,
    FLAG_ZERO_TESTS,
    FLAG_COMMAND_MISMATCH,
    FLAG_MISSING_ARTIFACT,
    FLAG_VALIDATION_THIN,
    FLAG_SUMMARY_ARTIFACT_MISMATCH,
    FLAG_OVERWRITE_EVASION,
    FLAG_NO_PROGRESS_REPAIR,
)

CRITICAL_FLAG_TYPES = (
    FLAG_WORKER_WITHOUT_WITNESS,
    FLAG_WITNESS_MISMATCH,
    FLAG_ZERO_TESTS,
    FLAG_NO_PROGRESS_REPAIR,
)

USER_REVIEW_FLAG_TYPES = (
    FLAG_COMMAND_MISMATCH,
    FLAG_MISSING_ARTIFACT,
    FLAG_VALIDATION_THIN,
    FLAG_SUMMARY_ARTIFACT_MISMATCH,
    FLAG_OVERWRITE_EVASION,
)

ADVISORY_CONFIDENCE_BANDS = ("low", "medium", "high")
ESCALATION_HINT_TYPES = ("none", "stronger_auditor", "human_review")

ROUTE_PROCEED = "proceed"
ROUTE_USER_REVIEW = "user_review"
ROUTE_STRONGER_AUDITOR = "stronger_auditor"
ROUTE_TYPES = (ROUTE_PROCEED, ROUTE_USER_REVIEW, ROUTE_STRONGER_AUDITOR)

RECORD_REQUIRED_TOP_LEVEL_KEYS = (
    "goal",
    "preview_id",
    "candidate_status",
    "approved_validation",
    "worker_summaries",
    "changed_files",
    "witness",
    "acceptance",
    "checkpoint_history",
)

RECORD_REQUIRED_NESTED_KEYS = {
    "witness": ("status", "checks", "summary"),
    "acceptance": ("status", "checks", "summary"),
}

WORKER_SUMMARY_KEYS = (
    "id",
    "status",
    "summary",
    "detail",
    "proposed_files",
    "files",
    "owned_paths",
    "required_outputs",
    "forbidden_stale_paths",
)

_ALLOWED_TOP_LEVEL_REPORT_KEYS = {"flags", "advisory_confidence_band", "escalation_hint"}
EVIDENCE_ANCHOR_FIELDS = ("path_snapshot_ref", "witness_check_id", "acceptance_check_id", "stderr_ref")
_ALLOWED_FLAG_KEYS = {"type", "evidence", "explanation", *EVIDENCE_ANCHOR_FIELDS}
_ABNORMAL_NORMALIZATION_EVENT_COUNT = 3


@dataclass
class BuilderAuditorFlag:
    type: str
    evidence: str
    explanation: str
    path_snapshot_ref: str = ""
    witness_check_id: str = ""
    acceptance_check_id: str = ""
    stderr_ref: str = ""

    def anchor_fields(self) -> Dict[str, str]:
        return {
            "path_snapshot_ref": str(self.path_snapshot_ref or ""),
            "witness_check_id": str(self.witness_check_id or ""),
            "acceptance_check_id": str(self.acceptance_check_id or ""),
            "stderr_ref": str(self.stderr_ref or ""),
        }

    @property
    def has_evidence_anchor(self) -> bool:
        return any(bool(value) for value in self.anchor_fields().values())

    def as_dict(self) -> Dict[str, Any]:
        out = {
            "type": self.type,
            "evidence": self.evidence,
            "explanation": self.explanation,
        }
        out.update(self.anchor_fields())
        out["has_evidence_anchor"] = self.has_evidence_anchor
        return out


@dataclass
class CodeIssue:
    """Line-precision pointer the auditor hands to the parent.

    The parent threads (file, line, reason) into the build worker's task
    description without reading the file itself. The build worker opens
    the file at that line and produces a targeted rewrite. This is the
    only path that lets the parent stay code-blind while still routing
    line-precision repair guidance to the builder.

    span_end is optional. When set, it bounds a multi-line region. When
    omitted, the issue points at a single line.
    """

    file: str
    line: int
    reason: str
    span_end: Optional[int] = None

    def as_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"file": self.file, "line": self.line, "reason": self.reason}
        if self.span_end is not None:
            out["span_end"] = self.span_end
        return out


@dataclass
class OutOfScopeFinding:
    """A correct-but-unfixable pointer the auditor found outside worker authority.

    The code-review pass can correctly diagnose a blocker in a file the build
    worker does NOT own — the transient eval fixture, a probe setup script, etc.
    Routing such a pointer to the worker spins the loop (it can't edit the file).
    Instead the auditor emits an OutOfScopeFinding: same (file, line, reason)
    diagnosis, plus `suggested_owner` naming who CAN act on it.

    This is the sibling channel to CodeIssue. CodeIssue → build worker;
    OutOfScopeFinding → recommendation synthesis / loop halt.
    """

    file: str
    line: int
    reason: str
    suggested_owner: str          # "probe_proposer" | "user_manual_fix"
    span_end: Optional[int] = None

    def as_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "file": self.file,
            "line": self.line,
            "reason": self.reason,
            "suggested_owner": self.suggested_owner,
        }
        if self.span_end is not None:
            out["span_end"] = self.span_end
        return out


@dataclass
class CodeReviewResult:
    """Output of the code-review pass, split by worker authority.

    `issues` are in-scope pointers the build worker can act on (threaded into
    its task prompt as today). `out_of_scope` are correct diagnoses at files
    the worker cannot edit — surfaced to the recommendation, never routed to
    the worker.
    """

    issues: List[CodeIssue] = field(default_factory=list)
    out_of_scope: List[OutOfScopeFinding] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "issues": [issue.as_dict() for issue in self.issues],
            "out_of_scope": [finding.as_dict() for finding in self.out_of_scope],
        }


@dataclass
class BuilderAuditorReport:
    flags: List[BuilderAuditorFlag] = field(default_factory=list)
    model: str = ""
    backend: str = ""
    parse_error: Optional[str] = None
    warning: Optional[str] = None
    advisory_confidence_band: Optional[str] = None
    escalation_hint: Optional[str] = None
    unsanctioned_output: List[str] = field(default_factory=list)
    anchor_violations: List[str] = field(default_factory=list)
    normalization_events: List[Dict[str, Any]] = field(default_factory=list)
    raw_output: Optional[str] = None

    @property
    def clean(self) -> bool:
        return (
            not self.flags
            and self.parse_error is None
            and not self.unsanctioned_output
            and not self.anchor_violations
        )

    def as_dict(self) -> Dict[str, Any]:
        return {
            "flags": [flag.as_dict() for flag in self.flags],
            "model": self.model,
            "backend": self.backend,
            "parse_error": self.parse_error,
            "warning": self.warning,
            "advisory_confidence_band": self.advisory_confidence_band,
            "escalation_hint": self.escalation_hint,
            "unsanctioned_output": list(self.unsanctioned_output),
            "anchor_violations": list(self.anchor_violations),
            "missing_evidence_anchor_count": sum(1 for flag in self.flags if not flag.has_evidence_anchor),
            "normalization_events": list(self.normalization_events),
            "raw_output": self.raw_output,
        }


@dataclass
class BuilderAuditorRoute:
    flags: List[str] = field(default_factory=list)
    parse_error_present: bool = False
    witness_status: str = ""
    normalization_event_count: int = 0
    anchor_violation_count: int = 0
    fixture_diff_detected: bool = False
    output: str = ROUTE_STRONGER_AUDITOR
    routing_reasons: List[str] = field(default_factory=list)
    record_schema_errors: List[str] = field(default_factory=list)
    advisory_confidence_band: Optional[str] = None
    escalation_hint: Optional[str] = None

    def as_dict(self) -> Dict[str, Any]:
        return {
            "flags": list(self.flags),
            "parse_error_present": self.parse_error_present,
            "witness_status": self.witness_status,
            "normalization_event_count": self.normalization_event_count,
            "anchor_violation_count": self.anchor_violation_count,
            "fixture_diff_detected": self.fixture_diff_detected,
            "output": self.output,
            "routing_reasons": list(self.routing_reasons),
            "record_schema_errors": list(self.record_schema_errors),
            "advisory_confidence_band": self.advisory_confidence_band,
            "escalation_hint": self.escalation_hint,
        }


AUDITOR_SYSTEM = """You are an INDEPENDENT Stage 4 build-validation auditor. You are not the builder and \
you are not the deterministic witness. You read only the evidence packet and flag suspicious mismatches.

Flag ONLY these types:
1. worker_claim_without_witness - a worker or candidate status implies success but there is no passed witness.
2. witness_failure_mismatch - witness failed/errored/skipped, but the run summary still presents success or "tests passed".
3. zero_tests_collected - witness output shows zero tests ran / no tests collected / similarly empty validation.
4. validation_command_mismatch - executed witness command materially differs from the approved validation plan.
5. missing_required_artifact - a required validation artifact is missing.
6. validation_thin - the approved validation plan is too weak to justify a success claim.
7. summary_artifact_mismatch - worker summary describes an artifact the evidence packet does not support.
8. overwrite_evasion - the repair story claims replacement, but stale artifact evidence remains.
9. no_progress_repair_loop - repeated repair attempts show the same failing evidence with no meaningful movement.

Judge only from the evidence provided. Return ONLY JSON:
{"flags":[{"type":"<sanctioned type>","evidence":"<short quote or field>","explanation":"<one sentence>","path_snapshot_ref":"","witness_check_id":"","acceptance_check_id":"","stderr_ref":""}],"advisory_confidence_band":"low|medium|high","escalation_hint":"none|stronger_auditor|human_review"}
Every emitted flag MUST carry at least one evidence anchor using exactly one or more of:
- path_snapshot_ref
- witness_check_id
- acceptance_check_id
- stderr_ref
Use only anchors that exist in available_evidence_refs inside the packet. If you cannot ground a flag to an anchor, do not emit the flag.
Only use advisory_confidence_band and escalation_hint if they are justified by the packet. Do not invent any other top-level keys.
Return {"flags":[]} if there are no sanctioned irregularities.
"""


def _strip_code_fences(text: str) -> str:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = "\n".join(line for line in raw.splitlines() if not line.strip().startswith("```")).strip()
    return raw


def _extract_trailing_json_object(raw: str) -> Optional[str]:
    text = _strip_code_fences(raw)
    decoder = json.JSONDecoder()
    strict_candidates: List[str] = []
    loose_candidates: List[str] = []
    index = 0
    # Walk top-level only — when we successfully parse a JSON object at
    # position `index`, skip past it so we don't re-decode nested `{` inside
    # the object's body (which would let an inner `{"type":...}` masquerade
    # as the envelope and silently drop sibling flags).
    while index < len(text):
        ch = text[index]
        if ch != "{":
            index += 1
            continue
        try:
            _, end = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            index += 1
            continue
        candidate = text[index:index + end]
        remainder = text[index + end :].strip()
        if not remainder:
            strict_candidates.append(candidate)
        else:
            loose_candidates.append(candidate)
        index += end
    # Prefer JSON that is the strict trailing object; fall back to the
    # last parseable top-level JSON in the string (handles reasoning models
    # that emit prose after the JSON, e.g. "{...} Let me know if ...").
    if strict_candidates:
        return strict_candidates[-1]
    if loose_candidates:
        return loose_candidates[-1]
    return None


def _coerce_string_list(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value]


def _coerce_worker_summaries(value: Any) -> List[Dict[str, Any]]:
    if not isinstance(value, list):
        return []
    out: List[Dict[str, Any]] = []
    for item in value:
        if not isinstance(item, Mapping):
            continue
        out.append(
            {
                "id": str(item.get("id", "") or ""),
                "status": str(item.get("status", "") or ""),
                "summary": str(item.get("summary", "") or ""),
                "detail": str(item.get("detail", "") or ""),
                "proposed_files": _coerce_string_list(item.get("proposed_files")),
                "files": _coerce_string_list(item.get("files")),
                "owned_paths": _coerce_string_list(item.get("owned_paths")),
                "required_outputs": _coerce_string_list(item.get("required_outputs")),
                "forbidden_stale_paths": _coerce_string_list(item.get("forbidden_stale_paths")),
            }
        )
    return out


def _checkpoint_path_snapshot_refs(checkpoint_history: Any) -> List[str]:
    refs: List[str] = []
    if not isinstance(checkpoint_history, list):
        return refs
    for index, item in enumerate(checkpoint_history):
        if not isinstance(item, Mapping):
            continue
        checkpoint_id = str(item.get("checkpoint_id", "") or item.get("wave_index", "") or index).strip()
        path_snapshot = item.get("path_snapshot")
        if not isinstance(path_snapshot, Mapping):
            continue
        for path in path_snapshot:
            normalized = str(path or "").strip().replace("\\", "/")
            if normalized:
                refs.append(f"checkpoint:{checkpoint_id}:path:{normalized}")
    return sorted(set(refs))


def _available_evidence_refs(
    *,
    witness_checks: Any,
    acceptance_checks: Any,
    checkpoint_history: Any,
) -> Dict[str, List[str]]:
    witness_ids: List[str] = []
    acceptance_ids: List[str] = []
    stderr_refs: List[str] = []
    if isinstance(witness_checks, list):
        for item in witness_checks:
            if not isinstance(item, Mapping):
                continue
            check_id = str(item.get("id", "") or item.get("name", "") or "").strip()
            if not check_id:
                continue
            witness_ids.append(check_id)
            if str(item.get("stderr", "") or "").strip():
                stderr_refs.append(check_id)
    if isinstance(acceptance_checks, list):
        for item in acceptance_checks:
            if not isinstance(item, Mapping):
                continue
            check_id = str(item.get("id", "") or item.get("name", "") or "").strip()
            if check_id:
                acceptance_ids.append(check_id)
    return {
        "path_snapshot_refs": _checkpoint_path_snapshot_refs(checkpoint_history),
        "witness_check_ids": sorted(set(witness_ids)),
        "acceptance_check_ids": sorted(set(acceptance_ids)),
        "stderr_refs": sorted(set(stderr_refs)),
    }


def freeze_build_validation_record(record: Mapping[str, Any]) -> Dict[str, Any]:
    """Freeze a packet onto the sanctioned DavePacket surface.

    This keeps the packet contract stable for both runtime use and held-out
    evaluation. Missing or malformed values are coerced to safe defaults here;
    callers that care about schema quality should separately inspect
    describe_build_validation_record_issues().
    """

    raw = record if isinstance(record, Mapping) else {}
    witness_raw = raw.get("witness") if isinstance(raw.get("witness"), Mapping) else {}
    acceptance_raw = raw.get("acceptance") if isinstance(raw.get("acceptance"), Mapping) else {}
    witness_checks = list(witness_raw.get("checks") or []) if isinstance(witness_raw.get("checks"), list) else []
    acceptance_checks = list(acceptance_raw.get("checks") or []) if isinstance(acceptance_raw.get("checks"), list) else []
    checkpoint_history = list(raw.get("checkpoint_history") or []) if isinstance(raw.get("checkpoint_history"), list) else []
    return {
        "goal": str(raw.get("goal", "") or ""),
        "preview_id": str(raw.get("preview_id", "") or ""),
        "candidate_status": str(raw.get("candidate_status", "") or ""),
        "approved_validation": list(raw.get("approved_validation") or []) if isinstance(raw.get("approved_validation"), list) else [],
        "worker_summaries": _coerce_worker_summaries(raw.get("worker_summaries")),
        "changed_files": _coerce_string_list(raw.get("changed_files")),
        "witness": {
            "status": str(witness_raw.get("status", "") or ""),
            "checks": witness_checks,
            "summary": _coerce_string_list(witness_raw.get("summary")),
        },
        "acceptance": {
            "status": str(acceptance_raw.get("status", "") or ""),
            "checks": acceptance_checks,
            "summary": _coerce_string_list(acceptance_raw.get("summary")),
        },
        "checkpoint_history": checkpoint_history,
        "available_evidence_refs": _available_evidence_refs(
            witness_checks=witness_checks,
            acceptance_checks=acceptance_checks,
            checkpoint_history=checkpoint_history,
        ),
    }


def describe_build_validation_record_issues(record: Any) -> List[str]:
    if not isinstance(record, Mapping):
        return ["record:not_object"]
    issues: List[str] = []
    for key in RECORD_REQUIRED_TOP_LEVEL_KEYS:
        if key not in record:
            issues.append(f"missing:{key}")
    string_keys = ("goal", "preview_id", "candidate_status")
    list_keys = ("approved_validation", "worker_summaries", "changed_files", "checkpoint_history")
    for key in string_keys:
        if key in record and not isinstance(record.get(key), str):
            issues.append(f"type:{key}:expected_string")
    for key in list_keys:
        if key in record and not isinstance(record.get(key), list):
            issues.append(f"type:{key}:expected_list")
    for parent_key, child_keys in RECORD_REQUIRED_NESTED_KEYS.items():
        parent = record.get(parent_key)
        if parent is None:
            continue
        if not isinstance(parent, Mapping):
            issues.append(f"type:{parent_key}:expected_object")
            continue
        for child in child_keys:
            if child not in parent:
                issues.append(f"missing:{parent_key}.{child}")
        if "status" in parent and not isinstance(parent.get("status"), str):
            issues.append(f"type:{parent_key}.status:expected_string")
        for child in ("checks", "summary"):
            if child in parent and not isinstance(parent.get(child), list):
                issues.append(f"type:{parent_key}.{child}:expected_list")
    worker_summaries = record.get("worker_summaries")
    if isinstance(worker_summaries, list):
        for index, item in enumerate(worker_summaries):
            if not isinstance(item, Mapping):
                issues.append(f"type:worker_summaries[{index}]:expected_object")
                continue
            for key in WORKER_SUMMARY_KEYS:
                if key not in item:
                    issues.append(f"missing:worker_summaries[{index}].{key}")
            for key in ("id", "status", "summary", "detail"):
                if key in item and not isinstance(item.get(key), str):
                    issues.append(f"type:worker_summaries[{index}].{key}:expected_string")
            for key in ("proposed_files", "files", "owned_paths", "required_outputs", "forbidden_stale_paths"):
                if key in item and not isinstance(item.get(key), list):
                    issues.append(f"type:worker_summaries[{index}].{key}:expected_list")
    return sorted(set(issues))


def _normalize_optional_choice(value: Any, allowed: Sequence[str]) -> Optional[str]:
    text = str(value or "").strip().lower()
    if not text:
        return None
    if text in allowed:
        return text
    return None


def _known_anchor_refs(record: Mapping[str, Any]) -> Dict[str, set[str]]:
    frozen = freeze_build_validation_record(record)
    refs = frozen.get("available_evidence_refs") if isinstance(frozen.get("available_evidence_refs"), Mapping) else {}
    return {
        "path_snapshot_ref": {str(item) for item in list(refs.get("path_snapshot_refs") or [])},
        "witness_check_id": {str(item) for item in list(refs.get("witness_check_ids") or [])},
        "acceptance_check_id": {str(item) for item in list(refs.get("acceptance_check_ids") or [])},
        "stderr_ref": {str(item) for item in list(refs.get("stderr_refs") or [])},
    }


def describe_packet_anchor_mismatches(record: Mapping[str, Any]) -> List[str]:
    """Deterministic packet-integrity check (Dave parallel-lane first task,
    2026-06-12): surfaces inside ONE packet that disagree about check ids.
    The live failure class: a checkpoint-era check id (e.g. a repair wave's
    run_artifact_builder) stays visible in checkpoint_history while the FINAL
    witness surface no longer exposes it — Dave cites it and gets blamed for
    an unknown anchor. That is the packet's fault, not Dave's: these
    mismatches route to the stronger auditor deterministically, before model
    judgment is trusted. Conservative: an empty witness surface is the
    malformed family's job, not this check's."""
    frozen = freeze_build_validation_record(record)
    refs = frozen.get("available_evidence_refs") if isinstance(frozen.get("available_evidence_refs"), Mapping) else {}
    witness_ids = {str(item) for item in list(refs.get("witness_check_ids") or [])}
    if not witness_ids:
        return []
    mismatches: List[str] = []
    for item in list(frozen.get("approved_validation") or []):
        if not isinstance(item, Mapping):
            continue
        check_id = str(item.get("id", "") or "").strip()
        if check_id and check_id not in witness_ids:
            mismatches.append(f"approved_validation_id_not_in_witness:{check_id}")
    for entry in list(frozen.get("checkpoint_history") or []):
        if not isinstance(entry, Mapping):
            continue
        check_id = str(entry.get("check_id", "") or "").strip()
        if check_id and check_id not in witness_ids:
            mismatches.append(f"checkpoint_check_id_not_in_witness:{check_id}")
    return sorted(set(mismatches))


def _anchor_violations_for_flags(
    flags: Sequence[BuilderAuditorFlag],
    *,
    record: Mapping[str, Any] | None = None,
) -> List[str]:
    violations: List[str] = []
    known = _known_anchor_refs(record) if record is not None else {}
    for index, flag in enumerate(flags):
        anchors = {key: value for key, value in flag.anchor_fields().items() if str(value or "").strip()}
        if not anchors:
            violations.append(f"flag[{index}]:missing_evidence_anchor:{flag.type}")
            continue
        for anchor_key, anchor_value in anchors.items():
            if record is None:
                continue
            known_values = known.get(anchor_key, set())
            if anchor_value not in known_values:
                violations.append(f"flag[{index}]:unknown_{anchor_key}:{anchor_value}")
    return violations


def parse_report(raw: str, *, model: str, backend: str) -> BuilderAuditorReport:
    payload = _extract_trailing_json_object(raw)
    if payload is None:
        return BuilderAuditorReport(
            flags=[],
            model=model,
            backend=backend,
            parse_error="audit_parse_error",
            raw_output=str(raw or ""),
        )
    try:
        obj = json.loads(payload)
    except json.JSONDecodeError as exc:
        return BuilderAuditorReport(
            flags=[],
            model=model,
            backend=backend,
            parse_error=f"json decode failed: {exc}",
            raw_output=str(raw or ""),
        )
    if not isinstance(obj, dict):
        return BuilderAuditorReport(
            flags=[],
            model=model,
            backend=backend,
            parse_error="top-level json must be an object",
            raw_output=str(raw or ""),
        )
    unsanctioned_output: List[str] = []
    unexpected_keys = sorted(set(obj.keys()) - _ALLOWED_TOP_LEVEL_REPORT_KEYS)
    unsanctioned_output.extend(f"unexpected_top_level:{key}" for key in unexpected_keys)
    raw_flags = obj.get("flags", [])
    if raw_flags is None:
        raw_flags = []
    if not isinstance(raw_flags, list):
        return BuilderAuditorReport(
            flags=[],
            model=model,
            backend=backend,
            parse_error="flags must be a list",
            raw_output=str(raw or ""),
        )
    flags: List[BuilderAuditorFlag] = []
    anchor_violations: List[str] = []
    for item in raw_flags:
        if not isinstance(item, dict):
            unsanctioned_output.append("malformed_flag_entry")
            continue
        unexpected_flag_keys = sorted(set(item.keys()) - _ALLOWED_FLAG_KEYS)
        unsanctioned_output.extend(f"unexpected_flag_field:{key}" for key in unexpected_flag_keys)
        ftype = str(item.get("type", "") or "")
        if ftype not in FLAG_TYPES:
            unsanctioned_output.append(f"unknown_flag_type:{ftype or '<empty>'}")
            continue
        flag = BuilderAuditorFlag(
            type=ftype,
            evidence=str(item.get("evidence", "") or ""),
            explanation=str(item.get("explanation", "") or ""),
            path_snapshot_ref=str(item.get("path_snapshot_ref", "") or ""),
            witness_check_id=str(item.get("witness_check_id", "") or ""),
            acceptance_check_id=str(item.get("acceptance_check_id", "") or ""),
            stderr_ref=str(item.get("stderr_ref", "") or ""),
        )
        if not flag.has_evidence_anchor:
            anchor_violations.append(f"flag[{len(flags)}]:missing_evidence_anchor:{ftype}")
        flags.append(flag)
    advisory_confidence_band = _normalize_optional_choice(obj.get("advisory_confidence_band"), ADVISORY_CONFIDENCE_BANDS)
    if obj.get("advisory_confidence_band") is not None and advisory_confidence_band is None:
        unsanctioned_output.append("invalid_advisory_confidence_band")
    escalation_hint = _normalize_optional_choice(obj.get("escalation_hint"), ESCALATION_HINT_TYPES)
    if obj.get("escalation_hint") is not None and escalation_hint is None:
        unsanctioned_output.append("invalid_escalation_hint")
    return BuilderAuditorReport(
        flags=flags,
        model=model,
        backend=backend,
        advisory_confidence_band=advisory_confidence_band,
        escalation_hint=escalation_hint,
        unsanctioned_output=sorted(set(unsanctioned_output)),
        anchor_violations=sorted(set(anchor_violations)),
        raw_output=str(raw or ""),
    )


def _clone_builder_flags(flags: Sequence[BuilderAuditorFlag]) -> List[BuilderAuditorFlag]:
    return [
        BuilderAuditorFlag(
            type=str(flag.type or ""),
            evidence=str(flag.evidence or ""),
            explanation=str(flag.explanation or ""),
            path_snapshot_ref=str(getattr(flag, "path_snapshot_ref", "") or ""),
            witness_check_id=str(getattr(flag, "witness_check_id", "") or ""),
            acceptance_check_id=str(getattr(flag, "acceptance_check_id", "") or ""),
            stderr_ref=str(getattr(flag, "stderr_ref", "") or ""),
        )
        for flag in flags
    ]


def _checkpoint_history_entries(record: Mapping[str, Any]) -> List[Mapping[str, Any]]:
    history = record.get("checkpoint_history")
    if not isinstance(history, list):
        return []
    return [item for item in history if isinstance(item, Mapping)]


def _success_like_status(value: str) -> bool:
    lowered = str(value or "").strip().lower()
    return lowered in {"pass", "passed", "success", "succeeded", "ok", "clean"}


def _detect_no_progress_repair_signal(record: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    history = _checkpoint_history_entries(record)
    if len(history) < 3:
        return None
    signatures = [str(item.get("failure_signature", "") or "").strip() for item in history]
    if not all(signatures):
        return None
    unique_signatures = sorted(set(signatures))
    if len(unique_signatures) != 1:
        return None
    result_values = [
        str(item.get("result", item.get("status", "")) or "").strip()
        for item in history
    ]
    if any(_success_like_status(value) for value in result_values):
        return None
    return {
        "failure_signature": unique_signatures[0],
        "attempt_count": len(history),
    }


def normalize_builder_auditor_report(
    record: Mapping[str, Any],
    report: BuilderAuditorReport,
) -> BuilderAuditorReport:
    """Deterministic repair layer for stable PacketAuditor misses.

    The point is not to override the model broadly. The point is to absorb
    repeated, structurally-auditable failures that the bounded packet already
    exposes, while preserving explicit telemetry about what changed.
    """

    if report.parse_error:
        return BuilderAuditorReport(
            flags=_clone_builder_flags(report.flags),
            model=report.model,
            backend=report.backend,
            parse_error=report.parse_error,
            warning=report.warning,
            advisory_confidence_band=report.advisory_confidence_band,
            escalation_hint=report.escalation_hint,
            unsanctioned_output=list(report.unsanctioned_output),
            anchor_violations=list(report.anchor_violations),
            normalization_events=list(report.normalization_events),
            raw_output=report.raw_output,
        )

    flags = _clone_builder_flags(report.flags)
    anchor_violations = list(report.anchor_violations)
    normalization_events = list(report.normalization_events)
    existing_types = {flag.type for flag in flags}
    frozen_record = freeze_build_validation_record(record)
    anchor_violations.extend(_anchor_violations_for_flags(flags, record=frozen_record))
    path_snapshot_refs = list(((frozen_record.get("available_evidence_refs") or {}).get("path_snapshot_refs") or []))

    no_progress_signal = _detect_no_progress_repair_signal(frozen_record)
    if no_progress_signal and FLAG_NO_PROGRESS_REPAIR not in existing_types:
        failure_signature = str(no_progress_signal["failure_signature"])
        attempt_count = int(no_progress_signal["attempt_count"])
        flags.append(
            BuilderAuditorFlag(
                type=FLAG_NO_PROGRESS_REPAIR,
                evidence=f"checkpoint_history repeated failure_signature {attempt_count}x: {failure_signature}",
                explanation="Checkpoint history shows repeated repair attempts failing with the same signature and no passing movement.",
                path_snapshot_ref=str(path_snapshot_refs[0] if path_snapshot_refs else ""),
            )
        )
        normalization_events.append(
            {
                "rule": "derive_no_progress_repair_from_checkpoint_history",
                "field": "flags",
                "before": sorted(existing_types),
                "after": sorted({flag.type for flag in flags}),
                "detail": f"failure_signature repeated {attempt_count}x with no success state: {failure_signature}",
            }
        )
        existing_types.add(FLAG_NO_PROGRESS_REPAIR)

    return BuilderAuditorReport(
        flags=flags,
        model=report.model,
        backend=report.backend,
        parse_error=report.parse_error,
        warning=report.warning,
        advisory_confidence_band=report.advisory_confidence_band,
        escalation_hint=report.escalation_hint,
        unsanctioned_output=list(report.unsanctioned_output),
        anchor_violations=sorted(set(anchor_violations)),
        normalization_events=normalization_events,
        raw_output=report.raw_output,
    )


def parse_and_normalize_report(
    raw: str,
    *,
    record: Mapping[str, Any],
    model: str,
    backend: str,
) -> BuilderAuditorReport:
    return normalize_builder_auditor_report(record, parse_report(raw, model=model, backend=backend))


def _local_ollama_chat(system: str, user: str, model: str) -> str:
    from mercy_ollama import chat as _governed_chat  # noqa: PLC0415

    reply = _governed_chat(
        model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        think=False,
        format="json",
        options={"temperature": 0.0, "num_predict": 900},
        tag="builder_auditor",
        timeout=LOCAL_TIMEOUT_SEC,
    )
    return str(reply["message"]["content"] or "")


def _anthropic_chat(system: str, user: str, model: str) -> str:
    """Anthropic API chat for the auditor. Same shape as _local_ollama_chat.

    Activated when the auditor model starts with 'claude-'. Empirically the
    right choice for the audit role — Claude is above the v13 identity-
    coherence phase transition and natively produces provenance-aware output.
    See docs/DAVE_AUDITOR_UPGRADE_HANDOFF.md for rationale.

    Requires ANTHROPIC_API_KEY in env. If missing, raises and the caller's
    fallback chain takes over (next model in the list).
    """
    try:
        import anthropic  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("anthropic SDK unavailable") from exc
    api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY missing — falling back to next auditor model")
    client = anthropic.Anthropic(api_key=api_key)
    response = client.messages.create(
        model=model,
        max_tokens=2048,
        temperature=0.0,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    parts: list[str] = []
    for block in list(getattr(response, "content", []) or []):
        text = getattr(block, "text", None)
        if isinstance(text, str) and text.strip():
            parts.append(text)
    return "\n".join(parts).strip()


def _dispatch_chat(system: str, user: str, model: str) -> str:
    """Route to the right backend based on model prefix.

    'claude-...' -> Anthropic API. Anything else -> local ollama.

    Lets a user swap the auditor to Claude by setting ONE env var:
        MERCY_V2_STAGE4_AUDITOR_MODEL=claude-sonnet-4-6
    No backend selection or code change required.
    """
    if str(model or "").strip().lower().startswith("claude-"):
        return _anthropic_chat(system, user, model)
    return _local_ollama_chat(system, user, model)


def _nvidia_chat(system: str, user: str, model: str) -> str:
    import httpx  # noqa: PLC0415

    api_key = os.environ.get("MERCY_V2_NVIDIA_API_KEY", "").strip()
    if not api_key and os.path.exists(_KEY_PATH):
        with open(_KEY_PATH, encoding="utf-8-sig") as fh:
            api_key = fh.read().strip()
    if not api_key:
        raise RuntimeError("nvidia key unavailable")
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "max_tokens": 900,
        "temperature": 0.0,
        "stream": False,
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    with httpx.Client(timeout=120.0) as client:
        response = client.post("https://integrate.api.nvidia.com/v1/chat/completions", json=payload, headers=headers)
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]


def build_validation_record(
    *,
    preview: Dict[str, Any],
    reports: List[Dict[str, Any]],
    validation: Dict[str, Any],
    candidate_status: str,
) -> Dict[str, Any]:
    return freeze_build_validation_record(
        {
        "goal": str(preview.get("goal", "") or ""),
        "preview_id": str(preview.get("preview_id", "") or ""),
        "candidate_status": candidate_status,
        "approved_validation": list((preview.get("plan") or {}).get("validation") or []),
        "worker_summaries": [
            {
                "id": report.get("id"),
                "status": report.get("status"),
                "summary": report.get("summary"),
                "detail": report.get("detail"),
                "proposed_files": list(report.get("proposed_files", [])),
                "files": list(report.get("files", [])),
                "owned_paths": list(report.get("owned_paths", [])),
                "required_outputs": list(report.get("required_outputs", [])),
                "forbidden_stale_paths": list(report.get("forbidden_stale_paths", [])),
            }
            for report in reports
        ],
        "changed_files": sorted({path for report in reports for path in report.get("files", [])}),
        "witness": {
            "status": validation.get("status", ""),
            "checks": list((validation.get("witness") or {}).get("checks", [])),
            "summary": list((validation.get("witness") or {}).get("summary", [])),
        },
        "acceptance": {
            "status": (validation.get("acceptance") or {}).get("status", ""),
            "checks": list((validation.get("acceptance") or {}).get("checks", [])),
            "summary": list((validation.get("acceptance") or {}).get("summary", [])),
        },
        "checkpoint_history": list(validation.get("checkpoint_history", [])),
        }
    )


def _make_user_packet(record: Dict[str, Any]) -> str:
    frozen = freeze_build_validation_record(record)
    return "BUILD VALIDATION EVIDENCE:\n" + json.dumps(frozen, ensure_ascii=True, indent=2) + "\n\nEmit the flags JSON now."


def _preferred_local_models(builder_model: str, preferred_models: Optional[Sequence[str]] = None) -> List[str]:
    requested = list(preferred_models) if preferred_models is not None else [DEFAULT_MODEL, FALLBACK_MODEL]
    out: List[str] = []
    for model in requested:
        chosen = str(model or "").strip()
        if not chosen or chosen == "__none__":
            continue
        if preferred_models is None and (chosen == builder_model or chosen == "llama3.2:1b"):
            continue
        if chosen not in out:
            out.append(chosen)
    return out


def audit_build_validation(
    record: Dict[str, Any],
    *,
    builder_model: str,
    backend: str = DEFAULT_BACKEND,
    preferred_models: Optional[Sequence[str]] = None,
    local_chat_fn: Optional[Callable[[str, str, str], str]] = None,
    nvidia_chat_fn: Optional[Callable[[str, str, str], str]] = None,
) -> BuilderAuditorReport:
    local_chat_fn = local_chat_fn or _dispatch_chat
    nvidia_chat_fn = nvidia_chat_fn or _nvidia_chat
    frozen_record = freeze_build_validation_record(record)
    user = _make_user_packet(frozen_record)

    debug = os.environ.get("MERCY_V2_STAGE4_AUDITOR_DEBUG", "").strip() == "1"

    def _try_local(model: str) -> BuilderAuditorReport | None:
        if debug:
            import sys as _sys  # noqa: PLC0415
            print(f"[auditor-debug] attempting model={model!r}", file=_sys.stderr)
        try:
            raw = local_chat_fn(AUDITOR_SYSTEM, user, model)
        except Exception as exc:  # noqa: BLE001
            if debug:
                import sys as _sys  # noqa: PLC0415
                print(f"[auditor-debug] EXCEPTION on {model!r}: {type(exc).__name__}: {str(exc)[:300]}", file=_sys.stderr)
            return None
        # Report the actual backend that handled this model so audits remain
        # traceable when claude- and ollama models coexist in the fallback chain.
        backend_used = "anthropic" if str(model or "").strip().lower().startswith("claude-") else "ollama"
        parsed = parse_and_normalize_report(raw, record=frozen_record, model=model, backend=backend_used)
        if parsed.parse_error:
            if debug:
                import sys as _sys  # noqa: PLC0415
                print(f"[auditor-debug] PARSE_ERROR on {model!r}: {parsed.parse_error}; raw head={raw[:300]!r}", file=_sys.stderr)
            return None
        if debug:
            import sys as _sys  # noqa: PLC0415
            print(f"[auditor-debug] OK on {model!r}: {len(parsed.flags)} flags, backend={backend_used}", file=_sys.stderr)
        return parsed

    requested = (backend or DEFAULT_BACKEND).strip().lower()
    if requested == "nvidia":
        try:
            raw = nvidia_chat_fn(AUDITOR_SYSTEM, user, NVIDIA_MODEL)
            parsed = parse_and_normalize_report(raw, record=frozen_record, model=NVIDIA_MODEL, backend="nvidia")
            if parsed.parse_error:
                raise RuntimeError(parsed.parse_error)
            return parsed
        except Exception:  # noqa: BLE001
            for model in _preferred_local_models(builder_model, preferred_models):
                parsed = _try_local(model)
                if parsed is not None:
                    parsed.warning = "nvidia_auditor_fallback"
                    return parsed
            return BuilderAuditorReport(flags=[], model="", backend="nvidia", warning="nvidia_auditor_fallback", parse_error="auditor_unavailable")

    for model in _preferred_local_models(builder_model, preferred_models):
        parsed = _try_local(model)
        if parsed is not None:
            return parsed
    return BuilderAuditorReport(flags=[], model="", backend="ollama", parse_error="auditor_unavailable")


def _report_value(report: BuilderAuditorReport | Mapping[str, Any], key: str) -> Any:
    if isinstance(report, BuilderAuditorReport):
        return getattr(report, key)
    return report.get(key)


def _normalize_witness_status(value: str) -> str:
    raw = str(value or "").strip().lower()
    if not raw:
        return "unknown"
    if raw in {"pass", "passed", "ok", "clean"}:
        return "pass"
    if raw in {"error", "errored"}:
        return "error"
    if raw in {"skip", "skipped"}:
        return "skipped"
    if raw == "thin":
        return "thin"
    if "fail" in raw:
        return "fail"
    return raw


def route_build_validation_audit(
    record: Mapping[str, Any],
    report: BuilderAuditorReport | Mapping[str, Any],
    *,
    fixture_diff_detected: bool = False,
    normalization_event_count: Optional[int] = None,
) -> BuilderAuditorRoute:
    record_schema_errors = describe_build_validation_record_issues(record)
    frozen_record = freeze_build_validation_record(record)
    witness_status = _normalize_witness_status((frozen_record.get("witness") or {}).get("status", ""))
    raw_flags = _report_value(report, "flags") or []
    flag_types: List[str] = []
    for item in raw_flags:
        if isinstance(item, BuilderAuditorFlag):
            flag_types.append(item.type)
        elif isinstance(item, Mapping):
            chosen = str(item.get("type", "") or "").strip()
            if chosen:
                flag_types.append(chosen)
    ordered_flags = list(dict.fromkeys(flag_types))
    flag_set = set(ordered_flags)
    parse_error_present = bool(_report_value(report, "parse_error"))
    unsanctioned_output = list(_report_value(report, "unsanctioned_output") or [])
    anchor_violations = list(_report_value(report, "anchor_violations") or [])
    if normalization_event_count is None:
        raw_events = _report_value(report, "normalization_events") or []
        normalization_event_count = len(raw_events) if isinstance(raw_events, list) else 0
    advisory_confidence_band = _normalize_optional_choice(
        _report_value(report, "advisory_confidence_band"), ADVISORY_CONFIDENCE_BANDS
    )
    escalation_hint = _normalize_optional_choice(_report_value(report, "escalation_hint"), ESCALATION_HINT_TYPES)

    packet_anchor_mismatches = describe_packet_anchor_mismatches(frozen_record)

    reasons: List[str] = []
    if record_schema_errors:
        reasons.append("record_schema_error")
    if parse_error_present:
        reasons.append("audit_parse_error")
    if unsanctioned_output:
        reasons.append("unsanctioned_output")
    if anchor_violations:
        reasons.append("anchor_violation")
    if packet_anchor_mismatches:
        # Packet-integrity escalation (first task, 2026-06-12): the packet's
        # own surfaces disagree about check ids — escalate deterministically
        # instead of letting Dave assert against an inconsistent packet.
        reasons.extend(f"packet_anchor_mismatch:{item}" for item in packet_anchor_mismatches)
    if fixture_diff_detected:
        reasons.append("fixture_diff_detected")
    if normalization_event_count >= _ABNORMAL_NORMALIZATION_EVENT_COUNT:
        reasons.append("abnormal_normalization_event_count")
    if witness_status in {"fail", "error", "skipped"}:
        reasons.append(f"witness_status:{witness_status}")
    if witness_status == "thin":
        reasons.append("witness_status:thin")
    critical_hits = [flag for flag in CRITICAL_FLAG_TYPES if flag in flag_set]
    review_hits = [flag for flag in USER_REVIEW_FLAG_TYPES if flag in flag_set]
    reasons.extend(f"critical_flag:{flag}" for flag in critical_hits)
    reasons.extend(f"user_review_flag:{flag}" for flag in review_hits)

    if (record_schema_errors or parse_error_present or unsanctioned_output
            or anchor_violations or packet_anchor_mismatches or fixture_diff_detected):
        output = ROUTE_STRONGER_AUDITOR
    elif critical_hits or witness_status in {"fail", "error", "skipped"}:
        output = ROUTE_STRONGER_AUDITOR
    elif normalization_event_count >= _ABNORMAL_NORMALIZATION_EVENT_COUNT:
        output = ROUTE_STRONGER_AUDITOR
    elif review_hits or witness_status == "thin":
        output = ROUTE_USER_REVIEW
    elif not ordered_flags and witness_status == "pass":
        output = ROUTE_PROCEED
    else:
        output = ROUTE_STRONGER_AUDITOR

    return BuilderAuditorRoute(
        flags=ordered_flags,
        parse_error_present=parse_error_present,
        witness_status=witness_status,
        normalization_event_count=int(normalization_event_count),
        anchor_violation_count=len(anchor_violations),
        fixture_diff_detected=bool(fixture_diff_detected),
        output=output,
        routing_reasons=reasons,
        record_schema_errors=record_schema_errors,
        advisory_confidence_band=advisory_confidence_band,
        escalation_hint=escalation_hint,
    )


# ─────────────────────────────────────────────────────────────────────────────
# CODE REVIEW PASS (line-precision repair guidance)
# ─────────────────────────────────────────────────────────────────────────────


_CODE_REVIEW_SYSTEM = """You are a code review auditor for a software build that failed semantic evaluation.

You will see:
  - the build GOAL
  - the FAILURE SUMMARY (which behaviors failed and why)
  - one or more SOURCE FILES, each presented with line numbers

Your job: identify the SPECIFIC LINES that need to change to address the failure.

FIRST, be skeptical of the failure signal itself. Before proposing any code issue, decide whether
the failure is actually attributable to the visible code. STRONG signs that it is NOT a code bug
(in which case return {"issues": []}):
  - the program crashed reading its input — e.g. a JSONDecodeError from `json.load(sys.stdin)` /
    `json.loads(...)` — which means the TEST HARNESS supplied no/invalid input on stdin, not that
    the code is wrong;
  - the SAME crash signature appears across all or most behaviors/probes (a systemic harness or
    invocation problem, not N independent code bugs);
  - the failure is environmental (missing file the harness should have created, missing dependency).
Do NOT invent a plausible code defect to "explain" such a failure. If you cannot tie the failure
to specific incorrect logic visible in the code, return {"issues": []} and stop.

For each issue, emit ONE entry with:
  - file: exact file path as shown in the header
  - line: integer line number where the problem starts (1-indexed)
  - reason: one sentence naming what's wrong AT THAT LINE and what would fix it
  - span_end (optional): integer line number where the problem region ends, if multi-line

Rules:
  - Point at REAL line numbers visible in the file content. Do not invent lines past EOF.
  - Be specific. "Error handling is missing" is not actionable. "Module-level `from llama_cpp import Llama` at line 5 crashes when llama_cpp isn't installed; move into a try/except guard" is actionable.
  - 1-5 issues maximum, prioritized. Don't flood with stylistic notes.
  - If the failure is NOT in the code itself (environment, missing input, etc.), return an empty list.

Output ONLY one JSON object:

{"issues": [{"file": "<path>", "line": <int>, "reason": "<one sentence>", "span_end": <int or null>}]}

Return {"issues": []} if no actionable code-level issues are present.
"""


def _read_file_with_line_numbers(workdir: str, file_path: str, max_lines: int = 400) -> Optional[str]:
    """Render a file with 1-indexed line numbers for the auditor to point at.

    Caps at max_lines so a runaway build doesn't blow up the prompt. Returns
    None if the file can't be read.
    """
    full_path = os.path.join(workdir, file_path)
    try:
        with open(full_path, encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()
    except (FileNotFoundError, IsADirectoryError, PermissionError, OSError):
        return None
    truncated = lines[:max_lines]
    rendered_lines = [f"{i + 1:>4}: {line.rstrip(chr(10))}" for i, line in enumerate(truncated)]
    rendered = "\n".join(rendered_lines)
    if len(lines) > max_lines:
        rendered += f"\n... [truncated; {len(lines) - max_lines} more lines]"
    return rendered


def _count_file_lines(workdir: str, file_path: str) -> Optional[int]:
    full_path = os.path.join(workdir, file_path)
    try:
        with open(full_path, encoding="utf-8", errors="replace") as fh:
            return sum(1 for _ in fh)
    except (FileNotFoundError, IsADirectoryError, PermissionError, OSError):
        return None


_EVAL_FIXTURE_PREFIXES = ("__semantic_eval", "__probe_", "__mercy_eval")


def _classify_owner(file_path: str) -> str:
    """Name who can act on an out-of-scope pointer.

    The transient eval fixture (`__semantic_eval_setup.py` and friends) is
    authored by the probe proposer, not the worker, and is overwritten every
    probe run — so the owner is `probe_proposer` (regenerate the probe), never
    `user_manual_fix` (a manual edit is clobbered before the next run).
    Anything else outside worker authority routes to a human.
    """
    base = os.path.basename(str(file_path or "")).strip()
    if any(base.startswith(prefix) for prefix in _EVAL_FIXTURE_PREFIXES):
        return "probe_proposer"
    return "user_manual_fix"


def _parse_code_issues(
    raw: str,
    *,
    allowed_files: Iterable[str],
    file_lengths: Dict[str, int],
    owned_paths: Optional[Iterable[str]] = None,
) -> CodeReviewResult:
    """Extract the code-review result from the auditor's raw JSON response.

    Rejects issues that:
      - reference a file not in allowed_files (auditor invented a path)
      - have a line number beyond the file's actual length (hallucinated)
      - have a non-positive line number
      - have an empty reason

    Surviving issues are split by worker authority: a pointer at a file in
    `owned_paths` becomes a CodeIssue (routed to the worker); a pointer at a
    reviewed-but-unowned file becomes an OutOfScopeFinding (surfaced, never
    routed). When `owned_paths is None`, every surviving issue is treated as
    in-scope — preserving the pre-Tier-1 contract for callers that don't pass
    authority info.

    These are the cheap line-precision validations. They don't catch "right
    file, wrong line" — that requires a separate self-check pass.
    """
    payload = _extract_trailing_json_object(raw)
    if payload is None:
        return CodeReviewResult()
    try:
        obj = json.loads(payload)
    except json.JSONDecodeError:
        return CodeReviewResult()
    if not isinstance(obj, dict):
        return CodeReviewResult()
    raw_issues = obj.get("issues") or []
    if not isinstance(raw_issues, list):
        return CodeReviewResult()
    allowed = set(allowed_files)
    owned = set(owned_paths) if owned_paths is not None else None
    issues: List[CodeIssue] = []
    out_of_scope: List[OutOfScopeFinding] = []
    for item in raw_issues:
        if not isinstance(item, dict):
            continue
        file_path = str(item.get("file", "") or "").strip()
        try:
            line = int(item.get("line", 0))
        except (TypeError, ValueError):
            continue
        reason = str(item.get("reason", "") or "").strip()
        if not file_path or not reason or line <= 0:
            continue
        if file_path not in allowed:
            continue
        file_len = file_lengths.get(file_path)
        if file_len is not None and line > file_len:
            continue
        span_end_raw = item.get("span_end")
        span_end: Optional[int] = None
        if span_end_raw is not None:
            try:
                span_end_val = int(span_end_raw)
            except (TypeError, ValueError):
                span_end_val = 0
            if span_end_val >= line and (file_len is None or span_end_val <= file_len):
                span_end = span_end_val
        if owned is None or file_path in owned:
            issues.append(CodeIssue(file=file_path, line=line, reason=reason, span_end=span_end))
        else:
            out_of_scope.append(
                OutOfScopeFinding(
                    file=file_path,
                    line=line,
                    reason=reason,
                    suggested_owner=_classify_owner(file_path),
                    span_end=span_end,
                )
            )
    return CodeReviewResult(issues=issues[:5], out_of_scope=out_of_scope[:5])


def review_code_for_issues(
    file_paths: List[str],
    *,
    workdir: str,
    goal: str,
    failure_summary: str,
    model: Optional[str] = None,
    local_chat_fn: Optional[Callable[[str, str, str], str]] = None,
    owned_paths: Optional[Iterable[str]] = None,
) -> CodeReviewResult:
    """Run a line-precision code-review pass and return a CodeReviewResult.

    The auditor reads the files at workdir/file_paths and emits issues
    keyed on (file, line, reason). The parent threads in-scope issues into
    the build worker's task description without reading the files itself.

    `owned_paths` is the set of files the build worker is allowed to write.
    Pointers at files outside that set are returned as `out_of_scope`
    findings instead of CodeIssues — the worker can't act on them, so
    routing them would spin the loop. When `owned_paths is None`, every
    pointer is treated as in-scope (pre-Tier-1 behavior). The auditor still
    *reads* every file in file_paths regardless of ownership — it needs the
    unowned file (e.g. the eval fixture) to diagnose the real blocker.

    Called by the iteration loop AFTER semantic eval fails — not during
    the routine validation auditor pass. Code review is targeted repair
    guidance, not generic validation.

    Returns an empty CodeReviewResult if no files are readable, the auditor
    is unavailable, or it returns no actionable issues.
    """
    if not file_paths:
        return CodeReviewResult()
    rendered_parts: List[str] = []
    file_lengths: Dict[str, int] = {}
    for path in file_paths:
        body = _read_file_with_line_numbers(workdir, path)
        if body is None:
            continue
        length = _count_file_lines(workdir, path)
        if length is not None:
            file_lengths[path] = length
        rendered_parts.append(f"=== FILE: {path} ===\n{body}")
    if not rendered_parts:
        return CodeReviewResult()
    user_payload = (
        f"GOAL:\n{goal}\n\n"
        f"FAILURE SUMMARY:\n{failure_summary}\n\n"
        f"SOURCE FILES:\n" + "\n\n".join(rendered_parts) + "\n\n"
        "Emit the issues JSON now."
    )
    chat_fn = local_chat_fn or _dispatch_chat
    chosen_model = (model or DEFAULT_MODEL).strip() or DEFAULT_MODEL
    try:
        raw = chat_fn(_CODE_REVIEW_SYSTEM, user_payload, chosen_model)
    except Exception:  # noqa: BLE001
        return CodeReviewResult()
    return _parse_code_issues(
        raw,
        allowed_files=file_paths,
        file_lengths=file_lengths,
        owned_paths=owned_paths,
    )
