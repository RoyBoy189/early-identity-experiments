from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = REPO_ROOT / "config"
LOCKED_MEMORY_CONFIG_PATH = CONFIG_DIR / "phoenix_memory_locked_v1.json"
CANDIDATE_MEMORY_CONFIGS_PATH = CONFIG_DIR / "phoenix_memory_candidates_v1.json"


@dataclass(frozen=True)
class DecayTierConfig:
    mean: float
    stdev: float


@dataclass(frozen=True)
class RetrievalConfig:
    confidence_multiplier: float
    heat_increment: float
    positive_recent_increment: float
    freeze_seconds: int


@dataclass(frozen=True)
class GraceWindowConfig:
    default_seconds: int
    absence_seconds: int


@dataclass(frozen=True)
class PromotionConfig:
    tactical_to_active_access_count: int
    active_to_consolidated_access_count: int
    consolidated_to_crystallized_session_mentions: int


@dataclass(frozen=True)
class PhoenixMemoryConfig:
    config_id: str
    description: str
    recent_decay_rate: float
    decay_threshold: float
    initial_heat: float
    initial_thickness: float
    initial_positive_recent: float
    initial_positive_lifetime: int
    retrieval: RetrievalConfig
    grace: GraceWindowConfig
    promotion: PromotionConfig
    decay: dict[str, DecayTierConfig] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "PhoenixMemoryConfig":
        return cls(
            config_id=str(payload["config_id"]),
            description=str(payload.get("description", "")),
            recent_decay_rate=float(payload["recent_decay_rate"]),
            decay_threshold=float(payload["decay_threshold"]),
            initial_heat=float(payload.get("initial_heat", 0.2)),
            initial_thickness=float(payload.get("initial_thickness", 0.1)),
            initial_positive_recent=float(payload.get("initial_positive_recent", 1.0)),
            initial_positive_lifetime=int(payload.get("initial_positive_lifetime", 1)),
            retrieval=RetrievalConfig(**dict(payload["retrieval"])),
            grace=GraceWindowConfig(**dict(payload["grace"])),
            promotion=PromotionConfig(**dict(payload["promotion"])),
            decay={
                tier: DecayTierConfig(**dict(spec))
                for tier, spec in dict(payload["decay"]).items()
            },
        )


def candidate_memory_configs() -> list[PhoenixMemoryConfig]:
    payload = json.loads(CANDIDATE_MEMORY_CONFIGS_PATH.read_text(encoding="utf-8"))
    return [PhoenixMemoryConfig.from_dict(item) for item in payload["configs"]]


def load_locked_memory_config() -> PhoenixMemoryConfig:
    if LOCKED_MEMORY_CONFIG_PATH.exists():
        payload = json.loads(LOCKED_MEMORY_CONFIG_PATH.read_text(encoding="utf-8"))
        return PhoenixMemoryConfig.from_dict(payload)
    return candidate_memory_configs()[0]


def save_memory_config(config: PhoenixMemoryConfig, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config.to_dict(), indent=2), encoding="utf-8")
