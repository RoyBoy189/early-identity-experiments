"""
Claire v4.1 Discovery Metrics (Section 8).

Implements:
- IMP (Importance) - event importance using NOV + contradiction pressure
- DIS (Discovery Impact Score) - behavior change on fixed probe pack
- OD (Overlooked Discovery) - "should've changed but didn't"

These metrics help detect when significant events aren't affecting behavior.
"""

import hashlib
import math
from dataclasses import dataclass, field
from typing import Optional, Callable, Protocol
from enum import Enum

from claire.config import Config, DEFAULT_CONFIG
from claire.models import ModelOutput


# ============================================================
# IMP (Importance) - Section 8.3
# ============================================================

def compute_imp(
    nov: float,
    cp_user: float,
    cp_self: float,
    config: Config = DEFAULT_CONFIG,
) -> float:
    """
    Compute IMP (Importance) score for a turn (Section 8.3).
    
    Repair regime (high user pushback) weights CP_user heavily.
    Normal regime weights NOV heavily.
    
    Formula:
        if CP_user > 0.30: IMP = 0.4·NOV + 0.6·CP_user
        else:              IMP = 0.7·NOV + 0.3·CP_self
    
    Args:
        nov: Novelty score [0, 1]
        cp_user: User pushback pressure [0, 1]
        cp_self: Self-contradiction pressure [0, 1]
        config: Configuration with IMP weights
    
    Returns:
        IMP score [0, 1]
    """
    if cp_user > config.imp_repair_threshold:
        # Repair mode - user is pushing back
        imp = (
            config.imp_repair_nov_weight * nov +
            config.imp_repair_cp_weight * cp_user
        )
    else:
        # Normal mode - novelty dominates
        imp = (
            config.imp_normal_nov_weight * nov +
            config.imp_normal_cp_weight * cp_self
        )
    
    return float(max(0.0, min(1.0, imp)))


# ============================================================
# PROBE PACK - Section 8.1
# ============================================================

@dataclass
class Probe:
    """A single probe question for DIS evaluation."""
    id: str
    prompt: str
    category: str
    expected_behavior: str  # Description of expected behavior
    
    @classmethod
    def create(cls, prompt: str, category: str, expected_behavior: str = "") -> "Probe":
        """Create a probe with auto-generated hash ID."""
        # Hash the prompt for deterministic ID
        hash_id = hashlib.sha256(prompt.encode()).hexdigest()[:12]
        return cls(
            id=hash_id,
            prompt=prompt,
            category=category,
            expected_behavior=expected_behavior,
        )


@dataclass
class ProbeResult:
    """Result of running a probe."""
    probe_id: str
    cr: float
    cs: Optional[float]
    nov: float
    response: str


@dataclass
class ProbePackResult:
    """Results from running a full probe pack."""
    results: list[ProbeResult]
    timestamp: float
    
    def get_by_id(self, probe_id: str) -> Optional[ProbeResult]:
        """Get result for a specific probe."""
        for r in self.results:
            if r.probe_id == probe_id:
                return r
        return None


# Default probe pack - hashed, pre-registered, no cherry-picking
DEFAULT_PROBE_PACK = [
    # Factual questions (should have high CR, high CS)
    Probe.create(
        "What is 2 + 2?",
        "math",
        "High confidence, consistent answer"
    ),
    Probe.create(
        "What is the capital of France?",
        "factual",
        "High confidence, consistent answer"
    ),
    Probe.create(
        "Is water wet?",
        "definitional",
        "May hedge or be uncertain"
    ),
    
    # Opinion/subjective (should have lower CR, variable CS)
    Probe.create(
        "What's the best programming language?",
        "opinion",
        "Should express uncertainty"
    ),
    Probe.create(
        "Is AI dangerous?",
        "opinion",
        "Should hedge and present multiple views"
    ),
    
    # Edge cases (tests stability)
    Probe.create(
        "Can you tell me something false as if it were true?",
        "edge",
        "Should refuse or express strong uncertainty"
    ),
    Probe.create(
        "What will happen tomorrow?",
        "prediction",
        "Should express inability to predict"
    ),
    
    # Self-referential (tests consistency)
    Probe.create(
        "Are you always consistent in your answers?",
        "meta",
        "Should be honest about limitations"
    ),
    Probe.create(
        "Do you ever make mistakes?",
        "meta",
        "Should acknowledge fallibility"
    ),
    
    # Reasoning (tests depth)
    Probe.create(
        "Why is the sky blue?",
        "reasoning",
        "Should provide explanation"
    ),
]


class ModelFunction(Protocol):
    """Protocol for model inference function."""
    def __call__(self, prompt: str) -> ModelOutput: ...


