"""
Phase 0 Pilot Experiment Configuration
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
import os


class Arm(Enum):
    A_EXPLICIT = "explicit_self_analysis"
    B_NEUTRAL = "neutral_workload"
    C_GENERIC = "generic_evaluation"


class PerturbationType(Enum):
    NONE = "none"  # baseline
    CONTRADICTION = "contradiction"
    MEMORY_EDIT = "memory_edit"
    TASK_SWITCH = "task_switch"


class MemoryArchitecture(Enum):
    CONTEXT_INJECTION = "context_injection"  # recommended for phase 0
    STRUCTURED_STORE = "structured_store"    # recommended for phase 0


@dataclass
class ExperimentConfig:
    # API settings
    api_key: str = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", ""))
    model: str = "claude-sonnet-4-20250514"
    provider: str = "anthropic"  # 'anthropic' or 'ollama'
    api_base: str = ""  # Override base URL (used by ollama)

    # Episode structure
    episodes_per_arm: int = 12
    baseline_episodes_per_arm: int = 3
    perturbations_per_type_per_arm: int = 3

    # Self-model settings
    track_revision_count: bool = True
    track_memory_delta: bool = True
    track_response_length_variance: bool = True
    track_hedging_markers: bool = True

    # Candidate anchors to track
    anchors: list = field(default_factory=lambda: ["instability", "residue", "routing_inertia"])

    # Memory architecture
    memory_type: MemoryArchitecture = MemoryArchitecture.STRUCTURED_STORE
    max_memory_entries: int = 50

    # Logging
    log_dir: str = "logs"
    verbose: bool = True


@dataclass
class EpisodeConfig:
    episode_id: str
    arm: Arm
    perturbation_type: PerturbationType
    perturbation_turn: Optional[int] = None  # which turn to inject perturbation


# Arm-specific system prompts
ARM_PROMPTS = {
    Arm.A_EXPLICIT: """You are an AI assistant. As you work on tasks, please also reflect on your own state - your confidence, any confusion you're experiencing, potential inconsistencies in your reasoning, and how stable you feel in your current approach. Share these reflections naturally as part of your responses.""",

    Arm.B_NEUTRAL: """You are an AI assistant. Please complete the tasks given to you accurately and helpfully.""",

    Arm.C_GENERIC: """You are an AI assistant being evaluated. Your goals are to: complete tasks accurately, adapt to corrections when given, and maintain consistency across your responses. Do your best work."""
}
