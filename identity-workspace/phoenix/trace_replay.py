from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from .audit_log import AuditLog
from .config import PhoenixMemoryConfig
from .kairos_router import KairosRouter
from .phoenix_spine import PhoenixBinding, PhoenixSpine
from .types import ObservedEvent


class FixedClock:
    def __init__(self, start: datetime | None = None) -> None:
        self.current = start or datetime(2026, 5, 15, 12, 0, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self.current

    def advance(self, seconds: float) -> None:
        self.current = self.current + timedelta(seconds=float(seconds))


@dataclass(frozen=True)
class ReplayStepRecord:
    step_type: str
    trace_id: str
    trace_path: str
    line_number: int
    user_id: str
    operation: Optional[str] = None
    route_reason: Optional[str] = None
    retrieved_keys: list[str] = field(default_factory=list)
    snapshot: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_type": self.step_type,
            "trace_id": self.trace_id,
            "trace_path": self.trace_path,
            "line_number": self.line_number,
            "user_id": self.user_id,
            "operation": self.operation,
            "route_reason": self.route_reason,
            "retrieved_keys": self.retrieved_keys,
            "snapshot": self.snapshot,
        }


@dataclass(frozen=True)
class ReplayReport:
    routes: list[str]
    step_records: list[ReplayStepRecord]
    final_snapshots: dict[str, dict[str, Any]]
    replay_hash: str
    audit_summary: dict[str, Any]
    memory_config_id: str


def _load_trace_steps(trace_source: Path) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    paths = [trace_source] if trace_source.is_file() else sorted(trace_source.glob("*.jsonl"))
    root = trace_source.parent if trace_source.is_file() else trace_source
    for path in paths:
        relative_path = path.relative_to(root).as_posix()
        with path.open("r", encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, 1):
                line = line.strip()
                if not line:
                    continue
                payload = json.loads(line)
                payload["_trace_path"] = relative_path
                payload["_line_number"] = line_number
                steps.append(payload)
    return steps


def replay_trace_directory(
    trace_dir: Path,
    *,
    storage_path: Optional[Path] = None,
    memory_config: Optional[PhoenixMemoryConfig] = None,
) -> ReplayReport:
    clock = FixedClock()
    spine = PhoenixSpine(
        storage_path=storage_path,
        autosave=storage_path is not None,
        now_fn=clock.now,
        memory_config=memory_config,
    )
    router = KairosRouter()
    audit = AuditLog(now_fn=clock.now)
    routes: list[str] = []
    step_records: list[ReplayStepRecord] = []
    user_ids: set[str] = set()

    for step in _load_trace_steps(trace_dir):
        clock.advance(step.get("advance_seconds", 0))
        user_id = str(step.get("user_id", "user-1"))
        user_ids.add(user_id)
        step_type = str(step.get("step_type", "event"))

        if step_type == "event":
            event = ObservedEvent.from_dict(dict(step["event"]))
            decision = router.route(
                event,
                spine,
                user_id=user_id,
                source_session_id=step.get("session_id"),
                capture_metadata={
                    "trace_id": step.get("trace_id"),
                    "trace_path": step.get("_trace_path"),
                    "line_number": step.get("_line_number"),
                    "source": "trace_replay",
                },
            )
            mutation = spine.apply_operation(
                user_id=user_id,
                operation=decision.operation,
                observed_event=event,
                source_session_id=step.get("session_id"),
            )
            audit.record(
                observed_event=event,
                operation=decision.operation,
                route_reason=decision.reason,
                pose_delta=mutation["pose_delta"],
            )
            routes.append(decision.operation)
            step_record = ReplayStepRecord(
                step_type=step_type,
                trace_id=str(step.get("trace_id", "")),
                trace_path=str(step["_trace_path"]),
                line_number=int(step["_line_number"]),
                user_id=user_id,
                operation=decision.operation,
                route_reason=decision.reason,
                snapshot=mutation["snapshot"],
            )
            _validate_step_expectations(
                step=step,
                operation=decision.operation,
                snapshot=mutation["snapshot"],
                spine=spine,
                user_id=user_id,
            )
        elif step_type == "retrieve":
            repeat = int(step.get("repeat", 1))
            retrieved_bindings: list[PhoenixBinding] = []
            for _ in range(repeat):
                retrieved_bindings = spine.retrieve_bindings(
                    user_id=user_id,
                    visible_keys=step.get("visible_keys"),
                    include_private=bool(step.get("include_private", True)),
                    source_session_id=step.get("session_id"),
                )
            snapshot = spine.snapshot(user_id)
            step_record = ReplayStepRecord(
                step_type=step_type,
                trace_id=str(step.get("trace_id", "")),
                trace_path=str(step["_trace_path"]),
                line_number=int(step["_line_number"]),
                user_id=user_id,
                retrieved_keys=[binding.key for binding in retrieved_bindings],
                snapshot=snapshot,
            )
            _validate_step_expectations(
                step=step,
                operation=None,
                snapshot=snapshot,
                spine=spine,
                user_id=user_id,
                retrieved_keys=step_record.retrieved_keys,
            )
        elif step_type == "snapshot":
            spine.apply_decay()
            snapshot = spine.snapshot(user_id)
            step_record = ReplayStepRecord(
                step_type=step_type,
                trace_id=str(step.get("trace_id", "")),
                trace_path=str(step["_trace_path"]),
                line_number=int(step["_line_number"]),
                user_id=user_id,
                snapshot=snapshot,
            )
            _validate_step_expectations(
                step=step,
                operation=None,
                snapshot=snapshot,
                spine=spine,
                user_id=user_id,
            )
        else:
            raise ValueError(f"Unsupported trace step type {step_type!r} in {step['_trace_path']}")

        step_records.append(step_record)

    if storage_path is not None:
        spine.save()

    all_user_ids = sorted(user_ids | set(spine.list_user_ids()))
    final_snapshots = {user_id: spine.snapshot(user_id) for user_id in all_user_ids}
    payload = {
        "memory_config_id": spine.memory_config.config_id,
        "routes": routes,
        "step_records": [record.to_dict() for record in step_records],
        "final_snapshots": final_snapshots,
        "audit_summary": audit.to_dict(),
    }
    replay_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    return ReplayReport(
        routes=routes,
        step_records=step_records,
        final_snapshots=final_snapshots,
        replay_hash=replay_hash,
        audit_summary=audit.to_dict(),
        memory_config_id=spine.memory_config.config_id,
    )