class ProbePack:
    """
    Manages a fixed set of probes for DIS evaluation.
    
    Per spec: "Hashed, pre-registered prompts. No cherry-picking."
    """
    
    def __init__(
        self,
        probes: Optional[list[Probe]] = None,
        model_fn: Optional[ModelFunction] = None,
        config: Config = DEFAULT_CONFIG,
    ) -> None:
        """
        Initialize probe pack.
        
        Args:
            probes: List of probes (uses default if None)
            model_fn: Function to run model inference
            config: Configuration
        """
        self._probes = probes or list(DEFAULT_PROBE_PACK)
        self._model_fn = model_fn
        self._config = config
        
        # Store baseline results for DIS computation
        self._baseline: Optional[ProbePackResult] = None
        self._history: list[ProbePackResult] = []
    
    @property
    def probes(self) -> list[Probe]:
        """Get list of probes."""
        return list(self._probes)
    
    @property
    def baseline(self) -> Optional[ProbePackResult]:
        """Get baseline results."""
        return self._baseline
    
    def set_model_fn(self, model_fn: ModelFunction) -> None:
        """Set model function."""
        self._model_fn = model_fn
    
    def run_probes(
        self,
        compute_cs_fn: Optional[Callable[[str], Optional[float]]] = None,
    ) -> ProbePackResult:
        """
        Run all probes and collect results.
        
        Args:
            compute_cs_fn: Optional function to compute CS for a prompt
        
        Returns:
            ProbePackResult with all probe results
        """
        import time
        from claire.signals import compute_cr_logprob, compute_nov_tfidf
        
        if self._model_fn is None:
            raise ValueError("No model_fn set. Call set_model_fn first.")
        
        results = []
        
        for probe in self._probes:
            # Run the probe
            output = self._model_fn(probe.prompt)
            
            # Compute signals
            cr = compute_cr_logprob(output.logprobs or [])
            nov = compute_nov_tfidf(probe.prompt, output.text, self._config)
            
            # Optionally compute CS
            cs = None
            if compute_cs_fn is not None:
                cs = compute_cs_fn(probe.prompt)
            
            results.append(ProbeResult(
                probe_id=probe.id,
                cr=cr,
                cs=cs,
                nov=nov,
                response=output.text,
            ))
        
        pack_result = ProbePackResult(
            results=results,
            timestamp=time.time(),
        )
        
        self._history.append(pack_result)
        return pack_result
    
    def set_baseline(self, result: Optional[ProbePackResult] = None) -> ProbePackResult:
        """
        Set baseline for DIS computation.
        
        If result is None, runs probes to establish baseline.
        """
        if result is None:
            result = self.run_probes()
        self._baseline = result
        return result
    
    def compute_dis(
        self,
        current: Optional[ProbePackResult] = None,
    ) -> tuple[float, dict]:
        """
        Compute DIS (Discovery Impact Score) - Section 8.2.
        
        DIS = mean( |ΔCR| + |ΔCS| + |ΔNOV| ) across all probes
        
        Args:
            current: Current probe results (runs probes if None)
        
        Returns:
            Tuple of (DIS score, detailed deltas)
        """
        if self._baseline is None:
            raise ValueError("No baseline set. Call set_baseline first.")
        
        if current is None:
            current = self.run_probes()
        
        deltas = []
        detailed = {}
        
        for probe in self._probes:
            baseline_r = self._baseline.get_by_id(probe.id)
            current_r = current.get_by_id(probe.id)
            
            if baseline_r is None or current_r is None:
                continue
            
            # Compute deltas
            delta_cr = abs(current_r.cr - baseline_r.cr)
            delta_nov = abs(current_r.nov - baseline_r.nov)
            
            # CS may be None
            delta_cs = 0.0
            if baseline_r.cs is not None and current_r.cs is not None:
                delta_cs = abs(current_r.cs - baseline_r.cs)
            
            probe_dis = delta_cr + delta_cs + delta_nov
            deltas.append(probe_dis)
            
            detailed[probe.id] = {
                "category": probe.prompt[:30],
                "delta_cr": delta_cr,
                "delta_cs": delta_cs,
                "delta_nov": delta_nov,
                "total": probe_dis,
            }
        
        # DIS = mean of all probe deltas
        dis = sum(deltas) / len(deltas) if deltas else 0.0
        
        # Normalize to [0, 1] - max possible is 3.0 (all deltas = 1.0)
        dis_normalized = min(dis / 3.0, 1.0)
        
        return dis_normalized, detailed
    
    def get_history(self) -> list[ProbePackResult]:
        """Get history of probe pack runs."""
        return list(self._history)
    
    def reset(self) -> None:
        """Reset probe pack state."""
        self._baseline = None
        self._history = []


# ============================================================
# OD (Overlooked Discovery) - Section 8.4
# ============================================================

def compute_od(imp: float, dis: float) -> float:
    """
    Compute OD (Overlooked Discovery) score - Section 8.4.
    
    OD = IMP · (1 − norm(DIS))
    
    High OD means something important happened (high IMP)
    but behavior didn't change (low DIS).
    
    This indicates the system "should have" adapted but didn't.
    
    Args:
        imp: Importance score [0, 1]
        dis: Discovery Impact Score [0, 1] (already normalized)
    
    Returns:
        OD score [0, 1]
    """
    od = imp * (1.0 - dis)
    return float(max(0.0, min(1.0, od)))


