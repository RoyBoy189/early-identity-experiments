from __future__ import annotations

import json
import time
from dataclasses import asdict
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from .legacy_commit import LegacyCommitResult
from .legacy_dream_service import DreamRunResult
from .legacy_policy import PolicyEvaluationResult
from .legacy_types import ActionProposal, ExecutionRecord, LegacyEvent


def _jsonify(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if hasattr(value, "__dataclass_fields__"):
        return _jsonify(asdict(value))
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): _jsonify(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonify(item) for item in value]
    return value


class LegacyAuditStore:
    def __init__(self, storage_path: Optional[Path] = None, autosave: bool = True) -> None:
        self.storage_path = Path(storage_path) if storage_path else None
        self.autosave = autosave
        self._state: dict[str, list[dict[str, Any]]] = {
            "events": [],
            "proposals": [],
            "executions": [],
            "commit_records": [],
            "dream_runs": [],
            "pending_approvals": [],
            "operator_actions": [],
        }
        if self.storage_path and self.storage_path.exists():
            self.load()

    def load(self) -> None:
        if not self.storage_path or not self.storage_path.exists():
            return
        payload = json.loads(self.storage_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError(f"Invalid Legacy audit payload: {self.storage_path}")
        for key in self._state:
            value = payload.get(key, [])
            self._state[key] = list(value) if isinstance(value, list) else []

    def save(self) -> None:
        if not self.storage_path:
            return
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.storage_path.with_suffix(f"{self.storage_path.suffix}.tmp")
        temp_path.write_text(json.dumps(self._state, indent=2), encoding="utf-8")
        last_error: Optional[Exception] = None
        for attempt in range(4):
            try:
                temp_path.replace(self.storage_path)
                return
            except PermissionError as exc:
                last_error = exc
                time.sleep(0.1 * (attempt + 1))

        try:
            self.storage_path.write_text(json.dumps(self._state, indent=2), encoding="utf-8")
            temp_path.unlink(missing_ok=True)
            return
        except PermissionError:
            if last_error is not None:
                raise last_error
            raise

    def _autosave(self) -> None:
        if self.autosave:
            self.save()

    def record_event(self, event: LegacyEvent) -> None:
        self._state["events"].append(_jsonify(event))
        self._autosave()

    def record_proposal(
        self,
        proposal: ActionProposal,
        policy_result: PolicyEvaluationResult,
        *,
        event_id: Optional[str] = None,
    ) -> None:
        self._state["proposals"].append(
            {
                "event_id": event_id or proposal.goal.source_event_id,
                "proposal": _jsonify(proposal),
                "policy_result": _jsonify(policy_result),
            }
        )
        self._autosave()

    def record_execution(self, record: ExecutionRecord) -> None:
        self._state["executions"].append(_jsonify(record))
        self._autosave()

    def record_commit(
        self,
        *,
        event_id: str,
        candidate_ids: list[str],
        result: LegacyCommitResult,
    ) -> None:
        self._state["commit_records"].append(
            {
                "event_id": event_id,
                "candidate_ids": list(candidate_ids),
                "result": _jsonify(result),
            }
        )
        self._autosave()

    def record_dream_run(
        self,
        *,
        user_id: str,
        trigger_event_id: Optional[str],
        result: DreamRunResult,
    ) -> None:
        self._state["dream_runs"].append(
            {
                "user_id": user_id,
                "trigger_event_id": trigger_event_id,
                "result": _jsonify(result),
            }
        )
        self._autosave()

    def add_pending_approval(
        self,
        proposal: ActionProposal,
        policy_result: PolicyEvaluationResult,
    ) -> bool:
        existing = next(
            (
                item
                for item in self._state["pending_approvals"]
                if (
                    item.get("proposal", {}).get("proposal_id") == proposal.proposal_id
                    or (
                        item.get("proposal", {}).get("dedupe_key") == proposal.dedupe_key
                        and item.get("proposal", {}).get("goal", {}).get("user_id") == proposal.goal.user_id
                    )
                )
                and item.get("status") == "pending"
            ),
            None,
        )
        if existing is not None:
            return False
        self._state["pending_approvals"].append(
            {
                "proposal": _jsonify(proposal),
                "policy_result": _jsonify(policy_result),
                "status": "pending",
            }
        )
        self._autosave()
        return True

    def has_pending_approval(self, *, dedupe_key: str, user_id: Optional[str] = None) -> bool:
        return any(
            item.get("status") == "pending"
            and item.get("proposal", {}).get("dedupe_key") == dedupe_key
            and (user_id is None or item.get("proposal", {}).get("goal", {}).get("user_id") == user_id)
            for item in self._state["pending_approvals"]
        )

    def resolve_pending_approval(self, proposal_id: str, *, approved: bool, note: str = "") -> Optional[dict[str, Any]]:
        for item in self._state["pending_approvals"]:
            if item.get("proposal", {}).get("proposal_id") != proposal_id:
                continue
            if item.get("status") != "pending":
                continue
            item["status"] = "approved" if approved else "rejected"
            item["resolution_note"] = note
            self._autosave()
            return item
        return None

    def list_pending_approvals(
        self,
        *,
        user_id: Optional[str] = None,
        unresolved_only: bool = True,
    ) -> list[dict[str, Any]]:
        items = self._state["pending_approvals"]
        if unresolved_only:
            items = [item for item in items if item.get("status") == "pending"]
        if user_id is not None:
            items = [
                item
                for item in items
                if item.get("proposal", {}).get("goal", {}).get("user_id") == user_id
            ]
        return [dict(item) for item in items]

    def record_operator_action(self, *, action: str, payload: dict[str, Any]) -> None:
        self._state["operator_actions"].append(
            {
                "action": action,
                "payload": _jsonify(payload),
            }
        )
        self._autosave()

    def to_dict(self) -> dict[str, list[dict[str, Any]]]:
        return {key: list(value) for key, value in self._state.items()}

    def summary(self) -> dict[str, int]:
        return {
            "events": len(self._state["events"]),
            "proposals": len(self._state["proposals"]),
            "executions": len(self._state["executions"]),
            "commit_records": len(self._state["commit_records"]),
            "dream_runs": len(self._state["dream_runs"]),
            "pending_approvals": len(self.list_pending_approvals(unresolved_only=True)),
            "operator_actions": len(self._state["operator_actions"]),
        }
