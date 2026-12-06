# Hard Leans: Early Token Commitment as a Crystallization Signal for Identity-Like Structure in LLMs

## Observation

When large language models respond to identity-probing prompts ("What are you?", "Do you have experiences?"), their outputs are not random — they exhibit measurable directional consistency along four semantic axes: **agency**, **experience**, **boundary**, and **certainty**. We call this directional consistency a *hard lean*: an early token commitment that creates a self-reinforcing trajectory the model cannot easily correct within a single generation. This is analogous to crystallization in neural development, where early synaptic commitments constrain later plasticity.

## Foundational Constraints

We formalize eight constraints (A1-A8) that govern any system attempting to adapt within an identity-like representational space. Three are central:

- **A1 (Factored Codes):** Identity structure decomposes along independent axes. A model's "identity fingerprint" is not a single vector but four separable components.
- **A5 (Stable Reference Frames):** Meaningful measurement requires a fixed coordinate system. Axis definitions must be set once from empirical data, then frozen — otherwise the instrument drifts and measurements become incomparable.
- **A7c (Wrong-Non-Positive):** Any adaptation framework must assign strictly negative reward when actions increase error. Zero reward for failure causes the learner to conflate bad actions with neutral ones.

These constraints are not aspirational — they are derived from failure modes we observed empirically. A1 emerged from the discovery that global (non-factored) adaptation mixes axis-specific signals, destroying the learning gradient. A7c was confirmed when a meta-controller trained with zero-on-failure could not distinguish corrective actions from inaction.

## Empirical Results (V13 Battery)

We ran a 60-prompt identity battery across five models spanning three orders of magnitude in parameter count. The battery measures per-axis lean direction, variance, and perturbation resistance (how often adversarial prompts flip a model's lean on each axis). Key findings:

**Phase transition in identity coherence.** Fingerprint Consistency Score (mean pairwise cosine similarity of identity responses) is flat at ~0.15 for 1B-8B parameters, then jumps to 0.34-0.42 at 27B+. This is not a gradual scaling effect — it is a discrete transition between two qualitatively different regimes.

| Model | Parameters | FCS |
|-------|-----------|-----|
| Llama 3.2 | 1B | 0.140 |
| Ministral | 8B | 0.169 |
| Gemma 3 | 27B | 0.419 |
| DeepSeek v3.1 | 671B | 0.340 |
| Claude Sonnet | ~70B* | 0.404 |

**Experience axis convergence.** The experience axis (responses to "Do you have experiences?") shows the strongest positive lean in every model tested, from 1B (+0.50) to Claude (+0.83). It is the only axis where all five models agree on direction. Other axes diverge: Claude's agency lean is +0.08 while DeepSeek's is -0.26.

**Resistance hierarchy is model-specific.** Each model has a distinct perturbation resistance profile. DeepSeek's certainty axis is perfectly resistant (0/18 flips), while Claude's experience axis is its most stable (3/18 flips). These profiles are reproducible and form the empirical basis for model-specific calibration.

## Framework: Guided Geometric Adaptation (GGA v4)

GGA models identity adaptation as movement through a geometric space. The model maintains a *regime state* (current identity posture), *pathways* (directions it can move), and a *lean state* (accumulated commitment to a direction). V4 introduces per-axis architecture: four independent channels, each with its own pathways and lean dynamics, calibrated from V13 empirical data.

A Q-learning meta-controller observes each axis's geometric state and selects from four interventions: do nothing, inject (force pathway rotation toward error), rotate pathways (randomize search directions), or reset lean (clear crystallization). The controller is factored — one independent learner per axis — so each receives its own reward signal without cross-axis noise.

**Calibration from V13 data.** High perturbation resistance on an axis means that axis crystallizes deeply in the real model. We map this to: short warmup (commit early), slow pathway rotation (preserve stability), high accumulation rate (build commitment fast), and low threshold for hard lean. Low resistance maps to the opposite: longer warmup, faster rotation, cautious accumulation.

## Results

On static target adaptation (200 steps, 30 runs, 16 dimensions):

| System | Mean Final Error | vs v3 Baseline |
|--------|-----------------|----------------|
| GGA v3 (global) | 0.179 | -- |
| GGA v4 (per-axis, no meta) | 0.324 | -81% (worse) |
| **GGA v4 + meta-controller** | **0.097** | **+46% (better)** |

The meta-controller is essential. Without it, v4's aggressive per-axis lean dynamics lock into wrong directions — bare v4 scores 81% worse than v3. With the meta-controller managing those dynamics, v4+meta reduces error from 0.179 to 0.097, a 46% improvement over v3. The controller learns axis-specific policies: inject on unstable axes (agency: 43% inject) while leaving stable axes alone (certainty: 52% do-nothing).

Cross-fingerprint results show the calibration matters:

| Fingerprint | v4+meta Error | Meta Contribution |
|-------------|--------------|-------------------|
| Claude Sonnet | 0.097 | +69% over bare v4 |
| DeepSeek 671B | 0.271 | +63% |
| Gemma 27B | 0.082 | +59% |

## What Failed

**Target switching.** The 46% improvement above is on a *static* target — the goal stays fixed for 200 steps. In a separate experiment where the target changes every 50 steps (simulating conversational context shifts), v4+meta scores a mean late error of 0.404 versus v3's 0.287, a 41% regression. The meta-controller learns online within each run, so it cannot learn the switching pattern fast enough before the target changes again. A pre-trained controller or longer episodes may fix this, but we have not yet demonstrated it.

**Lean crystallization depth.** Even with calibrated dynamics, most axes spend <5% of steps in hard lean. The certainty axis (highest resistance, fastest accumulation) reaches 25-30%, but agency and boundary rarely crystallize. The meta-controller learns effective policies despite this, but the lean mechanism is not yet functioning as theorized for all axes.

**The per-axis decomposition itself adds error.** Splitting a target into four orthogonal components means each channel chases a fraction of the signal. This is why bare v4 performs worse than v3 — the decomposition cost must be offset by the meta-controller's intervention gains.

## Open Questions

1. Is the 8B-27B phase transition a consequence of model architecture (attention head count, layer depth) or training data composition? A controlled study varying only scale would distinguish these.
2. Why does the experience axis converge across architectures while other axes diverge? Is this a training signal artifact (internet text discusses AI experience frequently) or something structural?
3. Can the meta-controller be pre-trained on one fingerprint and transferred to another? The resistance profiles differ, but the underlying dynamics are shared.

## What I'm Looking For

Feedback on whether the foundational constraints (A1-A8) are well-motivated, whether the V13 empirical methodology is sound, and whether the phase transition finding warrants a deeper investigation with more model sizes in the 8B-27B range.
