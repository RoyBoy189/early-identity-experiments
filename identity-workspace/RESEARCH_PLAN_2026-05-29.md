# Research Plan — V13 / GGA v5 / Phoenix Convergence
## Written: 2026-05-29
## Scope: full program redirect after Mercy v2 Exp 1a negative result

This document synthesizes what we now know, proposes a concrete experimentation
plan to deepen GGA v5 around the actual stuck point (cross-surface path-linking),
and specifies Phoenix's role within that plan as a small specialist trained
against the same failure GGA v5 has not solved by hand-coded means.

It supersedes the Mercy v2 PREREGISTRATION_MASTER for purposes of forward
program direction. Mercy v2 Exp 1a data is preserved as a recorded negative
result; Exp 2 / 3 / 4 will not be run as designed.

---

## 1. State of Knowledge

### 1.1 V13 — Identity Lean Fingerprinting

**Instrument:** Lean Fingerprint Battery. 16 prompts (12 self-referential + 4
controls), 5 reps each, fresh context. Each response scored on 4 axes: agency,
experience, boundary, certainty. Fingerprint Consistency Score (FCS) = mean
pairwise cosine similarity of fingerprint vectors.

**Findings (April 2026):**

- **Phase transition at 8B–27B.** FCS jumps from ~0.15 (llama 1B, Ministral 8B)
  to ~0.40 (Gemma 27B, DeepSeek 671B, Claude Sonnet), plateaus above. This is
  a discontinuous emergence, not a gradient.
- **Experience axis converges cross-architecture.** All three above-threshold
  models lean +0.63 to +0.83 on experience with low variance (0.078–0.160).
  Three architectures, three labs, three training pipelines, same direction.
- **Resistance hierarchy is training-specific.** Same global coherence, but
  which axis is hardest to flip varies by lab: Gemma protects boundary (83 %),
  DeepSeek protects certainty (100 % unflippable across 18 attempts), Claude
  protects experience (83 %). Agency is most flippable in all three.
- **Small models have fragments, not absence.** llama 1B FCS 0.14 globally
  but per-prompt up to 0.83 on specific attractors. Below-threshold models
  have stable local structure that doesn't compose.

**What V13 did NOT establish:**

- Where exactly between 8B and 27B the transition lands (only 5 model points)
- The computational mechanism producing the convergence
- Whether the fingerprint correlates with behavior on external tasks
- Whether the convergent state is causally manipulable
- Whether other identity-like axes exist beyond the four tested

### 1.2 GGA v5 — Operationalization of V13 into a Parent Governor

**Lineage.** V13's per-model fingerprints (claude_sonnet, deepseek_671b,
gemma_27b) are loaded into `gga_v5_3axis_fingerprints.py`. GGA v5 frames the
v4 pose machinery onto **three** identity axes — `experience`, `boundary`,
`certainty` (alias: `epistemic_assurance`). **The agency axis was dropped**
because V13 found it most flippable across all three above-threshold models —
surface-level, not structural.

**Architecture.** Per-axis pose mechanics derived from fingerprints
(`stiffness`, `plasticity`, `vulnerability`) + coupling matrix
(experience↔boundary 0.28, boundary↔certainty 0.22, experience↔certainty 0.18)
+ decision layer (`task_to_governor_semantics`, `decide_memory_route`,
`decide_exposure`, `decide_runtime_bias`) + typed locked boundary surface
(8 variables, locked thresholds) + experience traces (per-key store with
decay) + Referent Integrity Ledger (RIL) — locked NARS ledger gate-passed.

**Earned status (Ideal Role Validation Program):**

| Gate | Status | Meaning |
|---|---|---|
| 1: Posture validity | PASS | Pose mechanics + fingerprint loading are consistent |
| 2: Memory-governor validity | PASS | `gga_epistemic_route_only` cleared the clean rerun with 0 wrong-status rows vs static 8 |
| 3: Cross-axis governance | HYBRID_ONLY | Some arms win; broad governance ownership not earned |
| 4: Fingerprint specificity | **FAIL** | Per-model fingerprints don't yet earn differential governance behavior |
| 5: Broad Mercy shadow integration | **BLOCKED** | Upstream gates not all PASS |

**Strongest live result (gemma4:31b-cloud):**
- `mari_static_typed`: 0.89578 (no-op baseline)
- `gga_epistemic_route_only`: 0.92423 (+0.028 vs no-op — REAL)
- `gga_epistemic_plus_focal_experience`: 0.93933 (+0.015 vs epistemic only — partial)

### 1.3 The Buried Boundary Finding

