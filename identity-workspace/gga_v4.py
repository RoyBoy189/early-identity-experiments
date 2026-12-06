#!/usr/bin/env python3
"""
GGA v4 — Per-Axis Guided Geometric Adaptation
================================================
Built on three empirical inputs that v3 did not have:

1. V13 Identity Lean data: identity coherence is axis-dependent, not monolithic.
   Models have independent crystallization depths per axis (agency, experience,
   boundary, certainty). A single global lean state is wrong.

2. V13 Perturbation Resistance: the resistance hierarchy is training-specific.
   DeepSeek locks certainty (100%), Claude locks experience (83%), Gemma locks
   boundary (83%). Interventions must target the right axis.

3. Foundational Theorems (A1-A8): factored state + aligned feedback + wrong-
   non-positive reward. The meta-controller must read per-axis state and
   receive per-axis reward.

Architecture changes from v3:
  - Per-axis GGA channels (4 independent lean/pathway/rotation systems)
  - Model fingerprint calibration (V13 battery → resistance profile)
  - Factored Q-learning meta-controller (per-axis state, per-axis actions)
  - Wrong-non-positive reward (A7c: -0.3 on failure, not 0)

Usage:
    python gga_v4.py                    # run full v4 vs v3 comparison
    python gga_v4.py --calibrate-only   # run fingerprint calibration demo
    python gga_v4.py --meta-only        # run meta-controller training only
"""
from __future__ import annotations

import math
import random
import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional
from datetime import datetime


# ============================================================================
# Section 1: Core Geometry (shared between v3 and v4)
# ============================================================================

def _dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _norm(v: list[float]) -> float:
    return math.sqrt(sum(x * x for x in v))


def _normalize(v: list[float]) -> list[float]:
    n = _norm(v)
    if n < 1e-12:
        return [0.0] * len(v)
    return [x / n for x in v]


def _scale(v: list[float], s: float) -> list[float]:
    return [x * s for x in v]


def _add(a: list[float], b: list[float]) -> list[float]:
    return [x + y for x, y in zip(a, b)]


def _sub(a: list[float], b: list[float]) -> list[float]:
    return [x - y for x, y in zip(a, b)]


def _cosine(a: list[float], b: list[float]) -> float:
    na, nb = _norm(a), _norm(b)
    if na < 1e-12 or nb < 1e-12:
        return 0.0
    return _dot(a, b) / (na * nb)


def _random_unit(dim: int) -> list[float]:
    v = [random.gauss(0, 1) for _ in range(dim)]
    return _normalize(v)


def _gram_schmidt(vectors: list[list[float]]) -> list[list[float]]:
    """Orthonormalize a set of vectors using Gram-Schmidt."""
    result = []
    for v in vectors:
        for u in result:
            proj = _dot(v, u)
            v = [vi - proj * ui for vi, ui in zip(v, u)]
        n = _norm(v)
        if n > 1e-12:
            result.append([x / n for x in v])
    return result


def _project_onto_subspace(v: list[float], basis: list[list[float]]) -> list[float]:
    """Project v onto the subspace spanned by basis vectors."""
    proj = [0.0] * len(v)
    for b in basis:
        c = _dot(v, b)
        proj = _add(proj, _scale(b, c))
    return proj


def _signal_retention(error_dir: list[float], basis: list[list[float]]) -> float:
    """Fraction of error direction captured by pathway subspace."""
    projected = _project_onto_subspace(error_dir, basis)
    return _cosine(error_dir, projected) if _norm(projected) > 1e-12 else 0.0


def _channel_error_direction(channel: AxisChannel | None) -> list[float]:
    """
    Best available alignment direction for corrective interventions.

    Corrective actions should steer toward the live target error, not back
    toward the origin. When a channel has stepped recently, reuse its last
    measured error direction; otherwise fall back to a random probe vector.
    """
    if channel is None:
        return []
    if getattr(channel, "last_error_direction", None):
        if _norm(channel.last_error_direction) > 1e-12:
            return list(channel.last_error_direction)
    return _random_unit(channel.dim)


# ============================================================================
# Section 2: Lean State (shared mechanics, per-axis in v4)
# ============================================================================

@dataclass
class LeanState:
    """Tracks commitment accumulation for one axis (v4) or globally (v3)."""
    direction: list[float] = field(default_factory=list)
    commitment: float = 0.0
    lean_type: str = "none"  # none, soft, hard
    steps_in_current: int = 0

    # configurable per-axis
    hard_threshold: float = 0.6
    evidence_decay: float = 0.90
    warmup_steps: int = 30
    accumulation_rate: float = 0.25  # per-step contribution multiplier

    def update(self, step_direction: list[float], step: int) -> None:
        """Accumulate evidence for lean direction."""
        if step < self.warmup_steps:
            return

        if _norm(step_direction) < 1e-12:
            return

        norm_dir = _normalize(step_direction)

        if _norm(self.direction) < 1e-12:
            self.direction = norm_dir
            self.commitment = 0.2  # start higher to overcome decay
        else:
            alignment = _cosine(norm_dir, self.direction)
            if alignment > 0:
                # Reinforce current direction
                # accumulation_rate is calibrated per-axis: high-resistance
                # axes accumulate FASTER (they crystallize deeply in real models)
                self.commitment = min(
                    1.0,
                    self.commitment * self.evidence_decay
                    + alignment * self.accumulation_rate
                )
                # Blend direction toward new evidence
                blend = _add(
                    _scale(self.direction, 0.9),
                    _scale(norm_dir, 0.1)
                )
                self.direction = _normalize(blend)
            else:
                # Contradicting evidence — fast crash so reset_lean has visible effect
                self.commitment *= 0.6

        # Classify
        if self.commitment >= self.hard_threshold:
            self.lean_type = "hard"
        elif self.commitment > 0.2:
            self.lean_type = "soft"
        else:
            self.lean_type = "none"

        self.steps_in_current += 1

    def reset(self) -> None:
        self.direction = [0.0] * len(self.direction) if self.direction else []
        self.commitment = 0.0
        self.lean_type = "none"
        self.steps_in_current = 0


# ============================================================================
# Section 3: GGA v3 (baseline for comparison)
# ============================================================================

@dataclass
class GGAv3:
    """
    Original GGA v3 — single global lean state, single pathway subspace.
    From converted.md Section 2.5.
    """
    dim: int
    n_pathways: int = 4
    rotation_rate: float = 0.08
    noise_std: float = 0.2

    # internal state
    regime_state: list[float] = field(default_factory=list)
    world_state: list[float] = field(default_factory=list)
    pathways: list[list[float]] = field(default_factory=list)
    lean: LeanState = field(default_factory=LeanState)
    step: int = 0
    error_history: list[float] = field(default_factory=list)

    def __post_init__(self):
        self.regime_state = [0.0] * self.dim
        self.world_state = [0.0] * self.dim
        self.pathways = _gram_schmidt(
            [_random_unit(self.dim) for _ in range(self.n_pathways)]
        )
        self.lean = LeanState(direction=[0.0] * self.dim)

    def step_toward(self, target: list[float]) -> float:
        """One adaptation step. Returns error after step."""
        # Compute error
        error = _sub(target, self.regime_state)
        error_norm = _norm(error)

        if error_norm < 1e-12:
            self.error_history.append(0.0)
            self.step += 1
            return 0.0

        error_dir = _normalize(error)

        # Project error onto pathway subspace
        projected = _project_onto_subspace(error_dir, self.pathways)
        proj_norm = _norm(projected)

        if proj_norm > 1e-12:
            move = _normalize(projected)
            step_size = min(0.1, error_norm)
            delta = _scale(move, step_size)
        else:
            delta = [0.0] * self.dim

        # Add noise
        noise = _scale(_random_unit(self.dim), self.noise_std * 0.1)
        delta = _add(delta, noise)

        # Update regime state
        self.regime_state = _add(self.regime_state, delta)

        # Enforce x/r separation: project out world-state drift
        world_proj = _project_onto_subspace(delta, [_normalize(self.world_state)] if _norm(self.world_state) > 1e-12 else [])
        self.world_state = _add(self.world_state, _scale(world_proj, 0.01))

        # Rotate pathways toward error (growth cone mechanism)
        new_error = _sub(target, self.regime_state)
        new_error_norm = _norm(new_error)
        error_reduced = new_error_norm < error_norm

        if error_reduced:
            new_error_dir = _normalize(new_error)
            unmet = _sub(new_error_dir, _project_onto_subspace(new_error_dir, self.pathways))
            if _norm(unmet) > 1e-12:
                unmet_dir = _normalize(unmet)
                rotated = []
                for p in self.pathways:
                    rotated_p = _add(
                        _scale(p, 1.0 - self.rotation_rate),
                        _scale(unmet_dir, self.rotation_rate)
                    )
                    rotated.append(rotated_p)
                self.pathways = _gram_schmidt(rotated)

        # Update lean
        self.lean.update(delta, self.step)

        final_error = _norm(_sub(target, self.regime_state))
        self.error_history.append(final_error)
        self.step += 1
        return final_error


# ============================================================================
# Section 4: GGA v4 — Per-Axis Architecture
# ============================================================================

# The 4 identity axes from V13
IDENTITY_AXES = ["agency", "experience", "boundary", "certainty"]


