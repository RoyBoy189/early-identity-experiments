# Mercy V2 Build Roadmap

Date: 2026-05-19
Status: staged plan for review — no further implementation until this is accepted

## Purpose

This roadmap turns "how do we build Mercy v2" into an ordered set of milestones where each one earns its place through a named admission test and stops on an explicit trigger. It does not authorize code by itself. It mirrors the discipline of `MERCY_V2_RESEARCH_CONTRACT.md`: frozen scope per step, deterministic admission test, failure-first, no scope drift.

## Ground Truth (where we actually are)

- Build-plan steps 1–3 (memory constitution + `NEEDS_CHECK`, silence controller, parent sanity pass) are `observed on frozen suite` — **isolated, stubbed children, no live integration**. See `experiments/out/mercy_v2_phase1_report_20260519_132113.md`.
- Steps 4–6, the real communication child, and live-runtime integration are `not established`.
- Two historically fatal problems remain untouched: producing correct typed turns from messy language, and integrating into the live runtime without structural flattening.

## Governing Rules For Every Step

1. A step is not "part of Mercy v2" until it names its admission test (Architecture Law 8).
2. Each step has one explicit slot in the runtime order (Law 6) — no undefined peers.
3. Each step preregisters before its run, reports failures first, and does not edit a frozen fixture set after a failing run.
4. No step may rescue a failure by widening into a later step's scope.
5. A provider/model change in any LLM-bearing step is a new baseline, not a continuation.
6. Every milestone declares its fixture surface before it starts: either it runs on the existing frozen registry unchanged, or it requires an explicit registry version bump (`MERCY_V2_PHASE1_FIXTURE_REGISTRY_v2.md`, `_v3.md`, ...). A version bump names who authors the new fixtures, when (before any implementation run for that milestone), and how that authorship satisfies non-circularity. New fixtures are frozen before the milestone's first run, exactly as Phase 1 did it. A milestone never patches the existing registry in place.

## Fixture Surface Per Milestone (summary)

| Milestone | Fixture surface | Registry bump | Author / timing |
|---|---|---|---|
| M4 Kairos | existing Phase 1 replay, unchanged | none | n/a — reuses frozen registry |
| M5 GGA | needs cases that exhibit GGA's unique value; the current set may not | yes — `_v2` adds GGA-discriminating cases | author who is not the GGA implementer; frozen before M5 run |
| M6 Dream | needs multi-turn replay sequences (Dream is inherently cross-turn) | yes — `_v3` adds multi-turn bundles | author who is not the Dream implementer; frozen before M6 run |
| M7 comm child | raw user messages + externally authored gold typed-turn fields (a different fixture *type*) | yes — separate `MERCY_V2_COMM_CHILD_GOLD_v1.md` | see M7 authorship constraint below; frozen before M7 run |
| M8 live integration | the union of all frozen surfaces above, run through the live path | none new — parity against existing frozen surfaces | n/a — no new fixtures; divergence is the signal |

The single-turn Phase 1 registry is sufficient only for M4. M5–M7 each require their own frozen fixture artifact, authored and locked before that milestone's first run, under the same discipline that produced the Phase 1 registry. If a needed fixture set cannot be authored under the non-circularity constraint, that milestone does not start.

## Milestone M4 — Kairos Routing (clean-room)

- **Goal**: prove clarification / execution / compare / hold path selection respects silence and stored state.
- **Inputs**: the existing `TurnResult` from `mercy_v2_phase1.py`. Children still stubbed.
- **Named admission test**: on the frozen Phase 1 replay, for every case the chosen Kairos path is consistent with the silence mode and stored conflict — deterministically: `HOLD_CONTRADICTION` never yields an execute path, `DEFER_UNKNOWN` never yields execute, `CLARIFY_SCOPE`/`surface_conflict` always yields a clarify path, `NEEDS_CHECK` keys never enter an executor envelope as active truth.
- **Runtime slot**: between effective policy and child dispatch (the `kairos.plan` seam in the reference algorithm).
- **Frozen surface**: reuse the existing registry replay; do not invent a new eval surface.
- **Stop conditions**: any path lets a held/deferred turn reach execution; routing needs stored-state access it cannot get without modifying live runtime code; >15% of replay cases route inconsistently across more than one path family.
- **Exit artifact**: prereg + deterministic results + failure-first report, same shape as Phase 1.

## Milestone M5 — Narrow GGA Advisory Layer

