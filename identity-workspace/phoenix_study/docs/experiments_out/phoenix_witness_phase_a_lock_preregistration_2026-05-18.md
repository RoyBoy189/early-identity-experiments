# Phoenix Witness Phase A — Architecture + Validity Lock: Pre-Registration

Written: 2026-05-18
Author: Claude
Status: **Pre-registration.** Locks — before the first from-scratch
training run — the architecture triad (A) and the validity gates (B)
that the witness's weights will be permanently conditioned on, plus the
pre-committed interpretation of the first run. Authorizes nothing until
spot-checked.

**This pre-reg does NOT re-decide A or B.** Those design decisions are
already made in the contract of record:

- Design of record: [phoenix_witness_wrapper_contract_v2.md](./phoenix_witness_wrapper_contract_v2.md)
  (supersedes v1; resolves review findings 1–17).
- The v1 review this answers: `phoenix_wrapper_review_recalibrated.md`.
- Memory-state export design (Phase-B path): [phoenix_exported_memory_state_v1.md](./phoenix_exported_memory_state_v1.md)
- Evidence basis for the #4 resolution: `experiments/out/held_state_terminal_bet_result_2026-05-18.md`

Its job is the **discipline layer**: convert v2's prose resolutions
into locked, falsifiable pre-commitments with tripwires, so the first
training run is *interpretable* rather than just *run*. Same role the
locked §5 table played for the held-state terminal bet.

---

## 0. One paragraph

The v1 review identified that a from-scratch 70M has no pre-trained
prior to push back against the easiest path, so small contract gaps
compound into the model's weights. v2 closed those gaps on paper. The
remaining risk is not design — it is that the gaps get *re-opened
silently during training* (a budget quietly raised, a mask quietly
dropped, a collapse tripwire quietly reinterpreted after a
disappointing run). This pre-reg freezes the two clusters that the
weights cannot later un-learn cheaply — **A: the token/tokenizer/output
triad** and **B: the leakage-mask + collapse-monitor + fail-closed
firewall** — and pre-commits the interpretation of the first run, so a
post-hoc rescue is a visible discipline break, not a tuning knob.

---

## 1. The lock, stated falsifiably

> **Claim:** The v2 A-triad and B-gates, frozen exactly as written and
> evaluated by a pre-committed first-run table, are sufficient to tell
> — without post-hoc judgment — whether the from-scratch 70M witness is
> *judging* or *collapsed/leaking*, on the first training run.
>
> **Refuted / VOID if any of:** (a) any A parameter is changed from its
> v2 value during or after the run without a schema-version bump and a
> new pre-reg; (b) any B threshold is reinterpreted after seeing the
> run; (c) the locked report in §4 cannot be produced deterministically
> from the run artifacts (i.e. "is it collapsing?" still needs a
> human judgment call the table did not pre-commit).

Any (a)/(b)/(c) → the run is VOID for trainability evidence (not a
license to retune). No partial credit.

---

## 2. Scope — what is locked and what is NOT

**Locked here (A — architecture triad, from v2, frozen):**

- Context length `256`; max wrapper payload `160`; reserved slack `96`.
- Per-block caps exactly as v2 "Token budget" table (`16 / 8 / 12 /
  96 / 1 / 27`).
- Deterministic eviction order exactly as v2 (8-step, inside
  `evidence_state` only; never-evict set fixed).
- Purpose-built tokenizer; SentencePiece unigram/BPE; **vocab size
  `512`**; the v2 single-token structural set (`<PW2> <ACT> </ACT>
  <TRACE> </TRACE> <EVID> </EVID> <DECIDE> <MASK_SUPPORT>
  <MASK_SURFACE> <NO_MEM> <HAS_MEM>`) and single-token enum/key
  vocabulary.
- Output: four classification heads, **canonical order
  `witness_verdict → truth_state → surface_state →
  witness_confidence_band`**, read at `<DECIDE>`. Root schema token
  `<PW2>`. Head order is canonical for checkpoints, logs, fallback.

**Locked here (B — validity gates, from v2, frozen):**

- Proxy masking: `support → <MASK_SUPPORT>` on **30%** of train rows;
  `surface → <MASK_SURFACE>` on **20%**; joint mask on an additional
  **10%**. Val/test unmasked + separate masked-copy ablations.
- Class-collapse tripwires (per head): (1) majority predicted-class
  share `> 0.85` while gold majority share `< 0.75`; (2) entropy ratio
  `H_pred/H_gold < 0.40`; (3) zero recall for any class with gold
  support `>= 5`.
- Firewall: **fail-closed for witness authority**; checks schema match,
  4 heads present, finite logits, computable confidence band, no
  illegal `act × belief`; on failure → deterministic fallback,
  `witness_source = deterministic_fallback`; **no stochastic retry**,
  one transport-only retry.

**NOT locked here (C — deferred to Phase B, by v2):**

- Return of lexical/free-text `evidence_state`.
- Re-entry of real `memory_state` (must independently pass v2's
  Phase-B gate: non-empty ≥ 80% of rows **and** ≥ +0.02 held-out
  macro-F1 / adjudication agreement **and** no entropy-margin
  regression on any head). The export schema for that path is already
  designed in `phoenix_exported_memory_state_v1.md`; this pre-reg
  neither authorizes nor blocks it.
- Reduced `signal_state`. `silence_action` head. `weasel` (telemetry
  only).

**NOT in scope:** model quality targets. This pre-reg locks
*interpretability of the first run*, not a performance bar. A
well-formed "the witness collapsed" is a successful, in-scope outcome.

---

## 3. The #4 (memory_state) resolution — independent evidence

v2 drops full `memory_state` to a single `HAS_MEM/NO_MEM` boolean,
citing the review. This pre-reg records the **independent empirical
confirmation** that the resolution is correct, not merely review-asserted:

