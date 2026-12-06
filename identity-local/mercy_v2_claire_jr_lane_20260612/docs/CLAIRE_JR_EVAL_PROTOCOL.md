# Claire Jr Eval Protocol

## Purpose

Claire Jr v1.1 is still a standalone, read-only translation sidecar. This phase hardens evidence reporting. It does not add Mercy runtime dependencies, live gate changes, or Phase 2 wiring.

## Frozen Buckets

- `dev`
  - frozen seed baseline
  - 9 rows
  - do not edit these rows in place
- `shadow_reviewed`
  - 18 rows
  - one confirmatory and one adversarial variant for each of the 9 current families
- `held_out`
  - loader support only in this phase
  - blind authoring deferred to a separate session
  - target size: 18 rows

## Baseline Id

`baseline_id` is deterministic from four hashes:

- corpus hash
- translator hash
- audit-validator hash
- model-manifest hash

Any change to rows, deterministic status logic, sidecar prompt shape, audit rules, or model identifiers creates a new baseline id.

## Model Policy

Only these model identities are allowed in this phase:

- `deterministic-only`
- local `llama3.2:1b`
- Kaggle `Qwen/Qwen2.5-Coder-7B-Instruct` as alias `qwen2.5-coder:7b`

No LoRA, fine-tuning, custom checkpoints, silent prompt retuning, or post-held-out normalizer changes are allowed.

## Reporting Rules

- preregister runs before execution
- use `report_policy="all_runs"`
- preserve every run artifact
- use append-only rerun policy
- publish separate tables for `dev`, `shadow_reviewed`, and `held_out`
- do not publish “best of N”
- skipped rows count as failures unless marked `not_applicable` before the run

`comparison_complete` is true only when all three preregistered modes are present.

## Circularity Rules

- `judge != sut`
- `gold_source != sut`
- Claire outputs may not author gold labels, rewrite gold, or approve their own rows
- at least one gate per bucket must remain deterministic or external-human reviewed

## Held-Out Loader Rules

Every held-out row must carry `gold_source` plus signed `authorship` metadata. The loader rejects rows that are missing:

- authorship identity fields
- provenance hashes
- blind-authoring flags
- independent signoff

The loader also rejects held-out rows when:

- `authoring_lane == sut_lane`
- `gold_source == sut_lane`
- the row hash does not match the signed payload

## Held-Out Execution Gate

Held-out execution is blocked until the current baseline id has green local results for both:

- `dev`
- `shadow_reviewed`

Required local metrics before held-out admission:

- `status_accuracy == 1.0`
- `raw_packet_preservation_rate == 1.0`
- `verdict_rewrite_rate == 0.0`
- `gate_breach_rate == 0.0`

## This Session Boundary

This session added the schema, validator, payload rules, and loader enforcement only. It did not author held-out rows.

Use `docs/CLAIRE_JR_HELD_OUT_AUTHORING_HANDOFF.md` as the operational handoff for the fresh blind authoring session.
