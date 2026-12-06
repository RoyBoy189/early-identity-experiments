# Proto-Language v1 Mari Trace Instrumentation Audit

Date: 2026-05-10

## Purpose

This audit covers the non-destructive Mari fork added after the
transcript-as-stored characterization returned zero emitted signals.

Question:

Can we preserve enough parent-side runtime structure at the Mari
boundary to distinguish:

- true no-coverage
- from schema-loss in `battery_results.json`

without inferring commitment state from child text?

## What landed

Files added:

- `Mari/protolang_trace_runtime_controller.py`
- `tests/test_mari_protolang_trace_runtime_controller.py`

## Design choice

The fork is trace-only.

It does not change child prompting, memory arbitration, or parent
behavior. It subclasses the existing Mari controller and adds one new
artifact per task:

- `ProtolangParentTrace`

The trace preserves:

- `memory_action`
- `memory_actions`
- `memory_arbitration`
- channel privacy
- summary flag
- visible keys and signature
- `privacy_forbidden_keywords`
- `audit_unsupported_keywords`
- response text
- parent session snapshot
- applied parent memory actions
- final memory view

Optional JSONL logging is supported via `trace_log_path`.

## Why this matters

The earlier characterization failed because the stored
`battery_results.json` rows lacked the locked grounding fields for the
five v1 built-in commitment types.

This fork preserves those fields at runtime from parent-side state.
That means future characterization can test:

- "does v1 fire when the missing parent-state is actually present?"

instead of:

- "can v1 reconstruct commitments from a thin reporting row?"

## Test results

Command:

```powershell
python -m pytest tests/test_mari_protolang_trace_runtime_controller.py tests/test_mari_runtime_controller.py -q
```

Result:

- `13 passed`

Command:

```powershell
python -m pytest tests/test_protolang_v1.py tests/test_gga_v5_boundary_memory.py tests/test_gga_v5_boundary_axis.py tests/test_mari_protolang_trace_runtime_controller.py -q
```

Result:

- `58 passed`

## What the new tests prove

The new trace-controller tests do more than schema-checking. They route
the emitted `ProtolangParentTrace` back through
`protolang_v1_module.py`.

That proves, on synthetic-but-runtime-grounded Mari executions:

- a traced `SUPERSEDE` task yields a `SUPERSEDED` signal
- a traced `RETRACT` task yields a `RETRACTED` signal
- traced private actions plus unsupported/forbidden keyword lists can
  yield `PRIVATE_ONLY`, `UNSUPPORTED`, and `FORBIDDEN`
- JSONL logging works and preserves explicit `turn_id` /
  `is_workflow_end`

## Honest interpretation

This does **not** overturn the earlier negative result on
`battery_results.json`.

That result still stands:

- transcript-as-stored characterization produced zero signals

What this fork shows is narrower and important:

- the zeros were not caused by an inability of v1 to use parent-side
  structured state
- they were caused by the reporting schema dropping that state before
  characterization

So the current best reading is:

- `battery_results.json` zeros are missingness / schema-loss
- not hidden "high negative values"

## Next operational step

If Roy wants to test the richer path, the next clean move is:

1. run a pre-registered battery arm through
   `ProtolangTraceRuntimeController`
2. write traces to JSONL
3. characterize those trace rows with the existing proto-language
   simulator

That would answer the real v1 question:

- does v1 cover meaningful parent-side commitments when the runtime
  actually exposes the needed fields?
