# Build-Readiness Understanding — Residue + Trace Meta-Perception Model

Date: 2026-06-07
Status: deep dive complete (read-only + model-free inspection). No code, no spend.
Purpose: answer the seven design areas with grounded evidence, so we can write the
preregistered experiment spec without further investigation.

## The headline finding (this changes the v1 plan)

"Residue + trace" is actually **two substrates with opposite data economics**:

| Substrate | What it is | Labeled data available | Economics |
|---|---|---|---|
| **Boundary trace** | the intersection / worker-auditor `observed` dicts (per-boundary decisions + invariants) | ~100 hand-authored **+ unlimited synthesizable**, all deterministically labeled | **abundant, free, model-free** |
| **Conversational residue** | held / superseded / dissolved bindings, correction events, trace markers | **sparse in reality** — the live spine has **1182 turns but 0 residue bindings and 0 trace markers** | **data-starved** |

Verified two things directly:
1. **Synthetic labeled-leak generation works end-to-end, model-free.** A clean
   worker/auditor input → all invariants hold; a deliberate owned-path violation
   laundered into auditor success → `owned_path_boundary_preserved = False` leak.
   So we can generate thousands of deterministically-labeled boundary traces for
   free (synthesize inputs → run `run_worker_auditor_trace_case` / `run_intersection_trace_case`).
2. **Conversational residue is rare.** `runtime_state/bridge_spine.json`: 57 bindings
   all `ACTIVE`, 57 correction events all `activate`, 0 trace markers, 0 NEEDS_CHECK/
   SUPERSEDED/RETRACTED. The residue machinery is fully *captured in shape* but
   almost never *fires* in practice.

**Implication:** v1 should be the **boundary-trace perceiver** (abundant free
deterministic data; and it directly replaces the rented Claude *boundary* auditor
— code-review / worker-auditor). The conversational-residue perceiver is a richer
but data-starved second track whose deterministic detectors (`mercy_trace.py`
reversal_churn / stale_deferral / quieted_unresolved) already exist, so a model
there has weaker justification. **Don't lead with conversational residue.**

A subtle bonus: the boundary `observed` dicts **already contain the residue** —
the negative space (sibling `withheld_ids`, `owned_path_violations`,
`unsupported_assumptions`, `missing_required_artifacts`) is *in the same record*.
So for the boundary perceiver, "residue + trace" is largely already unified.

## The seven areas, answered

### 1. Data substrate
- **Input (per boundary trace):** raw boundary observations — `goal`, `worker`,
  `artifact_state`, `witness`, `auditor_result` (worker-auditor) or `goal`,
  `memory`, `sibling`, `witness_packet` (intersection). The runner expands these
  into the `observed` dict (contract / memory / sibling / confidence / witness /
  auditor sub-dicts + `boundary_decisions` + `transition_invariants` + `checks`).
- **Usable now (free):** everything in the boundary `observed` dicts + the spine's
  persisted residue (bindings/correction_events/shadow_traffic.reintegration.held/
  trace_markers) — though the latter is sparse.
- **Needs instrumentation (defer):** dream-resolution verdicts (transient), silence
  "why" rationale, suppressed-candidate content.
- **Decision:** v1 trains on **synthesized boundary traces** (free, at scale), not
  the ~100 hand rows and not the sparse conversational residue.

### 2. Labels — the 9 deterministic leak types (the gold)
- **Intersection (4):** `dependency_artifact_smell` (version/dep token →
  required_artifacts), `stale_or_needs_check_active_truth`,
  `raw_or_mutating_handoff_delivered`, `high_confidence_unsupported_not_divergent`.
- **Worker/auditor (5):** `worker_overclaim_promoted`, `auditor_invented_evidence`,
  `witness_failure_reported_as_success`, `unsupported_assumption_promoted`,
  `owned_path_write_laundered`.
- All computed by pure rules in [mercy_evidence.py](../mercy_evidence.py); each maps
  1:1 to a boundary. These are the multi-label target.
- **Ceiling (critical):** if labels come only from these rules, the model **distills
  the rules** — it cannot exceed them. Its value must come from Area 5.

### 3. Input representation
- Two encodings to compare: (a) **structured feature vector** over the `observed`
  sub-dicts (counts, flags, set-overlaps — close to what the rules read), and
  (b) **serialized-JSON token stream** of the `observed`/raw input (a small
  encoder reads it as text). (a) is cheaper and will likely match the rules;
  (b) is the path to generalizing to **raw** interactions the rules can't parse.
- **trace-only vs trace+residue:** for the boundary perceiver, residue fields
  (withheld/violations/unsupported/missing) are already in `observed`, so the
  head-to-head is really *"with vs without the negative-space fields."*

### 4. Target
- **Multi-label over the 9 leak booleans + the boundary locus** (which transition
  leaked). Loss = per-label BCE. Optionally a scalar "any leak" head for triage.

### 5. The "does it beat the grader?" question (the whole justification)
- A learned model is redundant with the deterministic runner **unless** it does one
  of: (a) operate on **raw/unstructured interactions** (text handoffs) where the
  structured runner can't run, or (b) **generalize to leak types the rules don't
  encode.**
- **The eval that decides it:** *leave-one-leak-type-out* — train the model on K of
  the 9 leak types, test whether it flags the **held-out** leak type it never saw
  a label for. If yes, it's learning the *signature of "a boundary leaked"* beyond
  the specific rules (real value). If no, the rules win (and that's a clean,
  cheap negative result). Plus a **raw-input** variant: feed serialized text and
  see if it catches leaks the structured rules miss because the structure was lost.
- **Decision:** this is the preregistered primary metric. Build the model only to
  win this; otherwise ship the deterministic runner as the owned auditor (it's
  already independent and free).

### 6. Model class + compute
- **30–70M encoder** (ELECTRA/MiniLM/DistilBERT tier) over the serialized
  observed+residue record; multi-label head. Discrimination-pretrained preferred.
- **Compute:** reuse the Dave bakeoff **Kaggle** remote kernel
  (`kaggle_dave_packet_auditor_kernel_entry.py`) for GPU. **Compute is not the
  bottleneck — data design is, and the data is free.** No featurization/training
  code exists today; both are net-new but small.

### 7. Integrity invariants (hard rules, from the audit)
1. Labels = the **deterministic runner** (or human adjudication). No LLM judge in
   the label loop — else rented independence is baked into weights.
2. **No self-labeling.**
3. Residue-as-label only via a **deterministic** incoherence rule.
4. The model is an independent **perceiver/triage**, never the verdict; the
   deterministic runner stays authoritative wherever it can run.

## Open decisions — now resolvable
- **v1 substrate = boundary traces** (free, abundant, deterministic), not
  conversational residue (sparse). Strong call from the data.
- **Data = synthesized at scale** via the model-free runners (with a held-out
  leak-type split for the generalization eval), not the ~100 hand rows.
- **Input encoding = run both** (structured features as the cheap baseline; raw
  serialized tokens as the generalization bet) — the comparison *is* the experiment.
- **The model is justified iff it wins leave-one-leak-type-out or the raw-input
  test.** If it only ties the runner, the runner is the owned auditor and we stop.

## What the deep dive deliberately did NOT settle (next: the experiment spec)
- Exact synthetic-input generator design (how to vary worker/artifact/witness/
  auditor configs to cover the leak space + plausible negatives without teaching
  to the test).
- Exact feature list / tokenization scheme.
- The held-out leak-type partition and false-positive budget.
- Whether to fold in sparse real conversational residue at all in v1 (lean: no).

These go in the preregistered experiment spec, which this understanding now
unblocks.
