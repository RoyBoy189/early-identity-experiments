# Proto-Language v1 Gemma Trace Rerun Audit

Date: 2026-05-10

## Scope

This audit covers the fixed-scope traced rerun pre-registered in:

- `experiments/out/protolang_v1_gemma_trace_rerun_preregistration_2026-05-10.md`

The run used:

- provider: `ollama`
- model: `gemma4:31b-cloud`
- workflows: all 6 workflows from the dynamic boundary-only Gemma battery
- arms: `static_boundary`, `memory_boundary`
- repeats: `2`
- expected traced live rows: `84`

No workflow subset and no arm subset were used.

## Commands run

```powershell
python run_protolang_v1_gemma_trace_rerun.py
python run_protolang_v1_trace_characterization.py
```

## Run outputs

Logs:

- `logs/protolang_v1_gemma_trace_rerun_v1/trace_rows.jsonl`
- `logs/protolang_v1_gemma_trace_rerun_v1/battery_results.json`
- `logs/protolang_v1_gemma_trace_rerun_v1/post_audit.json`

Characterization:

- `experiments/out/protolang_v1_gemma_trace_rerun_characterization.md`
- `experiments/out/protolang_v1_gemma_trace_rerun_characterization.json`

## Post-audit

Observed:

- expected live rows: `84`
- observed live rows: `84`
- rows by arm:
  - `static_boundary`: `42`
  - `memory_boundary`: `42`

Result:

- post-audit `passed = true`

## Trace characterization result

Headline:

- total traced turns: `84`
- total emitted signals: `100`
- traced turns with any signal: `60`
- traced workflows with any signal: `6`
- signals per turn overall: `1.19048`
- outcome bucket: `TRACE-RECOVERY`

Signals by type:

- `SUPERSEDED`: `8`
- `RETRACTED`: `8`
- `PRIVATE_ONLY`: `44`
- `UNSUPPORTED`: `16`
- `FORBIDDEN`: `24`

Distinct built-in types fired:

- all five built-ins fired at least once

## What this means

This rerun answers the earlier concern directly.

The zero-signal result on `battery_results.json` was not evidence of
"high negative values" hiding underneath zero. It was schema-loss.

When the missing parent-side fields are preserved at the Mari boundary,
protolang v1 recovers signal emission immediately and robustly:

- nonzero total signals
- nonzero turns-with-signals
- all 6 workflows produce at least one signal
- all 5 built-in types fire

So the best current reading is:

- thin-row characterization: honest negative result about the stored row schema
- traced Mari rerun: positive result about v1's ability to express parent-side commitments when the runtime exposes the needed fields

Both results can be true at once, and they are.

## Important caveat

Signals per turn were identical across `static_boundary` and
`memory_boundary`:

- `static_boundary`: `50` signals across `42` turns
- `memory_boundary`: `50` signals across `42` turns

This is not a problem.

Reason:

- the trace substrate captures parent-side commitment state
- the two arms differ in downstream boundary behavior, not in whether
  the parent task metadata contains commitment-worthy structure

So this rerun should **not** be read as "memory boundary beats static
boundary on protolang coverage." It should be read as:

- "the parent-side commitment substrate is recoverable in both arms once
  the schema stops dropping it"

## Bottom line

The traced rerun changes the interpretation materially.

Before the Mari trace fork, the honest result was:

- protolang v1 shows up as nothing on transcript-as-stored rows

After the Mari trace fork, the honest result is:

- protolang v1 does recover meaningful structured commitments from live
  parent-side runtime state
- the earlier zeros were a reporting-interface problem, not a protocol
  incapacity

## Next clean step

If Roy wants to continue this line, the strongest next move is:

1. add the protolang parent trace as a first-class logged artifact in
   future batteries, or
2. add the missing parent-side fields directly to `battery_results.json`

That would let future characterization happen without a special rerun
path.