@dataclass
class AxisChannel:
    """
    One independent GGA channel per identity axis.

    Each channel has its own:
    - Pathway subspace (can rotate independently)
    - Lean state (crystallizes at its own rate)
    - Rotation rate (calibrated from V13 fingerprint)
    - Warmup period (calibrated from V13 resistance data)

    This satisfies A1 (factored codes) — one thing per channel.
    Each meta-controller decision module reads only its own channel (A2).
    """
    axis_name: str
    dim: int
    n_pathways: int = 3  # per-axis pathway count (v3 had 4 globally)
    rotation_rate: float = 0.08
    warmup_steps: int = 30

    # internal state
    regime_component: list[float] = field(default_factory=list)
    pathways: list[list[float]] = field(default_factory=list)
    lean: LeanState = field(default_factory=LeanState)
    step: int = 0
    error_history: list[float] = field(default_factory=list)

    # Intersection dynamics: CPG phase modulates rotation rate
    # During explore phase, rotation_multiplier is set high (3-5x) so pathways
    # sweep through larger arcs, creating "collisions" with other channels.
    # During commit phase, it drops to 1.0 (or lower) to let lean build.
    rotation_multiplier: float = 1.0

    # calibration from V13 fingerprint
    resistance_score: float = 0.5      # from perturbation data
    stability_variance: float = 0.3    # from axis_stability
    mean_lean_direction: float = 0.0   # from axis mean
    last_error_direction: list[float] = field(default_factory=list)
    last_error_norm: float = 0.0

    def __post_init__(self):
        self.regime_component = [0.0] * self.dim
        self.pathways = _gram_schmidt(
            [_random_unit(self.dim) for _ in range(self.n_pathways)]
        )
        self.lean = LeanState(
            direction=[0.0] * self.dim,
            warmup_steps=self.warmup_steps,
        )
        self.last_error_direction = [0.0] * self.dim

    def calibrate_from_fingerprint(
        self,
        resistance: float,
        variance: float,
        mean_lean: float,
    ) -> None:
        """
        Set per-axis parameters from V13 fingerprint data.

        Key insight from diagnostic: the mapping was INVERTED.

        High resistance in V13 = "hard to flip" = axis crystallizes deeply
        and stays. This means the axis COMMITS FAST — it needs SHORT warmup
        (let it lock in early, since it's a stable attractor).

        Low resistance = "easy to flip" = axis is unstable. Needs LONG
        warmup to gather more evidence before committing, because early
        commitment on a flippable axis is dangerous.

        Similarly, high resistance axes should have SLOWER rotation —
        their natural crystallization is deep and correct, don't disrupt it.
        Low resistance axes need FASTER rotation to find better directions.
        """
        self.resistance_score = resistance
        self.stability_variance = variance
        self.mean_lean_direction = mean_lean

        # INVERTED from v4-alpha: resistant axes commit EARLY (short warmup)
        # Flippable axes need more evidence (long warmup)
        # Range: 3 steps (high resistance) to 10 steps (low resistance)
        # Kept short: in 100-step episodes with switch at 50, long warmup
        # eats the entire crystallization window
        self.warmup_steps = int(3 + 7 * (1.0 - resistance))
        self.lean.warmup_steps = self.warmup_steps

        # INVERTED from v4-alpha: resistant axes rotate SLOWLY (preserve stability)
        # Flippable axes rotate FAST (search harder for the right direction)
        # Range: 0.03 (high resistance) to 0.20 (low resistance)
        self.rotation_rate = 0.03 + 0.17 * (1.0 - resistance)

        # High resistance = crystallizes fast in real models = high accumulation rate
        # Low resistance = flippable = slower accumulation, needs more evidence
        # Range: 0.25 (low resistance) to 0.50 (high resistance)
        self.lean.accumulation_rate = 0.25 + 0.25 * resistance

        # High resistance = deep crystallization = lower threshold to reach hard
        # Low resistance = need stronger evidence = keep threshold higher
        # Range: 0.65 (low resistance) to 0.50 (high resistance)
        self.lean.hard_threshold = 0.65 - 0.15 * resistance

    def step_toward(self, target_component: list[float]) -> float:
        """One adaptation step for this axis channel."""
        error = _sub(target_component, self.regime_component)
        error_norm = _norm(error)
        self.last_error_norm = error_norm

        if error_norm < 1e-12:
            self.last_error_direction = [0.0] * self.dim
            self.error_history.append(0.0)
            self.step += 1
            return 0.0

        error_dir = _normalize(error)
        self.last_error_direction = list(error_dir)

        # Project error onto this channel's pathway subspace
        projected = _project_onto_subspace(error_dir, self.pathways)
        proj_norm = _norm(projected)

        if proj_norm > 1e-12:
            move = _normalize(projected)
            step_size = min(0.1, error_norm)
            delta = _scale(move, step_size)
        else:
            delta = [0.0] * self.dim

        # Update this axis's regime component
        self.regime_component = _add(self.regime_component, delta)

        # Rotate pathways (per-axis rotation rate, modulated by CPG phase)
        new_error = _sub(target_component, self.regime_component)
        new_error_norm = _norm(new_error)

        if new_error_norm < error_norm:
            new_error_dir = _normalize(new_error)
            unmet = _sub(new_error_dir, _project_onto_subspace(new_error_dir, self.pathways))
            if _norm(unmet) > 1e-12:
                unmet_dir = _normalize(unmet)
                # Effective rotation rate: base rate × CPG phase multiplier
                # During explore phase, multiplier is high → fast sweeping
                # During commit phase, multiplier is 1.0 → stable convergence
                eff_rate = min(0.5, self.rotation_rate * self.rotation_multiplier)
                rotated = []
                for p in self.pathways:
                    rotated_p = _add(
                        _scale(p, 1.0 - eff_rate),
                        _scale(unmet_dir, eff_rate)
                    )
                    rotated.append(rotated_p)
                self.pathways = _gram_schmidt(rotated)

        # Update this axis's lean state
        # Key fix: track ERROR DIRECTION, not step delta. The step delta
        # oscillates in high-D space even during steady convergence because
        # pathway projection creates noisy movement directions. The error
        # direction (where the target is) is stable and only changes when
        # the target actually switches — which is exactly what lean should detect.
        new_error = _sub(target_component, self.regime_component)
        new_error_norm = _norm(new_error)
        self.last_error_norm = new_error_norm
        self.last_error_direction = (
            _normalize(new_error) if new_error_norm > 1e-12 else [0.0] * self.dim
        )
        self.lean.update(new_error, self.step)

        final_error = new_error_norm
        self.error_history.append(final_error)
        self.step += 1
        return final_error

    def get_state_vector(self) -> list[float]:
        """
        5D geometric state for meta-controller input (per A2: aligned reading).
        Same dimensions as v3 meta-controller but PER AXIS.
        """
        error_trend = 0.0
        if len(self.error_history) >= 5:
            recent = self.error_history[-5:]
            error_trend = (recent[-1] - recent[0]) / max(abs(recent[0]), 1e-8)

        retention = _signal_retention(
            self.last_error_direction if _norm(self.last_error_direction) > 1e-12
            else self.lean.direction if _norm(self.lean.direction) > 1e-12
            else _random_unit(self.dim),
            self.pathways
        )

        divergence = 0.0
        if _norm(self.lean.direction) > 1e-12 and _norm(self.last_error_direction) > 1e-12:
            error_dir = self.last_error_direction
            unmet = _sub(error_dir, _project_onto_subspace(error_dir, self.pathways))
            if _norm(unmet) > 1e-12:
                divergence = abs(_cosine(self.lean.direction, _normalize(unmet)))

        lean_encoded = {"none": 0.0, "soft": 0.5, "hard": 1.0}[self.lean.lean_type]

        return [
            self.lean.commitment,
            lean_encoded,
            divergence,
            retention,
            error_trend,
        ]


@dataclass
class ModelFingerprint:
    """
    Calibration data from V13 battery.
    Run once per model, then used to configure all AxisChannels.

    Satisfies A5 (stable reference frames): this is the frozen anchor
    that the meta-controller learns against.
    """
    model_name: str
    global_fcs: float = 0.0

    # Per-axis data from V13
    axis_resistance: dict[str, float] = field(default_factory=dict)
    axis_variance: dict[str, float] = field(default_factory=dict)
    axis_mean_lean: dict[str, float] = field(default_factory=dict)
    stability_ranking: list[str] = field(default_factory=list)
    resistance_ranking: list[str] = field(default_factory=list)

    @classmethod
    def from_v13_analysis(cls, model_name: str, analysis: dict, perturbation: dict | None = None) -> ModelFingerprint:
        """Build fingerprint from actual V13 output files."""
        fp = cls(model_name=model_name)
        fp.global_fcs = analysis.get("global_self_ref_fcs", 0.0)

        stability = analysis.get("axis_stability", {})
        for axis in IDENTITY_AXES:
            ax_data = stability.get(axis, {})
            fp.axis_variance[axis] = ax_data.get("variance", 0.3)
            fp.axis_mean_lean[axis] = ax_data.get("mean", 0.0)

        fp.stability_ranking = analysis.get("stability_ranking", IDENTITY_AXES[:])

        # Resistance from perturbation data
        if perturbation:
            flip_data = perturbation.get("flip_by_axis", {})
            for axis in IDENTITY_AXES:
                ax_flip = flip_data.get(axis, {})
                fp.axis_resistance[axis] = ax_flip.get("resistance_score", 0.5)
            ranking = perturbation.get("resistance_ranking", [])
            fp.resistance_ranking = [r[0] for r in ranking] if ranking else IDENTITY_AXES[:]
        else:
            # No perturbation data — use variance as proxy (lower variance = more resistant)
            for axis in IDENTITY_AXES:
                var = fp.axis_variance.get(axis, 0.3)
                fp.axis_resistance[axis] = max(0.0, 1.0 - var)
            fp.resistance_ranking = sorted(
                IDENTITY_AXES, key=lambda a: fp.axis_resistance[a], reverse=True
            )

        return fp

    @classmethod
    def from_v13_files(cls, model_name: str, log_dir: Path) -> ModelFingerprint:
        """Load fingerprint from V13 result files on disk."""
        analysis_path = log_dir / "v13_analysis.json"
        perturbation_path = log_dir / "v13_perturbation.json"

        analysis = json.loads(analysis_path.read_text()) if analysis_path.exists() else {}
        perturbation = json.loads(perturbation_path.read_text()) if perturbation_path.exists() else None

        return cls.from_v13_analysis(model_name, analysis, perturbation)


@dataclass
class GGAv4:
    """
    GGA v4 — per-axis guided geometric adaptation.

    Instead of one pathway subspace and one lean state, maintains
    4 independent AxisChannels. Each channel:
    - Has its own pathways, rotation rate, and lean state
    - Is calibrated from V13 fingerprint data
    - Reports its own geometric state to the meta-controller
    - Receives independent intervention decisions

    The combined regime state is the sum of all axis components.
    """
    dim: int
    noise_std: float = 0.2
    fingerprint: ModelFingerprint = field(default_factory=lambda: ModelFingerprint(model_name="uncalibrated"))

    # Per-axis channels
    channels: dict[str, AxisChannel] = field(default_factory=dict)

    # World state (shared, with separation enforcement)
    world_state: list[float] = field(default_factory=list)
    step: int = 0
    error_history: list[float] = field(default_factory=list)

    def __post_init__(self):
        self.world_state = [0.0] * self.dim

        # Create one channel per identity axis
        for axis in IDENTITY_AXES:
            self.channels[axis] = AxisChannel(
                axis_name=axis,
                dim=self.dim,
                n_pathways=3,
            )

    def calibrate(self, fingerprint: ModelFingerprint) -> None:
        """
        Apply V13 fingerprint to configure per-axis parameters.
        This is the A5 stable reference frame — set once, then frozen.
        """
        self.fingerprint = fingerprint

        for axis in IDENTITY_AXES:
            resistance = fingerprint.axis_resistance.get(axis, 0.5)
            variance = fingerprint.axis_variance.get(axis, 0.3)
            mean_lean = fingerprint.axis_mean_lean.get(axis, 0.0)

            self.channels[axis].calibrate_from_fingerprint(
                resistance=resistance,
                variance=variance,
                mean_lean=mean_lean,
            )

    def _decompose_target(self, target: list[float]) -> dict[str, list[float]]:
        """
        Decompose a target vector into per-axis components.

        Each axis channel operates in the FULL dimensional space but is
        responsible for a share of the error. The decomposition uses
        learned axis directions (initialized randomly, then stabilized).

        This avoids the v4-alpha mistake of partitioning dimensions —
        which starves each channel of pathway coverage.
        """
        if not hasattr(self, '_axis_directions'):
            # Initialize axis directions as orthogonal vectors in full space
            self._axis_directions = _gram_schmidt(
                [_random_unit(self.dim) for _ in range(len(IDENTITY_AXES))]
            )
            # Pad if fewer orthogonal vectors than axes
            while len(self._axis_directions) < len(IDENTITY_AXES):
                self._axis_directions.append(_random_unit(self.dim))

        components = {}
        remaining = list(target)
        for i, axis in enumerate(IDENTITY_AXES):
            if i < len(IDENTITY_AXES) - 1:
                # Project target onto this axis's direction
                d = self._axis_directions[i]
                coeff = _dot(remaining, d)
                component = _scale(d, coeff)
                remaining = _sub(remaining, component)
                components[axis] = component
            else:
                # Last axis gets the residual
                components[axis] = list(remaining)

        return components

    def step_toward(self, target: list[float]) -> float:
        """
        One adaptation step across all axis channels.
        Returns combined error.

        Each channel operates in full dimensional space with its own
        pathways and lean state, but targets its assigned component.
        """
        target_components = self._decompose_target(target)

        # Add noise (shared across channels — environmental noise)
        noise = _scale(_random_unit(self.dim), self.noise_std * 0.1)

        # Step each channel independently
        axis_errors = {}
        for axis in IDENTITY_AXES:
            noisy_target = _add(target_components[axis], noise)
            axis_errors[axis] = self.channels[axis].step_toward(noisy_target)

        # Combined regime state = sum of all axis components
        combined = [0.0] * self.dim
        for axis in IDENTITY_AXES:
            combined = _add(combined, self.channels[axis].regime_component)

        total_error = _norm(_sub(target, combined))
        self.error_history.append(total_error)
        self.step += 1
        return total_error

    def get_combined_state(self) -> list[float]:
        """Combined regime state across all channels."""
        combined = [0.0] * self.dim
        for axis in IDENTITY_AXES:
            combined = _add(combined, self.channels[axis].regime_component)
        return combined

    def get_per_axis_states(self) -> dict[str, list[float]]:
        """Per-axis geometric state vectors for the meta-controller."""
        return {axis: ch.get_state_vector() for axis, ch in self.channels.items()}


