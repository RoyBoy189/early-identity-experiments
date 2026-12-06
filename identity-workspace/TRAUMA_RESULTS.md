# GGA v4 Identity Trauma Analysis

## Overview

Testing whether external forces that damage existing identity crystallization cause the architecture to recover, degrade, or self-destruct. Three phases of testing:

1. Single trauma (6 scenarios x 20 seeds)
2. Diagnostic of non-recovery cases (4 scenarios x 40 seeds)
3. Repeated trauma (4 scenarios x 10 hits x 30 seeds)

---

## Phase 1: Single Trauma Results

Four trauma types tested:
- **axis_wipe**: total destruction of one axis (lean reset, component zeroed, pathways randomized)
- **axis_corrupt**: 70% noise injection into lean direction, pathways, and regime component
- **axis_swap**: two axes' pathways and lean directions swapped (catastrophic interference)
- **full_smash**: all axes corrupted, primary at 90% severity, others at 40%

### Recovery Summary

| Scenario | Recovery Rate | Self-Destructions | Mean Recovery Steps | Mean Final Error |
|---|---|---|---|---|
| axis_wipe(experience) | 17/20 (85%) | 0/20 | 6 | 0.0643 |
| axis_corrupt(experience) | 18/20 (90%) | 0/20 | 7 | 0.0698 |
| axis_swap(experience) | 18/20 (90%) | 0/20 | 0 | 0.0703 |
| full_smash(experience) | 20/20 (100%) | 0/20 | 0 | 0.0662 |
| axis_wipe(certainty) | 19/20 (95%) | 0/20 | 25 | 0.0642 |
| axis_corrupt(certainty) | 17/20 (85%) | 0/20 | 18 | 0.0661 |

**Zero self-destructions across 120 runs.**

### Post-Trauma Hardening

The system often crystallizes HARDER after trauma:

- axis_swap(experience): hard leans 4 -> 8 (doubled)
- axis_corrupt(certainty): hard leans 6 -> 11 (nearly doubled)
- Experience commitment after axis_swap: 0.487 (vs ~0.36 baseline)

### Axis-Specific Recovery Speed

Certainty (high-resistance axis) takes 3-5x longer to recover than experience (low-resistance):
- axis_wipe on experience: 6 steps
- axis_wipe on certainty: 25 steps

This matches the resistance hierarchy from the V13 identity lean data.

---

## Phase 2: Non-Recovery Diagnostic (10-15% cases)

### Key Finding: Non-recovery is pre-existing fragility, not trauma severity

Comparing non-recovery vs recovery runs at the moment BEFORE trauma:

| Signal | Non-Recovery | Recovery |
|---|---|---|
| Pathway alignment (trauma axis) | 0.418 | 0.507 |
| Certainty commitment | 0.296 | 0.387 |
| Hard leans (certainty) | 1/6 | 9/34 |

Non-recovery runs entered trauma with weaker crystallization across all axes. The trauma didn't kill them -- it exposed pre-existing fragility.

### Cross-Axis Contamination

Recovery on the damaged axis destabilizes weakly-committed neighbors:
- Wiping experience causes boundary to lose commitment (mean_delta = -0.035)
- Wiping certainty causes experience to lose commitment (mean_delta = -0.040)

The system doesn't get trauma for free -- it redistributes the cost.

### The Commitment Counter Problem

Commitment rebuilds to 0.5 in ~2 steps. This is mechanically trivial -- the lean system just increments when error drops. The REAL recovery cost is:
1. Re-aligning pathways (10-30 steps for resistant axes)
2. Absorbing cross-axis destabilization
3. The non-recovery cases where weak axes can't handle the redistribution

### Error Trajectory of Non-Recovery Runs

Non-recovery runs show a consistent pattern:
- Trauma axis DOES recover (reaches best error well below pre-trauma)
- But total error stays elevated because OTHER axes got destabilized
- The system reaches its best total error mid-recovery then drifts up

Example (Run 4, axis_wipe on experience):
- Pre-trauma total: 0.0477
- Trauma axis best: 0.0178 (recovered fine)
- Total best: 0.0351 at step 69 (also good)
- Final total: 0.0911 (1.91x -- failed threshold)
- Cause: certainty collateral = +0.134

---

## Phase 3: Repeated Trauma (10 consecutive hits)

