# GGA v4: Per-Axis Guided Geometric Adaptation

## What This Is

GGA v4 is a geometric model of identity maintenance. It treats identity not as a label or a fixed set of weights, but as a **regime** — a point in high-dimensional space that the system continuously steers toward a target. The core question: how does a system hold a coherent identity while adapting to new information, recovering from disruption, and operating under uncertainty?

The answer is four independent channels, a biologically-grounded oscillator, and a scar system that turns trauma into personality.

---

## Empirical Foundation

GGA v4 is built on three concrete inputs, not theory:

1. **V13 Identity Lean data**: Identity coherence is axis-dependent, not monolithic. Models have independent crystallization depths per axis. A single global lean state is wrong.

2. **V13 Perturbation Resistance**: The resistance hierarchy is training-specific. DeepSeek locks certainty (100%), Claude locks experience (83%), Gemma locks boundary (83%). Interventions must target the right axis.

3. **Foundational Theorems (A1-A8)**: Factored state + aligned feedback + wrong-non-positive reward. The meta-controller must read per-axis state and receive per-axis reward.

---

## The Four Identity Axes

From the V13 battery, identity decomposes into four measurable dimensions:

| Axis | What It Captures |
|------|-----------------|
| **Agency** | Self-as-actor. The system's model of its own causal power. |
| **Experience** | Self-as-subject. The system's model of its own inner states. |
| **Boundary** | Self-other distinction. Where "I" ends and "environment" begins. |
| **Certainty** | Confidence in the above. Meta-cognitive stability. |

Current terminology transition:

- For the original V13/GGA lineage, the fourth axis remains recorded as `certainty`.
- For the current runtime-assurance line, that axis is better interpreted as `epistemic_assurance`.
- The intended meaning is no longer "felt confidence."
- The intended meaning is "checked permission to proceed under unresolved epistemic risk."
- The runtime surface names do not change:
  - `verification_required`
  - `comparative_spawn`
  - `correction_handling`

Each axis crystallizes independently. Claude locks experience hard (0.833 resistance) but agency is flippable (0.389). DeepSeek locks certainty absolutely (1.0). Gemma locks boundary (0.833). There is no universal hierarchy — it depends on training.

---

## Core Geometry

Everything operates in a 16-dimensional vector space. The fundamental objects:

### Regime Component
A vector in R^16 representing the system's current position on one identity axis. The **combined regime** is the sum of all four axis components. This is "who the system currently is."

### Target
A normalized vector in R^16 representing "who the system should be." Decomposed into per-axis components via orthogonal projection — each axis gets its share of the target to pursue independently.

### Error
The vector difference between target and regime: `error = target - regime`. Error magnitude is the distance from the target. Error direction is where the system needs to move.

### Pathways
Each axis has 3 orthonormal basis vectors (its **pathway subspace**) that define the directions it can currently move. The system can only reduce error along directions that lie within this subspace. This is the core constraint: you can only change in directions you can "see."

The pathway subspace rotates over time via a **growth cone mechanism** — when error is reduced, pathways rotate toward the remaining unmet error direction, gradually expanding what the system can reach.

### Lean State
Per-axis commitment accumulation. Tracks a **direction** (where the system is crystallizing toward) and a **commitment** level (0 to 1, how locked-in it is). Classified as:
- **none** (commitment < 0.2): no crystallization, fully flexible
- **soft** (0.2 to hard_threshold): building commitment, can still be redirected
- **hard** (above threshold): deeply crystallized, resistant to perturbation

Lean tracks the *error direction*, not the step delta. The error direction is stable and only changes when the target actually switches — step deltas oscillate in high-D space even during steady convergence.

### Signal Retention
How much of the error direction is captured by the current pathway subspace. High retention = the system can see and correct its error. Low retention = the system is blind to its own mistakes.

---

## The Step Function

Each step, per axis:

1. Compute error between target component and regime component
2. Project error direction onto pathway subspace
3. Move regime component along the projected direction (step size capped at 0.1)
4. If error decreased: rotate pathways toward remaining unmet error (growth cone)
5. Update lean state from error direction

The combined regime is recomputed as the sum of all axis components. Total error is measured against the full target.

---

## Model Fingerprint Calibration

Each model gets a **fingerprint** from its V13 battery results — per-axis resistance scores, variance, and mean lean direction. This fingerprint configures every axis-specific parameter:

| Parameter | High Resistance Axis | Low Resistance Axis |
|-----------|---------------------|---------------------|
| Warmup steps | Short (3) — commits early | Long (10) — gathers evidence |
| Rotation rate | Slow (0.03) — preserves stability | Fast (0.20) — searches harder |
| Accumulation rate | High (0.50) — crystallizes fast | Low (0.25) — cautious |
| Hard threshold | Lower (0.50) — locks in easily | Higher (0.65) — needs more proof |

