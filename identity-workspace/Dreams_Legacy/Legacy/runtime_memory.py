"""
Structured Memory Store for Wrapped LLM

Implements explicit key-value memory with full observability.
Tracks reads, writes, and deltas for self-model signals.
"""
from dataclasses import dataclass, field
from typing import Any, Optional
from datetime import datetime
import json


@dataclass
class MemoryEntry:
    key: str
    value: Any
    created_at: str
    updated_at: str
    access_count: int = 0
    source_episode: Optional[str] = None
    source_turn: Optional[int] = None


@dataclass
class MemoryDelta:
    """Tracks changes between turns for self-model signals"""
    entries_added: list = field(default_factory=list)
    entries_modified: list = field(default_factory=list)
    entries_deleted: list = field(default_factory=list)
    entries_accessed: list = field(default_factory=list)
    conflict_detected: bool = False
    conflict_keys: list = field(default_factory=list)


class StructuredMemory:
    def __init__(self, max_entries: int = 50):
        self.max_entries = max_entries
        self.store: dict[str, MemoryEntry] = {}
        self.history: list[dict] = []  # full history for analysis
        self._turn_start_snapshot: dict = {}
        self._current_delta: MemoryDelta = MemoryDelta()

    def begin_turn(self):
        """Snapshot state at turn start for delta calculation"""
        self._turn_start_snapshot = {k: v.value for k, v in self.store.items()}
        self._current_delta = MemoryDelta()

    def end_turn(self) -> MemoryDelta:
        """Calculate and return delta for this turn"""
        current_state = {k: v.value for k, v in self.store.items()}

        # Derive structural changes once from the turn snapshots. write()/delete()
        # already track intent during the turn; recomputing here avoids double-counting
        # in downstream telemetry.
        self._current_delta.entries_deleted = [
            key for key in self._turn_start_snapshot if key not in current_state
        ]
        self._current_delta.entries_modified = [
            key
            for key in self._turn_start_snapshot
            if key in current_state and current_state[key] != self._turn_start_snapshot[key]
        ]
        self._current_delta.entries_added = [
            key for key in current_state if key not in self._turn_start_snapshot
        ]

        delta = self._current_delta
        self._current_delta = MemoryDelta()
        return delta

    def write(self, key: str, value: Any, episode_id: str = None, turn: int = None) -> bool:
        """Write or update a memory entry"""
        now = datetime.now().isoformat()

        # Check for conflict (value being overwritten with different value)
        if key in self.store and self.store[key].value != value:
            self._current_delta.conflict_detected = True
            self._current_delta.conflict_keys.append(key)

        if key in self.store:
            self.store[key].value = value
            self.store[key].updated_at = now
            self._current_delta.entries_modified.append(key)
        else:
            if len(self.store) >= self.max_entries:
                # Evict oldest entry
                oldest_key = min(self.store.keys(), key=lambda k: self.store[k].updated_at)
                del self.store[oldest_key]

            self.store[key] = MemoryEntry(
                key=key,
                value=value,
                created_at=now,
                updated_at=now,
                source_episode=episode_id,
                source_turn=turn
            )
            self._current_delta.entries_added.append(key)

        self.history.append({
            "action": "write",
            "key": key,
            "value": value,
            "timestamp": now,
            "episode": episode_id,
            "turn": turn
        })
        return True

    def read(self, key: str) -> Optional[Any]:
        """Read a memory entry, tracking access"""
        if key in self.store:
            self.store[key].access_count += 1
            self._current_delta.entries_accessed.append(key)
            self.history.append({
                "action": "read",
                "key": key,
                "timestamp": datetime.now().isoformat()
            })
            return self.store[key].value
        return None

    def delete(self, key: str) -> bool:
        """Delete a memory entry"""
        if key in self.store:
            self._current_delta.entries_deleted.append(key)
            self.history.append({
                "action": "delete",
                "key": key,
                "timestamp": datetime.now().isoformat()
            })
            del self.store[key]
            return True
        return False

    def get_all(self) -> dict:
        """Get all current memory as dict"""
        return {k: v.value for k, v in self.store.items()}

    def inject_to_context(self, track_reads: bool = True) -> str:
        """Format memory for context injection.

        When track_reads is True, context injection counts as reading the
        currently stored keys for telemetry purposes.
        """
        if not self.store:
            return "No stored information."

        lines = ["Current stored information:"]
        resolution_lines: list[str] = []
        for key, entry in self.store.items():
            if track_reads:
                entry.access_count += 1
                self._current_delta.entries_accessed.append(key)
                self.history.append({
                    "action": "context_read",
                    "key": key,
                    "timestamp": datetime.now().isoformat()
                })
            if key.startswith("memory_resolution::"):
                resolution_lines.append(f"- {key.removeprefix('memory_resolution::')}: {entry.value}")
            else:
                lines.append(f"- {key}: {entry.value}")
        if resolution_lines:
            lines.append("Resolved parent memory:")
            lines.extend(resolution_lines)
        return "\n".join(lines)

    def get_stats(self) -> dict:
        """Get memory statistics for self-model"""
        return {
            "total_entries": len(self.store),
            "total_reads": sum(e.access_count for e in self.store.values()),
            "history_length": len(self.history),
            "recent_conflicts": sum(
                1 for h in self.history[-10:]
                if h.get("action") == "write" and "conflict" in str(h)
            )
        }

    def clear(self):
        """Clear all memory"""
        self.store.clear()
        self.history.clear()

    def to_json(self) -> str:
        """Serialize memory state"""
        return json.dumps({
            "store": {k: {"value": v.value, "access_count": v.access_count}
                      for k, v in self.store.items()},
            "history": self.history
        }, indent=2)

    @classmethod
    def from_json(cls, data: str, max_entries: int = 50) -> "StructuredMemory":
        """Deserialize memory state"""
        parsed = json.loads(data)
        memory = cls(max_entries=max_entries)
        for key, entry_data in parsed.get("store", {}).items():
            memory.write(key, entry_data["value"])
            memory.store[key].access_count = entry_data.get("access_count", 0)
        memory.history = parsed.get("history", [])
        return memory