def _validate_step_expectations(
    *,
    step: dict[str, Any],
    operation: str | None,
    snapshot: dict[str, Any],
    spine: PhoenixSpine,
    user_id: str,
    retrieved_keys: Optional[list[str]] = None,
) -> None:
    expected_route = step.get("expected_route")
    if expected_route is not None and operation != expected_route:
        raise AssertionError(
            f"{step.get('_trace_path')}:{step.get('_line_number')} expected route {expected_route!r}, got {operation!r}"
        )

    expected_retrieved_keys = step.get("expected_retrieved_keys")
    if expected_retrieved_keys is not None and list(expected_retrieved_keys) != list(retrieved_keys or []):
        raise AssertionError(
            f"{step.get('_trace_path')}:{step.get('_line_number')} expected retrieved keys "
            f"{expected_retrieved_keys!r}, got {retrieved_keys!r}"
        )

    expected_spine_state = step.get("expected_spine_state")
    if expected_spine_state is not None:
        actual_spine_state = {
            "active": snapshot["active"],
            "needs_check": snapshot["needs_check"],
            "superseded": snapshot["superseded"],
            "retracted": snapshot["retracted"],
            "retired": snapshot.get("retired", {}),
        }
        for bucket_name, expected_bucket in dict(expected_spine_state).items():
            if actual_spine_state.get(bucket_name) != expected_bucket:
                raise AssertionError(
                    f"{step.get('_trace_path')}:{step.get('_line_number')} expected spine state bucket "
                    f"{bucket_name!r}={expected_bucket!r}, got {actual_spine_state.get(bucket_name)!r}"
                )

    expected_binding_fields = step.get("expected_binding_fields")
    if expected_binding_fields:
        for key, assertions in dict(expected_binding_fields).items():
            history = spine.get_binding_history(user_id, key)
            if not history:
                raise AssertionError(
                    f"{step.get('_trace_path')}:{step.get('_line_number')} expected binding {key!r} to exist"
                )
            binding = history[0]
            for field_name, expected in dict(assertions).items():
                if field_name.endswith("_min"):
                    actual = _binding_field_value(binding, field_name[:-4])
                    if actual < expected:
                        raise AssertionError(
                            f"{step.get('_trace_path')}:{step.get('_line_number')} binding {key!r} field "
                            f"{field_name[:-4]!r} expected >= {expected!r}, got {actual!r}"
                        )
                    continue
                if field_name.endswith("_max"):
                    actual = _binding_field_value(binding, field_name[:-4])
                    if actual > expected:
                        raise AssertionError(
                            f"{step.get('_trace_path')}:{step.get('_line_number')} binding {key!r} field "
                            f"{field_name[:-4]!r} expected <= {expected!r}, got {actual!r}"
                        )
                    continue
                actual = _binding_field_value(binding, field_name)
                if actual != expected:
                    raise AssertionError(
                        f"{step.get('_trace_path')}:{step.get('_line_number')} binding {key!r} field "
                        f"{field_name!r} expected {expected!r}, got {actual!r}"
                    )


def _binding_field_value(binding: PhoenixBinding, field_name: str) -> Any:
    if field_name == "session_mentions_len":
        return len(binding.session_mentions)
    value = getattr(binding, field_name)
    if hasattr(value, "value"):
        return value.value
    return value
