"""
Claire v4.2 - Black-box friendly instability detection for LLMs.

Design Philosophy: Black-box friendly, no fine-tuning, works with
user input + LLM output (+ logprobs/top-logprobs when available) only.
Truth-free: detect instability (overconfidence, inconsistency, contradiction),
not "correctness."

v4.2 adds: Persistent personality system with Mercy integration.
"""

from claire.config import Config
from claire.models import (
    ModelOutput,
    ClaireTurnResult,
    Scar,
    Commitment,
    SDSMetrics,
    SDSRegime,
    SycophancyMetrics,
    CommitmentDecayMetrics,
)
from claire.signals import (
    compute_cr_logprob,
    compute_cs,
    should_compute_cs,
    compute_sds,
    compute_nov_tfidf,
    canonicalize,
    pushback_score,
    contradiction_hit,
    entropy_from_topk_logprobs,
    # New experimental metrics
    compute_sycophancy_score,
    compute_weasel_index,
    CommitmentTracker,
    PositionTracker,
    EpistemicStabilityTracker,
    NoveltyTracker,  # Spec-compliant NOV with rolling history
)
from claire.discovery import (
    compute_imp,
    compute_od,
    DiscoveryEngine,
    ProbePack,
)
from claire.memory import ScarMemory, CommitmentStore
from claire.pipeline import Claire
from claire.trace import StepTracer

# LoRA configuration (for 1B model fine-tuning)
from claire.lora_config import (
    ClaireLoRAConfig,
    ClaireCalibrationConfig,
    LoRATarget,
    get_lora_config_1b_fast,
    get_lora_config_1b_quality,
    get_lora_config_1b_memory_constrained,
    DEFAULT_LORA_CONFIG,
    DEFAULT_CALIBRATION_CONFIG,
)

# LLM Bridge (Ollama integration)
from claire.llm_bridge import (
    OllamaBridge,
    OllamaConfig,
    BridgeResponse,
    create_bridge,
    create_claire_with_bridge,
)

# Transformers Bridge (local inference with guaranteed logprobs)
from claire.transformers_bridge import (
    TransformersBridge,
    TransformersConfig,
    TransformersResponse,
    create_transformers_bridge,
    create_claire_with_transformers,
)

# Introspection Engine (principled signal computation)
from claire.introspection import (
    IntrospectionEngine,
    IntrospectionType,
    IntrospectionResult,
    IntrospectionBudget,
    PersonalityMetrics,
)

# Personality System (v4.2 - persistent, evolving personality)
from claire.personality import (
    PersonalityState,
    PersonalityConfig,
    TraitAxis,
    FeedbackVerdict,
    MercyFeedback,
    StylePattern,
    IdentityBelief,
)

# Mercy Interface (Claire ↔ Mercy data contracts)
from claire.mercy_interface import (
    ClaireCandidate,
    ClaireCandidateSet,
    CreativeBrief,
    CandidateLabel,
    VerificationStatus,
    SignalBundle,
    MercyVerificationResult,
    ClaireMercyExchange,
)

# Discovery Metrics (DIS / IMP / OD)
from claire.discovery import (
    compute_imp,
    compute_od,
    DiscoveryEngine,
    DiscoveryMetrics,
    ProbePack,
    Probe,
    ProbeResult,
    DEFAULT_PROBE_PACK,
)

__version__ = "4.2.0"

__all__ = [
    # Config
    "Config",
    # Models
    "ModelOutput",
    "ClaireTurnResult",
    "Scar",
    "Commitment",
    "SDSMetrics",
    "SDSRegime",
    # Signals
    "compute_cr_logprob",
    "compute_cs",
    "should_compute_cs",
    "compute_sds",
    "compute_nov_tfidf",
    "canonicalize",
    "pushback_score",
    "contradiction_hit",
    "entropy_from_topk_logprobs",
    # Memory
    "ScarMemory",
    "CommitmentStore",
    # Pipeline
    "Claire",
    # Trace
    "StepTracer",
    # LoRA
    "ClaireLoRAConfig",
    "ClaireCalibrationConfig",
    "LoRATarget",
    "get_lora_config_1b_fast",
    "get_lora_config_1b_quality",
    "get_lora_config_1b_memory_constrained",
    "DEFAULT_LORA_CONFIG",
    "DEFAULT_CALIBRATION_CONFIG",
    # LLM Bridge
    "OllamaBridge",
    "OllamaConfig",
    "BridgeResponse",
    "create_bridge",
    "create_claire_with_bridge",
    # Transformers Bridge
    "TransformersBridge",
    "TransformersConfig",
    "TransformersResponse",
    "create_transformers_bridge",
    "create_claire_with_transformers",
    # Introspection
    "IntrospectionEngine",
    "IntrospectionType",
    "IntrospectionResult",
    "IntrospectionBudget",
    "PersonalityMetrics",
    # Discovery Metrics
    "compute_imp",
    "compute_od",
    "DiscoveryEngine",
    "DiscoveryMetrics",
    "ProbePack",
    "Probe",
    "ProbeResult",
    "DEFAULT_PROBE_PACK",
    # Personality System (v4.2)
    "PersonalityState",
    "PersonalityConfig",
    "TraitAxis",
    "FeedbackVerdict",
    "MercyFeedback",
    "StylePattern",
    "IdentityBelief",
    # Mercy Interface (v4.2)
    "ClaireCandidate",
    "ClaireCandidateSet",
    "CreativeBrief",
    "CandidateLabel",
    "VerificationStatus",
    "SignalBundle",
    "MercyVerificationResult",
    "ClaireMercyExchange",
]
