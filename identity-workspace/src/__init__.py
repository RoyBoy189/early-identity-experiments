"""
Phase 0 Pilot: Hypothesis-Blind Self-Modeling Experiment

Core question: Can a wrapped, stateful LLM system predict its own future
instability better than an outside observer can?

Key distinction:
- self-report: what the model SAYS about itself (linguistic)
- self-model: what the wrapper MEASURES about the system (computational)
"""

from .config import ExperimentConfig, EpisodeConfig, Arm, PerturbationType
from .backends import create_backend, AnthropicBackend, OllamaCloudBackend
from .memory import StructuredMemory
from .self_model import SelfModel, SelfModelPrediction
from .wrapper import WrappedLLM
from .perturbations import PerturbationInjector
from .episode import EpisodeRunner, EpisodeResult
from .experiment import Experiment
from .scorer import Scorer
from .strategy import Strategy, StrategyValidationError, default_strategy_for_scenario
from .introspection import IntrospectionEngine, HealthSignals, IntrospectionGate, DeepChecker
from .hybrid import HybridConfig, HybridRunner

__all__ = [
    "ExperimentConfig",
    "EpisodeConfig",
    "Arm",
    "PerturbationType",
    "StructuredMemory",
    "SelfModel",
    "SelfModelPrediction",
    "WrappedLLM",
    "PerturbationInjector",
    "EpisodeRunner",
    "EpisodeResult",
    "Experiment",
    "Scorer",
    "Strategy",
    "StrategyValidationError",
    "default_strategy_for_scenario",
    "IntrospectionEngine",
    "HealthSignals",
    "IntrospectionGate",
    "DeepChecker",
    "HybridConfig",
    "HybridRunner",
]
