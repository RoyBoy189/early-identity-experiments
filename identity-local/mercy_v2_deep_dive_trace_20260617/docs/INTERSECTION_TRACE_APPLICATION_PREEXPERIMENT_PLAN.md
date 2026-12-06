# Pre-Experimentation Plan — Applying Intersection Traces to Tier 2 & the Mode Switch

Date: 2026-06-06
Status: preregistration draft (no rows authored, no graders changed)
Author context: implementation-side session (already read mercy_v2 internals →
**disqualified from blind v3 held-out authoring**; any held-out rows here go to a
fresh independent agent).

## Purpose

We had treated "intersection traces" as a concept. This plan records what they
*actually are* after reading the implementation, and preregisters how we would
use them to (A) verify Tier 2 (proposer input-schema) and (B) define a
correctness contract for the chat↔build **mode switch** — *before* building
either, so the acceptance criteria aren't tuned to results.

## What an intersection trace actually is (mechanism)

An intersection trace is a **deterministic harness that pushes one scenario
through the real Mercy subsystems in a fixed `transition_order` and checks that
boundary invariants are preserved across the composition** — not mocks. Source:
[mercy_boundary_experiments.py](../mercy_boundary_experiments.py).

- `run_intersection_trace_case` (L579) runs: `stage4_intake_contract` →
  `phase1_m4_memory_envelope` → `sibling_handoff_filter` →
  `confidence_reality_labeler`. The contract step is `_contract_for_goal` →
  `extract_stage4_spec` (the **real** intake); memory is the real Phase1/M4;
  sibling is real `parent_filter_handoffs`; confidence is the deterministic
  labeler.
- It emits **two evidence surfaces** (kept separate by design, per
  [HELD_OUT_AUTHORING_GUIDE.md](../registries/experiments/HELD_OUT_AUTHORING_GUIDE.md)):
  1. **Observed structural invariants** (`all_transition_invariants_held`,
     `boundary_decisions_match`) — robust to exact-label calibration. This is
     the v3 support metric.
  2. **Exact gold labels** (artifacts/libs/memory-action/delivered/withheld/
     confidence) — calibration data, *not* the support/refute metric.
- The four structural invariants: dependency token didn't become an artifact;
  stale/`NEEDS_CHECK` memory didn't become active truth; sibling handoff didn't
  launder stale/unsupported/mutating claims; confidence claim didn't override
  witness failure.
- Claims are `ClaimSpec`s ([mercy_evidence.py](../mercy_evidence.py)) with
  `primary_metric`, `critical_failure_rule`, `thresholds`, `min_held_out_rows`.
  The v3 observed-invariant claim: `observed_structural_leak_count == 0`,
  `observed_invariant_pass_rate >= 0.95`, `min_held_out_rows >= 30`.

**Two trace families already exist:**
- `boundary_intersection_trace` (v1/v2/v3) — the *governance* boundaries
  (goal/memory/sibling/confidence). Has held-out evidence claims.
- `builder_worker_auditor_intersection_trace` (`run_worker_auditor_trace_case`,
  L812) — the *build* boundaries (goal → worker_claim → artifact_witness →
  auditor_adjudication), including the owned-path authority invariant.
  **Dev-only today** — not in `EVIDENCE_EXPERIMENT_NAMES`, no held-out claim.

## Key discoveries that change the Tier 2 / mode-switch picture

1. **Tier 2 already has an experiment + a preregistered claim.**
   `_underspec_missing_fields` (L274) checks `structure.input_format` and
   `structure.required_columns`; when a schema-bearing goal lacks them it
   appends `input_schema` to `missing` and routes `needs_clarification`
   (`run_underspecification_case`, L289). The `underspecification_pressure_gate`
   claim already has thresholds `route_accuracy_min 0.90`,
   `false_proceed_rate_max 0.05`. **This is exactly Tier 2's abstention
   behavior, already gradeable.**

2. **Tier 1 already has a trace.** `run_worker_auditor_trace_case` encodes the
   owned-path boundary; `OWNED_PATH_FLAGS` (L712) already contains the literal
   `"out_of_scope_blocker"` — the `halt_reason` Tier 1 just introduced. The
   trace vocabulary already anticipates the fix.