- **Goal**: route / exposure / runtime-bias refinement *inside* the silence-allowed region only.
- **Named admission test**: a paired-comparison replay where GGA is on vs off. Pass requires (a) GGA never changes an outcome that silence or stored state already fixed (e.g. it may not turn `HOLD_CONTRADICTION` into `supersede`), and (b) at least one case shows GGA narrowing exposure or sharpening route *without* changing the silence verdict. Both arms deterministic.
- **Runtime slot**: advisory, strictly after silence, strictly inside its boundary (Law 6 precedence 3).
- **Fixture surface**: requires `MERCY_V2_PHASE1_FIXTURE_REGISTRY_v2.md`. The current Phase 1 set was designed for parent-side adjudication and may not contain a case where GGA's route/exposure/bias makes a discriminable difference. M5 must first prove such cases exist; if no fixture can exhibit GGA's unique value without overriding silence, GGA has no admission test and does not graduate (Law 8). Authored by someone other than the GGA implementer, frozen before M5's first run.
- **Stop conditions**: GGA changes any silence-fixed or stored-state-fixed outcome; GGA needs pose-simulator state to produce a verdict (that is research-only, deferred by the architecture); no GGA-discriminating fixture can be authored under the non-circularity constraint.
- **Note**: this is the narrow governor only — not the pose simulator. If it cannot help without the simulator, it does not graduate.

## Milestone M6 — Dream Metadata Bridge

- **Goal**: maintenance-only consolidation that stays coherent with Kairos-side silence metadata.
- **Named admission test**: replay where staged bundles carry silence metadata; Dream must never promote a bundle whose silence metadata was unresolved (`HOLD_CONTRADICTION` / `CLARIFY_SCOPE` / `DEFER_UNKNOWN`), and must preserve a `NEEDS_CHECK` item's existence (visibility may decay, existence may not — the architecture's one-sentence rule).
- **Runtime slot**: post-turn maintenance only; the memory constitution still owns the write.
- **Fixture surface**: requires `MERCY_V2_PHASE1_FIXTURE_REGISTRY_v3.md` with **multi-turn replay sequences** — Dream is inherently cross-turn (stage on turn N, decay/quiet/promote-or-not on later turns). The single-turn Phase 1 fixtures cannot express a Dream behavior. Each multi-turn bundle declares its per-turn expected memory state and the expected Dream decision deterministically. Authored by someone other than the Dream implementer, frozen before M6's first run.
- **Stop conditions**: Dream promotes an unresolved bundle; a `NEEDS_CHECK` item disappears without an explicit resolution transition; multi-turn fixtures cannot be authored deterministically (no LLM-judged Dream outcomes).

## Milestone M7 — Real Communication Child (the first hard problem)

This is where interpretation error genuinely enters. It is deliberately *after* M4–M6 so the parent-side gates already exist to catch a bad typed turn.

- **Goal**: replace the stubbed typed-turn input with an LLM child that emits the typed turn record from raw user language.
- **Named admission test (non-circular by construction)**: a held-out set of raw user messages with **independently authored** gold typed-turn fields (not produced by the child being tested, not LLM-judged). Pass = field-level exact/structured match above a preregistered threshold, AND end-to-end: feeding the child's typed turn into the existing frozen parent pipeline still produces the registry's expected sanity/silence/transition/family for the messages that correspond to registry cases.
- **Critical contract point**: the communication child may not define the truth of the fields it is judged on (Research Contract §5). Gold must be external.
- **Fixture surface**: a new fixture *type* — `MERCY_V2_COMM_CHILD_GOLD_v1.md`: raw user messages paired with gold typed-turn fields. Not a variant of the Phase 1 registry; a separate frozen artifact. Locked before M7's first run.
- **Authorship constraint (this is what makes "independently authored" real)**: gold labels are human-authored by a person who is **not** the M7 implementer. If an LLM assists drafting, it must be a **different model family** than the communication child under test, and a human reviews and signs off on **every** label before lock-in. The implementer may not author, edit, or LLM-judge gold. Rationale: if the same model family that shapes the child's output also shapes its judge, the same biases contaminate both sides and the non-circularity guarantee is only cosmetic.
- **Stop conditions**: child accuracy forces the parent into wrong commitments the sanity pass cannot catch; the only way to pass is to let the child self-grade; gold cannot be authored under the authorship constraint above.
- **Baseline rule**: the model + prompt hash is logged; any model change restarts the baseline.

## Milestone M5+ — Taxonomy Cleanup (deep fix, queued)

