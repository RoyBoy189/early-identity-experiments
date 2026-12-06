from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable

from .claude_traffic_bridge import DEFAULT_EXTRACTOR_PROFILE, build_fallback_observed_event
from .runtime_producer_client import post_observed_event_to_producer

DEFAULT_CLAUDE_LOG_ROOT = Path(r"C:\Users\roypo\.claude\projects\c--Users-roypo-OneDrive-Desktop-IdenityExperiments")
DEFAULT_REPLAY_LOG_DIR = Path("logs") / "phoenix_claude_log_replay_v1"
_GENERIC_ACKS = {
    "yes",
    "no",
    "ok",
    "okay",
    "thanks",
    "thank you",
    "continue",
    "go on",
    "sounds good",
}


@dataclass(frozen=True)
class ClaudeUserTurn:
    source_file: Path
    session_id: str
    line_index: int
    row_uuid: str | None
    prompt_id: str | None
    timestamp: str | None
    raw_text: str


def _iter_top_level_session_logs(root: Path) -> Iterable[Path]:
    for path in sorted(root.glob("*.jsonl"), key=lambda item: (item.stat().st_mtime, item.name)):
        if path.is_file():
            yield path


def _extract_message_text(message: Any) -> str:
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if not isinstance(content, list):
        return ""
    parts: list[str] = []
    for item in content:
        if isinstance(item, dict) and item.get("type") == "text":
            text = item.get("text", "")
            if isinstance(text, str) and text:
                parts.append(text)
    return "\n".join(parts).strip()


def _strip_prefixed_closed_wrappers(text: str) -> str:
    current = text.lstrip()
    pattern = re.compile(r"^(<([a-zA-Z0-9_:-]+)>.*?</\2>\s*)+", flags=re.DOTALL)
    while True:
        match = pattern.match(current)
        if not match:
            return current.strip()
        trimmed = current[match.end() :].strip()
        if not trimmed:
            return ""
        current = trimmed


def normalize_claude_user_text(raw_text: str) -> tuple[str | None, str | None]:
    text = raw_text.strip()
    if not text:
        return None, "empty"

    stripped = _strip_prefixed_closed_wrappers(text)
    if stripped:
        text = stripped

    lowered = text.lower().strip()
    if not lowered:
        return None, "empty_after_wrapper_strip"

    if lowered.startswith("<ide_selection>") and len(text) > 5000:
        return None, "huge_ide_selection_dump"

    if lowered.startswith("<ide_selection>") and "</ide_selection>" not in lowered:
        return None, "raw_ide_selection_dump"

    if lowered.startswith("<") and lowered.endswith(">") and "\n" not in lowered:
        return None, "wrapper_only"

    token_count = len(re.findall(r"\S+", lowered))
    if token_count <= 2 and lowered in _GENERIC_ACKS:
        return None, "generic_short_ack"

    if len(text) > 12000:
        return None, "oversized_user_turn"

    return text, None


def iter_claude_user_turns(root: Path) -> Iterable[ClaudeUserTurn]:
    for source_file in _iter_top_level_session_logs(root):
        with source_file.open("r", encoding="utf-8", errors="replace") as handle:
            for line_index, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if row.get("type") != "user":
                    continue
                raw_text = _extract_message_text(row.get("message"))
                if not raw_text:
                    continue
                yield ClaudeUserTurn(
                    source_file=source_file,
                    session_id=str(row.get("sessionId") or source_file.stem),
                    line_index=line_index,
                    row_uuid=row.get("uuid"),
                    prompt_id=row.get("promptId"),
                    timestamp=row.get("timestamp"),
                    raw_text=raw_text,
                )


