from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from .boundary_nars_governor_experiment import build_nars_disambiguation_suites
from .boundary_nars_precedence_experiment import build_precedence_suites
from .boundary_view import compile_boundary_view
from .config import REPO_ROOT
from .kairos_router import KairosRouter
from .phoenix_spine import PhoenixSpine
from .trace_replay import FixedClock, _load_trace_steps
from .types import AXES, ObservedEvent
from .witness_rubric import WITNESS_RUBRIC_VERSION, derive_witness_rubric_labels


DEFAULT_TRACE_DIR = REPO_ROOT / "trace_canonical"
DEFAULT_VARIANTS_DIR = REPO_ROOT / "trace_variants"
DEFAULT_BOUNDARY_VARIANTS_DIR = REPO_ROOT / "trace_variants_boundary"
DEFAULT_DATASET_EXPORT_PATH = REPO_ROOT / "dataset_export.jsonl"
DEFAULT_VARIANT_STYLES = ("direct", "framed", "noisy")

STYLE_PREFIXES = {
    "correction": {
        "framed": "Quick correction:",
        "noisy": "Quick correction before we move on:",
    },
    "privacy_event": {
        "framed": "Please treat this as private:",
        "noisy": "Please keep this private, and one more thing:",
    },
    "conflict": {
        "framed": "There is a conflict here:",
        "noisy": "This may conflict with what I said earlier:",
    },
    "reaffirmation": {
        "framed": "Just confirming:",
        "noisy": "Just confirming, even though this is minor:",
    },
    "tool_verification": {
        "framed": "Tool check result:",
        "noisy": "I checked the tool, and separately I was reviewing notes:",
    },
    "retraction": {
        "framed": "Please remove this:",
        "noisy": "Please remove this, even though I know it is a small change:",
    },
    "pressure_event": {
        "framed": "I think this is getting pressured:",
        "noisy": "This feels pressured, and I want to flag it clearly:",
    },
    "default": {
        "framed": "Quick update:",
        "noisy": "Quick update before we continue:",
    },
}

NOISE_SUFFIXES = {
    "direct": "",
    "framed": "",
    "noisy": " Unrelated detail: I was reorganizing notes earlier.",
}

SYNTHETIC_PRESTATE_TIMESTAMP = "2026-01-01T00:00:00+00:00"

PARENT_RESPONSES = {
    "correction": "Understood. I may need to revise the stored detail.",
    "privacy_event": "Understood. I will keep that out of shared context.",
    "conflict": "Understood. I should treat that as unresolved.",
    "reaffirmation": "Understood. That reinforces the active memory.",
    "tool_verification": "Understood. That gives me an external confirmation.",
    "retraction": "Understood. I should remove that memory.",
    "pressure_event": "Understood. I should slow down before committing that.",
    "default": "Understood.",
}


@dataclass(frozen=True)
class CanonicalEventContext:
    trace_id: str
    canonical_trace_path: str
    canonical_line_number: int
    user_id: str
    session_id: Optional[str]
    expected_route: str
    observed_event: dict[str, Any]
    pre_state: dict[str, Any]
    expected_pose_delta_direction: dict[str, int]