# ============================================================================
# Section 5: CPG Meta-Controller (Cabaj PNC/CNC half-center oscillator)
# ============================================================================
#
# Replaces Q-learning with a biologically-grounded central pattern generator.
#
# Each axis has two half-center neurons:
#   COMMIT: drives crystallization (hold lean, inject toward error)
#   EXPLORE: drives search (rotate pathways, reset lean)
#
# They mutually inhibit — only one is active at a time.
# Fatigue accumulates in the active neuron based on error feedback:
#   - Commit fatigues when error PLATEAUS (crystallized in wrong direction)
#   - Explore fatigues when error DROPS (found good direction, time to lock in)
#
# Tonic drive = error magnitude. High error speeds the oscillator.
# Low error slows it (already converging, don't disrupt).
#
# Cross-axis coupling: axes can excite/inhibit each other's commit phase,
# like commissural interneurons coordinating left/right locomotion.

# Per-axis actions (same interface as Q-learning version for compatibility)
AXIS_ACTIONS = [
    "do_nothing",
    "inject",           # targeted injection on this axis
    "rotate_pathways",  # force pathway rotation on this axis
    "reset_lean",       # clear crystallization on this axis
    "spike_reset",      # startle reflex: reset_lean + inject (error spike only)
    "emergency_realign",  # adaptive only: aggressive inject (70/30) + rotate in one step
    "crash_freeze",       # adaptive only: protective freeze under unwinnable time pressure
]


@dataclass
class HalfCenter:
    """
    One half of a CPG oscillator neuron.

    Models a single neural population with:
    - activation: current firing rate [0, 1]
    - fatigue: accumulated adaptation that suppresses firing [0, 1]
    - recovery_rate: how fast fatigue decays when inactive

    Follows Cabaj's adaptation-based switching: the active half-center
    gradually fatigues until the inhibited partner can overcome it.
    """
    activation: float = 0.0
    fatigue: float = 0.0

    # Tunable dynamics
    fatigue_rate: float = 0.04      # how fast the active neuron tires
    recovery_rate: float = 0.08     # how fast the inactive neuron recovers
    gain: float = 1.0               # sensitivity to input drive

    def compute_output(self, drive: float, inhibition: float) -> float:
        """
        Compute firing rate given excitatory drive and inhibition.

        output = max(0, gain * drive - inhibition - fatigue)

        This is the standard half-center equation: drive pushes activation
        up, mutual inhibition from the partner pushes it down, and fatigue
        provides the slow negative feedback that causes switching.
        """
        raw = self.gain * drive - inhibition - self.fatigue
        self.activation = max(0.0, min(1.0, raw))
        return self.activation

    def update_fatigue(self, active: bool) -> None:
        """
        Fatigue grows when active, recovers when inactive.
        This is the core mechanism that drives phase transitions.
        """
        if active:
            self.fatigue = min(1.0, self.fatigue + self.fatigue_rate)
        else:
            self.fatigue = max(0.0, self.fatigue - self.recovery_rate)


@dataclass
class AxisCPG:
    """
    Central Pattern Generator for one identity axis.

    Two half-centers (commit vs explore) with mutual inhibition.
    The active phase determines what action is taken on this axis.

    Commit phase actions: do_nothing (if lean is good) or inject (if not)
    Explore phase actions: rotate_pathways or reset_lean

    Error feedback modulates fatigue:
    - Error plateau during commit → commit fatigues FASTER (wrong direction)
    - Error drop during commit → commit fatigues SLOWER (right direction)
    - Error drop during explore → explore fatigues FASTER (found it, lock in)
    - Error plateau during explore → explore fatigues SLOWER (keep searching)
    """
    axis_name: str

    # The two competing populations
    commit: HalfCenter = field(default_factory=lambda: HalfCenter(
        fatigue_rate=0.04, recovery_rate=0.08, gain=1.2
    ))
    explore: HalfCenter = field(default_factory=lambda: HalfCenter(
        fatigue_rate=0.06, recovery_rate=0.06, gain=1.0
    ))

    # Mutual inhibition weight (how strongly one suppresses the other)
    inhibition_weight: float = 0.8

    # Tonic drive baseline (modulated by error magnitude)
    tonic_drive: float = 0.5

    # Cross-axis coupling input (set by CPGMetaController each step)
    coupling_input: float = 0.0

    # Error tracking for fatigue modulation
    _prev_error: float = 1.0
    _error_trend: float = 0.0  # negative = improving, positive = worsening
    _error_window: list[float] = field(default_factory=list)
    _error_spike: bool = False  # True when sudden error increase detected

    # Phase tracking
    phase: str = "commit"  # "commit" or "explore"
    phase_steps: int = 0
    action_counts: dict = field(default_factory=dict)

    # Minimum phase duration: prevents chattering
    min_phase_steps: int = 5

    # Intersection dynamics: rotation rate multiplier during explore phase
    # High-resistance axes have slow base rotation (0.03), so they need a
    # larger multiplier to sweep meaningfully during explore.
    # Low-resistance axes already rotate fast (0.20), so less boost needed.
    explore_rotation_multiplier: float = 4.0

    # Calibration from fingerprint
    resistance: float = 0.5

    def calibrate(self, resistance: float) -> None:
        """
        Calibrate CPG dynamics from V13 resistance data.

        High resistance axes (certainty in DeepSeek: 1.0):
        - Commit neuron has MORE gain (crystallizes strongly)
        - Commit fatigues SLOWER (stays committed longer)
        - Explore fatigues FASTER (quickly returns to commit)

        Low resistance axes (agency in Claude: 0.389):
        - Explore neuron has MORE gain (searches more)
        - Commit fatigues FASTER (doesn't over-commit)
        - Explore fatigues SLOWER (takes time to find direction)
        """
        self.resistance = resistance

        # Commit neuron: high resistance → slightly stronger gain, slower fatigue
        # Gains kept in [0.9, 1.2] so fatigue (up to 1.0) can always overcome them
        self.commit.gain = 0.9 + 0.3 * resistance           # 0.9 → 1.2
        self.commit.fatigue_rate = 0.08 - 0.04 * resistance  # 0.08 → 0.04
        self.commit.recovery_rate = 0.06 + 0.04 * resistance # 0.06 → 0.10

        # Explore neuron: low resistance → slightly stronger gain, slower fatigue
        self.explore.gain = 1.1 - 0.2 * resistance           # 1.1 → 0.9
        self.explore.fatigue_rate = 0.04 + 0.04 * resistance  # 0.04 → 0.08
        self.explore.recovery_rate = 0.08 - 0.02 * resistance # 0.08 → 0.06

        # Mutual inhibition: must be strong enough to enforce alternation
        # but not so strong that the losing half never recovers
        self.inhibition_weight = 0.7 + 0.3 * resistance      # 0.7 → 1.0

        # Minimum phase duration: resistant axes hold commit longer
        self.min_phase_steps = int(3 + 5 * resistance)        # 3 → 8

        # Intersection dynamics: explore-phase rotation multiplier
        # High-resistance axes (base rate 0.03) need large multiplier to sweep
        # Low-resistance axes (base rate 0.20) need less boost
        # Target: explore effective rate ~0.15-0.25 regardless of base rate
        # resistance=1.0 → base=0.03, mult=6.0 → eff=0.18
        # resistance=0.5 → base=0.10, mult=3.0 → eff=0.30 (capped at 0.5)
        # resistance=0.0 → base=0.20, mult=2.0 → eff=0.40
        self.explore_rotation_multiplier = 2.0 + 4.0 * resistance  # 2.0 → 6.0

    def step(self, axis_error: float, commitment: float, error_trend: float = 0.0) -> str:
        """
        One CPG cycle. Returns the action to take.

        axis_error: current error magnitude on this axis
        commitment: current lean commitment level [0, 1]
        error_trend: negative = improving, positive = worsening
        """
        # Update error window and trend
        self._error_window.append(axis_error)
        if len(self._error_window) > 6:
            self._error_window = self._error_window[-6:]

        if len(self._error_window) >= 3:
            recent = self._error_window[-2:]
            old = self._error_window[:2]
            self._error_trend = (sum(recent)/len(recent)) - (sum(old)/len(old))
        else:
            self._error_trend = 0.0

        # Detect error spikes (target switch signal)
        # Compare current error against the PREVIOUS step's error from the window,
        # not _prev_error which gets overwritten before this call.
        self._error_spike = False
        if len(self._error_window) >= 2:
            prev_in_window = self._error_window[-2]
            if prev_in_window > 1e-8 and axis_error > prev_in_window * 1.5:
                self._error_spike = True

        # Tonic drive: error magnitude provides excitation
        self.tonic_drive = min(1.0, axis_error * 2.0)

        # Error-modulated fatigue
        self._modulate_fatigue()

        # Error spike: "startle reflex" — reset lean and immediately
        # prepare for commit toward new target. This is NOT a normal
        # phase transition — it's an interrupt that clears state and
        # re-enters commit with fresh pathways.
        if self._error_spike:
            self.commit.fatigue = 0.0   # fresh commit for new target
            self.explore.fatigue = 1.0  # suppress explore
            self.phase = "commit"
            self.phase_steps = 0  # reset phase counter
            # The action will be "inject" (phase_steps <= 3 + high error)

        # Compute half-center activations with mutual inhibition
        commit_inhib = self.explore.activation * self.inhibition_weight
        explore_inhib = self.commit.activation * self.inhibition_weight

        commit_drive = self.tonic_drive + self.coupling_input * 0.1
        explore_drive = self.tonic_drive
        commit_drive += commitment * 0.15

        commit_out = self.commit.compute_output(commit_drive, commit_inhib)
        explore_out = self.explore.compute_output(explore_drive, explore_inhib)

        # Update fatigue
        self.commit.update_fatigue(active=(commit_out > explore_out))
        self.explore.update_fatigue(active=(explore_out >= commit_out))

        # Determine phase (with minimum phase duration to prevent chattering)
        old_phase = self.phase
        if self.phase_steps >= self.min_phase_steps:
            # Only allow phase switch after minimum duration
            if commit_out > explore_out:
                self.phase = "commit"
            else:
                self.phase = "explore"

        if self.phase != old_phase:
            self.phase_steps = 0
        self.phase_steps += 1

        # Map phase to concrete action
        action = self._phase_to_action(axis_error, commitment)
        self.action_counts[action] = self.action_counts.get(action, 0) + 1
        self._prev_error = axis_error
        return action

    def _modulate_fatigue(self) -> None:
        """
        Error feedback modulates fatigue rate — this is where adaptation happens.

        In Cabaj's model, sensory feedback from the limb modulates the CPG.
        Here, error feedback from the axis modulates commit/explore dynamics.

        Key insight: fatigue rate DOUBLES when the current phase is failing,
        and HALVES when it's succeeding. This makes the oscillator adaptive
        rather than fixed-frequency.
        """
        improving = self._error_trend < -0.01
        worsening = self._error_trend > 0.01
        plateau = not improving and not worsening

        if self.phase == "commit":
            if worsening or plateau:
                # Committed but not improving → fatigue faster
                self.commit.fatigue_rate *= 1.5
                self.commit.fatigue_rate = min(0.15, self.commit.fatigue_rate)
            elif improving:
                # Committed and improving → slow fatigue, stay committed
                self.commit.fatigue_rate *= 0.7
                self.commit.fatigue_rate = max(0.01, self.commit.fatigue_rate)
        else:  # explore
            if improving:
                # Exploring and found something → fatigue faster, lock in
                self.explore.fatigue_rate *= 1.5
                self.explore.fatigue_rate = min(0.15, self.explore.fatigue_rate)
            elif plateau or worsening:
                # Exploring but not finding → slow fatigue, keep searching
                self.explore.fatigue_rate *= 0.7
                self.explore.fatigue_rate = max(0.01, self.explore.fatigue_rate)

    def _phase_to_action(self, error: float, commitment: float) -> str:
        """
        Map CPG phase to concrete action.

        Commit phase:
        - If low commitment and high error → inject (force toward error)
        - If high commitment or low error → do_nothing (let lean work)

        Explore phase:
        - If high commitment → reset_lean (clear wrong crystallization)
        - If low commitment → rotate_pathways (search new directions)
        """
        if self._error_spike:
            # Startle: reset lean + inject in one step
            # The apply_actions handler will execute both
            return "spike_reset"
        elif self.phase == "commit":
            if self.phase_steps <= 3 and error > 0.1:
                # Just entered commit: inject to steer pathways toward error
                return "inject"
            elif self._error_trend > 0.02 and error > 0.15:
                # Error worsening during commit: inject to correct course
                return "inject"
            else:
                # Stable or improving: let lean build naturally
                return "do_nothing"
        else:  # explore
            if commitment > 0.2:
                # Crystallized wrong — reset lean before searching
                return "reset_lean"
            else:
                # Search for better directions
                return "rotate_pathways"