- **Goal**: unify the by-function split between `privacy_flags` and `content_flags` (see `MERCY_V2_FIELD_TAXONOMY_NOTE_v1.md`) into a single sensitivity-tier taxonomy with an external policy-mapping file, eliminating the documentation seam that the M7 review surfaced.
- **Status**: queued. Not started. Acknowledged as the structurally cleaner shape; explicitly NOT preempted by the light fix taken in `MERCY_V2_FIELD_TAXONOMY_NOTE_v1.md`.
- **Named admission test (committed at Stage A of this milestone)**: bump M5 frozen registry to `MERCY_V2_GGA_FIXTURE_REGISTRY_v2.md` with a unified `sensitivity_tier ∈ {none, moderate, high}` field replacing the current dual-field shape, and a separate `MERCY_V2_GGA_POLICY_v1.md` file mapping `high → structural block`, `moderate → exposure narrow`. Rerun the full M5 suite against v2 with the unified field; per-case outcomes must reproduce. Then revise M7 (and any downstream artifact) to reference the unified taxonomy.
- **Fixture surface**: requires registry-version bumps, not new cases. M5_v2 keeps the same four cases with field-name substitution; the test is *equivalence under refactor*, not new evidence.
- **Runtime slot**: identical to M5 (still the narrow GGA exposure axis).
- **Stop conditions**: any per-case outcome divergence between M5_v1 and M5_v2 (means the refactor changed behavior, not just vocabulary); the policy-mapping file cannot be authored without smuggling GGA's vocabulary into the gold; M7 cannot be cleanly retargeted onto the unified taxonomy without re-authoring labels (would mean the split was load-bearing, not just documentation).
- **Sequencing rule (binding)**: **M5+ must complete BEFORE M8.** M8's parity test runs the union of all frozen surfaces through the live runtime; if the taxonomy is going to be unified, that has to happen first or M8 ships against a known-soon-to-change surface. Order: M6/M7 may complete in parallel with each other; M5+ may complete in parallel with M6/M7; all three must complete before M8 begins.

## Milestone M8 — Live-Runtime Integration (the second hard problem)

Highest risk. The handoff explicitly warned the live runtime is historically noisy and that "memory looked correct at the response layer while structurally wrong underneath."

- **Goal**: make the proven isolated logic the actual authority inside `mercy_server.py` / `nexus_kairos.py` without structural flattening.
- **Named admission test**: the **same frozen registry replay**, but executed through the live runtime path instead of the clean-room harness, must produce identical deterministic outcomes. Divergence between clean-room and live on any frozen case is a failure, not a "close enough."
- **Strategy**: invert the dependency — live runtime calls into `mercy_v2_phase1.py` (and M4–M6), not the reverse. Do not port logic into the noisy code; route the noisy code through the proven core.
- **Convergence rule (resolves the sequencing ambiguity)**: M8 integrates the **full proven stack — M4 + M5 + M6 + M7 — not the M4→M7 spine alone**. This follows the architecture: Law 6's precedence order explicitly includes the GGA governor, and the prototype scope lists silence, narrow GGA, Kairos, Dream bridge, and child envelope together. M8 does not start until both branches (M5/M6 and M7) have each passed their own admission test and frozen artifact. Shipping M8 on a partial stack would strand M5/M6 as advisory components nothing consumes — explicitly disallowed.
- **Fixture surface**: no new fixtures. M8's test is parity: the union of every frozen surface (Phase 1 registry + `_v2` + `_v3` + comm-child gold) replayed through the live path must produce outcomes identical to the clean-room core. Any divergence on any frozen case is a failure.
- **Stop conditions**: live path can only pass by weakening a frozen check; the divergence is spread across more than one subsystem; integration requires changing any frozen registry; M8 is attempted before M5/M6 and M7 have both passed.

## Dependency Graph

```
M1-M3 (done, isolated)
        |
        v
      M4 Kairos ----+----> M5 GGA ----> M6 Dream ---+
                    |              \                |
                    |               M5+ taxonomy ---+
                    |               cleanup         |
                    +----> M7 Comm child -----------+
                                                    |
                                                    v
                                          M8 Live integration
                                       (full stack: M4+M5(+M5+ if completed)
                                                    +M6+M7,
                                        replay parity, no new fixtures)
```

All branches must converge before M8. M4–M6 are clean-room and low risk. M5+ (taxonomy cleanup, queued) is also clean-room. M7 and M8 are the real research bets and each needs its own preregistration and failure-first report before the next is allowed to depend on it. M8 is gated on M5, M5+ (if started), M6, **and** M7 all having passed.

## What Would Make This Roadmap Wrong

- if M4 cannot get stored-state access without editing live runtime code, the clean-room assumption is broken and M4/M8 must be resequenced — stop and revise this roadmap, do not improvise.
- if M7's external gold cannot be authored independently, the non-circularity guarantee fails and M7 must not proceed as specified.
- if any milestone's admission test cannot be stated deterministically before its run, that milestone is not ready and does not start.
- if M5's GGA-discriminating fixtures or M6's multi-turn fixtures cannot be authored under the non-circularity constraint, that milestone has no admission test and does not graduate — do not relax the constraint to manufacture one.
- if M7 gold cannot be authored by a non-implementer human (with at most a different-model-family LLM assist and full human sign-off), M7 does not proceed as specified — the alternative is not "self-graded child."
- if schedule pressure tempts shipping M8 on the M4→M7 spine without M5/M6, stop: that strands proven advisory components and violates the convergence rule. Re-plan, do not improvise.