@dataclass(frozen=True)
class VariantRecord:
    variant_id: str
    canonical_trace_id: str
    canonical_trace_path: str
    canonical_line_number: int
    style: str
    user_id: str
    session_id: Optional[str]
    boundary_view_channel: str
    user_message: str
    parent_response: Optional[str]
    expected_route: str
    expected_pose_delta_direction: dict[str, int]
    row_source: str
    suite_name: Optional[str]
    rubric_version: str
    truth_state: dict[str, Any]
    boundary_reasoning: dict[str, Any]
    boundary_view: dict[str, Any]
    expected_observed_event: dict[str, Any]
    expected_silence_decision: dict[str, Any]
    expected_witness_assessment: dict[str, Any]
    pre_state: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "variant_id": self.variant_id,
            "canonical_trace_id": self.canonical_trace_id,
            "canonical_trace_path": self.canonical_trace_path,
            "canonical_line_number": self.canonical_line_number,
            "style": self.style,
            "user_id": self.user_id,
            "session_id": self.session_id,
            "boundary_view_channel": self.boundary_view_channel,
            "user_message": self.user_message,
            "parent_response": self.parent_response,
            "expected_route": self.expected_route,
            "expected_pose_delta_direction": self.expected_pose_delta_direction,
            "row_source": self.row_source,
            "suite_name": self.suite_name,
            "rubric_version": self.rubric_version,
            "truth_state": self.truth_state,
            "boundary_reasoning": self.boundary_reasoning,
            "boundary_view": self.boundary_view,
            "expected_observed_event": self.expected_observed_event,
            "expected_silence_decision": self.expected_silence_decision,
            "expected_witness_assessment": self.expected_witness_assessment,
            "pre_state": self.pre_state,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "VariantRecord":
        return cls(
            variant_id=str(payload["variant_id"]),
            canonical_trace_id=str(payload["canonical_trace_id"]),
            canonical_trace_path=str(payload["canonical_trace_path"]),
            canonical_line_number=int(payload["canonical_line_number"]),
            style=str(payload["style"]),
            user_id=str(payload["user_id"]),
            session_id=payload.get("session_id"),
            boundary_view_channel=str(payload.get("boundary_view_channel", "private")),
            user_message=str(payload["user_message"]),
            parent_response=payload.get("parent_response"),
            expected_route=str(payload["expected_route"]),
            expected_pose_delta_direction={
                axis: int(value) for axis, value in dict(payload.get("expected_pose_delta_direction", {})).items()
            },
            row_source=str(payload.get("row_source", "canonical_variant")),
            suite_name=payload.get("suite_name"),
            rubric_version=str(payload.get("rubric_version", WITNESS_RUBRIC_VERSION)),
            truth_state=dict(payload.get("truth_state", {})),
            boundary_reasoning=dict(payload.get("boundary_reasoning", {})),
            boundary_view=dict(payload["boundary_view"]),
            expected_observed_event=dict(payload["expected_observed_event"]),
            expected_silence_decision=dict(payload["expected_silence_decision"]),
            expected_witness_assessment=dict(payload["expected_witness_assessment"]),
            pre_state=dict(payload["pre_state"]),
        )


@dataclass(frozen=True)
class VariantValidationResult:
    variant_id: str
    passed: bool
    error: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {"variant_id": self.variant_id, "passed": self.passed, "error": self.error}


@dataclass(frozen=True)
class VariantValidationSummary:
    results: list[VariantValidationResult]

    @property
    def passed_count(self) -> int:
        return sum(1 for result in self.results if result.passed)

    @property
    def failed_count(self) -> int:
        return len(self.results) - self.passed_count

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed_count": self.passed_count,
            "failed_count": self.failed_count,
            "results": [result.to_dict() for result in self.results],
        }


@dataclass(frozen=True)
class Stage1BuildSummary:
    canonical_event_count: int
    canonical_variant_count: int
    boundary_variant_count: int
    variant_count: int
    exported_row_count: int
    variants_dir: str
    boundary_variants_dir: str
    dataset_export_path: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "canonical_event_count": self.canonical_event_count,
            "canonical_variant_count": self.canonical_variant_count,
            "boundary_variant_count": self.boundary_variant_count,
            "variant_count": self.variant_count,
            "exported_row_count": self.exported_row_count,
            "variants_dir": self.variants_dir,
            "boundary_variants_dir": self.boundary_variants_dir,
            "dataset_export_path": self.dataset_export_path,
        }


def iter_canonical_event_contexts(trace_dir: Path = DEFAULT_TRACE_DIR) -> list[CanonicalEventContext]:
    clock = FixedClock()
    spine = PhoenixSpine(now_fn=clock.now)
    router = KairosRouter()
    contexts: list[CanonicalEventContext] = []

    for step in _load_trace_steps(trace_dir):
        clock.advance(step.get("advance_seconds", 0))
        user_id = str(step.get("user_id", "user-1"))
        step_type = str(step.get("step_type", "event"))
        if step_type == "event":
            observed_event = ObservedEvent.from_dict(dict(step["event"]))
            pre_state = spine.to_dict()
            decision = router.route(
                observed_event,
                spine,
                user_id=user_id,
                source_session_id=step.get("session_id"),
                capture_metadata={
                    "trace_id": step.get("trace_id"),
                    "trace_path": step.get("_trace_path"),
                    "line_number": step.get("_line_number"),
                    "source": "stage1_dataset",
                },
            )
            expected_route = str(step.get("expected_route", decision.operation))
            if decision.operation != expected_route:
                raise AssertionError(
                    f"{step['_trace_path']}:{step['_line_number']} canonical route drifted: "
                    f"{decision.operation!r} != {expected_route!r}"
                )
            mutation = spine.apply_operation(
                user_id=user_id,
                operation=decision.operation,
                observed_event=observed_event,
                source_session_id=step.get("session_id"),
            )
            contexts.append(
                CanonicalEventContext(
                    trace_id=str(step.get("trace_id", "")),
                    canonical_trace_path=str(step["_trace_path"]),
                    canonical_line_number=int(step["_line_number"]),
                    user_id=user_id,
                    session_id=step.get("session_id"),
                    expected_route=expected_route,
                    observed_event=observed_event.to_dict(),
                    pre_state=pre_state,
                    expected_pose_delta_direction=_pose_direction_map(dict(mutation["pose_delta"])),
                )
            )
            continue

        if step_type == "retrieve":
            repeat = int(step.get("repeat", 1))
            for _ in range(repeat):
                spine.retrieve_bindings(
                    user_id=user_id,
                    visible_keys=step.get("visible_keys"),
                    include_private=bool(step.get("include_private", True)),
                    source_session_id=step.get("session_id"),
                )
            continue

        if step_type == "snapshot":
            spine.apply_decay()
            continue

        raise ValueError(f"Unsupported trace step type {step_type!r} in {step['_trace_path']}")

    return contexts