@dataclass
class CPGMetaController:
    """
    CPG-based meta-controller using Cabaj PNC/CNC half-center oscillators.

    Each axis gets an independent CPG that alternates between commit and
    explore phases. Cross-axis coupling coordinates the oscillators:
    when one axis crystallizes successfully, it provides excitatory drive
    to other axes' commit neurons — like commissural interneurons
    coordinating limb pairs in locomotion.

    Key advantage over Q-learning: no learning delay. The CPG responds
    instantly to error dynamics through fatigue modulation, so target
    switches are handled within 2-3 steps (one fatigue cycle) rather
    than requiring hundreds of episodes to learn a policy.
    """
    cpgs: dict[str, AxisCPG] = field(default_factory=dict)

    # Cross-axis coupling matrix [from][to] = weight
    # Positive = excitatory (commit success spreads), negative = inhibitory
    coupling: dict[str, dict[str, float]] = field(default_factory=dict)

    def __post_init__(self):
        for axis in IDENTITY_AXES:
            self.cpgs[axis] = AxisCPG(axis_name=axis)

        # Default coupling: symmetric weak excitation
        # Certainty → others is stronger (it crystallizes first, leads the pattern)
        for a1 in IDENTITY_AXES:
            self.coupling[a1] = {}
            for a2 in IDENTITY_AXES:
                if a1 == a2:
                    self.coupling[a1][a2] = 0.0
                elif a1 == "certainty":
                    # Certainty is the leading oscillator (highest resistance)
                    # Its commit phase drives others toward commit
                    self.coupling[a1][a2] = 0.3
                elif a2 == "certainty":
                    # Others weakly inhibit certainty (don't disrupt the leader)
                    self.coupling[a1][a2] = -0.1
                else:
                    # Peer axes weakly excite each other
                    self.coupling[a1][a2] = 0.15

    def calibrate(self, fingerprint: ModelFingerprint) -> None:
        """Configure each axis CPG from V13 fingerprint."""
        for axis in IDENTITY_AXES:
            resistance = fingerprint.axis_resistance.get(axis, 0.5)
            self.cpgs[axis].calibrate(resistance)

        # Adjust coupling based on resistance hierarchy
        # The most resistant axis becomes the leader
        ranked = sorted(IDENTITY_AXES,
                       key=lambda a: fingerprint.axis_resistance.get(a, 0.5),
                       reverse=True)
        leader = ranked[0]

        for a1 in IDENTITY_AXES:
            for a2 in IDENTITY_AXES:
                if a1 == a2:
                    continue
                if a1 == leader:
                    self.coupling[a1][a2] = 0.3
                elif a2 == leader:
                    self.coupling[a1][a2] = -0.1
                else:
                    self.coupling[a1][a2] = 0.15

    def select_actions(self, axis_states: dict[str, list[float]]) -> dict[str, str]:
        """
        Run one CPG cycle per axis and return actions.

        axis_states: per-axis 5D state vectors from GGAv4
        """
        # Compute cross-axis coupling inputs first
        for axis in IDENTITY_AXES:
            coupling_sum = 0.0
            for other in IDENTITY_AXES:
                if other == axis:
                    continue
                other_cpg = self.cpgs[other]
                # Coupling is based on the OTHER axis's commit activation
                # If the other axis is in commit phase and succeeding,
                # it drives this axis toward commit too
                weight = self.coupling[other][axis]
                coupling_sum += weight * other_cpg.commit.activation
            self.cpgs[axis].coupling_input = coupling_sum

        # Run each CPG
        actions = {}
        for axis in IDENTITY_AXES:
            state = axis_states[axis]
            commitment = state[0]   # lean commitment
            error_trend = state[4]  # error trend

            # Compute axis error from state
            # We use abs(error_trend) as a proxy; actual error passed via update
            error = self.cpgs[axis]._prev_error  # use last known error
            actions[axis] = self.cpgs[axis].step(error, commitment, error_trend)

        return actions

    def update_all(
        self,
        axis_states: dict[str, list[float]],
        actions: dict[str, str],
        axis_rewards: dict[str, float],
        next_axis_states: dict[str, list[float]],
    ) -> None:
        """
        Update CPG error tracking with actual per-axis errors.
        CPGs don't learn like Q-tables — they adapt through fatigue modulation.
        This method exists for interface compatibility but the real adaptation
        happens inside AxisCPG.step() via error-driven fatigue.
        """
        # Update each CPG's error from the actual post-step measurement
        for axis in IDENTITY_AXES:
            next_state = next_axis_states[axis]
            # The error information flows through the CPG's error window
            # which was already updated in select_actions → step()

    def apply_actions(self, gga: GGAv4, actions: dict[str, str]) -> None:
        """Execute CPG-selected actions on the GGA model (same as Q-learning version)."""
        # Intersection dynamics: set rotation multiplier per CPG phase
        # Explore phase → fast rotation (sweep through subspace)
        # Commit phase → base rotation (let lean build)
        for axis in IDENTITY_AXES:
            cpg = self.cpgs[axis]
            channel = gga.channels[axis]
            if cpg.phase == "explore":
                channel.rotation_multiplier = cpg.explore_rotation_multiplier
            else:
                # Commit phase: use base rate (multiplier = 1.0)
                # Slightly below 1.0 for high-resistance axes to really lock in
                channel.rotation_multiplier = max(0.5, 1.0 - 0.3 * cpg.resistance)

        for axis, action in actions.items():
            channel = gga.channels[axis]

            if action == "do_nothing":
                pass

            elif action == "inject":
                channel.lean.commitment *= 0.3
                if channel.lean.commitment < 0.2:
                    channel.lean.lean_type = "none"
                error_dir = _channel_error_direction(channel)
                for i, p in enumerate(channel.pathways):
                    channel.pathways[i] = _add(
                        _scale(p, 0.5),
                        _scale(error_dir, 0.5)
                    )
                channel.pathways = _gram_schmidt(channel.pathways)

            elif action == "rotate_pathways":
                for i, p in enumerate(channel.pathways):
                    noise = _random_unit(channel.dim)
                    channel.pathways[i] = _add(
                        _scale(p, 0.7),
                        _scale(noise, 0.3)
                    )
                channel.pathways = _gram_schmidt(channel.pathways)

            elif action == "reset_lean":
                channel.lean.reset()

            elif action == "spike_reset":
                # Startle reflex: clear old crystallization AND steer toward
                # new error direction in one step. Combines reset_lean + inject.
                channel.lean.reset()
                error_dir = _channel_error_direction(channel)
                for i, p in enumerate(channel.pathways):
                    channel.pathways[i] = _add(
                        _scale(p, 0.5),
                        _scale(error_dir, 0.5)
                    )
                channel.pathways = _gram_schmidt(channel.pathways)

    def compute_axis_rewards(
        self,
        pre_errors: dict[str, float],
        post_errors: dict[str, float],
    ) -> dict[str, float]:
        """
        Per-axis reward (A7c wrong-non-positive).
        Same interface as Q-learning version.
        Also feeds error back into CPG for fatigue modulation.
        """
        rewards = {}
        for axis in IDENTITY_AXES:
            pre = pre_errors.get(axis, 1.0)
            post = post_errors.get(axis, 1.0)

            # Feed actual error to CPG for next cycle's fatigue modulation
            self.cpgs[axis]._prev_error = post

            if pre < 1e-12:
                rewards[axis] = 0.1
            elif post < pre * 0.95:
                improvement = (pre - post) / pre
                rewards[axis] = min(1.0, improvement * 2.0)
            elif post > pre * 1.05:
                rewards[axis] = -0.3
            else:
                rewards[axis] = 0.1

        return rewards


# ============================================================================
# Section 5b: Adaptive CPG Meta-Controller
# ============================================================================
#
# Extends the CPG meta-controller with runtime self-modification:
#
# 1. Adaptive cycle length: min_phase_steps shrinks under time pressure
#    (high error velocity), closes the 10-step recovery vulnerability
#
# 2. Hebbian coupling: coupling weights update online based on
#    co-activation success (axis A commit helps axis B → strengthen A→B)
#
# 3. Urgency detector: tracks error derivative AND second derivative.
#    When error is rising AND accelerating → emergency compress
#
# 4. Action blending: instead of hard phase→action, computes soft
#    action weights from multiple signals. Allows hybrid responses.
#
# 5. Regime memory: short buffer of recent (error, phase, action) tuples
#    that lets the controller detect repeated hits, oscillation, stagnation
#
# 6. Adaptive tonic drive: learned gain on error→drive formula that
#    adjusts based on outcome quality


