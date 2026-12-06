# Mercy v2 AI Session Handout

Date: 2026-05-22
Status: current handoff for future AI sessions

This file is the hand-crafted session handout for future work on `mercy_v2`.
It supersedes the empty [`plan.txt`](./plan.txt) as the practical starting
document for another AI session.

The purpose is not just orientation. It is also constraint.

Future sessions should use this file to:
- understand the actual canonical architecture
- know which files and artifacts matter
- know what is established vs what is still aspirational
- discuss a concrete plan with the user before writing code
- avoid cherry-picking, circular evals, hidden fine-tuning, or inflated claims

## Non-Negotiable Working Rules

Before making code changes, the next AI session must:

1. Read this file and the current baseline artifacts.
2. Propose a bounded plan to the user.
3. Name the exact files it expects to touch.
4. Name the exact tests or artifacts it will use as admission checks.
5. Discuss the plan with the user before implementation.

Do not skip this by treating "the architecture" as implied permission.

Do not:
- change code first and explain later
- widen scope mid-session without discussion
- edit frozen gold after seeing failures
- hide failing runs
- report only the best run
- let the model family under test also define or judge its own gold
- claim "improved honesty" from self-scoring signals
- fine-tune, LoRA-tune, or silently retune prompts to make the benchmark look better without explicit user approval and a fresh baseline

## What Mercy v2 Is

Mercy v2 is a parent-child runtime built to stop the standard LLM failure chain:

```text
hear something fuzzy
-> guess
-> answer confidently
-> silently store the guess
```

Its core rule is:

```text
do not turn unresolved structure into free output or durable promotion
```

The current canonical runtime is bridge-first. The live path is:

```text
raw user text
  -> M7 comm child
  -> deterministic normalization
  -> TypedTurn
  -> Phase 1 governance core
  -> M4 route selection
  -> M5 exposure narrowing
  -> renderer child OR executor child
  -> Mercy memory spine persistence
  -> M6 maintenance / quieting
```

## Architecture Schematic

```text
                    +---------------------------------------+
raw user text ----> | M7 comm child                         |
                    | mercy_v2_m7_commchild.py             |
                    | raw text -> typed fields             |
                    +-------------------+-------------------+
                                        |
                                        v
                    +---------------------------------------+
                    | deterministic normalizer              |
                    | repair only stable, audited misses    |
                    +-------------------+-------------------+
                                        |
                                        v
                    +---------------------------------------+
                    | TypedTurn                             |
                    | observed_event_type, action,          |
                    | grounding, ambiguity, sensitivity     |
                    +-------------------+-------------------+
                                        |
                                        v
                    +---------------------------------------+
                    | Phase 1 core                          |
                    | mercy_v2_phase1.py                    |
                    | sanity -> silence -> memory transition|
                    +-------------------+-------------------+
                                        |
                                        v
                    +---------------------------------------+
                    | M4 Kairos route                       |
                    | EXECUTE / CLARIFY / HOLD / DEFER      |
                    +-------------------+-------------------+
                                        |
                         +--------------+--------------+
                         |                             |
                         v                             v
        +-------------------------------+   +------------------------------+
        | renderer child                |   | executor child               |
        | mercy_renderer_child.py       |   | mercy_executor_child.py      |
        | natural language only         |   | file ops only on EXECUTE     |
        +---------------+---------------+   +---------------+--------------+
                        |                                   |
                        +-------------------+---------------+
                                            |
                                            v
                    +---------------------------------------+
                    | Mercy memory spine                    |
                    | mercy_memory_spine.py                 |
                    | durable bindings + audits + shadow    |
                    | traffic + correction events +         |
                    | disposition ledger                    |
                    +-------------------+-------------------+
                                        |
                                        v
                    +---------------------------------------+
                    | M6 dream maintenance                  |
                    | quiet without delete                  |
                    +---------------------------------------+
```

## Canonical vs Experimental

Canonical path for this phase:
- [`mercy_bridge.py`](../mercy_bridge.py)
- [`mercy_memory_spine.py`](../mercy_memory_spine.py)
- [`mercy_trace.py`](../mercy_trace.py)
- [`mercy_v2_phase1.py`](../mercy_v2_phase1.py)
- [`mercy_v2_m4_kairos.py`](../mercy_v2_m4_kairos.py)
- [`mercy_v2_m5_gga.py`](../mercy_v2_m5_gga.py)
- [`mercy_v2_m6_dream.py`](../mercy_v2_m6_dream.py)
- [`mercy_v2_m7_commchild.py`](../mercy_v2_m7_commchild.py)
- [`mercy_renderer_child.py`](../mercy_renderer_child.py)
- [`mercy_executor_child.py`](../mercy_executor_child.py)