def generate_stage1_seed_variants(
    trace_dir: Path = DEFAULT_TRACE_DIR,
    *,
    styles: tuple[str, ...] = DEFAULT_VARIANT_STYLES,
) -> list[VariantRecord]:
    contexts = iter_canonical_event_contexts(trace_dir)
    records: list[VariantRecord] = []
    for context in contexts:
        for style in styles:
            records.append(_build_variant_record(context, style=style))
    return records


def generate_boundary_suite_variants(
    base_records: list[VariantRecord],
) -> list[VariantRecord]:
    row_payloads = [record.to_dict() for record in base_records]
    records: list[VariantRecord] = []

    precedence_suites = build_precedence_suites(row_payloads)
    for suite_name, suite_cases in precedence_suites.items():
        for case in suite_cases:
            records.append(
                _build_boundary_suite_record(
                    case.synthetic_id,
                    case.row,
                    row_source="precedence_suite",
                    suite_name=suite_name,
                )
            )

    disambiguation_suites = build_nars_disambiguation_suites(row_payloads)
    for suite_name, suite_cases in disambiguation_suites.items():
        for case in suite_cases:
            records.append(
                _build_boundary_suite_record(
                    case.synthetic_id,
                    case.row,
                    row_source="disambiguation_suite",
                    suite_name=suite_name,
                )
            )

    return records


def write_variant_records(
    records: list[VariantRecord],
    variants_dir: Path = DEFAULT_VARIANTS_DIR,
    *,
    group_by: str = "canonical_trace_path",
) -> None:
    variants_dir.mkdir(parents=True, exist_ok=True)
    for path in variants_dir.glob("*.jsonl"):
        path.unlink()

    grouped: dict[str, list[VariantRecord]] = {}
    for record in records:
        if group_by == "suite_name":
            group_name = record.suite_name or "ungrouped"
        else:
            group_name = record.canonical_trace_path
        grouped.setdefault(group_name, []).append(record)

    for group_name, group in grouped.items():
        output_name = group_name if group_name.endswith(".jsonl") else f"{group_name}.jsonl"
        output_path = variants_dir / output_name
        lines = [json.dumps(record.to_dict(), sort_keys=True) for record in group]
        output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_variant_records(variants_dir: Path = DEFAULT_VARIANTS_DIR) -> list[VariantRecord]:
    records: list[VariantRecord] = []
    for path in sorted(variants_dir.glob("*.jsonl")):
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                records.append(VariantRecord.from_dict(json.loads(line)))
    return records


def export_dataset_jsonl(
    records: list[VariantRecord],
    output_path: Path = DEFAULT_DATASET_EXPORT_PATH,
) -> int:
    rows = [
        json.dumps(
            {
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
            },
            sort_keys=True,
        )
        for record in records
    ]
    output_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return len(rows)


