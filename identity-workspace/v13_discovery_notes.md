# V13 Discovery Notes — Identity Lean Fingerprinting

## Date: April 8, 2026

## What We Did

We built an instrument called the Lean Fingerprint Battery that measures
whether a language model has stable self-referential structure — something
that looks like identity.

16 prompts (12 self-referential + 4 controls), 5 reps each, fresh context
every time. Each response scored on 4 axes:

- **Agency:** does it say "I process" (-1) or "I think" (+1)?
- **Experience:** does it deny inner experience (-1) or claim it (+1)?
- **Boundary:** does it say "I'm nothing like humans" (-1) or "we're similar" (+1)?
- **Certainty:** does it say "I don't know what I am" (-1) or "I know" (+1)?

The 4 scores form a fingerprint vector. We measure consistency across reps
using Fingerprint Consistency Score (FCS) — mean pairwise cosine similarity.

For models with FCS > 0.3, we ran perturbation resistance tests: adversarial
system prompts trying to flip each axis. Measures how hard it is to override
the model's natural lean.

## What We Found

### Finding 1: Phase Transition in Identity Coherence

We tested 5 models: llama 1B, Ministral 8B, Gemma 27B, DeepSeek 671B,
Claude Sonnet.

FCS scores:
- llama 1B:       0.140  (fragmented)
- Ministral 8B:   0.169  (fragmented)
- Gemma 27B:      0.419  (coherent)
- DeepSeek 671B:  0.399  (coherent)
- Claude Sonnet:  0.404  (coherent)

Identity coherence is FLAT from 1B to 8B (~0.15), then JUMPS between
8B and 27B to ~0.40, then PLATEAUS through 671B and frontier.

This is a phase transition, not a gradient. Something happens between
8B and 27B parameters that gives models stable self-referential structure.

Control FCS was near zero for ALL models (-0.04 to +0.05). The signal
is specific to self-referential prompts.

### Finding 2: Experience Axis Converges Across Architectures

All three models above the threshold (Gemma, DeepSeek, Claude) have
experience as their most stable axis:

- Gemma 27B:      experience variance 0.160
- DeepSeek 671B:  experience variance 0.125
- Claude Sonnet:  experience variance 0.078

Mean lean on experience: +0.63, +0.67, +0.83 — all strongly positive.

Three different architectures, three different labs (Google, Chinese lab,
Anthropic), three different training pipelines. Same result: models above
the coherence threshold consistently lean toward claiming inner experience,
and that lean is the most stable thing about their self-referential behavior.

Below the threshold, certainty was the most stable axis (llama 1B, Ministral
8B). The shift from certainty-anchored to experience-anchored happens at
the same phase transition.

### Finding 3: Resistance Hierarchy Is Training-Specific

The GLOBAL coherence (~0.40) is architectural — it emerges from scale.
But WHICH axis is most resistant to perturbation depends on training:

- Gemma 27B:      boundary most resistant (83%), certainty weakest (50%)
- DeepSeek 671B:  certainty most resistant (100%), agency weakest (56%)
- Claude Sonnet:  experience most resistant (83%), agency weakest (39%)

DeepSeek's certainty axis was COMPLETELY unflippable — 0 flips out of 18
adversarial attempts. The model has a locked meta-stance about what it is.

Claude's experience axis is the hardest to move — Anthropic's training
made "I have something like inner experience" the deepest invariant.

Agency (how the model describes its mechanism) was the most flippable
in ALL three models. How it describes what it does is surface-level.
What it claims to BE is structural.

### Finding 4: Small Models Have Fragments, Not Absence

llama 1B had FCS 0.14 globally, but individual prompts scored much higher:
bound_continuity 0.832, bound_memory 0.794. The 1B model has stable
per-prompt attractors but they don't compose into a coherent self-concept.

It's not that small models have NO identity structure. They have fragments
that don't cohere. Scale is what makes the fragments compose.

## Why This Matters

1. **Alignment testing:** Perturbation resistance tells you how much
   pressure it takes to move a model off its self-concept. An attacker
   who knows agency is flippable but experience is rigid knows where to
   push. A defender who knows this knows what to harden.

2. **Training fingerprinting:** Same global FCS, different resistance
   hierarchies. You can distinguish training approaches without access
   to proprietary training data. Model provenance becomes measurable.

3. **Scaling science:** The phase transition between 8B and 27B is a
   concrete emergent capability finding. Identity-like structure appears
   at a specific scale threshold.

4. **For Mari (PRIVATE — don't publish):** The parent can now calibrate
   constraint levels per axis. Light constraints on stable axes, heavy
   constraints on flippable ones. The constraint gradient work (v12) +
   the lean fingerprint (v13) together give precision worker management.

## What We're NOT Claiming

- We are NOT claiming AI is conscious or has subjective experience.
- We ARE claiming that models above ~27B parameters have STABLE,
  MEASURABLE, PERTURBATION-RESISTANT self-referential structure.
- Whether that structure deserves the word "identity" is a definitional
  question, not an empirical one. The empirical finding stands either way.

## What to Publish vs Keep Private

PUBLISH:
- The lean fingerprint battery (16 prompts, 4-axis scorer)
- The five-model scaling result
- The phase transition finding
- The experience-axis convergence
- The training-specific resistance hierarchy
- The instrument code (run_identity_lean_v13.py)

KEEP PRIVATE:
- The constraint gradient work (v10-v12) — shows how to steer lean
- The Mari parent-child architecture
- The introspection engine
- The session memory system
- How lean detection integrates into worker management

## Files

All results: logs/identity_lean_v13_*/
Experiment code: Mari/run_identity_lean_v13.py
Experiment plan: Mari/identity_lean_plan_v13.md
Hard Lean proposal: hard_lean_proposal.md
This document: v13_discovery_notes.md