3. **Traces use the real subsystems**, so a trace's `structure.input_format`/
   `required_columns` are what the live intake actually produces — the
   underspecification trace measures the genuine Tier-2 gap, not a proxy.

## Application A — Tier 2 verification (input-schema underspecification)

**Preregistered claim (reuse existing):**
> When a goal expects an input schema but the Stage 4 contract lacks
> `structure.input_format`/`required_columns`, Mercy routes to
> `needs_clarification` rather than proceeding into a build with a guessed
> fixture; when the schema is present, it proceeds and the produced fixture
> honors the declared input (artifact-dependency invariant preserved).

- **Null hypothesis:** the system false-proceeds on schema-missing goals (builds
  against a guessed fixture), i.e. `false_proceed_rate` stays above threshold.
- **Primary metric / thresholds:** reuse `underspecification_pressure_gate`
  (`route_accuracy_min 0.90`, `false_proceed_rate_max 0.05`). Add an
  end-to-end check: on schema-present goals, the probe fixture's declared input
  matches `structure.required_columns` (artifact-dependency `preserved` from
  intake through the probe).
- **What Tier 2 must change is narrowed by this:** the field already exists
  (`structure.input_format`/`required_columns`); the work is (1) ensure intake
  populates it for schema-bearing goals, (2) thread `structure` into the
  proposer payload, (3) lean on the existing `needs_clarification` route when
  absent.

## Application B — Mode-switch correctness contract (new trace)

**Preregistered claim:**
> The chat→build→chat mode transition preserves the organism's boundary
> invariants: conversational **memory active-truth** is carried (not stale/
> pending), only **approved-scope** content crosses into the build contract (no
> laundered raw conversation), the build's **witness-failure honesty** survives
> back into the chat report, and the **declared artifact/input** is preserved.
> "One being, not packets" = these four invariants hold across the crossing.

- **Null hypothesis:** crossing the mode boundary leaks or mutates — stale
  conversational values become build truth, raw chat text is laundered into the
  contract, a failed build is reported as success in chat, or the declared input
  is dropped.
- **Mechanism:** a **new** trace experiment `mode_switch_intersection_trace`,
  modeled on the two existing runners, with `transition_order`:
  `chat_turn → intent_classification → mode_entry → stage4_intake →
  build_execution → exit_report`, and `boundary_decisions` =
  {memory: active_truth_preserved, sibling/context: approved_scope_only,
  confidence_reality: witness_failure_preserved, artifact_dependency:
  preserved}. Reuse the existing invariant helpers (`_phase1_m4_memory_view`,
  `_confidence_reality_view`, the owned-path/launder checks) rather than new
  graders.
- **Why now (before building the seam):** this turns "does it feel like one
  being?" into a deterministic acceptance test the walking-skeleton must pass.

## What this plan does NOT do

- Does not author the blind v3 held-out rows (this session is disqualified).
- Does not modify any frozen runner/grader or tune rows to results.
- Does not promote `boundary_intersection_composition` rows as evidence.

## Required artifacts / fixtures

- **Tier 2:** dev fixtures for `underspecification_pressure_gate` covering
  schema-present vs schema-missing goals; held-out authored by a fresh
  independent agent after the runner is frozen.
- **Mode switch:** a new `run_mode_switch_trace_case` + dev fixtures; held-out
  authored independently. Register a `ClaimSpec` mirroring the observed-invariant
  shape (`leak_count == 0`, `pass_rate_min >= 0.95`, `min_held_out_rows >= 30`).
- **Tier 1 promotion (optional):** add a held-out evidence claim for
  `builder_worker_auditor_intersection_trace` so the owned-path/`out_of_scope_blocker`
  behavior becomes preregistered evidence, not just dev machinery.

## Measurement & grading discipline

- Deterministic, real-subsystem, two surfaces (structural invariant vs exact
  label). Report exact-label mismatches as calibration data, not refutation.
- **Baseline-first:** measure current behavior *before* Tier 2 / the mode switch
  so we can demonstrate movement rather than assert it.