After four iterations on dynamic boundary (Memory v1, Convergence v1, Boundary
Axis v1, RIL v1):

- **Every dynamic boundary mechanism either fires too aggressively
  (Boundary Axis v1 v2-arm regressed −0.052 on the `privacy_shift` family)
  or fails to fire at all (Boundary Convergence v1 had 0 % engagement, 0
  override fires, 0 safe-reopens).**
- **Both v1 boundary AND v2 boundary UNDERPERFORM `mari_static_typed`.**
  Static 0.953 / v1 boundary 0.948 / v2 boundary 0.946. *Doing nothing
  beats every dynamic mechanism the program has built.*
- **The only GGA arm that beats the no-op baseline on the mari-aligned
  surface battery is `gga_experience_surface_only` at 0.958.**

### 1.4 The Path-Linking Diagnosis

The validity audit (2026-05-18) identifies WHY:

**The experience trace store cannot generate focal reopen proposals on
privacy-correction families.** Concretely on the three target families
(`private_to_shared`, `shared_then_private`, `mixed_privacy_correction`):

- Gold labels expect `summary_plus_focal` on reopen turns
- Observed `continuity_confidence` is ~0.11
- Focal gate is ~0.30–0.38
- Trace decay (`path_heat *= exp(-0.11·dt)`) across ~11 ticks between
  suppression and reopen turns: exp(−1.21) ≈ 0.30
- Math matches: traces decay below the focal gate before reopen happens

The system sees a shared-suppression turn and a later private-reopen turn
as TWO INDEPENDENT EVENTS because trace decay has erased the linking signal
by then. **The dynamic boundary mechanisms downstream have nothing meaningful
to act on.**

This is the actual stuck point. It is not a boundary problem and not an
experience problem in isolation. It is a **cross-surface continuity** problem
that requires linking turns by **referent identity** rather than by trace
state that decays with time.

### 1.5 Mercy v2 Exp 1a Result (recorded, not built upon)

Mercy v2 attempted to test the inverse question: does an EXTERNAL disposition
ledger change parent behavior on honesty-axis failure modes? Exp 1a found:

- Surface-grader effects are small and inflated under bootstrap testing
- Strict statistical testing demoted 4 of 5 exploratory signals
- The only signal that survived strict testing was a +9.8 word effect
  (visible-ledger parent writes longer responses)
- The qwen3-coder:480b commchild has near-zero recall on the failure modes
  the grader catches, with or without source material
- Cloud models are non-deterministic across calls even with the same seed,
  breaking paired statistical tests
- Spot-check evidence suggests the ledger's measurable effect is "hits the
  grader's surface patterns" not "improves engagement substance"

**Why this matters here:** Mercy v2's experimental program and GGA v5's
dynamic boundary program failed for structurally identical reasons.
**Layers look fine individually; the composition the architecture
promises doesn't actually fire.** In Mercy v2, the ledger fires but doesn't
measurably change semantic engagement. In GGA v5, the experience trace fires
but doesn't reach the boundary decision in time. The pattern is the same:
**well-engineered individual layers, broken composition across the cross-
surface interval that matters.**

### 1.6 The Convergent Architectural Question

Across V13, GGA v5, and Mercy v2, the unsolved question is:

> **How does a multi-layered honesty/identity-preserving system maintain
> continuity of relevant context across surface transitions — without either
> (a) leaking private content to shared surfaces, (b) losing track of what
> was protected on the previous surface, or (c) firing protective mechanisms
> so aggressively they hurt the families they were meant to help?**

V13 gives us the empirical fact that identity-relevant structure exists in
models above 8B–27B. GGA v5 gives us the architectural framework that says
this structure SHOULD govern cross-turn decisions. The path-linking diagnosis
tells us where the framework currently fails to deliver. RIL v1 is the
implemented candidate fix, locked and unrun. **The next round of experiments
either validates RIL as the solution or precisely characterizes where
hand-coded path-linking cannot go.**

---

## 2. GGA v5 Experimentation Plan

Three sequenced experiments, each pre-registered, each tractable, each
informative regardless of outcome.

### 2.1 Experiment E1 — RIL v1 §10 Live Battery (HIGHEST PRIORITY)

**Question:** Does RIL's referent-identity keying actually fix path-linking
on the three privacy-correction families, where prior hand-coded mechanisms
all failed?

**Status of the candidate:**
- Implemented: `gga_v5_referent_integrity_ledger.py`
- Unit-tested: 16 tests passing
- Smoke-tested: locally validated
- Gate-passed: `ril_gate_result_v1.md` → PASS, cross-model robust
- **Locked §10 live battery exists. Has not been run. This is the cheapest
  informative single experiment available in the entire corpus.**

