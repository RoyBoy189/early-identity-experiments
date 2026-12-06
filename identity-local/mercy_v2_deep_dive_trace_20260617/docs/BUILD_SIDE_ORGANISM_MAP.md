# Build-Side Organism Map — how the surround fits together

Date: 2026-06-07
Purpose: the build half of Mercy has many organs with intricate handoffs, so it
reads as "known parts, unclear whole." This map is the whole — every organ in the
surround around the builders, the data that flows between them, and the one
principle that organizes all of it.

## The one organizing principle

Every organ in the build surround does exactly one of two jobs:

- **VERDICT** — decides *truth*: did the build work? is the builder's story honest?
  **Must be deterministic, owned, and free.** A verdict on an LLM is rented or
  circular independence (this is the failure the integrity audit found).
- **CAPABILITY** — makes the build *better*: generate a fixture, suggest a repair,
  propose a revision. **Can be an LLM, rented, swappable, even absent.** Capability
  never decides truth.

The organism "fits together" precisely when **every verdict is deterministic/owned
and every LLM is capability-only.** Most of this session's findings are a single
violation of that rule seen from different sides.

## The flow

```
GOAL
  │
  ▼
PLANNER (parent)                  intent → contract → per-child mandate
  │   extract_stage4_spec, ExecutionObligations, Orchestrator plan
  ▼
BUILDER (child)                   writes code, reports claims      [not in scope here]
  │   mercy_agent.run_executor (EXECUTOR_MODEL)
  ▼
MEASURERS                         independently check the output
  │   ├─ Witness        (deterministic: runs code, tests, artifacts)   ← VERDICT
  │   └─ Semantic eval  (proposer+judge generate & grade probes)       ← VERDICT today,
  │                                                                       SHOULD be CAPABILITY
  ▼
AUDITOR                           checks claims + measurers for honesty, guides repair
  │   ├─ Structural flags  (overclaim, witness-mismatch, owned-path)   ← VERDICT
  │   └─ Code review       (line-precision "fix here" pointers)        ← CAPABILITY
  ▼
LOOP                              build → measure → audit → revise → rebuild
  │   mercy_iteration_loop; Tier-1 honest halts
  ▼
VERDICT + HONEST REPORT
```

## Every organ, tagged

| Stage | Organ | File / entry | Role | Status |
|---|---|---|---|---|
| Planner | intake / spec extraction | `mercy_stage4_intake.extract_stage4_spec` | (parent capability) | deterministic keyword/structure; hardened `_required_columns` (Tier 2) |
| Planner | contract | `mercy_build_contract.ExecutionObligations` | mandate carrier | carries `structure.input_format/required_columns`, `allowed_libs`, owned_paths |
| Planner | plan / decomposition | `mercy_orchestrator.Orchestrator` → `execute_approved_preview`, `_worker_payload` | parent planner | per-child `owned_paths` + `required_outputs` |
| Builder | executor | `mercy_agent.run_executor` (`MERCY_V2_EXECUTOR_MODEL`) | CAPABILITY | full-file writes; `max_tokens=4096` ceiling |
| Measure | witness | `_run_witness`, `mercy_stage4_witness`, `mercy_stage4_validation` | **VERDICT (deterministic, owned)** | runs code, tests collected, artifacts present |
| Measure | semantic eval | `mercy_semantic_eval` (`propose_behavior_probes`, `judge_probe_results`) | **VERDICT today — should be CAPABILITY** | **circular**: qwen authors + judges; weak per-run fixtures |
| Measure | acceptance harness | `csv_summary_acceptance.py` (built today) | **VERDICT (deterministic, owned)** | the honest replacement for semantic-eval-as-verdict; not yet wired loop-wide |
| Auditor | structural flags | `mercy_stage4_builder_auditor.audit_build_validation`, `route_build_validation_audit` | **VERDICT** | flag set is mostly deterministic-izable; ran on Claude/glm |
| Auditor | code review | `mercy_stage4_builder_auditor.review_code_for_issues` → `CodeIssue` / `OutOfScopeFinding` | CAPABILITY (guidance) | line pointers; was Claude; Tier-1 owned-path split |
| Loop | iteration | `mercy_iteration_loop.run_iteration_loop[_with_batches]` | orchestration | Tier-1 halts: `out_of_scope_blocker`, `no_progress` |
| Loop | revisor | `generate_revision_beliefs` (revision_chat_fn) | CAPABILITY | turns failures → new behaves_as beliefs |
| Report | synthesis | `synthesize_recommendation`, `BatchReport` | reporting | routes out-of-scope blockers to owner |
| Cross-cut | deterministic boundary checks | `mercy_boundary_experiments.run_worker_auditor_trace_case` + `mercy_evidence` leak detectors | **VERDICT (deterministic, owned)** | the owned independent auditor substrate (O3) |

