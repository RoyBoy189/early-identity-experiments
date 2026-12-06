#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from enum import Enum
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Dreams_Legacy.Legacy.legacy_supervisor import LegacySupervisor  # noqa: E402
from Dreams_Legacy.Legacy.parent_memory_spine import ParentMemorySpine  # noqa: E402
from Dreams_Legacy.Legacy.runtime_config import ExperimentConfig  # noqa: E402
from Dreams_Legacy.Legacy.thin_hybrid_runtime import ThinHybridRuntime  # noqa: E402


def _build_supervisor(args: argparse.Namespace) -> LegacySupervisor:
    runtime = ThinHybridRuntime(
        ParentMemorySpine(
            storage_path=Path(args.spine_path) if getattr(args, "spine_path", "") else None,
            autosave=True,
        )
    )
    child_config = ExperimentConfig(
        api_key=getattr(args, "api_key", ""),
        provider=getattr(args, "provider", "anthropic"),
        model=getattr(args, "model", "claude-sonnet-4-20250514"),
        api_base=getattr(args, "api_base", ""),
        verbose=False,
    )
    return LegacySupervisor(
        runtime=runtime,
        child_config=child_config,
        audit_path=Path(args.audit_path),
    )


def _jsonify(value):
    if isinstance(value, Enum):
        return value.value
    if hasattr(value, "__dataclass_fields__"):
        return {key: _jsonify(getattr(value, key)) for key in value.__dataclass_fields__}
    if isinstance(value, dict):
        return {str(key): _jsonify(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonify(item) for item in value]
    return value


def _print(payload: object) -> int:
    print(json.dumps(_jsonify(payload), indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Legacy operator CLI")
    parser.add_argument("--audit-path", required=True)
    parser.add_argument("--spine-path", default="")
    parser.add_argument("--provider", default="anthropic")
    parser.add_argument("--model", default="claude-sonnet-4-20250514")
    parser.add_argument("--api-key", default="")
    parser.add_argument("--api-base", default="")
    subparsers = parser.add_subparsers(dest="command", required=True)

    pending = subparsers.add_parser("pending", help="List pending approvals")
    pending.add_argument("--user-id", default="")

    approve = subparsers.add_parser("approve", help="Approve a pending proposal")
    approve.add_argument("proposal_id")
    approve.add_argument("--note", default="")

    reject = subparsers.add_parser("reject", help="Reject a pending proposal")
    reject.add_argument("proposal_id")
    reject.add_argument("--note", default="")

    summary = subparsers.add_parser("summary", help="Show audit summary counts")

    dream = subparsers.add_parser("dream", help="Run Dream once if due")
    dream.add_argument("--user-id", required=True)

    conflicts = subparsers.add_parser("conflicts", help="List unresolved conflicts for a user")
    conflicts.add_argument("--user-id", required=True)

    churn = subparsers.add_parser("churn", help="Show churn report for a user")
    churn.add_argument("--user-id", required=True)
    churn.add_argument("--key", default="")

    correct = subparsers.add_parser("promote-correction", help="Promote a user correction into durable memory")
    correct.add_argument("--user-id", required=True)
    correct.add_argument("--key", required=True)
    correct.add_argument("--value", required=True)
    correct.add_argument("--previous-value", default="")
    correct.add_argument("--note", default="")
    correct.add_argument("--session-id", default="")

    args = parser.parse_args()
    supervisor = _build_supervisor(args)

    if args.command == "pending":
        return _print(supervisor.list_pending_approvals(user_id=args.user_id or None))
    if args.command == "approve":
        record = supervisor.resolve_pending_approval(
            args.proposal_id,
            approved=True,
            note=args.note,
        )
        return _print({"approved": True, "record": record})
    if args.command == "reject":
        supervisor.resolve_pending_approval(
            args.proposal_id,
            approved=False,
            note=args.note,
        )
        return _print({"approved": False, "proposal_id": args.proposal_id})
    if args.command == "summary":
        return _print(supervisor.audit.summary())
    if args.command == "dream":
        result = supervisor.run_dream_if_due(user_id=args.user_id)
        return _print(
            {
                "executed": result.executed,
                "summary": result.summary,
                "skipped_reason": result.skipped_reason,
                "commit_result": {
                    "committed_item_ids": list(result.commit_result.committed_item_ids),
                    "suppressed_candidate_ids": list(result.commit_result.suppressed_candidate_ids),
                    "suppression_reasons": dict(result.commit_result.suppression_reasons),
                },
                "summary_binding_item_id": result.summary_binding_item_id,
                "summary_binding_text": result.summary_binding_text,
            }
        )
    if args.command == "conflicts":
        return _print(supervisor.list_unresolved_conflicts(user_id=args.user_id))
    if args.command == "churn":
        return _print(
            supervisor.memory_spine.get_churn_report(
                args.user_id,
                key=args.key or None,
            )
        )
    if args.command == "promote-correction":
        result = supervisor.promote_user_correction(
            user_id=args.user_id,
            key=args.key,
            corrected_value=args.value,
            previous_value=args.previous_value or None,
            note=args.note,
            session_id=args.session_id or None,
        )
        return _print(result)
    raise SystemExit(f"Unsupported command: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
