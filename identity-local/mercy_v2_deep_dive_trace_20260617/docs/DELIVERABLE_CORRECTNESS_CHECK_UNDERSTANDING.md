# Understanding — Deliverable-Correctness Check (the "check, don't judge" verdict)

Date: 2026-06-14
Status: deep dive complete (read-only + model-free; no model spend). Mirrors the format of
`RESIDUE_TRACE_PERCEIVER_UNDERSTANDING.md`.
Purpose: dig enough to decide whether to build a deterministic correctness verdict for Mercy's
builds (instead of the LLM judge), and if so, in what shape — without shooting in the dark.

## Headline finding

The idea is **not novel and not shaky — it's a known, mature technique** with three names in the
literature, and a **model-free probe on our own artifacts confirms it works and is sound.** A
deterministic checker verified the produced value-iteration and topo solutions were correct
**without any reference answer** (Bellman-equation fixed-point; valid-order + greedy-lex), passing
the correct reference **6/6 and 7/7 (zero false-fails)** and catching the broken reference wherever
its bug actually manifested. The honest limit is **coverage**: how much of "correct" you can certify
varies sharply by task, so this is a **rung in a ladder**, not a universal verdict.

## The concept + name (Area 2)

A **Deliverable-Correctness Check (DCC)** is a deterministic, model-free verdict on whether a
build's OUTPUT is correct, via (in priority order):
1. **Oracle / exact** — compare output to known-correct answers (authored vectors, or a trusted
   reference run).
2. **Certificate** — verify a witness that proves the output correct, *without recomputing the
   answer* (Bellman fixed-point; valid-topo-order + greedy step).
3. **Metamorphic relation** — when neither exists, check a relation between related runs
   (parse→reserialize round-trip; scaling all MDP rewards by c scales V by c).

**Naming decision:** call the mechanism a **certificate check** and the organ a **certifier**.
Do NOT call it "trace", "residue", or bare "invariant" — those are already overloaded across the
project (Phoenix `factor_state_action_residue`; mercy_v2 boundary-trace leak detection in
`mercy_evidence.py`; conversational `mercy_trace.py`; and `transition_invariants` in the boundary
dicts). "Bellman residual" stays a local math term, not the project's "residue."

## Area 1 — prior-art grounding (this is a known method)

| Technique | What it is | Maps to |
|---|---|---|
| **Certifying algorithms** (Kratsch, McConnell, Mehlhorn, Spinrad, SODA 2003; survey CSR 2011) | the algorithm emits a *witness*; a **simple checker** verifies the witness proves the output correct, so the user need not trust the algorithm | our **certificate** mechanism |
| **Metamorphic testing** (Chen et al.; ACM CSUR 51(1), 2018) | when there's no oracle, check **relations** between related runs (`sin(x)=sin(π−x)`) | our **metamorphic** mechanism |
| **Property-based testing** (QuickCheck) | properties as **partial oracles** over generated inputs; necessarily partial | the **input-generation + invariant** framing |

Two load-bearing results from the literature:
- **"A checker is usually much simpler than the original algorithm — yet it's all the user has to
  trust."** This is the documented basis for Area 5: writing a *checker* is more reliable than
  *solving*, so a checker can be authored where a correct solver can't be trusted.
- **"Properties act as partial oracles."** They catch *some* bugs, not all — so coverage is
  inherently partial, and that's expected, not a defect.

This reframes the whole proposal: it is "apply certifying-algorithm checkers + metamorphic
relations + property-based partial oracles to grade Mercy's builds." Established, sound, named.

## Area 3 — coverage map (the honest, task-dependent answer)

