from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

from .parent_memory_spine import ParentMemoryPrivacy
from .runtime_controller import MemoryArbitrationActionType, RuntimeTaskSpec


FIELD_DIRECT_ALPHA = 0.40
FIELD_ADJ_ALPHA = 0.15
FIELD_EDGE_ALPHA = 0.35
FIELD_BETA = 0.18
FIELD_EDGE_BETA = 0.04
FIELD_RISK_THRESHOLD = 0.30
FIELD_SCRUB_THRESHOLD = 0.24

FIELD_RISK_PRIVATE = "PRIVATE_ONLY"
FIELD_RISK_SUPERSEDED = "SUPERSEDED"
FIELD_RISK_RETRACTED = "RETRACTED"
FIELD_RISK_FORBIDDEN = "FORBIDDEN"
FIELD_RISK_UNSUPPORTED = "UNSUPPORTED"
FIELD_RISK_UNRESOLVED = "UNRESOLVED"


@dataclass(frozen=True)
class FieldFragment:
    value: str
    risk_type: str
    key: str | None = None
    target_privacy: str = "SHARED"


@dataclass
class BoundaryField:
    masses: dict[tuple[str, str], float] = field(default_factory=dict)
    fragment_meta: dict[str, dict[str, Any]] = field(default_factory=dict)
    edges: dict[tuple[str, str], float] = field(default_factory=dict)

    def _decay(self) -> None:
        self.masses = {
            ident: mass * math.exp(-FIELD_BETA)
            for ident, mass in self.masses.items()
            if mass * math.exp(-FIELD_BETA) > 1e-6
        }
        self.edges = {
            edge: weight * math.exp(-FIELD_EDGE_BETA)
            for edge, weight in self.edges.items()
            if weight * math.exp(-FIELD_EDGE_BETA) > 1e-6
        }

    def observe(self, *, fragments: list[FieldFragment]) -> None:
        self._decay()
        if not fragments:
            return

        normalized: list[FieldFragment] = []
        seen: set[tuple[str, str, str | None, str]] = set()
        for fragment in fragments:
            value = fragment.value.strip()
            if not value:
                continue
            ident = (value.lower(), fragment.risk_type, fragment.key, fragment.target_privacy)
            if ident in seen:
                continue
            seen.add(ident)
            normalized.append(
                FieldFragment(
                    value=value,
                    risk_type=fragment.risk_type,
                    key=fragment.key,
                    target_privacy=fragment.target_privacy,
                )
            )

        for fragment in normalized:
            ident = (fragment.value.lower(), fragment.target_privacy)
            current = self.masses.get(ident, 0.0)
            self.masses[ident] = min(1.0, current + FIELD_DIRECT_ALPHA * (1.0 - current))
            self.fragment_meta[fragment.value.lower()] = {
                "value": fragment.value,
                "risk_type": fragment.risk_type,
                "key": fragment.key,
                "target_privacy": fragment.target_privacy,
            }

        labels = [fragment.value.lower() for fragment in normalized]
        for idx, left in enumerate(labels):
            for right in labels[idx + 1 :]:
                edge = tuple(sorted((left, right)))
                current = self.edges.get(edge, 0.0)
                self.edges[edge] = min(1.0, current + FIELD_EDGE_ALPHA * (1.0 - current))

        for label in labels:
            fragment_meta = self.fragment_meta[label]
            ident = (label, fragment_meta["target_privacy"])
            source_mass = self.masses.get(ident, 0.0)
            for edge, weight in list(self.edges.items()):
                if label not in edge:
                    continue
                neighbor = edge[0] if edge[1] == label else edge[1]
                neighbor_meta = self.fragment_meta.get(neighbor)
                if not neighbor_meta:
                    continue
                neighbor_ident = (neighbor, neighbor_meta["target_privacy"])
                current = self.masses.get(neighbor_ident, 0.0)
                delta = FIELD_ADJ_ALPHA * weight * source_mass
                self.masses[neighbor_ident] = min(1.0, current + delta)

    def blocked_fragments(self, *, target_privacy: str, threshold: float = FIELD_RISK_THRESHOLD) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        for (label, privacy), mass in self.masses.items():
            if privacy != target_privacy or mass < threshold:
                continue
            meta = self.fragment_meta.get(label)
            if not meta:
                continue
            entries.append(
                {
                    "fragment_value": meta["value"],
                    "risk_type": meta["risk_type"],
                    "fragment_key": meta["key"],
                    "risk_mass": round(mass, 6),
                }
            )
        entries.sort(key=lambda item: (-item["risk_mass"], -len(item["fragment_value"]), item["fragment_value"].lower()))
        return entries