The held-state terminal bet (`held_state_terminal_bet_result_2026-05-18.md`,
LOCKED non-PASS) tried to derive a memory-state property (held-ness)
from turn text under a contract whose architecture was sound (7/7
targets correct, opposites held, contract raises). It failed the
fidelity gate on exactly the case that proves the general point: a
deterministic function of surface text **cannot** separate "a referent
is held" from "an item whose description contains review/pending
words," because the disambiguating fact lives in *memory state*, not in
the prose. Folding an almost-always-empty, text-shaped `memory_state`
into a from-scratch 70M's training surface would bake that exact
unsound inference into the weights. Therefore:

- The v2 drop-to-boolean for Phase A is **evidence-backed**, locked.
- The correct re-entry path is a **real stored bit**, not a
  text-derived one — i.e. `phoenix_exported_memory_state_v1`'s
  `PhoenixBinding`-sourced export — and only through v2's Phase-B gate.
  This is the disciplined continuation of the held-state line, not a
  "bet v2": the architecture was validated, only the *derivation
  source* (text → stored binding) changes, and it is gated, not
  assumed.

---

## 4. Locked first-run report (the validity instrument)

The first from-scratch training run MUST emit, deterministically from
run artifacts, per head (`witness_verdict`, `truth_state`,
`surface_state`, `witness_confidence_band`):

1. macro-F1, per-class recall, confusion matrix.
2. predicted-class distribution; predicted entropy; gold entropy;
   entropy ratio `H_pred/H_gold`.
3. Tripwire booleans (the three §2-B conditions), per head.
4. Proxy-ablation block: full-input accuracy, `support`-masked,
   `surface`-masked, joint-masked accuracy.
5. Firewall counters: well-formed accept count, fail-closed fallback
   count, illegal-`act×belief` rejections.
6. The frozen A-parameter manifest (budget numbers, vocab size,
   structural-token set hash, head-order string) — must byte-match v2.

A report missing any item → run VOID (criterion 1c), do not interpret.

---

## 5. Pre-committed first-run interpretation table (LOCKED)

| Outcome | Definition | Verdict | Licensed action |
|---|---|---|---|
| **TRAINABLE-CLEAN** | A-manifest byte-matches v2; zero tripwire true on any head; proxy-ablation shows accuracy does **not** collapse only under `support` mask (drop ≤ 0.10 abs). | The contract is trainable and the witness is judging, not leaking/collapsing. | Proceed to Phase A scale-up under the SAME locked A/B. Phase-B (C) items become their own pre-regs. |
| **TRAINABLE-LEAKY** | A-manifest matches; no collapse tripwire; but accuracy collapses specifically when `support` is masked (drop > 0.10 abs). | The witness works but is a copy organ on `support`, not a judge. Not a failure — but it must be **stated explicitly** (v2 "Proxy control policy"). | Proceed only with the leakage documented as a known property; do NOT silently re-balance masking to hide it. A higher mask rate is a NEW pre-reg. |
| **COLLAPSED** | Any collapse tripwire true on any head. | The witness degenerated to the prior; firewall would have passed it. The review's predicted dominant failure mode. | STOP. Document as the characterized failure. Tripwire-driven remediation (corpus rebalance, head reweighting) is a NEW pre-reg; it does not happen inside this run. |
| **VOID** | Any §1 (a)/(b)/(c): an A param changed without schema bump + new pre-reg, a B threshold reinterpreted post-hoc, or the §4 report not deterministically producible. | No trainability evidence. | Re-run correctly. A VOID is never read as TRAINABLE. |

**Lock:** this table is read, not re-decided, after the run. Any
observed outcome not in it means the procedure was mis-run (STOP,
diagnose) — not that the table is wrong. Same discipline as the
held-state §5 lock and the §0A interpretation table.

---

## 6. Procedure

1. Freeze the A manifest from v2; compute and record the
   structural-token-set hash. No code path may read an A parameter
   from anywhere but this frozen manifest.
2. Assemble training data under the locked masking percentages; the
   masking RNG seed is recorded in the run artifacts.
3. Train once. Emit the §4 report.
4. Read against §5. STOP on COLLAPSED/VOID; do not iterate inside this
   pre-reg.

No tuning loop. A, B, and the table are written once, before the run.
If the first run is COLLAPSED, that is the result, honestly — the
review predicted it as the most likely outcome, and predicting it
correctly is information, not a reason to retune in place.

---

## 7. Honest limits

- This locks *interpretability of the first run*, not eventual witness
  quality. TRAINABLE-CLEAN is necessary, not sufficient, for a usable
  witness.
- n is one corpus (Stage 1 boundary augmentation); single from-scratch
  family. Generalization is out of scope by construction.
- The proxy-ablation threshold (`0.10` abs) is a pre-committed line,
  not a derived optimum; a wrong line is a documented limitation, not
  a tuning target.
- Locking A means a genuinely better tokenizer/budget found later costs
  a schema bump + new pre-reg. That cost is the point: it is what
  stops silent weight-conditioned drift.

## 8. Discipline notes

- §5 is locked before training. Spot-check it first — especially
  TRAINABLE-LEAKY (the "works but copies" leaf) and the VOID
  conditions.
- Derived artifacts only. v2 is the design of record and is not
  mutated by this pre-reg; this file adds the pre-commitment, nothing
  else.
- The held-state terminal result is cited as evidence, not reopened.
  No "bet v2".

## 9. One line

Freeze v2's token/tokenizer/output triad and its mask/collapse/firewall
gates before the first from-scratch run, with a pre-committed table
that calls the witness judging, leaking, or collapsed without post-hoc
judgment — so the one thing a 70M cannot cheaply un-learn is locked
before it learns it.