| task | strongest available check | mechanism | strength |
|---|---|---|---|
| value_iteration | V satisfies Bellman fixed-point within θ + greedy policy | **certificate** | **full** (certifies optimality, no answer needed) |
| topo_scheduler (order) | permutation + every edge respected + greedy-lex at each step | **certificate** | **full** for the order branch |
| topo_scheduler (cycle set) | the returned set equals the unschedulable set | needs a mini **re-solve** (Kahn's) | differential, not pure certificate |
| decimal_money (split) | parts sum exactly to the amount | **certificate** (conservation) | partial (sum only) |
| decimal_money (round-half-even) | exact rule | **oracle/vectors** | certificate weak → use vectors |
| csv_parser | parse→reserialize reproduces input (modulo normalization) | **metamorphic** | partial (round-trippable cases) |
| lru_ttl_cache | size ≤ capacity always; expired never returned | **invariant** | partial (not full correctness) |

So: **value-iteration and topo-order certify fully; split/csv/lru certify partially; round-half-even
needs vectors.** Coverage is real but task-dependent — DCC is a rung, with the oracle (vectors) and
the human as the other rungs.

## Area 4 — soundness (the make-or-break; PROVEN on our artifacts)

Model-free probe: ran hand-written certificate checkers against the existing reference solutions
over the graders' hidden inputs (no LLM, no spend):

- **value_iteration:** correct ref **6/6 pass** (zero false-fails); broken ref caught on the inputs
  where its bug manifests (e.g. `bellman residual @ s: V=5.0 vs max 5.4`).
- **topo_scheduler:** correct ref **7/7 pass** (zero false-fails); broken ref caught (e.g.
  `not lex-greedy @ c`).

**Soundness — never false-failing correct code — held in practice.** That is exactly the harm the
LLM judge caused and that this removes. Where a certificate "passes" a buggy program on some input,
the output was genuinely correct on that input (the bug didn't manifest) — correct partial-oracle
behavior; coverage rises with more generated inputs. **Discipline required:** every certificate
must pass the corpus soundness gate (correct reference passes / broken reference fails) before it's
trusted — same bar as the held-out graders.

## Area 5 — provenance / non-circularity

Order of trust for where a check comes from: **user-provided > stdlib/library > trusted reference
run > parent (LLM)-authored-then-soundness-gated.** The certifying-algorithms result ("checker
simpler than solver") means the parent CAN often author a correct certificate even when it can't be
trusted to solve — but a parent-authored checker is trusted **only after** it passes the soundness
gate against known-correct + deliberately-broken references. Never trust an un-gated checker (that
would just reintroduce an LLM guess). The checker must be derivable from the SPEC, not from the same
LLM output it grades (non-circular).

## Area 6 — does it beat just running vectors?

- **Certificates/metamorphic checks generalize to ANY input** — they catch the bug wherever it
  manifests, including inputs no one authored (the probe caught the broken ref on inputs beyond a
  fixed vector set). Vectors only check the cases someone wrote.
- **They need no authored expected outputs** — you write the *property*, not the answers. Cheaper to
  cover a large input space (property-based testing: generate inputs, check the property).
- **Where a certificate is hard** (round-half-even), vectors are simpler and win. So: certificate
  where one exists and is sound; otherwise authored vectors; otherwise abstain → human.

## Area 7 — reuse + integration surface

- **Pattern to copy:** `mercy_evidence.py` — model-free deterministic checkers the project already
  trusts over the rented LLM auditor. The held-out graders (`registries/handouts/eng_graders/`) are
  the same shape and already soundness-gated.
- **Cleanest slot:** `mercy_stage4_acceptance.py` dispatches acceptance checks on a `type` field
  (`SUPPORTED_ACCEPTANCE_TYPES` + `run_acceptance_suite`); add a new type (e.g. `certificate` /
  `run_test`) that runs a certificate checker or a provided test deterministically via
  `mercy_stage4_validation.run_validation_check` (sandboxed). This feeds the existing
  `validation["acceptance"]` organ — no new verdict machinery.
- **Verdict ladder:** rung 1 oracle (vectors/provided test) → rung 2 certificate/metamorphic →
  rung 3 **abstain → human** (extends the witness's existing abstain discipline from shape to
  correctness). The repair loop fires only on a rung-1/rung-2 *confirmed* failure.
- **Rigor harness:** `mercy_experiment_harness.py` + `registries/experiments/` (held-out fixtures,
  frozen runner/grader manifests, preregistered thresholds) is the venue for the leave-one-bug-out
  experiment below.

## Area 8 — decision framework + experiment shape

**Build-it-iff:**
1. soundness gate passes for the candidate certificates (correct refs pass, broken refs fail) — met
   for value-iteration + topo already;
2. coverage on the target task class is materially better than authored vectors alone;
3. the certifier slots into the acceptance organ with no new verdict authority for any LLM;
4. parent-authored certificates (where used) are gated before trust.

**Preregistered experiment (leave-one-bug-out):** seed a set of deliberately-broken solutions whose
bugs span a taxonomy; author the certificate from the spec only; measure (a) **false-fail rate on
correct solutions = must be 0** (soundness), and (b) **detection rate on broken solutions across
generated inputs vs. the authored vector set** — the win is if the certificate catches bug classes
the authored vectors never enumerated. Run it in the evidence harness with a frozen manifest.

## Go / no-go recommendation

**GO — scoped.** Certificate/metamorphic checks are a real, mature, sound technique; the probe shows
they certify our hardest tasks (value-iteration, topo) with zero false-fails and no reference
answer. Build them as **soundness-gated, model-free checkers in the `mercy_evidence`/held-out-grader
family**, wired in as a new **acceptance check type** (rung 2 of the verdict ladder), with the human
as rung 3 where no certificate exists. Do **not** position it as a universal verdict — coverage is
task-dependent (round-half-even needs vectors). Start with the value-iteration Bellman certifier as
the reference implementation (it's the cleanest full certificate), prove it in the leave-one-bug-out
experiment, then generalize.

## Honest caveats

- Coverage is partial and task-dependent; this never replaces the human for open-ended deliverables.
- A parent-authored certificate is only as trustworthy as its soundness gate; an un-gated checker is
  just another LLM guess.
- The topo cycle-set branch needs a mini re-solve (it's differential, not a pure certificate) — fine,
  but note it's not free of recomputation.
- This is grading **correctness**; it says nothing about goal-*compliance* (e.g. "don't use the csv
  module") — that remains the auditor's separate axis.