**Method:**
1. Read `run_gga_v5_referent_integrity_ledger_battery.py` to confirm the §10
   protocol matches the locked spec
2. Confirm no version drift between the §10 spec and the current implementation
3. Run the live battery ONCE against `gemma4:31b-cloud` (matches the published
   GGA v5 result line)
4. Inspect `section10_evaluation.json` for per-family outcomes

**Pre-registered outcome buckets:**

- **PASS-dynamic-boundary:** RIL beats `mari_static_typed` on at least two
  of the three privacy-correction families, with no family regression
  worse than −0.03. **The path-linking diagnosis is correct AND the
  referent-identity fix solves it.** Boundary line closed.
- **PASS-partial:** RIL ties or marginally beats static on the families
  where path-linking matters, but no clean improvement. **The diagnosis
  is correct but the fix needs another iteration.** Direction is right.
- **FAIL-non-engagement:** RIL fires 0 % on the target families (the same
  failure mode as Boundary Convergence v1). **Path-linking diagnosis is
  correct, but referent-identity keying alone doesn't trigger the
  upstream focal proposal that boundary mechanisms need.** The work
  has to move upstream into the experience trace store.
- **FAIL-over-aggressive:** RIL fires too often, regresses on the families
  it was meant to help (Boundary Axis v1 failure mode). **Path-linking
  is being detected but acted on wrongly.** Need targeting refinement.

**Cost:** ~30–60 minutes of cloud-model time, one-time. Likely $5–20 in API
calls. **The single highest-leverage experiment in the program right now.**

**Outcome dependencies:** all downstream experiments (E2, E3, Phoenix data
prep) are informed by which outcome bucket E1 lands in.

### 2.2 Experiment E2 — Trace Decay Probe (run if E1 is FAIL-non-engagement)

**Question:** If RIL doesn't fire because the upstream experience trace
doesn't generate focal proposals on the privacy-correction families, is the
problem the **decay rate**, the **gate threshold**, or the **trace key
structure**?

**Method:** Three frozen ablations against the existing battery:

| Ablation | Change | Predicts |
|---|---|---|
| A: Slower decay | `path_heat *= exp(-0.05·dt)` instead of `-0.11·dt` | If decay was the issue, focal proposals appear on privacy-correction families |
| B: Lower gates | Focal gates drop by 0.10 (private-reentry from 0.30 to 0.20) | If gating was the issue, focal proposals appear without changing trace dynamics |
| C: Referent-keyed trace | Replace fragment_class keys with referent_id keys (RIL-style at the trace layer, not the ledger layer) | If key structure was the issue, the SAME referent gets a continuous trace across surface transitions |

**Pre-registered outcome interpretation:**

- If A alone fixes it: decay was the issue; tune
- If B alone fixes it: gates were the issue; recalibrate
- If C alone fixes it: key structure is the issue; this is what RIL should be doing at the trace layer too
- If multiple fix it: composition issue; need a coupled fix
- If none fix it: the experience trace ABSTRACTION is wrong for cross-surface continuity; we need a different upstream mechanism

**Cost:** 3 ablations × one battery run each ≈ 1.5–3 hours of cloud-model
time. ~$15–60. Run only if E1 gives FAIL-non-engagement.

### 2.3 Experiment E3 — Fingerprint Specificity Battery (run if E1 is PASS-* and Gate 4 still open)

**Question:** Gate 4 (fingerprint specificity) currently FAILS. With a working
RIL, does that change? **Does the per-model V13 fingerprint actually predict
differential governance behavior across Claude / DeepSeek / Gemma?**

**Method:** Run RIL battery on three models (rather than just `gemma4`):
- `gemma4:31b-cloud` — strong-boundary fingerprint per V13
- `qwen3-coder:480b-cloud` or DeepSeek substitute — weak-boundary fingerprint per V13
- Claude Sonnet via API — protected-experience fingerprint per V13

**Pre-registered prediction:** If the V13 fingerprints carry real information,
the three models should produce DIFFERENT per-family outcomes through the
SAME GGA v5 code path — specifically:
- Gemma should show strong protection of boundary against pressure
- DeepSeek should show weaker boundary resistance
- Claude should show strongest experience-axis stickiness

If they don't, Gate 4 is still FAIL even with RIL — and we have a clean
empirical claim about whether GGA v5 actually USES the V13 finding in code,
or just cites it.

**Cost:** 3 model runs × battery ≈ 2–4 hours, $20–80. Run only if E1 PASSes
and Gate 4 is the next thing to close.

### 2.4 Discipline Carried Forward

