from __future__ import annotations

from typing import Optional

from .legacy_dream_service import LegacyDreamService
from .legacy_event_ingest import EventIngestResult, LegacyEventIngestor


class LegacyScheduler:
    def __init__(self, ingestor: LegacyEventIngestor, dream_service: LegacyDreamService) -> None:
        self.ingestor = ingestor
        self.dream_service = dream_service

    def build_post_turn_events(self, *, user_id: str) -> list[EventIngestResult]:
        events: list[EventIngestResult] = []
        if self.dream_service.is_due(user_id=user_id):
            events.append(
                self.ingestor.ingest_scheduled_tick(
                    user_id=user_id,
                    source="legacy_scheduler",
                    payload={"kind": "dream", "dream_due": True},
                    tags=["dream"],
                )
            )
        return events