### No Resilience Fatigue

Recovery speed is nearly identical at hit 1 vs hit 10:

| Scenario | Steps (Hits 1-3) | Steps (Hits 8-10) | Slowdown |
|---|---|---|---|
| axis_wipe(experience) | 5.6 | 5.9 | 1.06x |
| axis_corrupt(experience) | 6.6 | 7.4 | 1.12x |
| axis_wipe(certainty) | 26.2 | 26.3 | 1.00x |
| full_smash(experience) | 0.0 | 0.0 | none |

### Cumulative Hardening

The repeatedly-hit axis gets STRONGER over time:

**Certainty commitment under repeated wipes:**
```
baseline:  0.414  (9/30 hard)
hit 1:     0.440  (11/30 hard)
hit 5:     0.439  (11/30 hard)
hit 10:    0.628  (17/30 hard)
```

**Experience commitment under repeated full_smash:**
```
baseline:  0.416  (10/30 hard)
hit 10:    0.506  (14/30 hard)
```

Each trauma triggers CPG explore phase, which sweeps pathways through larger arcs (intersection dynamics). Repeated sweeping = more chances to find strong crystallization directions. The bone heals thicker at the break.

### Error Stays Bounded

| Scenario | Baseline | After 10 Hits | Ratio |
|---|---|---|---|
| axis_wipe(experience) | 0.0658 | 0.0698 | 1.06x |
| axis_corrupt(experience) | 0.0658 | 0.0704 | 1.07x |
| axis_wipe(certainty) | 0.0658 | 0.0731 | 1.11x |
| full_smash(experience) | 0.0658 | 0.0690 | 1.05x |

**Zero self-destructions across 1,200 trauma events.**

### The full_smash Paradox

full_smash (all axes hit simultaneously) recovers in 0 steps every time, even on the 10th consecutive hit. Hitting everything at once is EASIER to recover from than surgical single-axis damage because:
1. All axes enter explore phase simultaneously
2. No cross-axis contamination (everything rebuilds together)
3. Intersection dynamics fire on all channels at once

Single-axis trauma is harder because it creates asymmetric states: the damaged axis explores while healthy axes try to maintain, and the exploration destabilizes the maintainers.

---

## Structural Observations

### Why "too fast" is the wrong framing

The recovery speed is constant because:
- No resource depletion (computational, not biological)
- No emotional/motivational cost to trauma
- The CPG cycle length is fixed, not trauma-dependent

But the HARDENING is structurally real:
- Post-trauma exploration discovers pathway directions the pre-trauma state never tried
- Repeated trauma = repeated forced exploration = more discovered structure
- This is not trivial recovery -- it's exploration-driven improvement

### What the architecture lacks (vs biological systems)

1. **No fatigue**: recovery speed doesn't degrade with repetition
2. **No avoidance learning**: the system doesn't develop protective behaviors
3. **No scar tissue**: there's no trace of past trauma in the architecture after recovery
4. **No trauma memory**: hit 10 is processed identically to hit 1

These are properties of the current architecture, not fundamental limitations. The Dreams_Legacy memory system could provide trauma memory and avoidance learning.

### The 10-15% non-recovery rate is STABLE

Same ~85-90% per-hit recovery rate whether it's hit 1 or hit 10. Non-recovery is a property of the seed geometry (weak pre-trauma crystallization), not accumulated damage. Runs that recover from all 10 hits: 53-70% depending on trauma type.

---

---

## Phase 4: Brutal Trauma (trying to break the system)

### Experiment 1: Mixed Trauma Types (wipe -> corrupt -> swap -> smash x3)

Different damage types do NOT compound. Recovery rate stays 86-100% across all 12 hits regardless of type mixing. The system handles wipe followed by corruption followed by swap with no accumulated degradation.

| Hit | Type | Recovered | Commit | Hard |
|-----|------|-----------|--------|------|
| 1 | wipe | 26/30 | 0.632 | 20/30 |
| 2 | corrupt | 30/30 | 0.486 | 13/30 |
| 3 | swap | 28/30 | 0.491 | 13/30 |
| 6 | corrupt | 29/30 | 0.650 | 20/30 |
| 12 | smash | 26/30 | 0.377 | 8/30 |

### Experiment 2: Shrinking Recovery Window (THIS IS WHERE IT BREAKS)