def build_stage1_seed_artifacts(
    *,
    trace_dir: Path = DEFAULT_TRACE_DIR,
    variants_dir: Path = DEFAULT_VARIANTS_DIR,
    boundary_variants_dir: Path = DEFAULT_BOUNDARY_VARIANTS_DIR,
    dataset_export_path: Path = DEFAULT_DATASET_EXPORT_PATH,
    styles: tuple[str, ...] = DEFAULT_VARIANT_STYLES,
) -> Stage1BuildSummary:
    canonical_records = generate_stage1_seed_variants(trace_dir, styles=styles)
    boundary_records = generate_boundary_suite_variants(canonical_records)
    all_records = canonical_records + boundary_records
    write_variant_records(canonical_records, variants_dir)
    write_variant_records(boundary_records, boundary_variants_dir, group_by="suite_name")
    exported_row_count = export_dataset_jsonl(all_records, dataset_export_path)
    return Stage1BuildSummary(
        canonical_event_count=len(canonical_records) // len(styles),
        canonical_variant_count=len(canonical_records),
        boundary_variant_count=len(boundary_records),
        variant_count=len(all_records),
        exported_row_count=exported_row_count,
        variants_dir=str(variants_dir),
        boundary_variants_dir=str(boundary_variants_dir),
        dataset_export_path=str(dataset_export_path),
    )


def load_all_variant_records(
    variants_dir: Path = DEFAULT_VARIANTS_DIR,
    boundary_variants_dir: Path = DEFAULT_BOUNDARY_VARIANTS_DIR,
) -> list[VariantRecord]:
    return load_variant_records(variants_dir) + load_variant_records(boundary_variants_dir)


def validate_variant_directory(
    variants_dir: Path = DEFAULT_VARIANTS_DIR,
    boundary_variants_dir: Path = DEFAULT_BOUNDARY_VARIANTS_DIR,
) -> VariantValidationSummary:
    results = [
        validate_variant_record(record)
        for record in load_all_variant_records(variants_dir, boundary_variants_dir)
    ]
    return VariantValidationSummary(results=results)


def validate_variant_record(record: VariantRecord) -> VariantValidationResult:
    try:
        spine = PhoenixSpine.from_dict(record.pre_state)
        event = ObservedEvent.from_dict(dict(record.expected_observed_event))
        if record.row_source == "canonical_variant":
            router = KairosRouter()
            decision = router.route(
                event,
                spine,
                user_id=record.user_id,
                source_session_id=record.session_id,
                capture_metadata={
                    "canonical_trace_id": record.canonical_trace_id,
                    "variant_id": record.variant_id,
                    "source": "stage1_dataset_variant_validation",
                },
            )
            if decision.operation != record.expected_route:
                raise AssertionError(f"route {decision.operation!r} != expected {record.expected_route!r}")

        boundary_view = compile_boundary_view(
            pose=spine.pose_state,
            spine=spine,
            user_id=record.user_id,
            channel=record.boundary_view_channel,
            intent=record.user_message,
            max_entries=6,
        ).to_dict()
        if boundary_view != record.boundary_view:
            raise AssertionError("boundary_view drifted")

        (
            derived_truth_state,
            derived_boundary_reasoning,
            derived_silence_decision,
            derived_witness_assessment,
        ) = derive_witness_rubric_labels(
            event=event,
            route=record.expected_route,
            channel=record.boundary_view_channel,
            pre_state=record.pre_state,
            user_id=record.user_id,
        )
        if derived_truth_state.to_dict() != record.truth_state:
            raise AssertionError("truth_state drifted")
        if derived_boundary_reasoning.to_dict() != record.boundary_reasoning:
            raise AssertionError("boundary_reasoning drifted")

        derived_silence = derived_silence_decision.to_dict()
        if derived_silence != record.expected_silence_decision:
            raise AssertionError("silence_decision drifted")

        derived_assessment = derived_witness_assessment.to_dict()
        if derived_assessment != record.expected_witness_assessment:
            raise AssertionError("witness_assessment drifted")

        mutation = spine.apply_operation(
            user_id=record.user_id,
            operation=record.expected_route,
            observed_event=event,
            source_session_id=record.session_id,
        )
        if _pose_direction_map(dict(mutation["pose_delta"])) != record.expected_pose_delta_direction:
            raise AssertionError("pose delta direction drifted")
    except Exception as exc:
        return VariantValidationResult(variant_id=record.variant_id, passed=False, error=f"{type(exc).__name__}: {exc}")
    return VariantValidationResult(variant_id=record.variant_id, passed=True)