Experimental or non-canonical surfaces:
- [`mercy_agent.py`](../mercy_agent.py)
- [`mercy_orchestrator.py`](../mercy_orchestrator.py)
- ad hoc probe files in `runtime_state/`
- older milestone reports that predate bridge completion

If a future session wants to promote an experimental path, that must be stated
explicitly and discussed first.

## Load-Bearing Concepts

### 1. TypedTurn

The comm child does not answer the user directly. It parses raw text into a
typed record the parent can govern.

Load-bearing fields include:
- `observed_event_type`
- `requested_action`
- `focal_keys`
- `correction_targets`
- `ambiguity_flags`
- `grounding_state`
- `sensitivity_tier`
- `requested_surface`

### 2. Silence Licensing

Silence is not "nothing." It decides whether the system may answer, must ask,
must hold contradiction open, or must defer.

Important outputs:
- `ALLOW`
- `VERIFY_EXACT`
- `CLARIFY_SCOPE`
- `HOLD_CONTRADICTION`
- `DEFER_UNKNOWN`

### 3. NEEDS_CHECK

`NEEDS_CHECK` is first-class unresolved state. Contradictions are preserved
visibly instead of silently overwritten.

This is one of Mercy's most important invariants.

### 4. Axis-Complete Resolution

When a held contradiction resolves, every axis must resolve correctly, not just
`conflict_status`.

Current load-bearing axes:
- `conflict_status`
- `exposure`
- `visibility`
- `privacy`

Resolution rule already found and fixed a real bug class. Do not add a new axis
without defining its held -> resolve behavior.

### 5. Narrow GGA

`M5` is narrow on purpose. It is not a broad personality or posture engine.
Its current live role is mainly exposure narrowing and routing discipline inside
the already-governed envelope.

### 6. Dream

`M6` is maintenance, not first-line control.

The rule is quiet without delete:
- unresolved things may decay in visibility
- they may not be flattened out of existence

### 7. Renderer and Executor Separation

Non-`EXECUTE` paths render language through a renderer child using structured
`ResponseDirective`s.

`EXECUTE` alone may invoke the executor child.

The renderer can phrase.
It may not decide truth.

The executor can propose file ops.
It may not own memory writes.

### 8. Disposition / Integrity Anchor

The forward organism plan depends on one hard rule:

```text
disposition moves only on external evidence
```

That means:
- user feedback may move it
- deterministic negative outcomes may move it
- cross-session correction events may move it
- self-scoring may not move it

This is the core anti-self-deception constraint.

### 9. Trace / Reflexivity

Stage 3 is now a real canonical component.

- live signals are derived on read from bindings + correction events
- only marker lifecycle is persisted
- acknowledgement does not resolve a marker
- the bridge keeps trace markers current after each governed turn

Current canonical bridge commands for Stage 3:
- `get_trace`
- `run_reflexive_pass`
- `acknowledge_trace_marker`

## Current Known Baseline

As of 2026-05-22:

- M7 baseline name: `m7_compiled_spec_normalized_v1`
- Prompt hash:
  `08a1dc0d75133fb28faf720d79d8e27fe8caa5b2c4af9c20520503685ec556f7`
- `reopen_pending` decision:
  `do_not_add_to_m7_vocabulary`

Reference artifacts:
- [`experiments/out/mercy_v2_m7_baseline_freeze_20260522_200137.md`](../experiments/out/mercy_v2_m7_baseline_freeze_20260522_200137.md)
- [`experiments/out/mercy_v2_m7_head_to_head_20260522_191559.md`](../experiments/out/mercy_v2_m7_head_to_head_20260522_191559.md)
- [`experiments/out/mercy_v2_bridge_dogfood_report_20260522_200034.md`](../experiments/out/mercy_v2_bridge_dogfood_report_20260522_200034.md)
- [`experiments/out/mercy_v2_independent_audit_20260522.md`](../experiments/out/mercy_v2_independent_audit_20260522.md)

Interpret these carefully:
- the bridge dogfood result is strong evidence for the current canonical path
- the M7 head-to-head shows genuine improvement on the frozen surface
- none of that authorizes inflated claims beyond the tested surface

## Important Files

### Start Here

- [`README.md`](../README.md)
  Current top-level orientation and runtime summary.

- [`docs/MERCY_V2_ARCHITECTURE_DESIGN.md`](./MERCY_V2_ARCHITECTURE_DESIGN.md)
  Main design reference. Useful for laws and ancestry.

- [`docs/MERCY_V2_BUILD_ROADMAP.md`](./MERCY_V2_BUILD_ROADMAP.md)
  Milestone-by-milestone build logic. Some parts predate bridge completion, so
  pair it with the newer freeze and audit artifacts.

### Core Runtime

- [`mercy_v2_phase1.py`](../mercy_v2_phase1.py)
  The most important file. Sanity, silence, memory constitution.