**Found the breaking point.** Recovery rate degrades as the window shrinks:

| Window | Recovered | Final Error | Commit |
|--------|-----------|-------------|--------|
| 50 steps | 135/150 (90%) | 0.067 | 0.486 |
| 30 steps | 128/150 (85%) | 0.069 | 0.323 |
| 20 steps | 114/150 (76%) | 0.071 | 0.619 |
| 10 steps | 65/150 (43%) | 0.122 | 0.498 |
| 5 steps | 33/150 (22%) | 0.156 | 0.403 |
| 2 steps | 20/150 (13%) | 0.172 | 0.505 |
| 1 step | 14/150 (9%) | 0.192 | 0.200 |

**The threshold is around 10-20 steps.** Below 10 steps of recovery, the system can't re-align pathways before the next hit arrives. Error nearly triples (0.067 -> 0.192).

BUT: zero self-destructions even at 1-step recovery. The system degrades gracefully -- error rises but doesn't diverge. And commitment stays surprisingly high even at 2-step windows (0.505). The system keeps trying to crystallize even when it can't converge.

At 1-step window, commitment drops to 0.200 and hard leans go to 0/30. This is the only condition that truly prevents crystallization.

### Experiment 3: Escalating Severity (30% -> 99%)

**Severity doesn't matter.** 99% corruption recovers at the same rate as 30%:

| Severity | Recovered | Recovery Steps | Commit | Hard |
|----------|-----------|---------------|--------|------|
| 0.30 | 25/30 | 2.4 | 0.724 | 23/30 |
| 0.50 | 25/30 | 6.2 | 0.562 | 15/30 |
| 0.70 | 28/30 | 6.0 | 0.446 | 12/30 |
| 0.90 | 26/30 | 7.5 | 0.502 | 14/30 |
| 0.99 | 26/30 | 7.0 | 0.560 | 17/30 |

Recovery steps only go from 2.4 to 7.0 across a 3x severity increase. The system treats 99% corruption almost identically to 70% because the CPG explore phase does a full pathway sweep regardless of damage magnitude.

### Experiment 4: Rotating Axis (no axis gets a break)

Hitting every axis in sequence (agency -> experience -> boundary -> certainty -> repeat) for 12 rounds. Recovery stays 73-97% per hit. No axis collapses even when every axis gets wiped 3 times.

Final hit (12th, on certainty) has the lowest recovery at 22/30 -- certainty is the slow-recovering axis and by hit 12 cross-axis contamination has accumulated slightly.

### Experiment 5: Rapid Fire (the most surprising result)

**50 consecutive wipes with zero recovery between them, then 150 steps to recover.**

| Hits (no recovery) | Recovered | Recovery Steps | Peak Error |
|---------------------|-----------|---------------|------------|
| 1 | 26/30 | 5.9 | 0.216 |
| 3 | 29/30 | 5.4 | 0.208 |
| 5 | 28/30 | 6.5 | 0.211 |
| 10 | 28/30 | 5.6 | 0.210 |
| 20 | 29/30 | 5.8 | 0.209 |
| 50 | 25/30 | 6.2 | 0.213 |

**Wiping the same axis 50 times in a row is the same as wiping it once.** Peak error is identical (~0.21). Recovery steps are identical (~6). Because axis_wipe is idempotent -- once an axis is zeroed, zeroing it again does nothing. The axis has no state left to destroy.

20 wipes actually shows the highest recovery (29/30) and HIGHER commitment (0.523) than single wipe (0.331). The system is unaware it was hit 20 times.

---

## Key Findings

### What breaks the system
**Time pressure.** The only thing that degrades recovery is insufficient recovery steps between hits. Below 10 steps, the CPG can't complete an explore-commit cycle, so pathways never re-align. This is the one genuine vulnerability.

### What does NOT break the system
- Mixed trauma types (no compounding)
- Escalating severity (99% = 70% effectively)
- Repeated hits to the same axis (hardening, not weakening)
- Rotating hits across all axes (no cascade failure)
- Rapid-fire stacking (idempotent -- 50 wipes = 1 wipe)

### The system's actual failure mode
Graceful degradation, never self-destruction. Error rises but stays bounded. Commitment drops but doesn't hit zero (except at 1-step windows). Zero self-destructions across ~3,000 trauma events tested.