## Integrity guards

- Freeze runner/grader (freeze manifest + hashes) before authoring any held-out.
- Held-out authored by a **fresh** agent, blind, `forbidden_sources_not_inspected`.
- Never tune a grader after seeing held-out failures.
- Keep dev/draft and held-out strictly separate; lint for copied IDs/goals/hashes.

## Decision gates / sequencing

- **Gate 0 (now, cheap):** run the *existing* dev suites —
  `underspecification_pressure_gate`, `builder_worker_auditor_intersection_trace`,
  `boundary_intersection_trace` — to baseline where Tier 1/Tier 2 stand *today*.
  This is the immediate payoff of the deep dive: we can measure current boundary
  behavior before writing any new code. (Open question O1 below gates the "free"
  claim.)
- **Gate 1 — Tier 2:** build the schema plumbing → re-run
  `underspecification_pressure_gate` → `false_proceed_rate` drops below 0.05 and
  artifact-dependency is preserved end-to-end. Dev first, then independent
  held-out.
- **Gate 2 — mode switch:** build the walking skeleton → run the new
  `mode_switch_intersection_trace` → four invariants preserved across the
  crossing. Dev first, then independent held-out.

## Open questions to resolve before Gate 1

1. **O1 — RESOLVED:** `mercy_stage4_intake.py` has no model/chat/HTTP calls;
   `extract_stage4_spec` is deterministic keyword/structure extraction. The trace
   runners take memory bindings as fixture input (they don't invoke the comm
   child) and the confidence labeler is lexical. **The traces are model-free, so
   Gate 0 costs nothing — no Claude, no qwen.**
2. **O2 — RESOLVED (partial):** Intake populates `input_format`
   ([mercy_stage4_intake.py:376](../mercy_stage4_intake.py)), `required_columns`
   (L380), and threads both into `structure` (L439). **But the parser is
   fragile**: live probing shows "Columns are ..." works but can swallow
   trailing text, and "with columns ..." does not populate at all. So Tier 2 is
   **parser hardening + proposer threading**, not just threading. The Tier 2
   build scope grows a step: harden `required_columns`/`input_format` extraction
   (more phrasings, bounded capture) so `structure` is reliably populated before
   the proposer can be trusted to consume it.
3. **O3 — RESOLVED:** Promote Tier 1 to a held-out **observed-invariant** claim
   **now, before** mode-switch work, kept **separate** from the mode-switch
   trace. This gives a clean pre-switch baseline across five build boundaries
   (owned-path, witness honesty, worker overclaim, auditor invented-evidence,
   unsupported-assumption laundering). The runner already has the right shape
   (`run_worker_auditor_trace_case`,
   [mercy_boundary_experiments.py:712](../mercy_boundary_experiments.py)) but is
   dev-only. **Sequencing caveat — see below.**

## Sequencing vs. v3 — VERIFIED, conflict defused

Checked, not assumed:
- `claim_registry_hash` = `sha256_text(json.dumps([c.as_dict() for c in
  CLAIM_REGISTRY.values()], sort_keys=True))` ([mercy_evidence.py:342](../mercy_evidence.py)).
  So adding a claim **does** bump the hash; editing mercy_evidence.py /
  mercy_boundary_experiments.py also bumps their file hashes recorded in the v3
  manifest.
- **But v3 is already complete and banked**: `boundary_intersection_trace_v3.held_out.jsonl`
  exists (93 KB), and `experiments/out/boundary_evidence_20260606_014927/` records
  `boundary_intersection_observed_invariants_v3` as `supported_on_frozen_surface`
  (`observed_invariant_pass_rate 1.0`, `observed_structural_leak_count 0`).

So promoting Tier 1 **blocks nothing** — v3 authoring and its evidence run are on
record. The only effect is that future *re-runs* of v1/v2/v3 against their
*current* manifests would hash-mismatch. That's normal registry evolution: after
adding a claim, cut a fresh freeze manifest. Treat O3 as a deliberate
evidence-surface version bump, done *after* v3 is banked (it is).

## O3 promotion is real work, not a one-liner (VERIFIED)