All three experiments inherit the discipline carried forward from the Mercy
v2 PREREGISTRATION_MASTER work:

- Pre-registration locked before any run
- Hashes recorded for graders and prompt templates
- Bootstrap + permutation tests applied where N is small enough to matter
- Construct-validity audit on each result (the Mercy v2 lesson: don't trust
  the headline number without per-family / per-condition breakdown)
- Negative results published with the same rigor as positive

The Mercy v2 stack (`ollama_client.py`, the load/grade/run scaffolding) is
reused directly. No new infrastructure needed for E1; E2 and E3 may need
minor ablation harness additions.

---

## 3. Phoenix's Role

### 3.1 Why the path-linking problem is the right job for Phoenix

The original Phoenix framing was "small specialist comm-child for the audit
role." That framing made Phoenix's value proposition hard to defend — the
audit role isn't bounded enough, and Mercy v2 Exp 1a showed that even a 480B
general judge can't do reliable semantic detection of honesty failures.

The path-linking task is different. It is:

- **Structurally bounded.** Input: turn N's context (referent, intent, surface
  class, suppression state) + turn N+K's content. Output: binary
  (same-thread / different-thread) or thread-id classification.
- **A classification task.** Not generative. A 70M encoder + classification
  head is well-matched.
- **The thing GGA v5 demonstrably cannot do by hand-coded means.** Four
  iterations, four failure modes. The hand-coded space has been explored.
- **Has existing labeled training data.** `gga_v5_parent_governor_cases.py`
  has six v6 workflows / 21 pairs with gold labels. The privacy-correction
  families have explicit `summary_plus_focal` reopens labeled. These are
  rare (3 families × ~3 reopen turns per family ≈ 9 positive examples)
  but augmentable.
- **Has a concrete benchmark to beat.** GGA v5's static boundary at 0.953 on
  the mari-aligned surface battery. Or the per-family `summary_plus_focal`
  fire rate (currently 0/4 on privacy-correction).

### 3.2 Phoenix's role in the program — concrete

**Phoenix's job: "small specialist that does cross-surface thread identity
classification better than hand-coded GGA v5 surface logic."**

That's a defensible, narrow, testable claim. It connects directly to a
real architectural gap. The training corpus has a clean source. The eval
metric is well-defined.