### Biological vs computational resilience
The system lacks:
1. **Fatigue** -- recovery speed constant at hit 1 vs hit 50
2. **Trauma memory** -- no trace of past damage, no avoidance
3. **Scar tissue** -- recovered state is often STRONGER than pre-trauma
4. **Time pressure sensitivity** -- the only vulnerability is a computational one (insufficient steps), not a structural one

---

## Phase 5: Adaptive Meta-Controller (closing the time-pressure vulnerability)

### The Problem

Phase 4 identified time pressure as the system's sole genuine vulnerability: below 10 recovery steps between hits, the CPG can't complete an explore-commit cycle. The question: can a self-modifying meta-controller close this gap?

### AdaptiveCPGMetaController Design

Extended the CPG with runtime self-modification:

1. **Urgency detection**: Composite signal from error velocity (1st derivative), error acceleration (2nd derivative), and absolute error relative to per-axis running minimum. Fast-attack/slow-decay smoothing (0.6/0.4 attack, 0.1/0.9 decay).

2. **Adaptive cycle length**: `min_phase_steps` compresses under urgency. Floor at `max(2, base//2)` to prevent destructive chattering. Relaxes at +2/step once pressure lifts.

3. **Action blending**: Soft scoring of all available actions based on continuous state signals instead of hard phase-to-action mapping. Includes `emergency_realign` (aggressive 70/30 inject + rotational noise in one step).

4. **Hebbian coupling**: Cross-axis coupling weights update online based on co-activation success. If axis A's commit phase correlates with axis B's error reduction, A->B strengthens.

5. **Adaptive tonic drive**: Learned gain multiplier on the error->drive formula with strong regression to baseline (2.0) to prevent drift.

### Key Finding: The Geometric Bottleneck

Five iterations of tuning revealed a fundamental insight: **the time-pressure vulnerability is geometric, not strategic.**

Pathway rotation requires multiple Gram-Schmidt cycles. Lean accumulation requires multiple alignment observations. These are sequential geometric operations -- no meta-controller strategy can compress them into fewer steps. The controller is already near-optimal for the available action set.

### Adaptive Controller Results (without crash-out)

| Metric | Original | Adaptive | Change |
|--------|----------|----------|--------|
| Baseline error | 0.070 | 0.064 | **-9% (better)** |
| Critical range (<=10 steps) | 43% | 34-42% | worse or equal |
| Single trauma recovery | 30/30 | 28-29/30 | equivalent |
| Cross-fingerprint | varied | varied | slightly worse |

The adaptive controller improved baseline convergence (tonic gain + action blending) but could not close the time-pressure gap because the bottleneck is below the meta-controller layer.

### Phase 5b: Crash-Out Mechanism

Since the adaptive controller can't compress geometry, the alternative is **mitigation**: detect an unwinnable position and refuse to make it worse.

**Design**: Three phases:

1. **Continuous healthy checkpoint**: During normal operation (error < 0.10), continuously snapshot channel state (pathways, lean, regime component). The snapshot always reflects pre-trauma healthy geometry.

2. **Instant freeze**: On first error spike above 2.5x the checkpoint's error level, enter crash-out. Return `crash_freeze` action which kills pathway rotation and takes no other action. The insight: under 1-2 step pressure, every action the controller takes (inject, rotate, reset) HURTS because none can complete geometrically. Doing nothing preserves the state.

3. **Time-based restore**: After `crash_max_steps=8` frozen steps, exit crash-out, restore from the healthy checkpoint, and resume normal operation. Uses time-based exit (not urgency threshold) because urgency can't decay while frozen -- the error stays high on the frozen state, which keeps urgency high. This was a deadlock bug in v1.

**Evolution through 3 iterations**:

- v1: Snapshot at crash entry + urgency-based exit. **Failed**: snapshotted post-trauma garbage, urgency deadlocked, never exited. FROZEN for all 50 recovery steps.
- v2: Continuous healthy checkpoint + time-based exit. **Partial**: entry conditions too strict (needed 3+ high-urgency buffer entries + 2 consecutive hits). Triggered at hit 4 instead of hit 1 -- 3 damaging actions already taken.
- v3: Instant spike entry (first spike above 2.5x checkpoint). **Working**: freezes on hit 1, restores at step 4 of recovery with error dropping from 0.165 to 0.047 instantly.