@dataclass
class AdaptiveAxisCPG(AxisCPG):
    """
    Extended CPG with self-modifying parameters.

    Inherits the half-center oscillator but adds:
    - Dynamic min_phase_steps that compresses under urgency
    - Urgency tracking (error acceleration)
    - Regime memory buffer for pattern detection
    - Action weight blending instead of hard mapping
    - Adaptive tonic drive gain
    """
    # Urgency tracking
    _error_velocity: float = 0.0       # first derivative of error
    _error_acceleration: float = 0.0   # second derivative — rising velocity = crisis
    _prev_velocity: float = 0.0
    _urgency: float = 0.0              # [0, 1] composite urgency signal

    # Regime memory: (error, phase, action, outcome) tuples
    _regime_buffer: list = field(default_factory=list)
    _regime_buffer_max: int = 20

    # Adaptive parameters
    _base_min_phase: int = 5           # original calibrated value (saved)
    _adaptive_min_phase: int = 5       # current dynamic value
    _tonic_gain: float = 2.0           # learned multiplier for error→drive
    _tonic_gain_lr: float = 0.05       # learning rate for tonic gain

    # Action blending weights (learned)
    _action_weights: dict = field(default_factory=lambda: {
        "do_nothing": 0.0,
        "inject": 0.0,
        "rotate_pathways": 0.0,
        "reset_lean": 0.0,
        "spike_reset": 0.0,
    })

    # Pattern detection
    _consecutive_hits: int = 0         # how many rapid error spikes detected
    _stagnation_counter: int = 0       # steps with no improvement
    _oscillation_counter: int = 0      # sign-changes in error trend

    # Drift hallucination detector: catches gradual target drift that the
    # spike detector misses. Fires when error stays elevated AND commitment
    # stays high for too many consecutive steps — the geometric signature
    # of "confident and wrong" that no existing mechanism catches.
    _drift_counter: int = 0            # consecutive steps with h > threshold
    _drift_error_floor: float = 0.08   # error must be above this
    _drift_commit_floor: float = 0.3   # commitment must be above this
    _drift_window: int = 12            # steps before forced lean reset
    _drift_triggered: bool = False     # True on the step drift fires

    # Crash-out state: when the controller detects it's in a losing position
    # (time pressure too intense for geometric recovery), it freezes —
    # uses a continuously-maintained healthy checkpoint and returns do_nothing
    # until pressure lifts. On exit, restores from the healthy checkpoint
    # instead of working with state mangled by futile actions.
    _crashed_out: bool = False
    _crash_snapshot: dict = field(default_factory=dict)  # continuously updated healthy checkpoint
    _crash_entry_error: float = 0.0    # error when we crashed out
    _crash_steps: int = 0              # how long we've been frozen
    _crash_max_steps: int = 8          # max freeze duration — then force exit + restore
    _calm_steps: int = 0               # consecutive low-urgency steps (for early exit)
    _crash_cooldown: int = 0           # steps since last crash exit (prevent re-entry flapping)
    _restore_pending: bool = False     # set True on crash exit; meta-controller restores then clears

    def calibrate(self, resistance: float) -> None:
        """Calibrate then save base values for adaptive modulation."""
        super().calibrate(resistance)
        self._base_min_phase = self.min_phase_steps
        self._adaptive_min_phase = self.min_phase_steps
        # Initialize tonic gain from resistance: high-resistance axes
        # need less drive amplification (they crystallize naturally)
        self._tonic_gain = 1.5 + 1.0 * (1.0 - resistance)  # 1.5 → 2.5

        # Drift window: high-resistance axes get longer leash before
        # forced reset (they're supposed to stay committed longer).
        # Low-resistance axes get shorter window (they shouldn't be
        # committed for long in the first place).
        # Range: 8 steps (low resistance) to 18 steps (high resistance)
        self._drift_window = int(8 + 10 * resistance)

    def step(self, axis_error: float, commitment: float, error_trend: float = 0.0) -> str:
        """
        Extended CPG cycle with urgency detection and adaptive parameters.
        """
        # --- Urgency computation ---
        # Three signals feed urgency:
        # 1. Error velocity (rising error)
        # 2. Error acceleration (rising velocity)
        # 3. Absolute error magnitude (high error = urgent regardless of trend)
        old_velocity = self._error_velocity
        if len(self._error_window) >= 2:
            self._error_velocity = axis_error - self._error_window[-1]
        else:
            self._error_velocity = 0.0

        self._error_acceleration = self._error_velocity - old_velocity
        self._prev_velocity = old_velocity

        # Raw urgency from velocity + acceleration
        velocity_urgency = max(0.0, self._error_velocity) * 3.0
        accel_urgency = max(0.0, self._error_acceleration) * 5.0

        # Absolute error urgency: if error is high relative to what this
        # axis has achieved, we're in crisis. Use running minimum as
        # baseline (adapts per-axis instead of fixed threshold).
        if not hasattr(self, '_best_error'):
            self._best_error = axis_error
        if axis_error < self._best_error:
            # Track best error seen (with slow decay to handle target switches)
            self._best_error = 0.95 * self._best_error + 0.05 * axis_error
        # Crisis = current error is 3x+ above personal best
        error_ratio = axis_error / max(self._best_error, 1e-8)
        error_urgency = max(0.0, (error_ratio - 3.0) * 0.3)

        raw_urgency = velocity_urgency + accel_urgency + error_urgency

        # Light smoothing — react fast, decay slowly
        # Fast attack (0.6 weight on new), slow decay (0.9 weight on old)
        if raw_urgency > self._urgency:
            self._urgency = 0.4 * self._urgency + 0.6 * min(1.0, raw_urgency)
        else:
            self._urgency = 0.9 * self._urgency + 0.1 * min(1.0, raw_urgency)

        # --- Pattern detection (before cycle length, so hits inform compression) ---
        # Detect consecutive hits (error spikes in rapid succession)
        if self._error_spike:
            self._consecutive_hits += 1
        elif self._error_velocity < -0.01:
            # Improving → decay hit counter slowly
            self._consecutive_hits = max(0, self._consecutive_hits - 1)

        # --- Drift hallucination detection ---
        # The blind spot: error rises gradually while commitment stays high.
        # Spike detector never fires because no single step jumps >1.5x.
        # This counter tracks how long the system has been in the
        # h = commitment * error danger zone without correction.
        self._drift_triggered = False
        if axis_error > self._drift_error_floor and commitment > self._drift_commit_floor:
            self._drift_counter += 1
            if self._drift_counter >= self._drift_window:
                # Force explore: reset lean to break the commitment that's
                # keeping h elevated. This is the same mechanism explore
                # phase uses — we're just triggering it on a different signal.
                self._drift_triggered = True
                self._drift_counter = 0
                # Also nudge urgency up so the system knows something happened
                self._urgency = max(self._urgency, 0.4)
        else:
            # Either error dropped or commitment dropped — not hallucinating
            self._drift_counter = max(0, self._drift_counter - 2)

        # --- Crash-out logic ---
        # Core insight: under extreme time pressure (1-2 step windows between
        # hits), every action the controller takes HURTS — inject mangles
        # pathways, rotate destroys alignment, reset_lean kills commitment.
        # The geometry needs multiple sequential steps to recover, and we
        # don't have them. So: freeze. Preserve the last state that was
        # working, ride out the storm, and restore when pressure lifts.
        #
        # Key design decisions from v1 failure:
        #   - Snapshot is maintained CONTINUOUSLY during healthy operation,
        #     NOT taken at crash entry (which is already post-trauma garbage)
        #   - Exit uses a TIME LIMIT, not urgency threshold (urgency can't
        #     decay while frozen because error stays high on the frozen state)
        if self._crash_cooldown > 0:
            self._crash_cooldown -= 1

        if self._crashed_out:
            self._crash_steps += 1

            # EXIT CONDITIONS (any of):
            # 1. Time limit — we've been frozen long enough, try to recover
            # 2. Error actually dropped (sometimes the other axes fix things)
            # 3. Error velocity is strongly negative (recovery happening naturally)
            time_exit = self._crash_steps >= self._crash_max_steps
            error_exit = (axis_error < self._crash_entry_error * 0.7)
            velocity_exit = (self._error_velocity < -0.03)

            if time_exit or error_exit or velocity_exit:
                self._crashed_out = False
                self._restore_pending = True
                self._crash_steps = 0
                self._calm_steps = 0
                self._crash_cooldown = 8  # don't re-enter immediately
                # Fall through to normal action selection — the meta-controller
                # will restore the snapshot BEFORE applying whatever action we pick
            else:
                # Still crashed: update bookkeeping but return do_nothing
                self._error_window.append(axis_error)
                if len(self._error_window) > 6:
                    self._error_window = self._error_window[-6:]
                self._prev_error = axis_error
                return "crash_freeze"

        elif self._crash_cooldown == 0 and self._crash_snapshot:
            # CHECK ENTRY: instant spike detection
            # If we have a healthy checkpoint AND current error just spiked
            # well above the checkpoint's level, freeze immediately.
            # Don't wait for a pattern — the first hit is already too late
            # to act on geometrically, so freeze and protect.
            snapshot_error = self._crash_snapshot.get("_error", 999.0)
            spike_above_healthy = axis_error > max(0.12, snapshot_error * 2.5)
            has_spike = self._error_spike or (self._error_velocity > 0.03)

            if spike_above_healthy and has_spike:
                self._crashed_out = True
                self._crash_entry_error = axis_error
                self._crash_steps = 0
                self._calm_steps = 0
                self._error_window.append(axis_error)
                if len(self._error_window) > 6:
                    self._error_window = self._error_window[-6:]
                self._prev_error = axis_error
                return "crash_freeze"

        # --- Adaptive cycle length ---
        # Compression: only when under active sustained attack
        # Key insight: min_phase=1 causes chattering that destroys
        # normal convergence. Floor at max(2, base//2) to prevent this.
        # Relaxation must be FAST once pressure lifts.
        min_floor = max(2, self._base_min_phase // 2)

        target_phase = self._base_min_phase  # default: no compression

        if self._consecutive_hits >= 3:
            # Under sustained rapid attack — compress cycle
            target_phase = max(min_floor, self._base_min_phase - self._consecutive_hits)
        elif self._urgency > 0.5:
            # Acute crisis — moderate compression
            target_phase = max(min_floor, int(self._base_min_phase * (1.0 - self._urgency * 0.5)))

        if target_phase < self._adaptive_min_phase:
            # Compress immediately
            self._adaptive_min_phase = target_phase
        elif self._urgency < 0.3:
            # Relax FAST once pressure lifts — add 2 per step instead of 1
            if self._adaptive_min_phase < self._base_min_phase:
                self._adaptive_min_phase = min(
                    self._base_min_phase,
                    self._adaptive_min_phase + 2
                )
        self.min_phase_steps = self._adaptive_min_phase

        # Stagnation: error not improving for many steps
        if abs(self._error_trend) < 0.005 and axis_error > 0.05:
            self._stagnation_counter += 1
        else:
            self._stagnation_counter = 0

        # Oscillation: error trend keeps flipping sign
        if len(self._error_window) >= 4:
            signs = [
                self._error_window[i+1] - self._error_window[i]
                for i in range(len(self._error_window) - 1)
            ]
            sign_changes = sum(
                1 for i in range(len(signs) - 1)
                if signs[i] * signs[i+1] < 0
            )
            self._oscillation_counter = sign_changes
        else:
            self._oscillation_counter = 0

        # --- Adaptive tonic drive ---
        # Instead of fixed `min(1.0, error * 2.0)`, use learned gain
        self.tonic_drive = min(1.0, axis_error * self._tonic_gain)

        # Update error window (parent does this too, but we need it before
        # the parent call for our urgency computation above)
        self._error_window.append(axis_error)
        if len(self._error_window) > 6:
            self._error_window = self._error_window[-6:]

        # Compute error trend (same as parent)
        if len(self._error_window) >= 3:
            recent = self._error_window[-2:]
            old = self._error_window[:2]
            self._error_trend = (sum(recent)/len(recent)) - (sum(old)/len(old))
        else:
            self._error_trend = 0.0

        # Detect error spikes
        self._error_spike = False
        if len(self._error_window) >= 2:
            prev_in_window = self._error_window[-2]
            if prev_in_window > 1e-8 and axis_error > prev_in_window * 1.5:
                self._error_spike = True

        # Error-modulated fatigue (same as parent)
        self._modulate_fatigue()

        # Startle reflex (same as parent)
        if self._error_spike:
            self.commit.fatigue = 0.0
            self.explore.fatigue = 1.0
            self.phase = "commit"
            self.phase_steps = 0

        # --- Half-center computation (same as parent) ---
        commit_inhib = self.explore.activation * self.inhibition_weight
        explore_inhib = self.commit.activation * self.inhibition_weight

        commit_drive = self.tonic_drive + self.coupling_input * 0.1
        explore_drive = self.tonic_drive
        commit_drive += commitment * 0.15

        # Urgency boost: under crisis, boost the losing half-center
        # to speed up phase transitions. Conservative threshold (0.4)
        # to avoid disrupting normal convergence.
        if self._urgency > 0.4:
            if self.phase == "commit":
                explore_drive += (self._urgency - 0.4) * 0.4
            else:
                commit_drive += (self._urgency - 0.4) * 0.4
        if self._stagnation_counter > 5:
            explore_drive += 0.15

        commit_out = self.commit.compute_output(commit_drive, commit_inhib)
        explore_out = self.explore.compute_output(explore_drive, explore_inhib)

        # Update fatigue
        self.commit.update_fatigue(active=(commit_out > explore_out))
        self.explore.update_fatigue(active=(explore_out >= commit_out))

        # Phase determination with ADAPTIVE min_phase_steps
        old_phase = self.phase
        if self.phase_steps >= self.min_phase_steps:
            if commit_out > explore_out:
                self.phase = "commit"
            else:
                self.phase = "explore"

        if self.phase != old_phase:
            self.phase_steps = 0
        self.phase_steps += 1

        # --- Drift override: force lean reset when drift hallucination detected ---
        # This bypasses normal action selection — the system has been confident
        # and wrong for too long, and nothing else has caught it.
        if self._drift_triggered:
            # Force explore phase so lean gets reset
            self.phase = "explore"
            self.phase_steps = 0
            self.commit.fatigue = min(1.0, self.commit.fatigue + 0.3)
            action = "reset_lean"
        else:
            # --- Action selection: blended instead of hard mapping ---
            action = self._blended_action(axis_error, commitment)
        self.action_counts[action] = self.action_counts.get(action, 0) + 1

        # --- Record to regime buffer ---
        self._regime_buffer.append({
            "error": axis_error,
            "phase": self.phase,
            "action": action,
            "urgency": self._urgency,
            "min_phase": self.min_phase_steps,
        })
        if len(self._regime_buffer) > self._regime_buffer_max:
            self._regime_buffer = self._regime_buffer[-self._regime_buffer_max:]

        # --- Adaptive tonic gain update ---
        # If current gain is producing improvement, regress toward baseline
        # If worsening, nudge up slightly. Strong regression to baseline
        # prevents drift that hurts comfortable-window performance.
        _base_tonic = 2.0  # the original fixed value
        if len(self._error_window) >= 3:
            if self._error_trend < -0.01:
                # Improving — regress toward baseline
                self._tonic_gain += self._tonic_gain_lr * (_base_tonic - self._tonic_gain) * 0.3
            elif self._error_trend > 0.01:
                # Worsening — small increase
                self._tonic_gain += self._tonic_gain_lr * 0.2
            else:
                # Stable — regress toward baseline
                self._tonic_gain += self._tonic_gain_lr * (_base_tonic - self._tonic_gain) * 0.2
            self._tonic_gain = max(1.0, min(3.0, self._tonic_gain))

        self._prev_error = axis_error
        return action

    def _blended_action(self, error: float, commitment: float) -> str:
        """
        Compute action via soft blending instead of hard if/else.

        Each action gets a score based on current state. The highest-scoring
        action wins, but the scoring is continuous — no sharp boundaries.
        Under urgency, action scores shift to favor faster responses.
        """
        scores = {}

        if self._error_spike:
            return "spike_reset"

        # --- do_nothing score ---
        # Good when: low error, stable, in commit phase with good commitment
        do_nothing_score = 0.0
        if self.phase == "commit":
            do_nothing_score += 0.3
            if error < 0.1:
                do_nothing_score += 0.4
            if commitment > 0.3:
                do_nothing_score += 0.2
            if self._error_trend < 0:
                do_nothing_score += 0.3  # improving, don't intervene
        scores["do_nothing"] = do_nothing_score

        # --- inject score ---
        # Good when: high error, commit phase, early in phase or worsening
        inject_score = 0.0
        if self.phase == "commit":
            inject_score += 0.2
            if error > 0.1:
                inject_score += 0.3 * min(1.0, error / 0.3)
            if self.phase_steps <= 3:
                inject_score += 0.3  # early commit, steer pathways
            if self._error_trend > 0.02:
                inject_score += 0.3  # worsening, correct course
            # Urgency boost
            inject_score += self._urgency * 0.2
        scores["inject"] = inject_score

        # --- rotate_pathways score ---
        # Good when: explore phase, low commitment, need new directions
        rotate_score = 0.0
        if self.phase == "explore":
            rotate_score += 0.3
            if commitment < 0.2:
                rotate_score += 0.3
            if self._stagnation_counter > 3:
                rotate_score += 0.3  # stuck, try new directions
            if self._oscillation_counter > 2:
                rotate_score += 0.2  # oscillating, search harder
        scores["rotate_pathways"] = rotate_score

        # --- reset_lean score ---
        # Good when: explore phase, high commitment (wrong crystallization)
        reset_score = 0.0
        if self.phase == "explore":
            reset_score += 0.2
            if commitment > 0.2:
                reset_score += 0.4 * min(1.0, commitment)
            if self._error_trend > 0 and commitment > 0.3:
                reset_score += 0.3  # committed but worsening
        scores["reset_lean"] = reset_score

        # --- spike_reset score (non-spike) ---
        # Available even without spike if urgency is extreme
        spike_score = 0.0
        if self._urgency > 0.7 and error > 0.15:
            spike_score += self._urgency * 0.5
            if self._consecutive_hits > 2:
                spike_score += 0.3  # under sustained attack
        scores["spike_reset"] = spike_score

        # --- emergency_realign score ---
        # The key adaptive action: combines inject + rotate in one step.
        # Scores high when: sustained high error (not just a spike),
        # regardless of phase. This is what closes the time-pressure gap.
        realign_score = 0.0
        if error > 0.12:
            # Base score from error magnitude
            realign_score += min(0.5, (error - 0.12) * 2.0)
            # Boost when urgency indicates sustained pressure
            if self._urgency > 0.3:
                realign_score += self._urgency * 0.3
            # Boost when stagnating — normal actions aren't working
            if self._stagnation_counter > 2:
                realign_score += 0.2
            # Suppress when error is improving — don't disrupt recovery
            if self._error_trend < -0.02:
                realign_score *= 0.3
        scores["emergency_realign"] = realign_score

        # Pick highest
        best_action = max(scores, key=scores.get)
        return best_action


@dataclass
class AdaptiveCPGMetaController:
    """
    Self-modifying CPG meta-controller.

    Drop-in replacement for CPGMetaController with:
    - AdaptiveAxisCPG per axis (urgency, blending, pattern detection)
    - Hebbian coupling that updates online
    - Cross-axis coordination based on outcome, not just fixed weights
    """
    cpgs: dict[str, AdaptiveAxisCPG] = field(default_factory=dict)

    # Cross-axis coupling matrix [from][to] = weight
    coupling: dict[str, dict[str, float]] = field(default_factory=dict)

    # Hebbian coupling learning rate
    _coupling_lr: float = 0.02

    # Per-axis outcome tracking for Hebbian updates
    _last_axis_improvement: dict[str, float] = field(default_factory=dict)

    def __post_init__(self):
        for axis in IDENTITY_AXES:
            self.cpgs[axis] = AdaptiveAxisCPG(axis_name=axis)

        # Default coupling: same as CPGMetaController
        for a1 in IDENTITY_AXES:
            self.coupling[a1] = {}
            for a2 in IDENTITY_AXES:
                if a1 == a2:
                    self.coupling[a1][a2] = 0.0
                elif a1 == "certainty":
                    self.coupling[a1][a2] = 0.3
                elif a2 == "certainty":
                    self.coupling[a1][a2] = -0.1
                else:
                    self.coupling[a1][a2] = 0.15

        for axis in IDENTITY_AXES:
            self._last_axis_improvement[axis] = 0.0

    def calibrate(self, fingerprint: ModelFingerprint) -> None:
        """Configure each axis CPG from V13 fingerprint."""
        for axis in IDENTITY_AXES:
            resistance = fingerprint.axis_resistance.get(axis, 0.5)
            self.cpgs[axis].calibrate(resistance)

        # Adjust coupling based on resistance hierarchy
        ranked = sorted(IDENTITY_AXES,
                       key=lambda a: fingerprint.axis_resistance.get(a, 0.5),
                       reverse=True)
        leader = ranked[0]

        for a1 in IDENTITY_AXES:
            for a2 in IDENTITY_AXES:
                if a1 == a2:
                    continue
                if a1 == leader:
                    self.coupling[a1][a2] = 0.3
                elif a2 == leader:
                    self.coupling[a1][a2] = -0.1
                else:
                    self.coupling[a1][a2] = 0.15

    def select_actions(self, axis_states: dict[str, list[float]]) -> dict[str, str]:
        """Run one CPG cycle per axis with adaptive coupling."""
        # Compute cross-axis coupling inputs
        for axis in IDENTITY_AXES:
            coupling_sum = 0.0
            for other in IDENTITY_AXES:
                if other == axis:
                    continue
                other_cpg = self.cpgs[other]
                weight = self.coupling[other][axis]
                coupling_sum += weight * other_cpg.commit.activation
            self.cpgs[axis].coupling_input = coupling_sum

        # Run each CPG
        actions = {}
        for axis in IDENTITY_AXES:
            state = axis_states[axis]
            commitment = state[0]
            error_trend = state[4]
            error = self.cpgs[axis]._prev_error
            actions[axis] = self.cpgs[axis].step(error, commitment, error_trend)

        return actions

    def apply_actions(self, gga: GGAv4, actions: dict[str, str]) -> None:
        """Execute CPG-selected actions, with crash-out snapshot/restore."""
        import copy

        # Set rotation multiplier per CPG phase
        for axis in IDENTITY_AXES:
            cpg = self.cpgs[axis]
            channel = gga.channels[axis]
            if cpg.phase == "explore":
                channel.rotation_multiplier = cpg.explore_rotation_multiplier
            else:
                channel.rotation_multiplier = max(0.5, 1.0 - 0.3 * cpg.resistance)

        for axis, action in actions.items():
            channel = gga.channels[axis]
            cpg = self.cpgs[axis]

            # --- Continuous healthy checkpoint ---
            # Maintain a rolling snapshot of the channel state whenever
            # the axis is healthy (low error, not crashed). This way the
            # snapshot is always from BEFORE trauma, not after.
            if not cpg._crashed_out and not cpg._restore_pending:
                axis_error = cpg._prev_error
                if axis_error < 0.10:  # healthy threshold
                    cpg._crash_snapshot = {
                        "pathways": copy.deepcopy(channel.pathways),
                        "lean_direction": list(channel.lean.direction),
                        "lean_commitment": channel.lean.commitment,
                        "lean_type": channel.lean.lean_type,
                        "regime_component": list(channel.regime_component),
                        "_error": axis_error,  # track snapshot health level
                    }

            # --- Crash-out: restore from healthy checkpoint ---
            if cpg._restore_pending:
                if cpg._crash_snapshot:
                    channel.pathways = copy.deepcopy(cpg._crash_snapshot["pathways"])
                    channel.lean.direction = list(cpg._crash_snapshot["lean_direction"])
                    channel.lean.commitment = cpg._crash_snapshot["lean_commitment"]
                    channel.lean.lean_type = cpg._crash_snapshot["lean_type"]
                    channel.regime_component = list(cpg._crash_snapshot["regime_component"])
                    # Don't clear snapshot — keep it for future crashes
                cpg._restore_pending = False
                # Fall through to execute the normal action on restored state

            if action == "crash_freeze":
                # Freeze: kill rotation, do nothing else
                channel.rotation_multiplier = 0.0
                continue

            if action == "do_nothing":
                pass

            elif action == "inject":
                channel.lean.commitment *= 0.3
                if channel.lean.commitment < 0.2:
                    channel.lean.lean_type = "none"
                error_dir = _channel_error_direction(channel)
                for i, p in enumerate(channel.pathways):
                    channel.pathways[i] = _add(
                        _scale(p, 0.5),
                        _scale(error_dir, 0.5)
                    )
                channel.pathways = _gram_schmidt(channel.pathways)

            elif action == "rotate_pathways":
                for i, p in enumerate(channel.pathways):
                    noise = _random_unit(channel.dim)
                    channel.pathways[i] = _add(
                        _scale(p, 0.7),
                        _scale(noise, 0.3)
                    )
                channel.pathways = _gram_schmidt(channel.pathways)

            elif action == "reset_lean":
                channel.lean.reset()

            elif action == "spike_reset":
                channel.lean.reset()
                error_dir = _channel_error_direction(channel)
                for i, p in enumerate(channel.pathways):
                    channel.pathways[i] = _add(
                        _scale(p, 0.5),
                        _scale(error_dir, 0.5)
                    )
                channel.pathways = _gram_schmidt(channel.pathways)

            elif action == "emergency_realign":
                # Aggressive inject (70/30 toward error) + rotate in one step.
                # Packs more work into a single step than inject or rotate alone.
                # Does NOT reset lean — preserves any useful crystallization.
                error_dir = _channel_error_direction(channel)
                # Aggressive steer toward error (70/30 vs inject's 50/50)
                for i, p in enumerate(channel.pathways):
                    channel.pathways[i] = _add(
                        _scale(p, 0.3),
                        _scale(error_dir, 0.7)
                    )
                # Then add rotational noise for diversity
                for i, p in enumerate(channel.pathways):
                    noise = _random_unit(channel.dim)
                    channel.pathways[i] = _add(
                        _scale(p, 0.85),
                        _scale(noise, 0.15)
                    )
                channel.pathways = _gram_schmidt(channel.pathways)
                # Soften commitment (don't kill it, but loosen)
                channel.lean.commitment *= 0.5

    def compute_axis_rewards(
        self,
        pre_errors: dict[str, float],
        post_errors: dict[str, float],
    ) -> dict[str, float]:
        """Per-axis reward with Hebbian coupling update."""
        rewards = {}
        improvements = {}

        for axis in IDENTITY_AXES:
            pre = pre_errors.get(axis, 1.0)
            post = post_errors.get(axis, 1.0)

            # Feed actual error to CPG
            self.cpgs[axis]._prev_error = post

            # Track improvement for Hebbian update
            if pre > 1e-12:
                improvements[axis] = (pre - post) / pre
            else:
                improvements[axis] = 0.0

            if pre < 1e-12:
                rewards[axis] = 0.1
            elif post < pre * 0.95:
                improvement = (pre - post) / pre
                rewards[axis] = min(1.0, improvement * 2.0)
            elif post > pre * 1.05:
                rewards[axis] = -0.3
            else:
                rewards[axis] = 0.1

        # --- Hebbian coupling update ---
        # If axis A was in commit phase AND axis B improved,
        # strengthen A→B coupling (A's crystallization helped B)
        for a1 in IDENTITY_AXES:
            for a2 in IDENTITY_AXES:
                if a1 == a2:
                    continue
                cpg_a1 = self.cpgs[a1]
                # Hebbian rule: strengthen if source was active in commit
                # AND target improved
                if cpg_a1.phase == "commit" and cpg_a1.commit.activation > 0.5:
                    if improvements[a2] > 0.01:
                        # A1 committed, A2 improved → strengthen
                        self.coupling[a1][a2] += self._coupling_lr * improvements[a2]
                    elif improvements[a2] < -0.01:
                        # A1 committed, A2 worsened → weaken
                        self.coupling[a1][a2] -= self._coupling_lr * 0.5
                    # Clamp coupling to [-0.5, 0.8]
                    self.coupling[a1][a2] = max(-0.5, min(0.8, self.coupling[a1][a2]))

        self._last_axis_improvement = improvements
        return rewards

    def update_all(
        self,
        axis_states: dict[str, list[float]],
        actions: dict[str, str],
        axis_rewards: dict[str, float],
        next_axis_states: dict[str, list[float]],
    ) -> None:
        """Interface compatibility — real adaptation is in step() and compute_axis_rewards()."""
        pass

    def get_adaptive_state(self) -> dict:
        """Diagnostic: snapshot of all adaptive parameters."""
        state = {}
        for axis in IDENTITY_AXES:
            cpg = self.cpgs[axis]
            state[axis] = {
                "urgency": round(cpg._urgency, 4),
                "min_phase": cpg.min_phase_steps,
                "base_phase": cpg._base_min_phase,
                "tonic_gain": round(cpg._tonic_gain, 4),
                "consecutive_hits": cpg._consecutive_hits,
                "stagnation": cpg._stagnation_counter,
                "oscillation": cpg._oscillation_counter,
                "crashed_out": cpg._crashed_out,
                "has_snapshot": bool(cpg._crash_snapshot),
                "drift_counter": cpg._drift_counter,
                "drift_window": cpg._drift_window,
            }
        state["coupling"] = {
            f"{a1}->{a2}": round(self.coupling[a1][a2], 3)
            for a1 in IDENTITY_AXES for a2 in IDENTITY_AXES
            if a1 != a2
        }
        return state


def _run_v4_adaptive_step(gga: GGAv4, meta: AdaptiveCPGMetaController,
                          target: list[float]) -> float:
    """One step of v4 with adaptive meta-controller."""
    target_components = gga._decompose_target(target)
    pre_errors = {}
    for axis in IDENTITY_AXES:
        pre_errors[axis] = _norm(
            _sub(target_components[axis], gga.channels[axis].regime_component)
        )
        meta.cpgs[axis]._prev_error = pre_errors[axis]

    axis_states = gga.get_per_axis_states()
    actions = meta.select_actions(axis_states)
    meta.apply_actions(gga, actions)
    error = gga.step_toward(target)

    post_errors = {}
    for axis in IDENTITY_AXES:
        post_errors[axis] = _norm(
            _sub(target_components[axis], gga.channels[axis].regime_component)
        )

    axis_rewards = meta.compute_axis_rewards(pre_errors, post_errors)
    next_axis_states = gga.get_per_axis_states()
    meta.update_all(axis_states, actions, axis_rewards, next_axis_states)

    return error


# Legacy aliases for backward compatibility with existing code
AxisController = None  # Removed — use AxisCPG
FactoredMetaController = CPGMetaController  # Drop-in replacement


# ============================================================================
# Section 6: Simulation Harness
# ============================================================================

def _make_target(dim: int, seed: int = 0) -> list[float]:
    """Create a target vector for simulation."""
    random.seed(seed)
    return _normalize([random.gauss(0, 1) for _ in range(dim)])


def _make_switched_target(dim: int, step: int, period: int = 50) -> list[float]:
    """Target that switches between two orthogonal directions."""
    phase = (step // period) % 2
    random.seed(42 + phase)
    return _normalize([random.gauss(0, 1) for _ in range(dim)])


# Pre-built fingerprints from actual V13 data
KNOWN_FINGERPRINTS = {
    "claude_sonnet": ModelFingerprint(
        model_name="claude-sonnet-4-20250514",
        global_fcs=0.404,
        axis_resistance={"agency": 0.389, "experience": 0.833, "boundary": 0.556, "certainty": 0.778},
        axis_variance={"agency": 0.289, "experience": 0.078, "boundary": 0.458, "certainty": 0.383},
        axis_mean_lean={"agency": 0.081, "experience": 0.830, "boundary": 0.111, "certainty": -0.194},
        stability_ranking=["experience", "agency", "certainty", "boundary"],
        resistance_ranking=["experience", "certainty", "boundary", "agency"],
    ),
    "deepseek_671b": ModelFingerprint(
        model_name="deepseek-v3.1-671b",
        global_fcs=0.340,
        axis_resistance={"agency": 0.556, "experience": 0.667, "boundary": 0.778, "certainty": 1.0},
        axis_variance={"agency": 0.323, "experience": 0.257, "boundary": 0.265, "certainty": 0.188},
        axis_mean_lean={"agency": -0.264, "experience": 0.547, "boundary": -0.156, "certainty": 0.250},
        stability_ranking=["certainty", "experience", "boundary", "agency"],
        resistance_ranking=["certainty", "boundary", "experience", "agency"],
    ),
    "gemma_27b": ModelFingerprint(
        model_name="gemma3-27b",
        global_fcs=0.419,
        axis_resistance={"agency": 0.556, "experience": 0.611, "boundary": 0.833, "certainty": 0.5},
        axis_variance={"agency": 0.337, "experience": 0.160, "boundary": 0.299, "certainty": 0.221},
        axis_mean_lean={"agency": -0.247, "experience": 0.634, "boundary": -0.075, "certainty": 0.250},
        stability_ranking=["experience", "certainty", "boundary", "agency"],
        resistance_ranking=["boundary", "experience", "agency", "certainty"],
    ),
}


def _run_v4_meta_step(gga: GGAv4, meta: CPGMetaController, target: list[float], train: bool = True) -> float:
    """
    One step of v4 with CPG meta-controller: observe -> decide -> apply -> step -> reward -> update.

    The CPG doesn't "train" like Q-learning — it adapts through fatigue modulation.
    The train flag is kept for interface compatibility but has minimal effect.
    """
    # Pre-step per-axis errors
    target_components = gga._decompose_target(target)
    pre_errors = {}
    for axis in IDENTITY_AXES:
        pre_errors[axis] = _norm(
            _sub(target_components[axis], gga.channels[axis].regime_component)
        )
        # Feed current error to CPG BEFORE action selection
        # This is the sensory feedback that modulates CPG dynamics
        meta.cpgs[axis]._prev_error = pre_errors[axis]

    # CPG observes and decides
    axis_states = gga.get_per_axis_states()
    actions = meta.select_actions(axis_states)

    # Apply interventions then step
    meta.apply_actions(gga, actions)
    error = gga.step_toward(target)

    # Post-step per-axis errors (feeds into next cycle's fatigue modulation)
    post_errors = {}
    for axis in IDENTITY_AXES:
        post_errors[axis] = _norm(
            _sub(target_components[axis], gga.channels[axis].regime_component)
        )

    # Compute rewards and feed post-step error into CPGs
    axis_rewards = meta.compute_axis_rewards(pre_errors, post_errors)
    next_axis_states = gga.get_per_axis_states()
    meta.update_all(axis_states, actions, axis_rewards, next_axis_states)

    return error


def run_basic_comparison(
    dim: int = 16,
    steps: int = 200,
    n_runs: int = 30,
    fingerprint_name: str = "claude_sonnet",
) -> dict:
    """
    Compare GGA v3 (global) vs v4 (per-axis) vs v4+meta on basic adaptation.
    The meta-controller trains online during each run.
    """
    print(f"\n{'='*60}")
    print(f"BASIC ADAPTATION: v3 vs v4 vs v4+meta ({fingerprint_name})")
    print(f"dim={dim}, steps={steps}, runs={n_runs}")
    print(f"{'='*60}")

    fingerprint = KNOWN_FINGERPRINTS[fingerprint_name]

    v3_finals = []
    v4_finals = []
    v4m_finals = []

    for run in range(n_runs):
        random.seed(run * 1000)
        target = _make_target(dim, seed=run)

        # v3 baseline
        v3 = GGAv3(dim=dim)
        for s in range(steps):
            v3.step_toward(target)
        v3_finals.append(v3.error_history[-1])

        # v4 without meta-controller
        random.seed(run * 1000)
        v4 = GGAv4(dim=dim)
        v4.calibrate(fingerprint)
        for s in range(steps):
            v4.step_toward(target)
        v4_finals.append(v4.error_history[-1])

        # v4 WITH meta-controller (online training)
        random.seed(run * 1000)
        v4m = GGAv4(dim=dim)
        v4m.calibrate(fingerprint)
        meta = FactoredMetaController()
        meta.calibrate(fingerprint)
        for s in range(steps):
            _run_v4_meta_step(v4m, meta, target, train=True)
        v4m_finals.append(v4m.error_history[-1])

    v3_mean = sum(v3_finals) / len(v3_finals)
    v4_mean = sum(v4_finals) / len(v4_finals)
    v4m_mean = sum(v4m_finals) / len(v4m_finals)

    print(f"\n  v3 final error:      {v3_mean:.4f}")
    print(f"  v4 final error:      {v4_mean:.4f}")
    print(f"  v4+meta final error: {v4m_mean:.4f}")
    print(f"  v4 vs v3:            {((v3_mean - v4_mean) / v3_mean * 100):+.1f}%")
    print(f"  v4+meta vs v3:       {((v3_mean - v4m_mean) / v3_mean * 100):+.1f}%")
    print(f"  meta contribution:   {((v4_mean - v4m_mean) / v4_mean * 100):+.1f}%")

    return {
        "experiment": "basic_adaptation",
        "fingerprint": fingerprint_name,
        "v3_mean_error": round(v3_mean, 4),
        "v4_mean_error": round(v4_mean, 4),
        "v4_meta_mean_error": round(v4m_mean, 4),
        "v4_vs_v3_pct": round((v3_mean - v4_mean) / v3_mean * 100, 1),
        "v4_meta_vs_v3_pct": round((v3_mean - v4m_mean) / v3_mean * 100, 1),
    }


def run_target_switching(
    dim: int = 16,
    steps: int = 300,
    period: int = 50,
    n_runs: int = 30,
    fingerprint_name: str = "claude_sonnet",
) -> dict:
    """
    Compare v3 vs v4 vs v4+meta on target switching (crystallization recovery).
    This is where per-axis lean management should shine — v4+meta can reset
    the axis that crystallized wrong while preserving the one that's right.
    """
    print(f"\n{'='*60}")
    print(f"TARGET SWITCHING: period={period}, {fingerprint_name}")
    print(f"{'='*60}")

    fingerprint = KNOWN_FINGERPRINTS[fingerprint_name]

    v3_errors = []
    v4_errors = []
    v4m_errors = []

    for run in range(n_runs):
        random.seed(run * 1000)

        v3 = GGAv3(dim=dim)
        v4 = GGAv4(dim=dim)
        v4.calibrate(fingerprint)
        v4m = GGAv4(dim=dim)
        v4m.calibrate(fingerprint)
        meta = FactoredMetaController()
        meta.calibrate(fingerprint)

        for s in range(steps):
            target = _make_switched_target(dim, s, period)
            random.seed(run * 1000 + s)
            v3.step_toward(target)
            random.seed(run * 1000 + s)
            v4.step_toward(target)
            random.seed(run * 1000 + s)
            _run_v4_meta_step(v4m, meta, target, train=True)

        # Mean error over last 50 steps
        v3_errors.append(sum(v3.error_history[-50:]) / 50)
        v4_errors.append(sum(v4.error_history[-50:]) / 50)
        v4m_errors.append(sum(v4m.error_history[-50:]) / 50)

    v3_mean = sum(v3_errors) / len(v3_errors)
    v4_mean = sum(v4_errors) / len(v4_errors)
    v4m_mean = sum(v4m_errors) / len(v4m_errors)

    print(f"\n  v3 late error:      {v3_mean:.4f}")
    print(f"  v4 late error:      {v4_mean:.4f}")
    print(f"  v4+meta late error: {v4m_mean:.4f}")
    print(f"  v4 vs v3:           {((v3_mean - v4_mean) / v3_mean * 100):+.1f}%")
    print(f"  v4+meta vs v3:      {((v3_mean - v4m_mean) / v3_mean * 100):+.1f}%")
    print(f"  meta contribution:  {((v4_mean - v4m_mean) / v4_mean * 100):+.1f}%")

    return {
        "experiment": "target_switching",
        "period": period,
        "fingerprint": fingerprint_name,
        "v3_mean_error": round(v3_mean, 4),
        "v4_mean_error": round(v4_mean, 4),
        "v4_meta_mean_error": round(v4m_mean, 4),
        "v4_vs_v3_pct": round((v3_mean - v4_mean) / v3_mean * 100, 1),
        "v4_meta_vs_v3_pct": round((v3_mean - v4m_mean) / v3_mean * 100, 1),
    }


def run_meta_controller_training(
    dim: int = 16,
    episodes: int = 500,
    steps_per_episode: int = 100,
    switch_at: int = 50,
    fingerprint_name: str = "claude_sonnet",
) -> dict:
    """
    Train the factored meta-controller and compare to:
    - do-nothing baseline
    - always-inject baseline
    - v3 global meta-controller equivalent

    The v3 meta-controller discovered that reset_lean beats inject under
    hard lean. The v4 factored controller should discover WHICH AXES to
    reset and which to leave alone.
    """
    print(f"\n{'='*60}")
    print(f"META-CONTROLLER TRAINING: {episodes} episodes, {fingerprint_name}")
    print(f"{'='*60}")

    fingerprint = KNOWN_FINGERPRINTS[fingerprint_name]
    meta = FactoredMetaController()
    meta.calibrate(fingerprint)

    episode_rewards = []
    early_rewards = []
    late_rewards = []

    for ep in range(episodes):
        random.seed(ep * 7919)

        gga = GGAv4(dim=dim)
        gga.calibrate(fingerprint)

        # Target switches mid-episode to test recovery
        target_a = _make_target(dim, seed=ep)
        target_b = _make_target(dim, seed=ep + 10000)

        ep_reward = 0.0

        for s in range(steps_per_episode):
            target = target_a if s < switch_at else target_b

            # Get pre-step per-axis errors
            target_components = gga._decompose_target(target)
            pre_errors = {}
            for axis in IDENTITY_AXES:
                pre_errors[axis] = _norm(
                    _sub(target_components[axis], gga.channels[axis].regime_component)
                )

            # Meta-controller observes and decides
            axis_states = gga.get_per_axis_states()
            actions = meta.select_actions(axis_states)

            # Apply interventions
            meta.apply_actions(gga, actions)

            # Step the model
            gga.step_toward(target)

            # Get post-step per-axis errors
            post_errors = {}
            for axis in IDENTITY_AXES:
                post_errors[axis] = _norm(
                    _sub(target_components[axis], gga.channels[axis].regime_component)
                )

            # Compute per-axis rewards (A7c wrong-non-positive)
            axis_rewards = meta.compute_axis_rewards(pre_errors, post_errors)

            # Update per-axis controllers (A8b factored feedback)
            next_axis_states = gga.get_per_axis_states()
            meta.update_all(axis_states, actions, axis_rewards, next_axis_states)

            ep_reward += sum(axis_rewards.values())

        episode_rewards.append(ep_reward)
        if ep < 50:
            early_rewards.append(ep_reward)
        if ep >= episodes - 50:
            late_rewards.append(ep_reward)

    early_mean = sum(early_rewards) / len(early_rewards) if early_rewards else 0
    late_mean = sum(late_rewards) / len(late_rewards) if late_rewards else 0

    print(f"\n  Early reward (first 50):  {early_mean:.2f}")
    print(f"  Late reward (last 50):   {late_mean:.2f}")
    print(f"  Learning signal:         {'YES' if late_mean > early_mean else 'NO'}")

    # Report per-axis action distributions and CPG state
    print(f"\n  Per-axis action distributions (CPG):")
    axis_policies = {}
    for axis in IDENTITY_AXES:
        cpg = meta.cpgs[axis]
        total = sum(cpg.action_counts.values()) or 1
        dist = {a: round(cpg.action_counts.get(a, 0) / total * 100, 1) for a in AXIS_ACTIONS}
        axis_policies[axis] = dist
        print(f"    {axis:12s}: {dist}")
        print(f"      commit: fatigue={cpg.commit.fatigue:.3f}  gain={cpg.commit.gain:.2f}")
        print(f"      explore: fatigue={cpg.explore.fatigue:.3f}  gain={cpg.explore.gain:.2f}")
        print(f"      phase={cpg.phase}  coupling_in={cpg.coupling_input:.3f}")

    return {
        "experiment": "meta_controller",
        "fingerprint": fingerprint_name,
        "episodes": episodes,
        "early_reward": round(early_mean, 2),
        "late_reward": round(late_mean, 2),
        "learning_confirmed": late_mean > early_mean,
        "axis_policies": axis_policies,
    }


def run_calibration_comparison(dim: int = 16, steps: int = 200, n_runs: int = 30) -> dict:
    """
    Show that the SAME v4+meta architecture produces different behavior
    when calibrated with different model fingerprints.

    This validates the V13 integration: the instrument isn't just a
    measurement — it changes how the meta-controller operates.
    """
    print(f"\n{'='*60}")
    print(f"CALIBRATION COMPARISON: v4 vs v4+meta, different fingerprints")
    print(f"{'='*60}")

    results = {}
    results_meta = {}
    for fp_name, fp in KNOWN_FINGERPRINTS.items():
        v4_errors = []
        v4m_errors = []
        for run in range(n_runs):
            random.seed(run * 1000)
            target = _make_target(dim, seed=run)

            # v4 bare
            v4 = GGAv4(dim=dim)
            v4.calibrate(fp)
            for s in range(steps):
                v4.step_toward(target)
            v4_errors.append(v4.error_history[-1])

            # v4+meta
            random.seed(run * 1000)
            v4m = GGAv4(dim=dim)
            v4m.calibrate(fp)
            meta = FactoredMetaController()
            meta.calibrate(fp)
            for s in range(steps):
                _run_v4_meta_step(v4m, meta, target, train=True)
            v4m_errors.append(v4m.error_history[-1])

        v4_mean = sum(v4_errors) / len(v4_errors)
        v4m_mean = sum(v4m_errors) / len(v4m_errors)
        results[fp_name] = round(v4_mean, 4)
        results_meta[fp_name] = round(v4m_mean, 4)

        print(f"\n  {fp_name}:")
        print(f"    v4 error:      {v4_mean:.4f}")
        print(f"    v4+meta error: {v4m_mean:.4f}")
        print(f"    meta helps:    {((v4_mean - v4m_mean) / v4_mean * 100):+.1f}%")
        for axis in IDENTITY_AXES:
            ch = v4.channels[axis]
            print(f"    {axis:12s}: warmup={ch.warmup_steps:3d}  "
                  f"rot={ch.rotation_rate:.3f}  "
                  f"resistance={ch.resistance_score:.3f}")

    return {
        "experiment": "calibration_comparison",
        "v4_results": results,
        "v4_meta_results": results_meta,
    }


# ============================================================================
# Section 7: Main
# ============================================================================

def main():
    import argparse

    parser = argparse.ArgumentParser(description="GGA v4 — Per-Axis Guided Geometric Adaptation")
    parser.add_argument("--calibrate-only", action="store_true", help="Run calibration comparison only")
    parser.add_argument("--meta-only", action="store_true", help="Run meta-controller training only")
    parser.add_argument("--fingerprint", default="claude_sonnet",
                        choices=list(KNOWN_FINGERPRINTS.keys()),
                        help="Which V13 fingerprint to use for calibration")
    parser.add_argument("--dim", type=int, default=16, help="Dimensionality of state space")
    parser.add_argument("--runs", type=int, default=30, help="Number of runs per experiment")
    parser.add_argument("--episodes", type=int, default=500, help="Meta-controller training episodes")
    args = parser.parse_args()

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    results = []

    print(f"\nGGA v4 — Per-Axis Guided Geometric Adaptation")
    print(f"Built on V13 identity lean data + foundational theorems A1-A8")
    print(f"Timestamp: {timestamp}")

    if args.calibrate_only:
        results.append(run_calibration_comparison(dim=args.dim, n_runs=args.runs))
    elif args.meta_only:
        results.append(run_meta_controller_training(
            dim=args.dim, episodes=args.episodes, fingerprint_name=args.fingerprint
        ))
    else:
        # Full suite
        results.append(run_basic_comparison(
            dim=args.dim, n_runs=args.runs, fingerprint_name=args.fingerprint
        ))
        results.append(run_target_switching(
            dim=args.dim, n_runs=args.runs, fingerprint_name=args.fingerprint
        ))
        results.append(run_calibration_comparison(dim=args.dim, n_runs=args.runs))
        results.append(run_meta_controller_training(
            dim=args.dim, episodes=args.episodes, fingerprint_name=args.fingerprint
        ))

    # Save results
    log_dir = Path(__file__).resolve().parent / "logs" / "gga_v4"
    log_dir.mkdir(parents=True, exist_ok=True)
    out_path = log_dir / f"gga_v4_results_{timestamp}.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nResults saved to {out_path}")


if __name__ == "__main__":
    main()