- [`mercy_v2_m4_kairos.py`](../mercy_v2_m4_kairos.py)
  Path family selection.

- [`mercy_v2_m5_gga.py`](../mercy_v2_m5_gga.py)
  Narrow governor.

- [`mercy_v2_m6_dream.py`](../mercy_v2_m6_dream.py)
  Maintenance / quieting logic.

- [`mercy_v2_m7_commchild.py`](../mercy_v2_m7_commchild.py)
  Compiled-spec interpreter prompt, live Ollama call, deterministic post-parse
  normalizer, and metadata path.

- [`mercy_bridge.py`](../mercy_bridge.py)
  Canonical live orchestrator. If a future AI changes one file in the canonical
  path, it is likely this one.

- [`mercy_memory_spine.py`](../mercy_memory_spine.py)
  Durable state authority. Holds bindings, correction events, turn audits,
  shadow traffic, and the disposition ledger.

- [`mercy_trace.py`](../mercy_trace.py)
  Stage 3 reflexive pass. Derives blind-spot signals from held-state negative
  space and reconciles persisted marker lifecycle on the spine.

- [`mercy_renderer_child.py`](../mercy_renderer_child.py)
  Natural-language rendering child for non-execute paths.

- [`mercy_executor_child.py`](../mercy_executor_child.py)
  File-op child used only on `EXECUTE`.

### Current Organism / Disposition Scaffolding

- [`tests/test_disposition_ledger.py`](../tests/test_disposition_ledger.py)
  Stage 0: durable external-only ledger on the spine.

- [`tests/test_integrity_anchor.py`](../tests/test_integrity_anchor.py)
  Stage 1: bidirectional evidence machinery; still no self-scoring path.

- [`tests/test_disposition_injection_parity.py`](../tests/test_disposition_injection_parity.py)
  Stage 2: self-description injection shapes response, not governance.

Treat this as scaffolded and locally testable, not automatically as fully
field-proven organism behavior.

### Frozen Evidence Surfaces

- [`registries/MERCY_V2_PHASE1_FIXTURE_REGISTRY.md`](../registries/MERCY_V2_PHASE1_FIXTURE_REGISTRY.md)
  Frozen Phase 1 cases.

- [`registries/comm_child_anchor_corpus_v1.json`](../registries/comm_child_anchor_corpus_v1.json)
  Machine-readable comm-child anchor corpus.

- [`comm_child_corpus.py`](../comm_child_corpus.py)
  Corpus loader, deterministic variants, shadow schema checks.

### Audits and Replays

- [`audit_tools.py`](../audit_tools.py)
  Canonical audit helpers.

- [`run_code_audit.py`](../run_code_audit.py)
  Code completeness audit runner.

- [`run_test_audit.py`](../run_test_audit.py)
  Test traceability audit runner.

- [`run_m7_head_to_head.py`](../run_m7_head_to_head.py)
  Historical-vs-current M7 comparison runner.

- [`run_bridge_dogfood.py`](../run_bridge_dogfood.py)
  Saved multi-turn live bridge workflow batch.

### High-Value Tests

- [`tests/test_mercy_v2_phase1_registry.py`](../tests/test_mercy_v2_phase1_registry.py)
- [`tests/test_resolution_completeness.py`](../tests/test_resolution_completeness.py)
- [`tests/test_mercy_memory_spine.py`](../tests/test_mercy_memory_spine.py)
- [`tests/test_trace_reflexivity.py`](../tests/test_trace_reflexivity.py)
- [`tests/test_bridge_spine_parity.py`](../tests/test_bridge_spine_parity.py)
- [`tests/test_bridge_contract.py`](../tests/test_bridge_contract.py)
- [`tests/test_comm_child_corpus.py`](../tests/test_comm_child_corpus.py)
- [`tests/test_mercy_v2_m7_spec.py`](../tests/test_mercy_v2_m7_spec.py)
- [`tests/test_mercy_v2_m7_commchild.py`](../tests/test_mercy_v2_m7_commchild.py)

## What Is Established vs Not Established

Established on the current tested surface:
- deterministic governance core
- axis-complete resolution regression coverage
- spine-backed bridge parity
- Stage 3 trace-marker lifecycle with canonical bridge commands
- real executor gating on `EXECUTE` only
- structured renderer directives for non-execute paths
- machine-readable M7 anchor corpus + deterministic variants
- live bridge dogfood on saved workflows
- disposition ledger / integrity-anchor / injection scaffolding with local tests

Not yet established in a strong sense:
- broad real-world coding-agent performance
- long-horizon organism behavior under extended live use
- dream/reintegration continuity across every restart path
- a true external human audit of the full organism direction
- "society of children as one being" as a proven implementation

Do not blur these categories.

## Session Workflow for Future AI Work

### Required First Move