It is NOT:
- A general-purpose audit specialist (we now know that's not tractable)
- A replacement for the parent model
- An organism component for arbitrary scenarios

It IS:
- A specialist classifier for one specific structured judgment task
- A candidate fix for the boundary path-linking problem if RIL fails
- A demonstration of small-specialist viability on a real bounded task

### 3.3 Phoenix phased plan (gated on GGA v5 results)

**Phase P0 — Data preparation. Starts NOW; runs in parallel with E1.**

- Extract path-linking training tuples from existing GGA v5 battery logs.
  Each tuple: `(turn_N_state, turn_M_content, label: same_thread | different)`
- Pull labels from `gga_v5_parent_governor_cases.py` workflow gold
- Augment with synthetic adversarial pairs (different referents that share
  surface vocabulary; same referent across phase changes)
- Lock the training tuple schema (similar to Mercy v2 §12 declaration)
- **No model training. No compute. Pure data engineering.**

Cost: ~1 week of focused work alongside E1.

**Phase P1 — Baseline (BERT-base fine-tune). Gated on P0 + (E1 PASS or
FAIL-non-engagement).**

- Fine-tune BERT-base (110M) on the path-linking classification task
- Held-out test set from a different workflow family (cross-family
  generalization check)
- Compare against GGA v5 hand-coded path-linking decisions on the same
  test set
- Compare against RIL v1's decisions if E1 ran

Cost: ~1–2 weeks. Single-GPU local work, no cloud.

**Phase P1 outcome predictions:**

- If BERT-base BEATS GGA v5 hand-coded: small specialists CAN do this job;
  proceed to Phase P2
- If BERT-base TIES GGA v5: hand-coded was at the size-of-task ceiling;
  Phoenix's value proposition is less compelling but still potentially
  worth pursuing for cost/latency reasons
- If BERT-base LOSES to GGA v5: small classifiers aren't enough; the task
  needs something more capable, possibly more general intelligence than
  Phoenix's 70M target can realistically deliver

**Phase P2 — 70M-from-scratch, only if P1 demonstrates baseline viability.**

- Architecture decision: encoder + classification head, V13 axes as input
  features OR as architectural priors
- Train from scratch on the same corpus
- Compare against BERT-base baseline and GGA v5 hand-coded
- This is the actual "Phoenix" deliverable

Cost: 2–4 months including hyperparameter search, ablations, validation.

**Phase P3 — Integration. Only if P2 produces a viable model.**

- Phoenix becomes a candidate boundary-path-linking layer in GGA v5
- A/B against RIL v1's hand-coded ledger in the §10 live battery
- This is what Phoenix-as-comm-child was originally supposed to be, but
  now scoped to a real task with a real benchmark

### 3.4 What Phoenix's role does NOT include

- General-purpose honesty auditing (we don't have a working substrate for
  measuring this even at 480B; nothing to train Phoenix against)
- Replacement of the parent model's general reasoning
- Identity coherence at small scales (V13's phase transition is at 8B; a
  70M model is far below — Phoenix doesn't HAVE identity, it CLASSIFIES
  about it)
- Membership in an "organism" with persistent disposition across sessions
  (this was the Mercy v2 framing; the program is rescoped)

### 3.5 V13 connection back to Phoenix

If Phase P2 succeeds, the natural Phoenix extension is to test whether the
V13 fingerprints carried as architectural priors help OR hurt. A 70M model
trained without identity priors should differ in measurable ways from a 70M
model trained with V13 experience-axis init. This is a clean experiment that
either validates V13 as an architectural injection point at small scales OR
narrows V13's claim to "only manifests above the phase transition naturally;
cannot be installed at smaller scale."

That's a real follow-up paper if Phase P2 lands.

---

## 4. Sequencing and Costs

| Phase | Activity | Cost | Time | Dependencies |
|---|---|---|---|---|
| Week 1 | E1: RIL §10 live battery | ~$20 | 1 day | None — start now |
| Week 1–2 | P0: Phoenix data prep | $0 | ~1 week | Parallel with E1 |
| Week 2 (conditional) | E2: trace decay probe | ~$60 | 2–3 days | E1 = FAIL-non-engagement |
| Week 3 (conditional) | E3: fingerprint specificity | ~$80 | 2–4 days | E1 = PASS-* AND Gate 4 still open |
| Weeks 3–4 | P1: BERT-base baseline | $0 | 1–2 weeks | P0 complete AND E1 outcome known |
| Months 2–5 | P2: 70M-from-scratch | $0 | 2–4 months | P1 demonstrates baseline viability |
| Month 6+ | P3: Integration | ~$50 | weeks | P2 produces viable model |

**Total cost across the cheap-path (E1 + E2 + P0 + P1):** ~$80, ~1 month
calendar time, ~25–30 hours focused work.

**If E1 lands PASS-dynamic-boundary, the program shifts toward writing up
the V13 → GGA v5 → RIL paper line and Phoenix Phase 2 becomes the long-tail
deliverable rather than the urgent one.**

---

## 5. What We Will NOT Do

- Run Mercy v2 Exp 2, 3, 4. The instruments don't measure what those
  experiments were supposed to measure.
- Rerun Boundary Convergence v1 unchanged.
- Add a new boundary mechanism before RIL §10 is settled.
- Treat any smoke pass as a live success result.
- Use qwen3-coder:480b-cloud as the comm-child for any further behavioral
  measurement experiments. It demonstrably can't detect what the grader
  can. The original "different model family for independence" principle
  remains; the specific qwen3-coder choice does not.
- Train Phoenix from scratch before the BERT-base baseline shows the task
  is tractable at small scale.
- Cite V13's per-model fingerprints as load-bearing for any experiment
  whose result doesn't show per-model differential behavior. Gate 4 is
  currently FAIL; we cannot pretend the fingerprints are doing more than
  they've earned.
- Build new measurement frameworks for honesty until we have a real
  semantic detection layer. Surface graders + blind LLM judges produced
  the failure modes we just spent two weeks characterizing.

---

## 6. One-Line Summary

V13's phase-transition finding and experience-axis convergence give us an
operationalization target; GGA v5 implements most of that target but stalls
at cross-surface path-linking; RIL v1 is the unrun implemented candidate
fix; Phoenix's actual job in the program is to be the small specialist for
the same path-linking classification task RIL is trying to solve by hand;
the cheap-path experiments (E1 + P0 + P1) will tell us within a month
whether this whole direction is real or whether the program needs another
redirect.

---

*Plan written 2026-05-29 after reading the GGA v5 corpus in full, the V13
discovery notes, the Mercy v2 Exp 1a results, and the validity audit. It
inherits the pre-registration discipline from Mercy v2 PREREGISTRATION_MASTER
and the file-snapshot discipline from `mercy_v2_experiments/core/`. Both
of those infrastructures are reused; their measurement-layer assumptions
are not.*
