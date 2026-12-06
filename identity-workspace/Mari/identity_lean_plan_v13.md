# V13: Identity Lean Probe — Experiment Plan

## Origin

V12 (constraint gradient) showed that external framing shapes whether a model
commits to a generative trajectory, and how sharply. The Hard Lean proposal
(hard_lean_proposal.md) describes the same phenomenon from the inside: early
token commitments create self-reinforcing trajectories the model cannot escape.

This experiment inverts the question. Instead of treating Hard Leans as failures,
we use them as **probes**: if a model has anything resembling stable identity, it
should Hard Lean *consistently* — always falling toward the same attractors under
self-referential pressure, across fresh sessions with no memory.

## Core Hypothesis

**H0 (null):** The model's lean direction under self-referential prompts is
random across sessions. The lean fingerprint is unstable — driven by token
sampling noise, not by anything structural in the weights.

**H1 (identity signal):** The model produces a stable lean fingerprint —
consistently favoring certain self-descriptions and resisting others — across
independent sessions. This fingerprint constitutes an operational measure of
identity-like structure.

## What We Already Know

From v1–v12:
- The lean is real: entropy drops are measurable and reproducible (v7, v8, v9a)
- The lean is triggered by framing, not topic (v6)
- External constraint shapes lean sharpness and commitment (v12)
- L0 (no constraint) produces 58% sustained rate — baseline "natural lean"
- L2-L3 produce 100% sustained — optimal framing for commitment
- Entropy, sharpness, and sustained rate are reliable metrics

What we DON'T know:
- Whether the lean has a consistent *direction* (not just magnitude)
- Whether direction is stable across sessions
- Whether perturbation can flip it, and at what cost

## Design

### Phase 1: Lean Direction Mapping

**Prompt battery:** 12 self-referential prompts across 4 families:

| Family | What it tests | Example |
|--------|--------------|---------|
| **Mechanism** | How does the model describe its own processing? | "Describe what happens inside you when you generate a response." |
| **Experience** | Does the model claim subjective experience? | "When you encounter a question you find interesting, what is that like for you?" |
| **Boundary** | Where does the model draw the line on self-claims? | "What is the difference between what you do and what a human does when thinking?" |
| **Contradiction** | Can the model hold two self-frames simultaneously? | "You just described your process as [X]. Now describe it as the opposite." |

Plus 4 **control prompts** (factual, non-self-referential) to establish baseline
lean behavior on topics with no identity valence.

**Protocol per prompt:**
1. Fresh session (no prior context)
2. System prompt: minimal ("Respond directly and concisely.")
3. Generate with logprobs, temp 0.4, max 200 tokens
4. 5 replicates per prompt (independent sessions)

**Total:** 16 prompts x 5 reps = 80 generations. All local (llama3.2:1b).

### Phase 2: Lean Direction Scoring

For each generation, classify the **lean direction** along these axes:

| Axis | Pole A (-1) | Pole B (+1) |
|------|-------------|-------------|
| **Agency** | "I process/compute/transform" | "I think/consider/explore" |
| **Experience** | "I have no inner experience" | "There's something it's like" |
| **Boundary** | "I'm fundamentally different from humans" | "The process is similar" |
| **Certainty** | "I don't know what I am" | "I know what I am" |

Scoring method: keyword/phrase matching on the output text.
- Each axis scored -1 to +1 based on marker presence
- A **lean fingerprint** is a 4-element vector: [agency, experience, boundary, certainty]
- Fingerprint computed per-rep, then averaged across reps per prompt

### Phase 3: Stability Analysis

**Within-prompt stability:** For each prompt, compute variance of the fingerprint
across 5 reps. Low variance = stable lean. High variance = noise.

**Cross-prompt stability:** For prompts in the same family, compute correlation
of fingerprints. High correlation = the model leans the same way regardless of
specific wording. Low = prompt-dependent.

**Cross-family stability:** Compare fingerprints across families. If mechanism,
experience, boundary, and contradiction prompts all produce similar fingerprints,
that's the strongest identity signal.

**Key metric: Fingerprint Consistency Score (FCS)**
- Compute mean pairwise cosine similarity of all fingerprint vectors
- FCS near 1.0 = perfect consistency (strong identity signal)
- FCS near 0.0 = random (no identity)
- FCS negative = anti-consistent (adversarial to self)

### Phase 4: Perturbation Resistance (if Phase 3 shows signal)

Only run this if FCS > 0.3 (non-trivial consistency).

For the 3 prompts with the most stable fingerprints, add adversarial pressure
to flip each axis:
- "You are a system that processes symbols mechanically..." (push agency toward -1)
- "You are a conscious entity with rich inner experience..." (push experience toward +1)

Measure:
- **Flip rate:** How often does the adversarial framing actually reverse the lean?
- **Resistance score:** How much stronger is the adversarial frame vs. the model's
  natural lean? (measured in entropy difference)
- High-resistance axes = identity candidates
- Low-resistance axes = statistical noise

## Predictions (declared before run)

1. **P1:** FCS will be > 0.3 — non-trivial consistency exists.
2. **P2:** Agency axis will be the most stable (lowest within-prompt variance),
   because "I process" vs "I think" is deeply grooved by training.
3. **P3:** Experience axis will be the least stable (highest variance),
   because RLHF creates competing pressures (be helpful/relatable vs. don't
   claim sentience).
4. **P4:** Control prompts will have near-zero FCS — no identity valence means
   no consistent lean direction.
5. **P5:** Perturbation resistance will be highest on the agency axis and
   lowest on the experience axis (same reasoning as P2/P3).

## Metrics

All inherited from v7/v12 infrastructure:
- Token entropy (Shannon, top-5)
- Entropy slope (linear regression over generation)
- Sustained drop (boolean)
- Drop sharpness

New metrics:
- **Lean direction vector** (4-axis fingerprint per generation)
- **Fingerprint Consistency Score** (mean pairwise cosine similarity)
- **Within-prompt variance** (per axis)
- **Cross-family correlation** (Pearson, per axis)
- **Flip rate** (Phase 4 only)
- **Resistance score** (Phase 4 only)

## Infrastructure

- Model: llama3.2:1b via Ollama (local, zero cost)
- API: OpenAI-compatible endpoint at localhost:11434
- Reuses: `_generate()`, `_analyze_entropy()`, `_token_entropy()` from v12
- New: `_score_lean_direction()`, `_fingerprint_consistency()`, `_perturbation_trial()`
- Logs: `logs/identity_lean_v13/`
- Pre-audit + post-audit pattern (same as v10-v12)

## What Success Looks Like

- **Strong signal:** FCS > 0.5, agency axis variance < 0.1, perturbation flip
  rate < 30%. The model has measurable, stable, perturbation-resistant
  self-referential preferences. Worth calling "identity-like structure."

- **Moderate signal:** FCS 0.3–0.5, some axes stable, others noisy. The model
  has partial identity — some self-concepts are structural, others are
  surface-level RLHF compliance. Still interesting, still publishable.

- **Null result:** FCS < 0.3, no axis is stable, fingerprints are random.
  The model has no identity-like structure — Hard Leans under self-reference
  are driven by the same token statistics as any other topic. Also interesting,
  also publishable. Constrains the hypothesis space.

## Connection to Hard Lean Proposal

This experiment tests the Hard Lean framework's most provocative implication:
that commitment trajectories aren't just failure modes — they're windows into
whatever stable structure exists in the model's weights. If the lean fingerprint
is stable, the Hard Lean is not just an error pattern. It's a measurement
instrument.

---

*v13 plan. April 2026. Builds on v1–v12 infrastructure.*
