from __future__ import annotations

import argparse
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .config import REPO_ROOT
from .kairos_router import KairosRouter
from .phoenix_spine import PhoenixSpine
from .types import ObservedEvent


DEFAULT_RUNTIME_INBOX_PATH = REPO_ROOT / "logs" / "phoenix_runtime_flow_v1" / "observed_events_inbox.jsonl"
DEFAULT_RUNTIME_STATE_DIR = REPO_ROOT / "logs" / "phoenix_runtime_flow_v1" / "state"
DEFAULT_RUNTIME_DECISIONS_PATH = REPO_ROOT / "logs" / "phoenix_runtime_flow_v1" / "runtime_decisions.jsonl"
DEFAULT_FIELD_SHADOW_CAPTURE_PATH = REPO_ROOT / "logs" / "phoenix_field_shadow_capture_v1" / "events.jsonl"
RUNTIME_FLOW_SCHEMA_VERSION = "PRF1"


def _append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, sort_keys=True) + "\n")


def _load_cursor(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"next_line_index": 0, "processed_event_count": 0}
    return json.loads(path.read_text(encoding="utf-8"))


def _save_cursor(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def append_runtime_event_envelope(
    inbox_path: Path,
    *,
    user_id: str,
    event: ObservedEvent,
    session_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    envelope = {
        "schema_version": RUNTIME_FLOW_SCHEMA_VERSION,
        "captured_at_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "user_id": user_id,
        "session_id": session_id,
        "event": event.to_dict(),
        "metadata": dict(metadata or {}),
    }
    _append_jsonl(inbox_path, envelope)
    return envelope


def _iter_new_envelopes(inbox_path: Path, *, next_line_index: int) -> list[tuple[int, dict[str, Any]]]:
    rows: list[tuple[int, dict[str, Any]]] = []
    if not inbox_path.exists():
        return rows
    with inbox_path.open("r", encoding="utf-8") as handle:
        for index, line in enumerate(handle):
            if index < next_line_index:
                continue
            line = line.strip()
            if not line:
                continue
            rows.append((index, json.loads(line)))
    return rows


def process_runtime_inbox(
    *,
    inbox_path: Path = DEFAULT_RUNTIME_INBOX_PATH,
    state_dir: Path = DEFAULT_RUNTIME_STATE_DIR,
    decisions_path: Path = DEFAULT_RUNTIME_DECISIONS_PATH,
    field_shadow_capture_path: Path = DEFAULT_FIELD_SHADOW_CAPTURE_PATH,
    max_events: int | None = None,
    use_correction_taxonomy: bool = True,
) -> dict[str, Any]:
    state_dir.mkdir(parents=True, exist_ok=True)
    cursor_path = state_dir / "runtime_cursor.json"
    spine_path = state_dir / "runtime_spine.json"

    cursor = _load_cursor(cursor_path)
    next_line_index = int(cursor.get("next_line_index", 0))
    processed_event_count = int(cursor.get("processed_event_count", 0))

    if spine_path.exists():
        spine = PhoenixSpine(storage_path=spine_path, autosave=True)
    else:
        spine = PhoenixSpine(storage_path=spine_path, autosave=True)

    router = KairosRouter(
        field_shadow_enabled=True,
        field_shadow_capture_path=field_shadow_capture_path,
        field_shadow_use_correction_taxonomy=use_correction_taxonomy,
    )

    new_rows = _iter_new_envelopes(inbox_path, next_line_index=next_line_index)
    if max_events is not None:
        new_rows = new_rows[: max(0, int(max_events))]

    processed_rows: list[dict[str, Any]] = []
    for line_index, envelope in new_rows:
        user_id = str(envelope.get("user_id", "user-1"))
        session_id = envelope.get("session_id")
        metadata = dict(envelope.get("metadata", {}))
        observed_event = ObservedEvent.from_dict(dict(envelope["event"]))

        decision = router.route(
            observed_event,
            spine,
            user_id=user_id,
            source_session_id=session_id,
            capture_metadata={**metadata, "source": "runtime_event_flow", "inbox_line_index": line_index},
        )
        mutation = spine.apply_operation(
            user_id=user_id,
            operation=decision.operation,
            observed_event=observed_event,
            source_session_id=session_id,
        )
        processed_row = {
            "schema_version": RUNTIME_FLOW_SCHEMA_VERSION,
            "processed_at_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "inbox_line_index": line_index,
            "user_id": user_id,
            "session_id": session_id,
            "event_id": observed_event.event_id,
            "event_type": observed_event.event_type,
            "operation": decision.operation,
            "route_reason": decision.reason,
            "provisional_operation": decision.provisional_operation,
            "signal_agrees": decision.signal_agrees,
            "metadata": metadata,
            "post_snapshot": mutation["snapshot"],
        }
        _append_jsonl(decisions_path, processed_row)
        processed_rows.append(processed_row)
        next_line_index = line_index + 1
        processed_event_count += 1

    spine.save()
    cursor_payload = {
        "next_line_index": next_line_index,
        "processed_event_count": processed_event_count,
        "updated_at_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    }
    _save_cursor(cursor_path, cursor_payload)

    return {
        "schema_version": RUNTIME_FLOW_SCHEMA_VERSION,
        "timestamp_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "inbox_path": str(inbox_path),
        "state_dir": str(state_dir),
        "decisions_path": str(decisions_path),
        "field_shadow_capture_path": str(field_shadow_capture_path),
        "processed_this_run": len(processed_rows),
        "processed_event_count": processed_event_count,
        "next_line_index": next_line_index,
        "use_correction_taxonomy": use_correction_taxonomy,
    }


def serve_runtime_inbox(
    *,
    inbox_path: Path = DEFAULT_RUNTIME_INBOX_PATH,
    state_dir: Path = DEFAULT_RUNTIME_STATE_DIR,
    decisions_path: Path = DEFAULT_RUNTIME_DECISIONS_PATH,
    field_shadow_capture_path: Path = DEFAULT_FIELD_SHADOW_CAPTURE_PATH,
    poll_seconds: float = 2.0,
    use_correction_taxonomy: bool = True,
    max_loops: int | None = None,
) -> dict[str, Any]:
    loops = 0
    last_summary: dict[str, Any] = {}
    while True:
        last_summary = process_runtime_inbox(
            inbox_path=inbox_path,
            state_dir=state_dir,
            decisions_path=decisions_path,
            field_shadow_capture_path=field_shadow_capture_path,
            use_correction_taxonomy=use_correction_taxonomy,
        )
        loops += 1
        if max_loops is not None and loops >= max_loops:
            break
        time.sleep(float(poll_seconds))
    return last_summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the live Phoenix runtime inbox with field-shadow capture")
    parser.add_argument("--inbox-path", default=str(DEFAULT_RUNTIME_INBOX_PATH))
    parser.add_argument("--state-dir", default=str(DEFAULT_RUNTIME_STATE_DIR))
    parser.add_argument("--decisions-path", default=str(DEFAULT_RUNTIME_DECISIONS_PATH))
    parser.add_argument("--field-shadow-capture-path", default=str(DEFAULT_FIELD_SHADOW_CAPTURE_PATH))
    parser.add_argument("--poll-seconds", type=float, default=2.0)
    parser.add_argument("--max-events", type=int, default=None)
    parser.add_argument("--max-loops", type=int, default=None)
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--disable-correction-taxonomy", action="store_true")
    args = parser.parse_args()

    kwargs = {
        "inbox_path": Path(args.inbox_path),
        "state_dir": Path(args.state_dir),
        "decisions_path": Path(args.decisions_path),
        "field_shadow_capture_path": Path(args.field_shadow_capture_path),
        "use_correction_taxonomy": not args.disable_correction_taxonomy,
    }
    if args.serve:
        serve_runtime_inbox(
            poll_seconds=float(args.poll_seconds),
            max_loops=args.max_loops,
            **kwargs,
        )
    else:
        process_runtime_inbox(max_events=args.max_events, **kwargs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