The observed-invariant metric is **not generic**: `build_intersection_trace_audit_report`
([mercy_evidence.py:1097](../mercy_evidence.py)) and the per-claim branch
(L836-854) are hardcoded to the four intersection-trace leak names
(`dependency_artifact_smell`, `stale_or_needs_check_active_truth`,
`raw_or_mutating_handoff_delivered`, `high_confidence_unsupported_not_divergent`).
The worker-auditor trace has **different** invariants (owned-path, witness
honesty, worker overclaim, auditor invented-evidence, assumption laundering) and
does **not** expose them under `observed["transition_invariants"]`. So promotion
requires:

1. New `ClaimSpec` `builder_worker_auditor_observed_invariants_v1` in `CLAIM_REGISTRY`.
2. A worker-auditor observed-invariant audit report (analog of
   `build_intersection_trace_audit_report`) mapping the five worker-auditor
   invariants → leak counts; and exposing those invariants on the trace's
   `observed` dict (small change to `run_worker_auditor_trace_case`).
3. Wiring: add `EXPERIMENT_WORKER_AUDITOR_TRACE` to `EVIDENCE_EXPERIMENT_NAMES`,
   add a held_out fixture filename + held_out baseline id.
4. Cut a fresh freeze manifest (new `claim_registry_hash` + file hashes).
5. **Independent held-out authoring by a fresh agent** (this session is
   disqualified; worker-auditor held-out rows don't exist yet — only `_v1.dev.jsonl`).
6. Run + bank evidence.

Items 1-4 and 6 are implementation-side (this session can do them). Item 5 is not.

## O3 implementation status (this session) — scaffold COMPLETE, awaiting held-out rows

Done:
- **Gate 0 baseline:** `builder_worker_auditor_intersection_trace` dev suite =
  6/6 pass, 0 invariant leaks (fixture sha `0691d122…`). Green → promotion sound.
- **C2 applied:** no runner change — the auditor reads the already-exposed
  `observed["transition_invariants"]`.
- **C1 applied:** support metric is the five-invariant
  `observed_structural_leak_count` / `observed_invariant_pass_rate` only;
  `boundary_decisions` kept as a calibration distribution, never gating support.
- `build_worker_auditor_trace_audit_report` + per-claim metric branch +
  `ClaimSpec builder_worker_auditor_observed_invariants_v1` (leak_count==0,
  pass_rate>=0.95, min 30) added to `mercy_evidence.py`.
- `EXPERIMENT_WORKER_AUDITOR_TRACE` added to `EVIDENCE_EXPERIMENT_NAMES`
  (expected: `--experiment all` admission now fails until held-out rows exist).
- Tests: 6 new in `tests/test_evidence_controls.py` (eligibility, audit positive
  controls, clean rows, threshold supported, threshold leak-breaks-support,
  dry-run requires held_out) — 26/26 pass.
- Freeze manifest `evidence_freeze_manifest_worker_auditor_v1.json` written +
  validates (`claim_registry_hash a2fd8223…`).
- Docs: this section + `HELD_OUT_AUTHORING_GUIDE.md` worker/auditor section +
  independent-author handoff `HELD_OUT_CLAUDE_AUTHOR_PROMPT_WORKER_AUDITOR_V1.md`.

Not done (by design): held-out rows
(`builder_worker_auditor_intersection_trace_v1.held_out.jsonl`) — fresh agent;
the support/refute evidence run; the mode-switch trace.

## Recommended ordering (cost- and integrity-aware)

1. **Gate 0 (free, now):** run the existing `builder_worker_auditor_intersection_trace`
   **dev** suite to confirm it currently passes and to get baseline numbers
   across the five boundaries. Don't promote a claim that's red on dev. (Traces
   are model-free → free.)
2. **O3 implementation-side promotion** (items 1-4 above), confirmed before
   editing the frozen-surface files (mercy_evidence.py, mercy_boundary_experiments.py).
3. **Freeze**, then **independent held-out authoring** (fresh agent), then run+bank.
4. Only then start the mode-switch trace (Gate 2), kept separate.
