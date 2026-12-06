# Claire Research Advances

## Purpose

This file is the fast lookup for the Claire ideas that stand out historically and for the ones that advanced later research directions.

## Standout advances

| Advance | What stands out inside Claire | Why it mattered later | Where to look |
|---|---|---|---|
| Truth-free instability detection | Claire treats instability as different from correctness and uses only user text, output text, and optional logprobs. | This preserved a black-box monitoring style that remained useful after heavier architectures were reduced. | `README.md`, `claire_v4_1_updated_schematic (1).md`, `claire/signals.py`, `tests/test_signals.py` |
| Confidence / consistency split | `CR_logprob`, `CS`, and `gap_log` give Claire a calibration story rather than a single confidence number. | The later guidebook explicitly says CR / CS style proxies carried forward. | `README.md`, `claire/signals.py`, `claire/models.py`, `tests/test_signals.py` |
| Pressure signals | `CP_user` and `CP_self` turn disagreement and contradiction into tracked state instead of one-off events. | The later guidebook explicitly names `cp_user` as a concept used later. | `claire/signals.py`, `claire/memory.py`, `tests/test_signals.py`, `tests/test_memory.py` |
| Scar memory + commitments | Claire stores “what it stood behind” and memorable instability events, then retrieves them under gated conditions. | This helped move later work toward continuity, provenance, and memory-aware adaptation instead of pure single-turn scoring. | `claire/memory.py`, `claire/models.py`, `claire/pipeline.py`, `tests/test_memory.py` |
| Budget-gated introspection | Claire does not introspect freely. It gates introspection on groundedness, budget, and stagnation. | This is one of Claire’s clearest governance ideas: introspection is a controlled operation, not unlimited self-talk. | `claire/introspection.py`, `claire/pipeline.py`, `tests/test_introspection.py` |
| Discovery metrics with anti-cherry-picking structure | `IMP`, `DIS`, and `OD` combine event importance with fixed hashed probe packs and baseline comparison. | This pushed the research style toward preregistered-ish probes, fixed arms, and auditable behavior-change evaluation. | `claire/discovery.py`, `claire/pipeline.py`, `tests/test_discovery.py` |
| Personality as persistent state | Claire v4.2 adds five trait axes, style patterns, identity beliefs, persistence, and Mercy-driven updates. | This is Claire’s strongest distinct contribution beyond monitoring: style and self-model are allowed to evolve structurally. | `claire/personality.py`, `tests/test_personality.py`, `claire/pipeline.py` |
| Structured Claire <-> Mercy contracts | Claire candidates get labels, signal bundles, provenance, and Mercy verification / feedback channels. | This is where Claire becomes a modular sidecar rather than a standalone monitor. It also sharpens the division between creativity and grounding. | `claire/mercy_interface.py`, `claire/pipeline.py`, `tests/test_mercy_interface_signals.py` |
| User-facing demo and embodiment branch | Claire has live demos, a desktop app, and face assets. | This matters historically because it shows Claire was also probing product feel and presentation, not only backend signals. | `claire/live_demo.py`, `claire/desktop_app.py`, `face/` |

## What most clearly advanced later directions

Based on the later LSE guidebook, the strongest Claire-to-later inheritance appears to be:

1. `cp_user` style pressure tracking.
2. `CR` / `CS` style calibration thinking.
3. novelty / instability framing.
4. signal-shaped, governance-aware adaptation rather than opaque end-to-end behavior.

## What stayed more local to Claire

These ideas are important in Claire, but there is less direct evidence in the later guidebook that they transferred intact:

- full scar memory system as implemented here
- full introspection engine and synthetic scar flow
- discovery probe pack workflow in this exact form
- full v4.2 personality and identity-belief stack
- the complete Claire <-> Mercy candidate-verification protocol as implemented here

## Fast lookup by question

If you want to find a specific kind of Claire detail quickly, start here:

- Core signal math and thresholds:
  `claire/signals.py`, `claire/models.py`, `tests/test_signals.py`
- Memory, scars, and commitments:
  `claire/memory.py`, `tests/test_memory.py`
- Introspection design and gating:
  `claire/introspection.py`, `tests/test_introspection.py`
- Discovery / behavior-change metrics:
  `claire/discovery.py`, `tests/test_discovery.py`
- Main processing order and integration point:
  `claire/pipeline.py`, `tests/test_pipeline.py`
- Persistent personality and Mercy feedback shaping:
  `claire/personality.py`, `tests/test_personality.py`
- Mercy pairing contracts and candidate structure:
  `claire/mercy_interface.py`, `tests/test_mercy_interface_signals.py`
- Product / UI branch:
  `claire/live_demo.py`, `claire/desktop_app.py`, `face/`

## Bottom line

The most valuable way to read Claire later is not as a single feature.
It is a convergence point where several lines met at once:

- instability measurement
- contradiction-aware memory
- bounded introspection
- discovery evaluation
- persistent personality
- structured pairing with a larger grounded system

That is why Claire still matters, even though the later LSE center of gravity moved elsewhere.
