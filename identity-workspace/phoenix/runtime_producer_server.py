from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
import uvicorn

from .field_shadow_capture import DEFAULT_CAPTURE_PATH as DEFAULT_FIELD_SHADOW_CAPTURE_PATH
from .runtime_event_enqueue import enqueue_event_from_payload
from .runtime_event_flow import (
    DEFAULT_RUNTIME_DECISIONS_PATH,
    DEFAULT_RUNTIME_INBOX_PATH,
    DEFAULT_RUNTIME_STATE_DIR,
)
from .types import ObservedEvent


def _count_jsonl_lines(path: Path) -> int:
    if not path.exists():
        return 0
    with path.open("r", encoding="utf-8") as handle:
        return sum(1 for line in handle if line.strip())


def _load_runtime_cursor(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"next_line_index": 0, "processed_event_count": 0}
    return json.loads(path.read_text(encoding="utf-8"))


class ObservedEventEnvelopeRequest(BaseModel):
    user_id: str
    session_id: str | None = None
    event: dict[str, Any]
    metadata: dict[str, Any] = Field(default_factory=dict)


class ObservedEventBatchRequest(BaseModel):
    rows: list[ObservedEventEnvelopeRequest]


def build_runtime_producer_app(
    *,
    inbox_path: Path = DEFAULT_RUNTIME_INBOX_PATH,
    state_dir: Path = DEFAULT_RUNTIME_STATE_DIR,
    decisions_path: Path = DEFAULT_RUNTIME_DECISIONS_PATH,
    field_shadow_capture_path: Path = DEFAULT_FIELD_SHADOW_CAPTURE_PATH,
) -> FastAPI:
    app = FastAPI(title="Phoenix Runtime Producer", version="0.1.0")

    @app.get("/api/status")
    def status() -> dict[str, Any]:
        cursor = _load_runtime_cursor(state_dir / "runtime_cursor.json")
        return {
            "inbox_path": str(inbox_path),
            "state_dir": str(state_dir),
            "decisions_path": str(decisions_path),
            "field_shadow_capture_path": str(field_shadow_capture_path),
            "queued_event_count": _count_jsonl_lines(inbox_path),
            "processed_event_count": int(cursor.get("processed_event_count", 0)),
            "captured_field_shadow_event_count": _count_jsonl_lines(field_shadow_capture_path),
            "runtime_decision_count": _count_jsonl_lines(decisions_path),
        }

    @app.post("/api/observed-event")
    def produce_observed_event(req: ObservedEventEnvelopeRequest) -> dict[str, Any]:
        try:
            ObservedEvent.from_dict(dict(req.event))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid ObservedEvent payload: {exc}") from exc

        envelope = enqueue_event_from_payload(
            event_payload=dict(req.event),
            user_id=req.user_id,
            session_id=req.session_id,
            metadata=dict(req.metadata),
            inbox_path=inbox_path,
        )
        return {
            "accepted": True,
            "queued_event_count": _count_jsonl_lines(inbox_path),
            "event_id": envelope["event"].get("event_id"),
        }

    @app.post("/api/observed-events/batch")
    def produce_observed_event_batch(req: ObservedEventBatchRequest) -> dict[str, Any]:
        accepted_count = 0
        accepted_event_ids: list[str | None] = []
        for row in req.rows:
            try:
                ObservedEvent.from_dict(dict(row.event))
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"Invalid ObservedEvent payload in batch: {exc}") from exc
            envelope = enqueue_event_from_payload(
                event_payload=dict(row.event),
                user_id=row.user_id,
                session_id=row.session_id,
                metadata=dict(row.metadata),
                inbox_path=inbox_path,
            )
            accepted_count += 1
            accepted_event_ids.append(envelope["event"].get("event_id"))
        return {
            "accepted": True,
            "accepted_count": accepted_count,
            "accepted_event_ids": accepted_event_ids,
            "queued_event_count": _count_jsonl_lines(inbox_path),
        }

    return app


def main() -> int:
    parser = argparse.ArgumentParser(description="Serve the Phoenix runtime ObservedEvent producer API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8091)
    parser.add_argument("--inbox-path", default=str(DEFAULT_RUNTIME_INBOX_PATH))
    parser.add_argument("--state-dir", default=str(DEFAULT_RUNTIME_STATE_DIR))
    parser.add_argument("--decisions-path", default=str(DEFAULT_RUNTIME_DECISIONS_PATH))
    parser.add_argument("--field-shadow-capture-path", default=str(DEFAULT_FIELD_SHADOW_CAPTURE_PATH))
    args = parser.parse_args()

    app = build_runtime_producer_app(
        inbox_path=Path(args.inbox_path),
        state_dir=Path(args.state_dir),
        decisions_path=Path(args.decisions_path),
        field_shadow_capture_path=Path(args.field_shadow_capture_path),
    )
    uvicorn.run(app, host=args.host, port=int(args.port))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
