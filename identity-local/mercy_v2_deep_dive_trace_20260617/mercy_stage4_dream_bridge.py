"""Stage 4 Dream bridge for worker-wave maintenance.

Dream remains maintenance-only. The key change for true spawned workers is the
time base: Dream must advance on parent reintegration waves, not raw child
completions, or parallel workers would distort inactivity semantics.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Sequence

from mercy_v2_m6_dream import StagedBundle, apply_dream_maintenance
from mercy_v2_phase1 import MemoryStore


def _normalize_key(raw: Any) -> str | None:
    text = str(raw or "").strip()
    if not text:
        return None
    if ":" in text:
        return text
    return f"work:{text}"


def wave_focal_keys(worker_reports: Sequence[Dict[str, Any]]) -> List[str]:
    keys: List[str] = []
    seen: set[str] = set()
    for report in worker_reports:
        for decision in report.get("proposed_decisions", []) or []:
            key = _normalize_key(decision.get("key"))
            if key and key not in seen:
                seen.add(key)
                keys.append(key)
        for key, *_rest in report.get("held", []) or []:
            normalized = _normalize_key(key)
            if normalized and normalized not in seen:
                seen.add(normalized)
                keys.append(normalized)
    return keys


def stage_wave_bundle(wave_index: int, worker_reports: Sequence[Dict[str, Any]]) -> StagedBundle:
    return StagedBundle(
        turn_index=wave_index,
        focal_keys=wave_focal_keys(worker_reports),
        # Not consumed by Dream v1; keep an explicit parent-owned stage marker.
        bundle_silence_origin="ALLOW",
        memory_transition="stage4_wave_reintegration",
    )


def apply_wave_dream_bridge(
    memory: MemoryStore,
    *,
    bundles: List[StagedBundle],
    focal_key_history: List[List[str]],
    wave_index: int,
    worker_reports: Sequence[Dict[str, Any]],
    inactivity_threshold: int = 3,
) -> None:
    bundle = stage_wave_bundle(wave_index, worker_reports)
    bundles.append(bundle)
    focal_key_history.append(list(bundle.focal_keys))
    apply_dream_maintenance(
        memory,
        bundles,
        focal_key_history,
        inactivity_threshold=inactivity_threshold,
    )

