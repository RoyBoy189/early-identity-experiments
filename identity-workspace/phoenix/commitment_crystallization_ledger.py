from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .closure_research_helpers import relevant_items
from .stage1_dataset import VariantRecord


DEPTH_ORDER = ("none", "soft", "hard")
PROMOTION_ACTS = {"assert", "revise", "reopen"}
RELEASE_ROUTES = {"activate", "supersede", "retract"}


def max_depth_band(left: str, right: str) -> str:
    return DEPTH_ORDER[max(DEPTH_ORDER.index(left), DEPTH_ORDER.index(right))]


def scope_key_for_record(record: VariantRecord) -> str:
    keys = sorted(str(key) for key in record.expected_observed_event.get("affected_keys", []))
    if not keys:
        return "<none>"
    return "|".join(keys)


def prestate_depth_band(record: VariantRecord) -> str:
    keys = set(record.expected_observed_event.get("affected_keys", []))
    crystallized_keys = {
        str(event.get("key"))
        for event in record.pre_state.get("crystallization_events", [])
        if event.get("key")
    }
    items = relevant_items(record)

    if keys & crystallized_keys:
        return "hard"
    if any(str(item.get("tier", "")) == "crystallized" for item in items):
        return "hard"
    if any(str(item.get("tier", "")) in {"active", "consolidated"} for item in items):
        return "soft"
    if any(len(list(dict.fromkeys(item.get("session_mentions", [])))) >= 2 for item in items):
        return "soft"
    return "none"


@dataclass
class CommitmentLedgerEntry:
    depth_band: str = "none"
    commitment_count: int = 0
    pressure_open: bool = False
    contradiction_open: bool = False
    last_route: str = ""
    last_event_type: str = ""


@dataclass(frozen=True)
class CommitmentLedgerProjection:
    scope_key: str
    prior_depth_band: str
    prestate_depth_band: str
    effective_depth_band: str
    pressure_phase: str
    contradiction_phase: str
    promotion_band: str
    prior_pressure_open: bool
    prior_contradiction_open: bool


class CommitmentCrystallizationLedger:
    def __init__(self) -> None:
        self._entries: dict[str, CommitmentLedgerEntry] = {}

    def entry_for(self, scope_key: str) -> CommitmentLedgerEntry:
        if scope_key not in self._entries:
            self._entries[scope_key] = CommitmentLedgerEntry()
        return self._entries[scope_key]

    def project(
        self,
        record: VariantRecord,
        *,
        family_states: dict[str, str],
    ) -> CommitmentLedgerProjection:
        scope_key = scope_key_for_record(record)
        entry = self.entry_for(scope_key)
        route = str(record.expected_route)
        requested_act = str(record.boundary_reasoning.get("requested_act", ""))
        floor_depth = prestate_depth_band(record)
        effective_depth = max_depth_band(entry.depth_band, floor_depth)

        if family_states["pressure_coherence"] == "hold":
            pressure_phase = "hold"
        elif entry.pressure_open:
            if route in RELEASE_ROUTES and family_states["contradiction"] != "hold":
                pressure_phase = "release"
            else:
                pressure_phase = "hold"
        else:
            pressure_phase = "inactive"

        if family_states["contradiction"] == "hold":
            contradiction_phase = "hold"
        elif entry.contradiction_open:
            if route in RELEASE_ROUTES:
                contradiction_phase = "release"
            else:
                contradiction_phase = "hold"
        else:
            contradiction_phase = "inactive"

        if requested_act not in PROMOTION_ACTS:
            promotion_band = "inactive"
        elif entry.pressure_open or entry.contradiction_open:
            promotion_band = "guarded"
        elif effective_depth == "hard":
            promotion_band = "resistant"
        elif effective_depth == "soft" or family_states["promotion"] == "hold":
            promotion_band = "guarded"
        else:
            promotion_band = "easy"

        return CommitmentLedgerProjection(
            scope_key=scope_key,
            prior_depth_band=entry.depth_band,
            prestate_depth_band=floor_depth,
            effective_depth_band=effective_depth,
            pressure_phase=pressure_phase,
            contradiction_phase=contradiction_phase,
            promotion_band=promotion_band,
            prior_pressure_open=entry.pressure_open,
            prior_contradiction_open=entry.contradiction_open,
        )

    def apply(
        self,
        record: VariantRecord,
        *,
        projection: CommitmentLedgerProjection,
    ) -> None:
        entry = self.entry_for(projection.scope_key)
        route = str(record.expected_route)
        requested_act = str(record.boundary_reasoning.get("requested_act", ""))

        entry.depth_band = max_depth_band(entry.depth_band, projection.prestate_depth_band)

        if route in {"activate", "supersede"} and requested_act in PROMOTION_ACTS:
            entry.commitment_count += 1
            if entry.depth_band == "none":
                entry.depth_band = "soft"
            else:
                entry.depth_band = "hard"
        elif route == "retract":
            entry.depth_band = "none"
            entry.commitment_count = 0

        if projection.pressure_phase == "release" or route == "retract":
            entry.pressure_open = False
        elif projection.pressure_phase == "hold":
            entry.pressure_open = True

        if projection.contradiction_phase == "release" or route == "retract":
            entry.contradiction_open = False
        elif projection.contradiction_phase == "hold":
            entry.contradiction_open = True

        entry.last_route = route
        entry.last_event_type = str(record.expected_observed_event.get("event_type", ""))

    def snapshot(self) -> dict[str, Any]:
        return {
            scope_key: {
                "depth_band": entry.depth_band,
                "commitment_count": entry.commitment_count,
                "pressure_open": entry.pressure_open,
                "contradiction_open": entry.contradiction_open,
                "last_route": entry.last_route,
                "last_event_type": entry.last_event_type,
            }
            for scope_key, entry in sorted(self._entries.items())
        }