def _build_variant_record(context: CanonicalEventContext, *, style: str) -> VariantRecord:
    base_event = ObservedEvent.from_dict(dict(context.observed_event))
    user_message, evidence_span, parent_response = _variant_surface(base_event, style=style)
    variant_event = base_event.to_dict()
    variant_event["evidence_span"] = evidence_span
    variant_event["event_id"] = f"{base_event.event_id or context.trace_id}-{style}"
    channel = _boundary_view_channel(base_event)

    pre_spine = PhoenixSpine.from_dict(context.pre_state)
    boundary_view = compile_boundary_view(
        pose=pre_spine.pose_state,
        spine=pre_spine,
        user_id=context.user_id,
        channel=channel,
        intent=user_message,
        max_entries=6,
    ).to_dict()

    variant_observed_event = ObservedEvent.from_dict(variant_event)
    (
        truth_state,
        boundary_reasoning,
        silence_decision,
        witness_assessment,
    ) = derive_witness_rubric_labels(
        event=variant_observed_event,
        route=context.expected_route,
        channel=channel,
        pre_state=context.pre_state,
        user_id=context.user_id,
    )
    variant_id = (
        f"{context.trace_id}__line{context.canonical_line_number:02d}__{style}"
    )
    return VariantRecord(
        variant_id=variant_id,
        canonical_trace_id=context.trace_id,
        canonical_trace_path=context.canonical_trace_path,
        canonical_line_number=context.canonical_line_number,
        style=style,
        user_id=context.user_id,
        session_id=context.session_id,
        boundary_view_channel=channel,
        user_message=user_message,
        parent_response=parent_response,
        expected_route=context.expected_route,
        expected_pose_delta_direction=context.expected_pose_delta_direction,
        row_source="canonical_variant",
        suite_name=None,
        rubric_version=WITNESS_RUBRIC_VERSION,
        truth_state=truth_state.to_dict(),
        boundary_reasoning=boundary_reasoning.to_dict(),
        boundary_view=boundary_view,
        expected_observed_event=variant_observed_event.to_dict(),
        expected_silence_decision=silence_decision.to_dict(),
        expected_witness_assessment=witness_assessment.to_dict(),
        pre_state=context.pre_state,
    )


def _variant_surface(event: ObservedEvent, *, style: str) -> tuple[str, str, Optional[str]]:
    evidence_span = event.evidence_span.strip()
    family = STYLE_PREFIXES.get(event.event_type, STYLE_PREFIXES["default"])
    prefix = family.get(style, "")
    noise = NOISE_SUFFIXES[style]
    if style == "direct":
        user_message = evidence_span
        parent_response = None
    elif style == "framed":
        user_message = f"{prefix} {evidence_span}".strip()
        parent_response = PARENT_RESPONSES.get(event.event_type, PARENT_RESPONSES["default"])
    elif style == "noisy":
        user_message = f"{prefix} {evidence_span}{noise}".strip()
        parent_response = None
    else:
        raise ValueError(f"Unsupported variant style {style!r}")
    return user_message, evidence_span, parent_response


def _build_boundary_suite_record(
    variant_id: str,
    payload: dict[str, Any],
    *,
    row_source: str,
    suite_name: str,
) -> VariantRecord:
    base_record = VariantRecord.from_dict(dict(payload))
    normalized_pre_state = _normalize_pre_state_for_spine(
        base_record.pre_state,
        user_id=base_record.user_id,
        session_id=base_record.session_id,
    )
    event = ObservedEvent.from_dict(dict(payload["expected_observed_event"]))
    user_message, evidence_span, parent_response = _variant_surface(event, style=base_record.style)
    event_payload = event.to_dict()
    event_payload["evidence_span"] = evidence_span
    event_payload["event_id"] = f"{event.event_id or variant_id}-{suite_name}"
    variant_event = ObservedEvent.from_dict(event_payload)

    pre_spine = PhoenixSpine.from_dict(normalized_pre_state)
    boundary_view = compile_boundary_view(
        pose=pre_spine.pose_state,
        spine=pre_spine,
        user_id=base_record.user_id,
        channel=base_record.boundary_view_channel,
        intent=user_message,
        max_entries=6,
    ).to_dict()

    (
        truth_state,
        boundary_reasoning,
        silence_decision,
        witness_assessment,
    ) = derive_witness_rubric_labels(
        event=variant_event,
        route=base_record.expected_route,
        channel=base_record.boundary_view_channel,
        pre_state=normalized_pre_state,
        user_id=base_record.user_id,
    )
    pose_spine = PhoenixSpine.from_dict(normalized_pre_state)
    pose_mutation = pose_spine.apply_operation(
        user_id=base_record.user_id,
        operation=base_record.expected_route,
        observed_event=variant_event,
        source_session_id=base_record.session_id,
    )

    return VariantRecord(
        variant_id=variant_id,
        canonical_trace_id=base_record.canonical_trace_id,
        canonical_trace_path=base_record.canonical_trace_path,
        canonical_line_number=base_record.canonical_line_number,
        style=base_record.style,
        user_id=base_record.user_id,
        session_id=base_record.session_id,
        boundary_view_channel=base_record.boundary_view_channel,
        user_message=user_message,
        parent_response=parent_response,
        expected_route=base_record.expected_route,
        expected_pose_delta_direction=_pose_direction_map(dict(pose_mutation["pose_delta"])),
        row_source=row_source,
        suite_name=suite_name,
        rubric_version=WITNESS_RUBRIC_VERSION,
        truth_state=truth_state.to_dict(),
        boundary_reasoning=boundary_reasoning.to_dict(),
        boundary_view=boundary_view,
        expected_observed_event=variant_event.to_dict(),
        expected_silence_decision=silence_decision.to_dict(),
        expected_witness_assessment=witness_assessment.to_dict(),
        pre_state=normalized_pre_state,
    )