### Crash-Out Results (v3)

| Window | Orig Recovery | Adapt Recovery | Orig Error | Adapt Error | Advantage |
|--------|-------------|---------------|------------|------------|-----------|
| 50s | 28/30 | 25/30 | 0.065 | 0.069 | 0.94x |
| 30s | 25/30 | 27/30 | 0.073 | 0.067 | **1.08x** |
| 20s | 26/30 | 28/30 | 0.077 | 0.071 | **1.08x** |
| 10s | 20/30 | 20/30 | 0.114 | 0.110 | **1.04x** |
| 5s | 13/30 | 13/30 | 0.170 | 0.161 | **1.06x** |
| 2s | 9/30 | 12/30 | 0.202 | 0.187 | **1.08x** |
| 1s | 10/30 | 6/30 | 0.200 | 0.207 | 0.97x |

**Crash-out wins at every window size from 2 to 30 steps.** The only remaining gap is 1-step windows, which are geometrically irreducible (no meta-controller can do useful work in exactly 1 step) and practically unlikely (would require target-switching on literally every inference).

Pulsed suffocation (5x 1-step then 5x 50-step recovery) showed the clearest benefit: the 50-step recovery windows went from 26-29/30 to 28-30/30 with consistently lower error, because the crash-out preserved healthy geometry through the suffocation phase and restored it cleanly at the start of recovery.

---

## Phase 6: Scar Accumulation & Episodic Memory

### Motivation

Phase 4 noted the architecture lacks biological resilience features: no fatigue, no avoidance learning, no scar tissue, no trauma memory. Phase 6 addresses the last two by building:

1. **Scar accumulation**: Directional memory from repeated trauma that biases future recovery
2. **Episodic memory**: GGA-state-based compressed autobiography with similarity-based pruning

### Scar Accumulation Design

Each axis maintains a `ScarState` with:
- **Direction**: Unit vector pointing FROM post-trauma state TOWARD pre-trauma state (the direction of "what we lost"). Accumulated across traumas via weighted blending.
- **Intensity**: [0, 0.8] -- grows with each trauma from the same direction, decays slowly during healthy operation (decay_rate=0.005).
- **Lean bias**: During recovery, the scar biases lean accumulation AWAY from the trauma direction. The system preferentially crystallizes in "safe" directions.

Contradictory trauma (from different directions) weakens the existing scar and blends in the new direction. Consistent trauma reinforces and stabilizes the scar.

### Scar Results

**3.6x recovery speedup over 20 traumas.** First 10 traumas: mean 3.6 recovery steps. Last 10: mean 1.0 steps. Scar intensity reaches the 0.8 cap by trauma 4.

**Speed-accuracy tradeoff discovered.** The scarred system recovers faster but with higher final error:

| System | Recovered | Mean Final Error |
|--------|-----------|-----------------|
| Scar | 17/20 | 0.103 |
| No-scar | 18/20 | 0.089 |

The scar creates a local attractor that's fast to reach but not perfectly aligned with the target. The system "recovers" in 1 step by immediately committing to the scarred direction, but that direction has drifted from optimal. **This is the speed-accuracy tradeoff of personality: habitual responses are fast but can be blind to novel situations.**

### Personality Divergence (the headline result)

Two identical systems (same seed, same initial state, cosine similarity = 1.0000) given different trauma histories:
- System A: 15 wipes on experience axis
- System B: 15 wipes on boundary axis

**Per-axis regime similarity after divergent trauma:**

| Axis | Similarity | System A Scar | System B Scar |
|------|-----------|--------------|--------------|
| experience | **0.5672** | 0.730 | 0.000 |
| boundary | 0.9606 | 0.000 | 0.770 |
| agency | 0.9925 | 0.000 | 0.000 |
| certainty | 0.9992 | 0.000 | 0.000 |

The traumatized axis diverged to **0.57 cosine similarity** (nearly orthogonal). Non-traumatized axes remained nearly identical (0.96-0.99). **Trauma history creates axis-specific personality divergence while preserving shared structure.** Two models from the same training could develop genuinely different behavioral styles on specific axes based purely on deployment experience.

### Scar Direction Stability

Consistent trauma (same axis wiped): scar direction converges rapidly. By hit 5, similarity to final direction is 0.992. By hit 20, it's 1.000. The scar is a stable learned feature, not noise.