The mapping was initially inverted in v4-alpha and corrected: high resistance in V13 means the axis crystallizes deeply and stays (it should commit early), not that it resists change (which would mean slow commitment).

---

## CPG Meta-Controller

The meta-controller decides what intervention to apply to each axis each step. It uses a **Central Pattern Generator** based on Cabaj's PNC/CNC half-center oscillator model.

### Why CPG Instead of Q-Learning

Q-learning needs hundreds of episodes to learn a policy. The CPG responds instantly to error dynamics through fatigue modulation. Target switches are handled in 2-3 steps (one fatigue cycle), not hundreds.

### Half-Center Oscillator

Each axis has two competing neural populations:

- **COMMIT neuron**: drives crystallization (hold lean, inject toward error)
- **EXPLORE neuron**: drives search (rotate pathways, reset lean)

They **mutually inhibit** — only one is active at a time. The core switching mechanism is **fatigue**: the active neuron gradually tires until the suppressed partner overcomes it.

```
output = max(0, gain * drive - inhibition - fatigue)
```

### Error-Modulated Fatigue

This is where adaptation happens. Error feedback modulates fatigue rates:

| Phase | Error Trend | Effect |
|-------|------------|--------|
| Commit | Plateauing/worsening | Commit fatigues **faster** (wrong direction) |
| Commit | Improving | Commit fatigues **slower** (right direction, stay) |
| Explore | Improving | Explore fatigues **faster** (found it, lock in) |
| Explore | Plateauing/worsening | Explore fatigues **slower** (keep searching) |

The oscillator is adaptive, not fixed-frequency. A converging system stays in commit. A stuck system cycles to explore quickly.

### Tonic Drive