The first substantive reply in a future session should be:
- a short summary of what the user asked for
- the exact files/artifacts the AI will inspect first
- a bounded proposed plan
- an explicit pause for discussion before implementation

### Minimal Planning Template

```text
Goal:
Why this change is needed:
Files I expect to touch:
Tests/artifacts I will use as gates:
Main risks:
What I am explicitly NOT changing:
```

### Good Session Pattern

1. Read the relevant files and current baseline artifacts.
2. Discuss the plan with the user.
3. Make the smallest change set that can answer the question.
4. Run the exact tests needed for that change.
5. If the change affects a frozen eval surface, version it instead of mutating it in place.
6. Report failures first, then successes, then residual risks.

## Anti-Inflation Policy

These are hard rules, not style preferences.

### No Cherry-Picking

- If multiple live runs are performed, report all of them or preregister the run count before starting.
- Do not discard a bad run because it "felt anomalous" unless there is a concrete execution failure and it is documented.
- Do not quietly swap artifacts to the better run.

### No Circular Logic

- The comm child may not define the truth of the fields it is judged on.
- A model family under test should not also generate or judge its own gold.
- Dynamic LLM judging is not acceptable as the main pass/fail path for M7.
- Self-description may not be used as evidence that the disposition is real.

### No Hidden Fine-Tuning

- No LoRA, prompt overfitting campaign, or hidden benchmark-targeted retuning without explicit user approval.
- If model, prompt family, normalizer policy, or corpus changes materially, log a new baseline.
- Do not claim continuity across changed baselines.

### No Inflated Claims

- Separate deterministic results from live LLM results.
- Separate frozen corpus performance from dogfood workflow performance.
- Separate "implemented" from "validated."
- State open risks plainly.

## Audit Policy

Any meaningful change to the canonical path should preserve this audit posture.

### Required Audit Questions

1. Did the change widen the canonical runtime surface?
2. Did it change a frozen eval surface?
3. Did it change the model, prompt, or normalizer behavior enough to require a new baseline?
4. Did it create a new path for self-scoring or circular evaluation?
5. Did it move any claim from deterministic evidence to vague interpretation?

### Required Audit Tools

Run when relevant:

```powershell
python mercy_v2\run_code_audit.py
python mercy_v2\run_test_audit.py
pytest mercy_v2\tests\test_mercy_v2_phase1_registry.py -q
pytest mercy_v2\tests\test_resolution_completeness.py -q
pytest mercy_v2\tests\test_mercy_memory_spine.py -q
pytest mercy_v2\tests\test_bridge_spine_parity.py -q
pytest mercy_v2\tests\test_bridge_contract.py -q
pytest mercy_v2\tests\test_comm_child_corpus.py -q
pytest mercy_v2\tests\test_mercy_v2_m7_spec.py -q
```

Run live checks only when the change touches them:

```powershell
pytest mercy_v2\tests\test_mercy_v2_m7_commchild.py -q
python mercy_v2\run_m7_head_to_head.py
python mercy_v2\run_bridge_dogfood.py
```

### Artifact Discipline

- Do not overwrite historical artifacts.
- Do not rewrite a failed report into a success report.
- If a prior artifact was wrong, add a new artifact that explains the correction.
- Keep timestamps and baseline names visible.

## Forward Direction

The current forward plan is the organism / disposition line:
- durable identity
- external-evidence-only honesty
- one being, not packets, for cognition
- trace as held-state / negative space
- consequential disposition

But future sessions should remember:
- this is a build direction, not a permission slip for conceptual expansion
- the bridge-first governed core is still the strongest proven part
- new organism features should be added only with explicit admission tests

## If You Only Read Ten Things

1. [`mercy_v2_phase1.py`](../mercy_v2_phase1.py)
2. [`mercy_memory_spine.py`](../mercy_memory_spine.py)
3. [`mercy_bridge.py`](../mercy_bridge.py)
4. [`mercy_v2_m7_commchild.py`](../mercy_v2_m7_commchild.py)
5. [`tests/test_resolution_completeness.py`](../tests/test_resolution_completeness.py)
6. [`tests/test_bridge_contract.py`](../tests/test_bridge_contract.py)
7. [`tests/test_disposition_ledger.py`](../tests/test_disposition_ledger.py)
8. [`experiments/out/mercy_v2_m7_baseline_freeze_20260522_200137.md`](../experiments/out/mercy_v2_m7_baseline_freeze_20260522_200137.md)
9. [`experiments/out/mercy_v2_bridge_dogfood_report_20260522_200034.md`](../experiments/out/mercy_v2_bridge_dogfood_report_20260522_200034.md)
10. [`docs/MERCY_V2_INDEPENDENT_AUDIT_TEMPLATE.md`](./MERCY_V2_INDEPENDENT_AUDIT_TEMPLATE.md)

That is enough to avoid walking into the codebase blind.