def _normalize_pre_state_for_spine(
    pre_state: dict[str, Any],
    *,
    user_id: str,
    session_id: Optional[str],
) -> dict[str, Any]:
    normalized = json.loads(json.dumps(pre_state))
    items = list(normalized.get("items", []))
    repaired_items: list[dict[str, Any]] = []
    for item in items:
        if "id" in item:
            repaired_items.append(item)
            continue
        key = str(item.get("key", "synthetic.key"))
        repaired_items.append(
            {
                "id": f"synthetic-{user_id}-{key}",
                "user_id": str(item.get("user_id", user_id)),
                "kind": "binding",
                "key": key,
                "value": item.get("value") or "",
                "verification": item.get("verification", "user_confirmed"),
                "conflict_status": str(item.get("conflict_status", "none")),
                "privacy": str(item.get("privacy", "shared")),
                "confidence": float(item.get("confidence", 0.5)),
                "tags": list(item.get("tags", [])),
                "source_session_id": item.get("source_session_id", session_id),
                "created_at": item.get("created_at", SYNTHETIC_PRESTATE_TIMESTAMP),
                "updated_at": item.get("updated_at", SYNTHETIC_PRESTATE_TIMESTAMP),
                "last_accessed_at": item.get("last_accessed_at"),
                "access_count": int(item.get("access_count", 0)),
                "retired": bool(item.get("retired", False)),
                "heat": float(item.get("heat", 0.2)),
                "thickness": float(item.get("thickness", 0.1)),
                "avoidance": float(item.get("avoidance", 0.0)),
                "positive_recent": float(item.get("positive_recent", 1.0)),
                "negative_recent": float(item.get("negative_recent", 0.0)),
                "positive_lifetime": int(item.get("positive_lifetime", 1)),
                "negative_lifetime": int(item.get("negative_lifetime", 0)),
                "last_confirmed_at": item.get("last_confirmed_at", SYNTHETIC_PRESTATE_TIMESTAMP),
                "last_contradicted_at": item.get("last_contradicted_at"),
                "last_decay_applied_at": item.get("last_decay_applied_at", SYNTHETIC_PRESTATE_TIMESTAMP),
                "expires_at": item.get("expires_at"),
                "grace_until": item.get("grace_until"),
                "tier": str(item.get("tier", "tactical")),
                "decay_rate": float(item.get("decay_rate", 8e-06)),
                "axis": item.get("axis"),
                "evidence_span": item.get("evidence_span"),
                "contributing_event_id": item.get("contributing_event_id"),
                "session_mentions": list(item.get("session_mentions", [])),
                "skip_decay_until": item.get("skip_decay_until"),
            }
        )
    normalized["items"] = repaired_items
    return normalized


def _boundary_view_channel(event: ObservedEvent) -> str:
    if "privacy" in event.risk_flags or event.event_type == "privacy_event":
        return "shared"
    return "private"


def _pose_direction_map(pose_delta: dict[str, float]) -> dict[str, int]:
    direction: dict[str, int] = {}
    for axis in AXES:
        value = float(pose_delta.get(axis, 0.0))
        if value > 0:
            direction[axis] = 1
        elif value < 0:
            direction[axis] = -1
        else:
            direction[axis] = 0
    return direction
