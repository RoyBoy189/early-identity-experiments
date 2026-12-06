from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .runtime_event_flow import DEFAULT_RUNTIME_INBOX_PATH, append_runtime_event_envelope
from .types import ObservedEvent


def enqueue_event_from_payload(
    *,
    event_payload: dict[str, Any],
    user_id: str,
    session_id: str | None = None,
    metadata: dict[str, Any] | None = None,
    inbox_path: Path = DEFAULT_RUNTIME_INBOX_PATH,
) -> dict[str, Any]:
    event = ObservedEvent.from_dict(dict(event_payload))
    return append_runtime_event_envelope(
        inbox_path,
        user_id=user_id,
        session_id=session_id,
        event=event,
        metadata=metadata,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Append one structured ObservedEvent envelope to the live Phoenix runtime inbox")
    parser.add_argument("--event-json-path", required=True, help="Path to a JSON file containing an ObservedEvent payload")
    parser.add_argument("--user-id", required=True)
    parser.add_argument("--session-id", default=None)
    parser.add_argument("--metadata-json", default="{}")
    parser.add_argument("--inbox-path", default=str(DEFAULT_RUNTIME_INBOX_PATH))
    args = parser.parse_args()

    event_payload = json.loads(Path(args.event_json_path).read_text(encoding="utf-8"))
    metadata = json.loads(str(args.metadata_json))
    enqueue_event_from_payload(
        event_payload=event_payload,
        user_id=str(args.user_id),
        session_id=args.session_id,
        metadata=metadata,
        inbox_path=Path(args.inbox_path),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