## The data handoffs (what flows between organs)

- **Planner → Builder:** the per-child mandate — `owned_paths`, `required_outputs`,
  contract `structure` (input schema), `allowed_libs`, behaviors. (Tier 2 threaded
  input schema + allowed_libs here.)
- **Builder → Measurers:** the worker report — `status`, `claimed_artifacts`,
  `touched_paths`, `assumptions` + the written files.
- **Measurers → Auditor:** the evidence packet — witness status/tests, artifact
  state, the worker's claims. (The auditor checks claims *against* this packet.)
- **Auditor → Loop → Builder:** repair guidance — in-scope `CodeIssue` pointers
  become `anchored_pointers` in the next build's task; `OutOfScopeFinding`s route to
  the recommendation (Tier 1).
- **Parent ↔ Child residue:** the mandate-vs-delivery diff —
  `shadow_traffic.reintegration.held` (what wasn't applied), missing required
  artifacts, owned-path violations. (This is the build-integrity residue; it is
  *not* the conversational user↔AI residue, which is sparse.)

## The seams (where the principle is violated today)

1. **The verdict leaked onto an LLM.** The semantic eval (qwen proposer + qwen
   judge) is a *verdict* but should be *capability*. This is the circularity the
   audit found (reported 100%, honest deterministic eval was 60%).
2. **The auditor is split but not cleanly.** Its structural flags are verdict-grade
   and deterministic-izable, but ran on a rented model (Claude/glm). Its code-review
   is capability. They should be separated: flags → deterministic; pointers → any model.
3. **The parent↔child residue isn't assembled.** The mandate-vs-delivery diff exists
   in pieces (reports, reintegration.held) but isn't one record across the multi-child plan.

## The remediation (one move)

**Push every verdict deterministic; demote every LLM to capability.**
- Wire the acceptance-harness pattern (deterministic) as the loop's judge, retiring
  the semantic eval *as verdict* (it stays as fixture-generation capability).
- Split the builder-auditor: deterministic structural flags (verdict) vs LLM code
  review (capability).
- Result: **ollama-only is sufficient** (it's all capability), and **no frontier
  model is load-bearing for integrity** (verdicts are owned, deterministic, free).

## How this session's work maps on

- **Tier 1** (honest halts) — loop integrity: stops spinning on unfixable/repeating
  pointers. Verdict-side.
- **Tier 2** (input schema + allowed_libs to proposer/builder) — planner→builder
  handoff fidelity. Capability-side.
- **O3** (worker/auditor observed-invariant claim) — promotes the deterministic
  boundary checks toward preregistered evidence. Verdict-side, owned.
- **The integrity audit** — discovered the verdict had leaked onto the LLM
  (circular). The core lesson, and the reason this map's principle exists.
- **The acceptance harness** — the first deterministic verdict that replaces an
  LLM judge. The template for the remediation.
- **"Claude carrying the auditor"** — the same leak from the other side: a
  verdict-grade role on a rented model. Resolved by making verdicts deterministic.

## Bottom line

The build surround is not a pile of parts — it is a **verdict layer** (must be
deterministic and owned) wrapped around a **capability layer** (LLMs that make it
better but never decide truth), woven by the iteration loop. Every confusion and
every integrity failure this session was the verdict and capability layers bleeding
into each other. Keep them separate and the organism is legible — and independent
without renting a frontier model.