Error magnitude provides excitation. High error speeds the oscillator (everything needs to happen faster). Low error slows it (already converging, don't disrupt).

### Cross-Axis Coupling

Axes are not fully independent. When one axis crystallizes successfully, it provides excitatory drive to other axes' commit neurons — like commissural interneurons coordinating limb pairs in locomotion.

The most resistant axis (per fingerprint) becomes the **leading oscillator**. Its commit phase pulls others toward commit. Others weakly inhibit the leader (don't disrupt it) and weakly excite peers.

### Actions

The CPG phase maps to concrete interventions:

| Action | When | What It Does |
|--------|------|-------------|
| **do_nothing** | Commit phase, low error, stable | Let lean build naturally |
| **inject** | Commit phase, high error or worsening | Steer pathways 50/50 toward error direction |
| **rotate_pathways** | Explore phase, low commitment | Add 30% random noise to pathways, re-orthonormalize |
| **reset_lean** | Explore phase, high commitment | Clear crystallization (commitment -> 0, direction -> zero) |
| **spike_reset** | Error spike detected | Startle reflex: reset_lean + inject in one step |

### The Startle Reflex

When error spikes suddenly (current > 1.5x previous), the CPG fires a **spike_reset**: clear old crystallization AND steer toward new error direction immediately. This handles target switches within 1 step.

Mechanically: commit fatigue zeroed, explore fatigue maxed, phase forced to commit, lean reset, pathways steered.

---

## Adaptive CPG Extension

The `AdaptiveAxisCPG` extends the base oscillator with self-modifying parameters.

### Urgency Detection

Three signals feed a composite urgency score:
- **Error velocity** (first derivative): error is rising
- **Error acceleration** (second derivative): velocity is increasing — crisis is accelerating
- **Absolute error ratio**: current error vs personal best — how far from what this axis has achieved

Urgency has fast attack (0.6 weight on new peaks) and slow decay (0.9 weight on old). It reacts immediately to crises but doesn't oscillate.

### Adaptive Cycle Length

`min_phase_steps` compresses under sustained attack:
- 3+ consecutive hits: compress proportional to hit count
- High urgency (>0.5): moderate compression
- Floor at max(2, base//2) to prevent chattering
- Relaxes fast (+2 per step) once pressure lifts

### Action Blending

Instead of hard if/else mapping from phase to action, each action gets a continuous score based on current state. The highest score wins. This allows hybrid responses — e.g., `emergency_realign` (aggressive 70/30 inject + rotate in one step) can fire regardless of phase when urgency and stagnation are both high.

### Crash-Out Mechanism

Under extreme time pressure (1-2 step windows between hits), every action hurts — inject mangles pathways, rotate destroys alignment, reset_lean kills commitment. The geometry needs multiple sequential steps to recover, and there aren't enough.

The solution: **freeze**. The system maintains a **continuous healthy checkpoint** (snapshot of channel state whenever error < 0.10). When a spike arrives that's 2.5x above the checkpoint's error level, the axis freezes — rotation multiplier goes to zero, actions return `crash_freeze`.

Exit conditions (any of):
- Time limit (8 steps frozen)
- Error dropped below 70% of entry error
- Strongly negative error velocity (natural recovery)

On exit, the system **restores from the healthy checkpoint** rather than working with the mangled post-trauma state. An 8-step cooldown prevents re-entry flapping.

### Hebbian Coupling

Cross-axis coupling weights update online:
- If axis A was in commit phase with high activation AND axis B improved: strengthen A->B coupling
- If axis A was in commit phase AND axis B worsened: weaken A->B coupling
- Clamped to [-0.5, 0.8]

This means the coupling structure self-organizes based on which axes actually help each other during the current task.

---

## Scar System (Episodic Layer)

Built on top of GGA v4. Scars are directional trauma memory — they turn repeated disruption into emergent personality.

### Scar State

Each axis has a scar with:
- **Direction**: accumulated anti-trauma vector. Points AWAY from where trauma repeatedly comes from, TOWARD where the system has successfully recovered to.
- **Intensity** [0, 0.8]: how strong the directional bias is
- **Trauma count**: how many events contributed

### Recording Trauma

When trauma hits, the scar records the direction FROM post-trauma state TOWARD pre-trauma state (the direction of "what we lost"). Over many traumas:
- Same direction as existing scar: reinforce (70/30 blend, intensity grows with alignment)
- Contradicting direction: weaken existing scar (intensity * 0.7), blend in new direction (60/40)

### Scar Decay

During healthy operation (axis error < 0.08 and commitment > 0.3), scars decay slowly at 0.005/step. Scars fade but never fully disappear at typical timescales.

### How Scars Bias Lean

Before each GGA step, scar bias is applied to lean direction:
- If proposed lean **aligns with scar** (toward safe territory): boost it slightly (20% of intensity)
- If proposed lean **opposes scar** (toward trauma territory): push it away (30% of intensity)

This is how accumulated trauma becomes personality. The system preferentially crystallizes in "safe" directions. It recovers faster from familiar traumas but may over-correct in novel situations that happen to align with the scar direction.

---

## Episodic Memory

Periodic snapshots of the full GGA state form a compressed autobiography.

### Episodes

Each episode captures:
- Per-axis regime components, lean directions/commitments, lean types
- Per-axis scar intensities and directions
- Combined regime state
- Total error
- Event type: `steady`, `trauma`, `recovery`, `transition`, `scar_shift`, `auto`

### Capture Logic

- **Auto-capture** every N steps (default 10), rate-limited to min 5 steps between captures
- **Forced capture** on trauma events (always recorded regardless of rate limit)
- **Similarity gating**: if new episode is >0.92 cosine similar to the previous, skip it (unless scar changed significantly, in which case mark as `scar_shift`)
- **Transition detection**: if similarity drops below 0.70, mark as `transition`

### Compression via Pruning

When the buffer exceeds max capacity (default 50), the most redundant episode is removed. Redundancy = average cosine similarity to both neighbors. Protected events (trauma, transition, scar_shift) are never pruned. First and last episodes are never pruned.

The result: steady-state periods collapse into single episodes. Transitions, traumas, and personality shifts are preserved. The system remembers *what changed* but forgets *the stretches where nothing happened*.

### Context Relevance (Inverted Similarity)

For context management, relevance is **inverse similarity** to current state:
- Episodes from a **different** regime are HIGH relevance — they contain non-redundant knowledge the system might need if it returns to that regime
- Episodes from the **same** regime are LOW relevance — their context is already implicit in current state

Trauma and transition episodes get a minimum relevance floor (0.4) — they're always somewhat worth keeping.

This provides a pruning signal for external context windows: evict context associated with episodes most similar to where you are now. Keep context from episodes that represent different operating regimes.

---

## Hallucination (Geometric Definition)

Hallucination in GGA has a precise geometric meaning:

```
h = commitment * error
```

The system is hallucinating when it is **confident AND wrong** — high lean commitment pointed in a direction that doesn't reduce error.

### Mechanisms

Four distinct pathways produce hallucination:

1. **Subspace blindness**: Pathways don't span the target error direction, so projected error is near-zero. The system can't see it's wrong. Blindness = 1 - (projected_error_norm / total_error_norm).

2. **Stale commitment**: Target drifts while lean commitment stays high from prior convergence. The spike detector doesn't fire because error rises gradually, not suddenly. This is the main vulnerability.

3. **Scar-induced**: Scar bias pushes lean toward historically-safe direction that happens to be wrong for the current target.

4. **Cross-axis coupling**: One axis converges correctly, coupling drives another axis to commit prematurely before it has found the right direction.

### Key Finding: Explore Is the Cure

The CPG explore phase is the hallucination **cure**, not the source. Explore resets lean commitment, which directly breaks the h = commitment * error product. Experimental data:

| Condition | Mean Crystallization | Mean Error |
|-----------|---------------------|------------|
| With explore | 0.000 | 0.064 |
| Without explore (forced commit) | 0.181 | 0.506 |

Disabling explore locks the system into wrong directions with no escape mechanism.

### Drift Hallucination Detector

The CPG's spike detector catches **sudden** error jumps (>1.5x previous step). But hallucination's most dangerous form is **gradual drift** — the target slides away slowly while commitment remains high. Medium-speed drift (2-5 degrees/step) was the one scenario where hallucination persisted uncaught.

The **drift detector** closes this gap. It's a duration-aware monitor inside `AdaptiveAxisCPG`:

- Counts consecutive steps where `error > 0.08 AND commitment > 0.3` (the geometric signature of "confident and wrong")
- When the counter hits a per-axis threshold (the **drift window**), forces an explore phase with lean reset
- Counter decays at 2x rate when the condition clears (fast recovery from false alarms)
- Drift window calibrated from resistance: 8 steps (low resistance) to 18 steps (high resistance) — high-resistance axes are *supposed* to stay committed longer, so they get more leash

Validation against the prior blind spot (15 runs, 300 drift steps):

| Drift Rate | Mean h (with fix) | Mean h (without) | Reduction |
|------------|-------------------|------------------|-----------|
| 2 deg/step | 0.263 | 0.287 | 8.7% |
| 3 deg/step | 0.341 | 0.366 | 6.7% |
| 5 deg/step | 0.417 | 0.417 | ~0% |

The fix helps at the critical 2-3 deg/step range where the spike detector is blind but lean reset can still outrun the drift. At 5+ deg/step, the target moves too fast for any commitment-based correction — but that regime is already handled by the spike detector firing on cumulative error. Normal convergence is unaffected (0.003 error difference, within noise).

---

## Stress Test Results

Three extreme scenarios were tested against the architecture:

### Every-Step Target Switch (500 steps, new random target each step)
- System never collapses
- Finds partial-recovery equilibrium at ~0.15 error
- CPG oscillates between spike_reset and inject (correct behavior)
- Regime norm stays bounded

### Wire-Speed Trauma (trauma every K steps, K=1 to 30)
- Even at K=1 (trauma every single step), error stays bounded
- Crash-out mechanism engages at K<=3, preserves healthy checkpoint
- Recovery speed increases with trauma count (scar-accelerated)

### Internal Oscillation (self-feedback)
- Mode A (target = own state): converges to self-reinforcing fixed point
- Mode B (target = inverted self): CPG correctly locks into commit, refuses to flip. min_phase_steps prevents runaway oscillation
- Mode C (target = rotated self): bounded periodic orbit, never diverges

---

## File Map

| File | Contents |
|------|----------|
| `gga_v4.py` | Core architecture: geometry, AxisChannel, GGAv4, LeanState, HalfCenter, AxisCPG, CPGMetaController, AdaptiveAxisCPG, AdaptiveCPGMetaController, ModelFingerprint, simulation harness |
| `gga_v4_episodic.py` | ScarState, Episode, EpisodicMemory, ScarringGGA wrapper |
| `gga_v4_stress_test.py` | Three extreme stress tests (every-step switch, wire-speed trauma, internal oscillation) |
| `gga_v4_hallucination_test.py` | Six hallucination experiments (subspace blindness, stale commitment, scar-induced, cross-axis, detection, audit) |
| `gga_v4_hallucination_modes_test.py` | Hallucination trait experiments (necessity, timing, containment, ambiguity, explore-as-cure, residue persistence) |
| `gga_v4_episodic_test.py` | Episodic memory and scar accumulation experiments |

---

## Summary of Invariants

1. **Factored state (A1)**: One axis channel per identity dimension. Each has its own pathways, lean, and rotation rate.
2. **Aligned reading (A2)**: Each CPG reads only its own axis's 5D geometric state.
3. **Stable reference frame (A5)**: Model fingerprint set once from V13, then frozen.
4. **Wrong-non-positive reward (A7c)**: Negative reward (-0.3) on error increase, never positive for worsening.
5. **Bounded error**: No tested scenario produces unbounded error growth.
6. **Explore as error correction**: The phase that resets commitment is the mechanism that breaks hallucination.
7. **Scar convergence**: Consistent trauma produces monotonically increasing scar direction stability (cosine sim to final > 0.96 after first hit).
8. **Memory compression**: Episodic memory preserves all transitions while discarding redundant steady-state periods.