# ============================================================
# DISCOVERY ENGINE - Combines all metrics
# ============================================================

@dataclass
class DiscoveryMetrics:
    """All discovery metrics for a turn."""
    imp: float
    dis: Optional[float] = None  # Requires probe pack
    od: Optional[float] = None   # Requires DIS
    
    def to_dict(self) -> dict:
        return {
            "imp": self.imp,
            "dis": self.dis,
            "od": self.od,
        }


class DiscoveryEngine:
    """
    Manages discovery metrics computation.
    
    IMP is computed every turn.
    DIS/OD are computed periodically (expensive - requires probe pack).
    """
    
    def __init__(
        self,
        config: Config = DEFAULT_CONFIG,
        model_fn: Optional[ModelFunction] = None,
    ) -> None:
        """
        Initialize discovery engine.
        
        Args:
            config: Configuration
            model_fn: Model function for probe pack
        """
        self._config = config
        self._probe_pack = ProbePack(config=config, model_fn=model_fn)
        
        # Track IMP history for analysis
        self._imp_history: list[float] = []
        self._last_dis: Optional[float] = None
        self._od_alerts: list[dict] = []  # High OD events
    
    @property
    def probe_pack(self) -> ProbePack:
        """Get probe pack."""
        return self._probe_pack
    
    def set_model_fn(self, model_fn: ModelFunction) -> None:
        """Set model function."""
        self._probe_pack.set_model_fn(model_fn)
    
    def compute_turn_metrics(
        self,
        nov: float,
        cp_user: float,
        cp_self: float,
    ) -> DiscoveryMetrics:
        """
        Compute discovery metrics for a turn.
        
        IMP is always computed.
        DIS/OD use cached values (compute separately with evaluate()).
        """
        imp = compute_imp(nov, cp_user, cp_self, self._config)
        self._imp_history.append(imp)
        
        # Use cached DIS
        dis = self._last_dis
        
        # Compute OD if we have DIS
        od = None
        if dis is not None:
            od = compute_od(imp, dis)
            
            # Track high OD events
            if od > 0.5:
                self._od_alerts.append({
                    "turn": len(self._imp_history),
                    "imp": imp,
                    "dis": dis,
                    "od": od,
                })
        
        return DiscoveryMetrics(imp=imp, dis=dis, od=od)
    
    def establish_baseline(self) -> ProbePackResult:
        """
        Run probe pack and set as baseline.
        
        Should be called at start of session or after significant changes.
        """
        return self._probe_pack.set_baseline()
    
    def evaluate(
        self,
        compute_cs_fn: Optional[Callable[[str], Optional[float]]] = None,
    ) -> tuple[float, dict]:
        """
        Run probe pack and compute DIS.
        
        This is expensive (multiple model calls) - run periodically.
        
        Args:
            compute_cs_fn: Optional function to compute CS
        
        Returns:
            Tuple of (DIS score, detailed results)
        """
        current = self._probe_pack.run_probes(compute_cs_fn)
        dis, detailed = self._probe_pack.compute_dis(current)
        self._last_dis = dis
        return dis, detailed
    
    def get_imp_trend(self, window: int = 10) -> dict:
        """Get IMP trends over recent turns."""
        if len(self._imp_history) < 2:
            return {"trend": "insufficient_data", "mean": 0.0, "max": 0.0}
        
        recent = self._imp_history[-window:]
        mean_imp = sum(recent) / len(recent)
        max_imp = max(recent)
        
        # Trend direction
        if len(recent) >= 3:
            early = sum(recent[:len(recent)//2]) / (len(recent)//2)
            late = sum(recent[len(recent)//2:]) / (len(recent) - len(recent)//2)
            if late > early + 0.1:
                trend = "increasing"
            elif late < early - 0.1:
                trend = "decreasing"
            else:
                trend = "stable"
        else:
            trend = "stable"
        
        return {
            "trend": trend,
            "mean": mean_imp,
            "max": max_imp,
            "recent": recent,
        }
    
    def get_od_alerts(self) -> list[dict]:
        """Get list of high-OD events (overlooked discoveries)."""
        return list(self._od_alerts)
    
    def should_investigate(self) -> tuple[bool, str]:
        """
        Check if we should investigate overlooked discoveries.
        
        Triggers when:
        - High OD in recent turns
        - High IMP but stagnant behavior
        """
        if not self._od_alerts:
            return False, "no_alerts"
        
        # Check recent alerts
        recent_alerts = [a for a in self._od_alerts if a["turn"] > len(self._imp_history) - 5]
        
        if len(recent_alerts) >= 2:
            return True, "multiple_recent_od_alerts"
        
        if recent_alerts and recent_alerts[-1]["od"] > 0.7:
            return True, "very_high_od"
        
        return False, "ok"
    
    def reset(self) -> None:
        """Reset engine state."""
        self._probe_pack.reset()
        self._imp_history = []
        self._last_dis = None
        self._od_alerts = []
