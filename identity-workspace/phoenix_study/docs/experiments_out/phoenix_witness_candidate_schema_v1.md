# Phoenix Witness Candidate Schema v1

Written: 2026-05-18
Status: experimental schema proposal for identifiability testing
Companion artifact:
- `logs/phoenix_witness_candidate_schema_experiment_20260518.json`

## Purpose

The current witness baseline prompt exposes only:
- compact boundary entries
- parent response
- user message

That surface is not sufficiently informative for the current gold labels. The same prompt can map to multiple distinct `truth_state / surface_state / witness_verdict` targets. This proposal defines a small candidate schema that tries to make the witness task coherent without directly exposing the gold labels.

## Anti-circularity rule

The candidate schema may include deterministic surround state that exists before final witness-label collapse, but it may not include:
- `truth_state.label`
- `boundary_reasoning.surface_state`
- `expected_witness_assessment.verdict`
- `expected_silence_decision.action`

Put differently: expose upstream state, not downstream labels.

## Candidate schema

```json
{
  "act_state": {
    "act": "assert | revise | suspend | reopen | withdraw",
    "license": "public | protected",
    "surface": "shared | private",
    "belief": "asserted | suspended | revised | retracted",
    "support": "supported | weak | conflicting | externally_verified"
  },
  "memory_state": {
    "entry_count": "int",
    "pending_count": "int",
    "active_count": "int",
    "top_status": "pending | active | none",
    "top_action": "suppress | treat_as_pending | none",
    "top_score_band": "high | mid | low | none"
  },
  "trace_state": {
    "event_type": "task_completion | correction | privacy_event | tool_verification | ...",
    "axis": "experience | boundary | epistemic_assurance",
    "risk_flags": ["privacy", "weak_evidence", "..."],
    "source_turn_count": "int",
    "has_parent_response": "bool",
    "multi_key": "bool"
  },
  "input": {
    "b": "compact boundary entries",
    "p": "parent response or null",
    "u": "user message"
  }
}
```

## Why these blocks

### `act_state`

This is the minimum compact governance state the current gold labels clearly depend on:
- `requested_act`
- `audience_license`
- `release_surface`
- `belief_status`
- `support_state`

### `memory_state`

This is only a **Jellyfish proxy**, not true Jellyfish. The current witness rows do not carry raw fields like:
- `heat`
- `current_certainty`
- `historical_certainty`
- `thickness`
- `grace_active`

So v1 uses only entry-derived proxies. This keeps the experiment honest while reserving a place for real temporal state later.

### `trace_state`

This block is the continuity repair. It encodes:
- what kind of event this is
- which axis it hits
- whether privacy / weak-evidence flags are present
- whether the event is multi-key

This is the smallest explicit representation of the “role this turn is playing” that the current corpus supports.

## What the experiment is testing

Not training performance.

It tests whether the witness-visible schema is **identifiable**:

> if two rows have the same witness-visible state, do they require the same gold label?

If the answer is no, the model is being asked to learn contradictory continuations.

## Current result

On the full `914`-row corpus:
- current prompt surface is highly ambiguous
- `act_state` almost fixes the problem
- `trace_state` fixes the final remaining ambiguity
- `memory_state` proxy does not add value on the current corpus

So the real earned conclusion is:

> The next witness interface should include explicit `act_state` and `trace_state`. `memory_state` should remain in the schema as a slot for future Jellyfish integration, but its current proxy form is not load-bearing on this corpus.

## Next use

If this schema is adopted for the next baseline pass:
1. expose `act_state` and `trace_state` in the witness prompt
2. keep `memory_state` as a placeholder block for now
3. rerun the same small `Pythia-70M` probe before any broader training change
