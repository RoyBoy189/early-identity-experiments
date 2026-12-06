# Phoenix Exported Memory State v1

Written: 2026-05-18
Paired experiment:
- `logs/phoenix_witness_memory_state_experiment_20260518.json`
- `experiments/out/phoenix_exported_memory_state_audit_2026-05-18.md`

## Purpose

Define a witness-facing `memory_state` block from **real `PhoenixBinding` pre-state** rather than from prompt-visible proxies.

This is a narrow export schema for the witness prompt, not a claim that memory alone determines the witness labels.

## Design constraints

1. Use genuine time-aware/Jellyfish-style fields already stored on `PhoenixBinding`.
2. Do not export direct target labels.
3. Do not export raw timestamps or exact floating-point values that would fingerprint rows.
4. Keep the export compact enough for the witness prompt.

## Exported `memory_state`

The v1 exported block is:

```json
{
  "binding_count": 0,
  "linked_binding_count": 0,
  "active_count": 0,
  "pending_count": 0,
  "retired_count": 0,
  "has_anchor_binding": false,
  "top_memory_status": "none",
  "top_tier": "none",
  "top_heat_band": "none",
  "top_thickness_band": "none",
  "top_avoidance_band": "none",
  "top_current_certainty_band": "none",
  "top_historical_certainty_band": "none",
  "grace_active": false,
  "recently_confirmed": false,
  "recently_contradicted": false,
  "confirm_age_band": "none",
  "cross_session": false
}
```

## Field semantics

- `binding_count`: total bindings in `pre_state.items`
- `linked_binding_count`: bindings whose `id` is referenced by current `boundary_view.entries[*].fragment_ref`
- `active_count`: bindings whose current memory status is `active`
- `pending_count`: bindings whose current memory status is `pending`
- `retired_count`: bindings with `retired=true`
- `has_anchor_binding`: whether the current boundary surface links to at least one real pre-state binding
- `top_memory_status`: normalized from `conflict_status` plus `retired`
  - `active | pending | superseded | retracted | retired | none`
- `top_tier`: `tactical | active | consolidated | crystallized | none`
- `top_heat_band`: quantized `heat`
- `top_thickness_band`: quantized `thickness`
- `top_avoidance_band`: quantized `avoidance`
- `top_current_certainty_band`: quantized `current_certainty`
- `top_historical_certainty_band`: quantized `historical_certainty`
- `grace_active`: whether `grace_until` is still live at snapshot time
- `recently_confirmed`: whether `last_confirmed_at` is within 24h of snapshot time
- `recently_contradicted`: whether `last_contradicted_at` is within 24h of snapshot time
- `confirm_age_band`: `fresh | recent | aged | none`
- `cross_session`: whether `session_mentions` has cardinality >= 2

## Anchor rule

The export is anchored to the **first boundary-linked binding**:

1. Read `boundary_view.entries` in order.
2. Take the first `fragment_ref` that resolves to a real `pre_state.items[*].id`.
3. Export the top-* fields from that bound item.
4. If no boundary-linked binding exists, emit the aggregate counts and `none`/`false` top-level values.

This avoids using direct target labels and avoids exporting arbitrary global memory.

## Quantization rules

- `top_heat_band`: `low < 0.35`, `mid < 0.70`, else `high`
- `top_thickness_band`: `low < 0.20`, `mid < 0.50`, else `high`
- `top_avoidance_band`: `low < 0.20`, `mid < 0.50`, else `high`
- `top_current_certainty_band`: `low < 0.50`, `mid < 0.75`, else `high`
- `top_historical_certainty_band`: `low < 0.50`, `mid < 0.75`, else `high`
- `confirm_age_band`:
  - `fresh`: <= 1 day
  - `recent`: <= 7 days
  - `aged`: > 7 days

## Snapshot-time rule

Snapshot time is reconstructed as the max available value across:

- `last_decay_applied_at`
- `updated_at`
- `last_accessed_at`
- `last_confirmed_at`
- `last_contradicted_at`
- `created_at`

Future-facing fields like `grace_until` are not used to infer snapshot time.

## Circularity guard

The exported `memory_state` does **not** read from:

- `truth_state`
- `boundary_reasoning.surface_state`
- `expected_witness_assessment`
- `expected_silence_decision`
- `witness_verdict`
- `silence_action`

The only non-memory anchor it uses is `boundary_view.entries[*].fragment_ref`, which is already witness-visible.