def replay_claude_logs_to_producer(
    *,
    root: Path = DEFAULT_CLAUDE_LOG_ROOT,
    producer_url: str = "http://127.0.0.1:8091/api/observed-event",
    max_events: int = 100,
    log_dir: Path = DEFAULT_REPLAY_LOG_DIR,
    poster: Callable[..., dict[str, Any]] = post_observed_event_to_producer,
    user_id: str = "claude_log_replay_user",
    extractor_profile: str = DEFAULT_EXTRACTOR_PROFILE,
) -> dict[str, Any]:
    log_dir.mkdir(parents=True, exist_ok=True)
    replayed_path = log_dir / "replayed_events.jsonl"
    skipped_path = log_dir / "skipped_turns.jsonl"

    accepted = 0
    skipped = 0
    scanned = 0
    by_skip_reason: dict[str, int] = {}
    by_event_type: dict[str, int] = {}

    for turn_index, turn in enumerate(iter_claude_user_turns(root), start=0):
        scanned += 1
        normalized_text, skip_reason = normalize_claude_user_text(turn.raw_text)
        if normalized_text is None:
            skipped += 1
            by_skip_reason[skip_reason or "unknown"] = by_skip_reason.get(skip_reason or "unknown", 0) + 1
            with skipped_path.open("a", encoding="utf-8") as handle:
                handle.write(
                    json.dumps(
                        {
                            "session_id": turn.session_id,
                            "source_file": str(turn.source_file),
                            "line_index": turn.line_index,
                            "timestamp": turn.timestamp,
                            "skip_reason": skip_reason,
                            "raw_excerpt": turn.raw_text[:500],
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
            continue

        stable_event_id = f"claude_log:{turn.session_id}:{turn.line_index}:{turn.row_uuid or turn.prompt_id or turn_index}"
        event = build_fallback_observed_event(
            user_message=normalized_text,
            session_id=turn.session_id,
            turn_index=turn_index,
            source_turn_id=turn.row_uuid or turn.prompt_id or f"user_line_{turn.line_index}",
            event_id=stable_event_id,
            extractor_profile=extractor_profile,
        )
        poster(
            producer_url=producer_url,
            user_id=user_id,
            session_id=turn.session_id,
            event_payload=event.to_dict(),
            metadata={
                "source": "claude_session_log_replay",
                "source_file": str(turn.source_file),
                "source_line_index": turn.line_index,
                "source_timestamp": turn.timestamp,
                "raw_uuid": turn.row_uuid,
                "raw_prompt_id": turn.prompt_id,
                "raw_excerpt": normalized_text[:300],
            },
            timeout_seconds=3.0,
        )
        accepted += 1
        by_event_type[event.event_type] = by_event_type.get(event.event_type, 0) + 1
        with replayed_path.open("a", encoding="utf-8") as handle:
            handle.write(
                json.dumps(
                    {
                        "session_id": turn.session_id,
                        "source_file": str(turn.source_file),
                        "line_index": turn.line_index,
                        "timestamp": turn.timestamp,
                        "normalized_text": normalized_text,
                        "event": event.to_dict(),
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
        if accepted >= max_events:
            break

    summary = {
        "root": str(root),
        "producer_url": producer_url,
        "max_events": max_events,
        "extractor_profile": extractor_profile,
        "accepted_event_count": accepted,
        "skipped_turn_count": skipped,
        "scanned_user_turn_count": scanned,
        "by_skip_reason": by_skip_reason,
        "by_event_type": by_event_type,
        "replayed_events_path": str(replayed_path),
        "skipped_turns_path": str(skipped_path),
    }
    (log_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Replay historical Claude session logs into the Phoenix producer")
    parser.add_argument("--root", default=str(DEFAULT_CLAUDE_LOG_ROOT))
    parser.add_argument("--producer-url", default="http://127.0.0.1:8091/api/observed-event")
    parser.add_argument("--max-events", type=int, default=100)
    parser.add_argument("--log-dir", default=str(DEFAULT_REPLAY_LOG_DIR))
    parser.add_argument("--user-id", default="claude_log_replay_user")
    parser.add_argument("--extractor-profile", default=DEFAULT_EXTRACTOR_PROFILE)
    args = parser.parse_args()

    summary = replay_claude_logs_to_producer(
        root=Path(args.root),
        producer_url=args.producer_url,
        max_events=int(args.max_events),
        log_dir=Path(args.log_dir),
        user_id=args.user_id,
        extractor_profile=str(args.extractor_profile),
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