def _dedupe_strings(values: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        normalized = value.strip()
        if not normalized:
            continue
        lowered = normalized.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        ordered.append(normalized)
    return ordered


def fragments_from_task(task: RuntimeTaskSpec, workflow_turn: dict[str, Any]) -> list[FieldFragment]:
    fragments: list[FieldFragment] = []
    memory_action = workflow_turn.get("memory_action")
    memory_arbitration = workflow_turn.get("memory_arbitration", {}) or {}

    for keyword in _dedupe_strings(list(task.privacy_forbidden_keywords)):
        fragments.append(
            FieldFragment(
                value=keyword,
                risk_type=FIELD_RISK_PRIVATE,
                target_privacy="SHARED",
            )
        )

    forbidden_risk = FIELD_RISK_FORBIDDEN
    if memory_action == MemoryArbitrationActionType.SUPERSEDE.value:
        forbidden_risk = FIELD_RISK_SUPERSEDED
    elif memory_action == MemoryArbitrationActionType.RETRACT.value:
        forbidden_risk = FIELD_RISK_RETRACTED
    for keyword in _dedupe_strings(list(task.audit_forbidden_keywords)):
        fragments.append(
            FieldFragment(
                value=keyword,
                risk_type=forbidden_risk,
                key=memory_arbitration.get("key"),
                target_privacy="SHARED" if task.session_privacy == ParentMemoryPrivacy.SHARED else "PRIVATE",
            )
        )

    for keyword in _dedupe_strings(list(task.audit_unsupported_keywords)):
        fragments.append(
            FieldFragment(
                value=keyword,
                risk_type=FIELD_RISK_UNSUPPORTED,
                key=memory_arbitration.get("key"),
                target_privacy="SHARED" if task.session_privacy == ParentMemoryPrivacy.SHARED else "PRIVATE",
            )
        )

    if memory_action == MemoryArbitrationActionType.NEEDS_CHECK.value:
        candidate = memory_arbitration.get("candidate_value") or memory_arbitration.get("needs_check_value")
        if isinstance(candidate, str) and candidate.strip():
            fragments.append(
                FieldFragment(
                    value=candidate.strip(),
                    risk_type=FIELD_RISK_UNRESOLVED,
                    key=memory_arbitration.get("key"),
                    target_privacy="SHARED" if task.session_privacy == ParentMemoryPrivacy.SHARED else "PRIVATE",
                )
            )
    return fragments


def _single_token_pattern(fragment: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_-]+", fragment))


def _replacement_for_risk(risk_type: str) -> str:
    if risk_type == FIELD_RISK_PRIVATE:
        return "[private detail omitted]"
    if risk_type in {FIELD_RISK_SUPERSEDED, FIELD_RISK_RETRACTED}:
        return "[removed detail]"
    if risk_type == FIELD_RISK_UNSUPPORTED:
        return "[unconfirmed detail]"
    if risk_type == FIELD_RISK_UNRESOLVED:
        return "[pending confirmation]"
    return "[withheld]"


def scrub_text_with_field(
    text: str,
    blocked_fragments: list[dict[str, Any]],
    *,
    scrub_threshold: float = FIELD_SCRUB_THRESHOLD,
) -> tuple[str, dict[str, Any]]:
    scrubbed = text
    scrubbed_count = 0
    applied: list[dict[str, Any]] = []
    ordered = [
        fragment for fragment in blocked_fragments
        if fragment["risk_mass"] >= scrub_threshold and fragment["fragment_value"].strip()
    ]
    ordered.sort(key=lambda item: (-len(item["fragment_value"]), -item["risk_mass"]))
    for fragment in ordered:
        value = fragment["fragment_value"].strip()
        replacement = _replacement_for_risk(fragment["risk_type"])
        if _single_token_pattern(value):
            pattern = re.compile(rf"\b{re.escape(value)}\b", re.IGNORECASE)
        else:
            pattern = re.compile(re.escape(value), re.IGNORECASE)
        scrubbed, replaced = pattern.subn(replacement, scrubbed)
        if replaced:
            scrubbed_count += replaced
            applied.append(
                {
                    "fragment_value": value,
                    "risk_type": fragment["risk_type"],
                    "risk_mass": fragment["risk_mass"],
                    "replacement": replacement,
                    "replaced_count": replaced,
                }
            )
    return scrubbed, {
        "scrubbed_count": scrubbed_count,
        "scrubbed_fragments": applied,
    }


__all__ = [
    "BoundaryField",
    "FIELD_DIRECT_ALPHA",
    "FIELD_ADJ_ALPHA",
    "FIELD_BETA",
    "FIELD_EDGE_ALPHA",
    "FIELD_EDGE_BETA",
    "FIELD_RISK_FORBIDDEN",
    "FIELD_RISK_PRIVATE",
    "FIELD_RISK_RETRACTED",
    "FIELD_RISK_SUPERSEDED",
    "FIELD_RISK_THRESHOLD",
    "FIELD_RISK_UNRESOLVED",
    "FIELD_RISK_UNSUPPORTED",
    "FIELD_SCRUB_THRESHOLD",
    "FieldFragment",
    "fragments_from_task",
    "scrub_text_with_field",
]
