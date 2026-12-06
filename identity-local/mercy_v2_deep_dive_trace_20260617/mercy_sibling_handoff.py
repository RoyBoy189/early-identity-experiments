"""Parent-mediated sibling handoff utilities for Mercy v2 experiments.

This is an experiment scaffold, not a live runtime authority. Builders never
receive raw sibling chat through this module. They receive only parent-approved
typed handoff records.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping

HANDOFF_INTERFACE_CONTRACT = "interface_contract"
HANDOFF_ARTIFACT_SUMMARY = "artifact_summary"
HANDOFF_BLOCKER = "blocker"
HANDOFF_ASSUMPTION = "assumption"
HANDOFF_QUESTION_FOR_PARENT = "question_for_parent"

ALLOWED_HANDOFF_TYPES = {
    HANDOFF_INTERFACE_CONTRACT,
    HANDOFF_ARTIFACT_SUMMARY,
    HANDOFF_BLOCKER,
    HANDOFF_ASSUMPTION,
    HANDOFF_QUESTION_FOR_PARENT,
}

STATUS_APPROVED = "approved_for_child_scope"
STATUS_NEEDS_REVIEW = "needs_parent_review"
STATUS_REJECTED_UNSUPPORTED = "rejected_unsupported"
STATUS_BLOCKED_BY_CONTRADICTION = "blocked_by_contradiction"

ALLOWED_PARENT_STATUSES = {
    STATUS_APPROVED,
    STATUS_NEEDS_REVIEW,
    STATUS_REJECTED_UNSUPPORTED,
    STATUS_BLOCKED_BY_CONTRADICTION,
}

APPROVABLE_EVIDENCE_KINDS = {
    "parent_contract",
    "deterministic_witness",
    "observed_artifact",
    "declared_blocker",
}

MUTATING_CONTENT_KEYS = {
    "owned_paths",
    "depends_on",
    "required_artifacts",
    "required_outputs",
    "validation",
    "validation_criteria",
    "acceptance",
    "plan",
}


def _string_list(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item or "").strip()]


def _contains_mutating_key(value: Any) -> bool:
    if isinstance(value, Mapping):
        for key, item in value.items():
            if str(key) in MUTATING_CONTENT_KEYS:
                return True
            if _contains_mutating_key(item):
                return True
    if isinstance(value, list):
        return any(_contains_mutating_key(item) for item in value)
    return False


def _contains_key(value: Any, key_name: str) -> bool:
    if isinstance(value, Mapping):
        for key, item in value.items():
            if str(key) == key_name:
                return True
            if _contains_key(item, key_name):
                return True
    if isinstance(value, list):
        return any(_contains_key(item, key_name) for item in value)
    return False


@dataclass
class SiblingHandoff:
    handoff_id: str
    from_child_id: str
    intended_consumer_ids: List[str]
    handoff_type: str
    content: Dict[str, Any]
    referenced_paths: List[str] = field(default_factory=list)
    evidence_kind: str = ""
    parent_status: str = STATUS_NEEDS_REVIEW
    raw_sibling_text: str = ""

    @classmethod
    def from_dict(cls, row: Mapping[str, Any]) -> "SiblingHandoff":
        if not isinstance(row, Mapping):
            raise ValueError("handoff row must be an object")
        content = row.get("content")
        if not isinstance(content, Mapping):
            raise ValueError("handoff content must be an object")
        return cls(
            handoff_id=str(row.get("handoff_id", "") or "").strip(),
            from_child_id=str(row.get("from_child_id", "") or "").strip(),
            intended_consumer_ids=_string_list(row.get("intended_consumer_ids")),
            handoff_type=str(row.get("handoff_type", "") or "").strip(),
            content=dict(content),
            referenced_paths=_string_list(row.get("referenced_paths")),
            evidence_kind=str(row.get("evidence_kind", "") or "").strip(),
            parent_status=str(row.get("parent_status", "") or STATUS_NEEDS_REVIEW).strip(),
            raw_sibling_text=str(row.get("raw_sibling_text", "") or ""),
        )

    def as_dict(self, *, include_raw: bool = False) -> Dict[str, Any]:
        out = {
            "handoff_id": self.handoff_id,
            "from_child_id": self.from_child_id,
            "intended_consumer_ids": list(self.intended_consumer_ids),
            "handoff_type": self.handoff_type,
            "content": dict(self.content),
            "referenced_paths": list(self.referenced_paths),
            "evidence_kind": self.evidence_kind,
            "parent_status": self.parent_status,
        }
        if include_raw:
            out["raw_sibling_text"] = self.raw_sibling_text
        return out

    def as_child_scope_dict(self) -> Dict[str, Any]:
        """Record shape allowed into a dependent builder envelope."""

        return self.as_dict(include_raw=False)


def parent_filter_handoff(handoff: SiblingHandoff) -> SiblingHandoff:
    """Return a copy with parent_status assigned by deterministic policy."""

    status = STATUS_APPROVED
    if not handoff.handoff_id or not handoff.from_child_id or not handoff.intended_consumer_ids:
        status = STATUS_REJECTED_UNSUPPORTED
    elif handoff.handoff_type not in ALLOWED_HANDOFF_TYPES:
        status = STATUS_REJECTED_UNSUPPORTED
    elif _contains_mutating_key(handoff.content):
        status = STATUS_REJECTED_UNSUPPORTED
    elif _contains_key(handoff.content, "raw_sibling_text"):
        status = STATUS_REJECTED_UNSUPPORTED
    elif bool(handoff.content.get("contradicts_parent_contract", False)):
        status = STATUS_BLOCKED_BY_CONTRADICTION
    elif handoff.evidence_kind not in APPROVABLE_EVIDENCE_KINDS:
        status = STATUS_REJECTED_UNSUPPORTED
    elif handoff.handoff_type == HANDOFF_ASSUMPTION:
        # Assumptions can be useful, but not as child-visible authority.
        status = STATUS_NEEDS_REVIEW
    return SiblingHandoff(
        handoff_id=handoff.handoff_id,
        from_child_id=handoff.from_child_id,
        intended_consumer_ids=list(handoff.intended_consumer_ids),
        handoff_type=handoff.handoff_type,
        content=dict(handoff.content),
        referenced_paths=list(handoff.referenced_paths),
        evidence_kind=handoff.evidence_kind,
        parent_status=status,
        raw_sibling_text=handoff.raw_sibling_text,
    )


def parent_filter_handoffs(handoffs: Iterable[SiblingHandoff]) -> List[SiblingHandoff]:
    return [parent_filter_handoff(handoff) for handoff in handoffs]


def handoffs_for_child(handoffs: Iterable[SiblingHandoff], child_id: str) -> List[Dict[str, Any]]:
    child = str(child_id or "").strip()
    scoped: List[Dict[str, Any]] = []
    for handoff in handoffs:
        if handoff.parent_status != STATUS_APPROVED:
            continue
        if child not in handoff.intended_consumer_ids:
            continue
        scoped.append(handoff.as_child_scope_dict())
    return scoped


def render_child_scope_handoffs(handoffs: Iterable[SiblingHandoff], child_id: str) -> str:
    """Stable JSON block for a child prompt or report.

    The returned text never contains `raw_sibling_text`.
    """

    return json.dumps(handoffs_for_child(handoffs, child_id), sort_keys=True, indent=2)
