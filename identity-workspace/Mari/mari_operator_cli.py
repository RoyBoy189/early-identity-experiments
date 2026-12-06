#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Mari.parent_memory_spine import ParentMemorySpine  # noqa: E402


def _print_json(payload: object) -> int:
    print(json.dumps(payload, indent=2))
    return 0


def _print_memory_text(summary: dict) -> int:
    print(f"User: {summary['user_id']}")
    print(f"Storage: {summary['storage_path'] or '(in-memory)'}")
    print(
        "Counts: "
        f"active={summary['counts']['active']} "
        f"needs_check={summary['counts']['needs_check']} "
        f"superseded={summary['counts']['superseded']} "
        f"retracted={summary['counts']['retracted']} "
        f"session_summaries={summary['counts']['session_summaries']}"
    )

    def _section(title: str, items: list[dict]) -> None:
        print(f"\n{title}:")
        if not items:
            print("  (none)")
            return
        for item in items:
            print(f"  - {item['key']} [{item['privacy']}] = {item['value']}")

    _section("Active", summary["active"])
    _section("Needs Check", summary["needs_check"])
    _section("Superseded", summary["superseded"])
    _section("Retracted", summary["retracted"])

    print("\nRecent Session Summaries:")
    if not summary["recent_session_summaries"]:
        print("  (none)")
    else:
        for item in summary["recent_session_summaries"]:
            print(f"  - {item['key']} [{item['privacy']}] = {item['value']}")

    if summary["last_io_warning"]:
        print(f"\nLast I/O Warning: {summary['last_io_warning']}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Mari operator CLI")
    parser.add_argument("--spine-path", required=True)
    parser.add_argument("--format", choices=("json", "text"), default="text")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("users", help="List user ids present in the spine")

    memory = subparsers.add_parser("memory", help="Show memory summary for a user")
    memory.add_argument("--user-id", required=True)
    memory.add_argument("--session-summary-limit", type=int, default=5)

    args = parser.parse_args()
    spine = ParentMemorySpine(storage_path=Path(args.spine_path), autosave=False)

    if args.command == "users":
        payload = {"users": spine.list_user_ids(), "storage_path": str(Path(args.spine_path))}
        return _print_json(payload)
    if args.command == "memory":
        summary = spine.get_operator_memory_summary(
            args.user_id,
            session_summary_limit=max(1, args.session_summary_limit),
        )
        if args.format == "json":
            return _print_json(summary)
        return _print_memory_text(summary)
    raise SystemExit(f"Unsupported command: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