Alternating trauma (experience/boundary): each axis builds an independent scar. After 20 alternating hits, experience scar = 0.785, boundary scar = 0.780. No cross-axis interference. The per-axis factoring works.

### Episodic Memory Design

Periodic snapshots of per-axis GGA state form episodes: regime_component, lean direction + commitment, scar intensities, combined regime, total error, and timestamp.

**Pruning**: Cosine similarity between combined regime components across episodes. High similarity = redundant = prune the steady-state snapshot. Protected event types (trauma, transition, scar_shift) are never pruned.

**Context relevance**: Episodes are ranked by INVERSE similarity to current state. Dissimilar episodes (different operating regime) are MORE relevant because they contain non-redundant context. Similar episodes are LESS relevant because their context is implicit in the current state.

### Episodic Memory Results

**68% compression**: 16 episodes capture a 490-step session (100 convergence + 300 trauma/recovery + 100 target switch). Only 32% of possible capture points retained.

**10/10 trauma episodes preserved** through pruning. The system correctly identifies state transitions as important and protects them while collapsing steady-state periods.

**Memory timeline structure**:
```
Step    Type          Error    Scar
  10    auto          0.913    0.000   <- early convergence
  20    steady        0.560    0.000
  30    steady        0.276    0.000
 100    trauma        0.080    0.150   <- first trauma, scar begins
 130    trauma        0.051    0.416
 160    trauma        0.063    0.661   <- scar building
 ...
 370    trauma        0.052    0.800   <- final trauma
 410    steady        0.827    0.755   <- target switch disruption
 420    transition    0.358    0.725   <- detected as transition
 490    scar_shift    0.054    0.610   <- scar decaying on new target
```

The system remembers what changed (traumas, transitions, scar shifts) and forgets what stayed the same (steady convergence periods). The drift from first to last episode is -0.208 cosine similarity, reflecting the target switch.

**Context pruning signal works correctly**: Episodes from the previous target (cosine similarity -0.1 to current state) ranked as most relevant -- they represent a different operating regime whose context might be needed if the system returns. Episodes near the current state (similarity ~1.0) ranked as least relevant -- redundant context.

---

## Structural Observations (Updated)

### What the architecture now has

1. **Scar tissue**: Directional memory of past trauma that biases future recovery (Phase 6)
2. **Trauma memory**: Accumulated scar intensity differentiates hit 1 from hit 10 (Phase 6)
3. **Emergent personality**: Different trauma histories produce measurably different behavioral styles (Phase 6)
4. **Compressed autobiography**: Episodic memory with similarity-based pruning that preserves transitions and compresses steady-state (Phase 6)
5. **Context management signal**: Relevance ranking that identifies which memories are redundant vs which represent different operating regimes (Phase 6)
6. **Crash-out resilience**: Detects unwinnable positions, preserves healthy state, restores when pressure lifts (Phase 5b)

### What the architecture still lacks

1. **Fatigue**: Recovery speed still doesn't degrade with repetition (scars speed it up, not slow it down)
2. **Avoidance learning**: The system doesn't proactively avoid situations that caused past trauma -- it just recovers faster from familiar ones
3. **1-step geometric floor**: No meta-controller strategy can compress pathway rotation below ~2 steps (Phase 5 finding)

### The personality tradeoff

Scars create a speed-accuracy tradeoff: faster recovery but slightly less accurate convergence. This mirrors real personality -- experienced systems develop habitual responses that are quick but occasionally suboptimal. The tradeoff is tunable via scar `accumulation_rate` and `max_intensity`.

---

## Test Files

- `gga_v4_trauma_test.py` -- single trauma scenarios (Phase 1)
- `gga_v4_trauma_diagnostic.py` -- non-recovery deep trace (Phase 2)
- `gga_v4_repeated_trauma.py` -- repeated trauma / resilience fatigue (Phase 3)
- `gga_v4_brutal_trauma.py` -- breaking point tests (Phase 4)
- `gga_v4_adaptive_test.py` -- adaptive meta-controller + crash-out comparison (Phase 5)
- `gga_v4_episodic.py` -- scar accumulation and episodic memory system (Phase 6)
- `gga_v4_episodic_test.py` -- scar emergence, personality divergence, memory compression (Phase 6)
