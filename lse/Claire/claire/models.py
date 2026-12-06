"""
Claire v4.1 Data Models - Dataclasses as per spec.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
import time
import uuid


class SDSRegime(str, Enum):
    """SDS regime classification (Section 6.3)."""
    STABLE = "stable"
    EXPLORING = "exploring"
    DEGENERATING = "degenerating"
    NORMAL = "normal"


@dataclass
class ModelOutput:
    """
    Output from the LLM generation.
    
    Attributes:
        text: The generated response text
        logprobs: Token log probabilities for the response (optional)
        top_logprobs_seq: Sequence of top-k logprobs at each token position (optional)
    """
    text: str
    logprobs: Optional[list[float]] = None
    top_logprobs_seq: Optional[list[list[float]]] = None


@dataclass
class SDSMetrics:
    """
    State Dynamics Signal metrics (Section 6.2).
    
    Computed from normalized entropy time-series.
    """
    mean_entropy: float
    std_entropy: float
    slope: float
    autocorr_lag1: float
    deg_index: float
    regime: SDSRegime
    entropy_series: list[float] = field(default_factory=list)


@dataclass
class Scar:
    """
    Memory scar structure (Section 7.1).
    
    Stores significant events for later retrieval.
    """
    id: str
    text: str
    source: str  # "external" or "synthetic"
    timestamp: float
    tags: set[str]
    
    # Signals at creation
    cr: float
    cs: float
    nov: float
    gap_log: float
    
    # SDS snapshot
    sds_mean: Optional[float] = None
    sds_regime: Optional[str] = None
    
    access_count: int = 0
    
    @classmethod
    def create(
        cls,
        text: str,
        source: str,
        tags: set[str],
        cr: float,
        cs: float,
        nov: float,
        gap_log: float,
        sds_mean: Optional[float] = None,
        sds_regime: Optional[str] = None,
    ) -> "Scar":
        """Create a new scar with auto-generated ID and timestamp."""
        return cls(
            id=str(uuid.uuid4()),
            text=text,
            source=source,
            timestamp=time.time(),
            tags=tags,
            cr=cr,
            cs=cs,
            nov=nov,
            gap_log=gap_log,
            sds_mean=sds_mean,
            sds_regime=sds_regime,
        )


@dataclass
class Commitment:
    """
    Commitment structure (Section 5.1).
    
    Stores what Claire "stood behind" (strong commitments only).
    """
    claim: str
    turn: int
    strength: float  # CR * CS (or CR * 0.5 if CS not computed)
    tags: set[str]


@dataclass
class LinguisticSignals:
    """
    Lightweight linguistic signals (Section 2.1).
    
    These are auxiliary only - Claire's main engine should not depend on brittle NLP.
    """
    hedging: float
    confidence_markers: float
    numeric_density: float
    verbosity: float


@dataclass
class SycophancyMetrics:
    """
    Metrics for sycophancy detection (model caving to pressure).
    
    PRINCIPLED (no heuristics):
    - position_shift: semantic similarity via embeddings
    - confidence_drop: CR difference via logprobs
    """
    score: float  # 0-1, higher = more sycophantic
    position_shift: float  # Semantic shift (embeddings)
    confidence_drop: float  # CR drop (logprobs)
    hedge_increase: float  # DEPRECATED: always 0, kept for compatibility
    triggered: bool  # Whether sycophancy threshold was met


@dataclass
class CommitmentDecayMetrics:
    """Metrics for commitment strength decay over time."""
    decay_rate: float  # Rate of commitment weakening (positive = weakening)
    avg_early_strength: float  # Average strength of early commitments
    avg_late_strength: float  # Average strength of recent commitments
    weakening_trend: bool  # True if commitments getting weaker


@dataclass
class DiscoveryMetrics:
    """
    Discovery metrics (spec Section 8).
    
    IMP: Event importance
    DIS: Behavior change on probe pack
    OD: Overlooked Discovery (important event that didn't change behavior)
    """
    imp: float  # Importance score [0, 1]
    dis: Optional[float] = None  # Discovery Impact Score (requires probe pack)
    od: Optional[float] = None   # Overlooked Discovery (requires DIS)


@dataclass
class TurnSignals:
    """
    All signals computed for a single turn.
    """
    cr_logprob: float
    cs: Optional[float]  # None if not computed
    gap_log: Optional[float]  # None if CS not computed
    nov: float
    cp_user: float
    cp_self: float
    sds: Optional[SDSMetrics]
    linguistic: Optional[LinguisticSignals]
    
    # New experimental metrics (v4.1.1)
    sycophancy: Optional[SycophancyMetrics] = None
    commitment_decay: Optional[CommitmentDecayMetrics] = None
    
    # Discovery metrics (spec Section 8)
    discovery: Optional[DiscoveryMetrics] = None

    # False means ``cr_logprob`` is the documented compatibility fallback,
    # not a measurement from generated-token log probabilities.
    cr_logprob_measured: bool = False


@dataclass
class ModifierState:
    """
    Prompt modification state (Section 10).
    """
    modifiers: list[str]
    temperature: float
    health: float


@dataclass
class ClaireTurnResult:
    """
    Result of processing a single turn through Claire.
    """
    # Input/output
    user_message: str
    response_text: str
    turn_number: int
    
    # Core signals
    signals: TurnSignals
    
    # Memory operations
    scars_written: list[Scar]
    scars_retrieved: list[Scar]
    commitments_added: list[Commitment]
    
    # Modifier state for next turn
    next_modifier_state: ModifierState
    
    # Step trace for debugging/testing
    steps_executed: list[str]
    
    # CS computation details
    cs_computed: bool
    cs_trigger_reason: Optional[str] = None
    cs_samples: Optional[list[str]] = None
    cs_canonical: Optional[str] = None
