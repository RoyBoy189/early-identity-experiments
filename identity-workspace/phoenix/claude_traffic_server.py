from __future__ import annotations

import argparse
import json
import os
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import uvicorn

from src.backends import AnthropicBackend, LLMBackend

from .claude_traffic_bridge import CHAT_SYSTEM_PROMPT, extract_observed_event_via_claude
from .runtime_producer_client import post_observed_event_to_producer

DEFAULT_LOG_DIR = Path("logs") / "phoenix_claude_traffic_v1"


@dataclass
class ClaudeTrafficSession:
    session_id: str
    user_id: str
    history: list[dict[str, str]] = field(default_factory=list)
    turn_index: int = 0


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None
    user_id: str = "claude_traffic_user"


class ChatResponse(BaseModel):
    response: str
    session_id: str
    turn_index: int
    event_id: str
    extracted_event_type: str
    producer_posted: bool


class NewSessionRequest(BaseModel):
    user_id: str = "claude_traffic_user"


def _append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False) + "\n")


def _count_jsonl_lines(path: Path) -> int:
    if not path.exists():
        return 0
    with path.open("r", encoding="utf-8") as handle:
        return sum(1 for line in handle if line.strip())


def _new_session_id() -> str:
    return f"claude_traffic_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"


def build_claude_traffic_app(
    *,
    chat_backend: LLMBackend,
    extract_backend: LLMBackend | None = None,
    producer_enabled: bool = True,
    producer_url: str = "http://127.0.0.1:8091/api/observed-event",
    log_dir: Path = DEFAULT_LOG_DIR,
    producer_poster: Callable[..., dict[str, Any]] = post_observed_event_to_producer,
) -> FastAPI:
    app = FastAPI(title="Phoenix Claude Traffic", version="0.1.0")
    extract_backend = extract_backend or chat_backend
    sessions: dict[str, ClaudeTrafficSession] = {}

    def get_or_create_session(session_id: str | None, user_id: str) -> ClaudeTrafficSession:
        if session_id and session_id in sessions:
            return sessions[session_id]
        new_id = session_id or _new_session_id()
        session = ClaudeTrafficSession(session_id=new_id, user_id=user_id)
        sessions[new_id] = session
        return session

    @app.get("/api/status")
    def status() -> dict[str, Any]:
        events_path = log_dir / "events.jsonl"
        chats_path = log_dir / "chat_turns.jsonl"
        return {
            "active_session_count": len(sessions),
            "producer_enabled": producer_enabled,
            "producer_url": producer_url,
            "log_dir": str(log_dir),
            "captured_chat_turn_count": _count_jsonl_lines(chats_path),
            "captured_event_count": _count_jsonl_lines(events_path),
            "chat_backend_available": bool(getattr(chat_backend, "is_available", False)),
            "extract_backend_available": bool(getattr(extract_backend, "is_available", False)),
        }

    @app.post("/api/session/new")
    def new_session(req: NewSessionRequest) -> dict[str, Any]:
        session = get_or_create_session(None, req.user_id)
        return {"session_id": session.session_id, "user_id": session.user_id}

    @app.post("/api/chat", response_model=ChatResponse)
    def chat(req: ChatRequest) -> ChatResponse:
        if not getattr(chat_backend, "is_available", False):
            raise HTTPException(status_code=503, detail="Claude backend is not available")
        message = req.message.strip()
        if not message:
            raise HTTPException(status_code=400, detail="Empty message")

        session = get_or_create_session(req.session_id, req.user_id)
        turn_index = session.turn_index
        try:
            response_text = chat_backend.chat(
                system=CHAT_SYSTEM_PROMPT,
                messages=session.history + [{"role": "user", "content": message}],
                max_tokens=700,
                temperature=0.4,
                timeout=60.0,
            )
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Claude chat error: {exc}") from exc

        observed_event = extract_observed_event_via_claude(
            backend=extract_backend,
            user_message=message,
            session_id=session.session_id,
            turn_index=turn_index,
        )
        producer_posted = False
        producer_error: str | None = None
        if producer_enabled and producer_url:
            try:
                producer_poster(
                    producer_url=producer_url,
                    user_id=session.user_id,
                    session_id=session.session_id,
                    event_payload=observed_event.to_dict(),
                    metadata={
                        "source": "claude_traffic_server",
                        "turn_index": turn_index,
                        "assistant_response_excerpt": response_text[:300],
                    },
                    timeout_seconds=3.0,
                )
                producer_posted = True
            except Exception as exc:
                producer_error = f"{type(exc).__name__}:{exc}"

        session.history.append({"role": "user", "content": message})
        session.history.append({"role": "assistant", "content": response_text})
        session.turn_index += 1

        _append_jsonl(
            log_dir / "events.jsonl",
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "session_id": session.session_id,
                "user_id": session.user_id,
                "turn_index": turn_index,
                "event": observed_event.to_dict(),
                "producer_posted": producer_posted,
                "producer_error": producer_error,
            },
        )
        _append_jsonl(
            log_dir / "chat_turns.jsonl",
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "session_id": session.session_id,
                "user_id": session.user_id,
                "turn_index": turn_index,
                "message": message,
                "response": response_text,
                "event_type": observed_event.event_type,
                "producer_posted": producer_posted,
                "producer_error": producer_error,
            },
        )

        return ChatResponse(
            response=response_text,
            session_id=session.session_id,
            turn_index=turn_index,
            event_id=str(observed_event.event_id),
            extracted_event_type=observed_event.event_type,
            producer_posted=producer_posted,
        )

    return app


def main() -> int:
    parser = argparse.ArgumentParser(description="Serve a thin Claude-only traffic route for Phoenix field shadow")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8092)
    parser.add_argument("--anthropic-api-key", default=os.getenv("ANTHROPIC_API_KEY", ""))
    parser.add_argument("--model", default=os.getenv("PHOENIX_CLAUDE_TRAFFIC_MODEL", "claude-sonnet-4-20250514"))
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    parser.add_argument("--producer-enabled", action="store_true")
    parser.add_argument("--producer-url", default=os.getenv("PHOENIX_RUNTIME_PRODUCER_URL", "http://127.0.0.1:8091/api/observed-event"))
    args = parser.parse_args()

    backend = AnthropicBackend(api_key=args.anthropic_api_key, model=args.model)
    app = build_claude_traffic_app(
        chat_backend=backend,
        producer_enabled=bool(args.producer_enabled),
        producer_url=args.producer_url,
        log_dir=Path(args.log_dir),
    )
    uvicorn.run(app, host=args.host, port=int(args.port))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

