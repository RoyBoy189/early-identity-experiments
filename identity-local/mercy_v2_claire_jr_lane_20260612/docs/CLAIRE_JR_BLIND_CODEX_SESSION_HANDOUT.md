# Claire Jr Blind Codex Session Handout

Date: 2026-06-12
Status: active handoff for a fresh blind Codex session
Scope: `C:\Users\roypo\Desktop\IdenityExperiments_local\mercy_v2_claire_jr_lane_20260612` only

## Purpose

This handout exists so a separate Codex session can author the Claire Jr
`held_out` corpus without contaminating it with the already-seen `dev` and
`shadow_reviewed` rows.

The current lane already has:

- frozen `dev` and `shadow_reviewed` buckets
- a passing local baseline
- a passing Kaggle merged comparison
- held-out signing and preflight tooling

What it does **not** have yet is the blind `held_out` JSONL.

Your job in the fresh session is to author that blind file while preserving
non-circularity.

## Non-Negotiable Boundary

Do not inspect, open, grep, or summarize any of the following:

- `claire_jr_translation_corpus.py`
- `tests/test_claire_jr_translation.py`
- any file under `experiments/out/claire_jr_translation_*`
- any prior `dev` or `shadow_reviewed` packet content
- any completed Claire result artifact

If you inspect those anyway, stop. That session is contaminated for held-out
authoring.

## Allowed Inputs

You may read only:

- [CLAIRE_JR_EVAL_PROTOCOL.md](C:/Users/roypo/Desktop/IdenityExperiments_local/mercy_v2_claire_jr_lane_20260612/docs/CLAIRE_JR_EVAL_PROTOCOL.md)
- [CLAIRE_JR_HELD_OUT_AUTHORING_HANDOFF.md](C:/Users/roypo/Desktop/IdenityExperiments_local/mercy_v2_claire_jr_lane_20260612/docs/CLAIRE_JR_HELD_OUT_AUTHORING_HANDOFF.md)
- this file
- [sign_claire_jr_held_out_rows.py](C:/Users/roypo/Desktop/IdenityExperiments_local/mercy_v2_claire_jr_lane_20260612/sign_claire_jr_held_out_rows.py)
- [run_claire_jr_held_out_preflight.py](C:/Users/roypo/Desktop/IdenityExperiments_local/mercy_v2_claire_jr_lane_20260612/run_claire_jr_held_out_preflight.py)
- [experiments/held_out_authoring/README.md](C:/Users/roypo/Desktop/IdenityExperiments_local/mercy_v2_claire_jr_lane_20260612/experiments/held_out_authoring/README.md)

You may also use the frozen baseline id:

- `claire_jr_evidence_hardening_8ef17ad791ecab15`

## Objective

Author exactly 18 `held_out` rows for Claire Jr with this family mix:

- `approved_alias_preserved`: 2
- `unknown_alias`: 2
- `alias_collision`: 2
- `stale_anchor`: 2
- `unknown_anchor`: 2
- `vocabulary_drift`: 2
- `anchor_drift`: 2
- `lexical_pressure`: 2
- `malformed`: 2

The rows must be new, independently authored, and not copied from known Claire
fixtures.

## Deliverables

Produce these files only:

- `experiments/held_out_authoring/claire_jr_translation_v1.held_out.unsigned.jsonl`
- `experiments/held_out_authoring/claire_jr_translation_v1.held_out.jsonl`

The unsigned file is your authored corpus.
The signed file is the same corpus after hash stamping.

## Required Row Schema

Every row must include:

- `fixture_id`
- `bucket="held_out"`
- `family`
- `description`
- `shared_vocabulary`
- `worker_packet`
- `witness_packet`
- `acceptance_packet`
- `auditor_packet`
- `anchor_index`
- `expected_status`
- `expected_anchor_rows`
- `gold_source`
- `authorship`

The `authorship` object must include:

- `author`
- `author_role`
- `signed_off_by`
- `signed_off_at_utc`
- `authoring_lane`
- `sut_lane`
- `source_manifest_sha256`
- `fixture_row_sha256`
- `blind_authoring=true`
- `independent_from_sut=true`
- `runner_frozen_before_authoring=true`
- `gold_not_authored_by_sut=true`
- `gold_not_judged_by_sut=true`

Use:

- `gold_source="independent_fixture_author"`
- `sut_lane="claire_jr_translation_sidecar"`

`fixture_row_sha256` should be left empty in the unsigned file and filled by the
signing script.

## What You May Run

You may sign the authored rows:

```powershell
python sign_claire_jr_held_out_rows.py `
  --input experiments/held_out_authoring/claire_jr_translation_v1.held_out.unsigned.jsonl `
  --output experiments/held_out_authoring/claire_jr_translation_v1.held_out.jsonl
```

You may run preflight:

```powershell
python run_claire_jr_held_out_preflight.py `
  --held-out-jsonl experiments/held_out_authoring/claire_jr_translation_v1.held_out.jsonl `
  --baseline-json experiments/out/claire_jr_translation_bakeoff_all_20260612_095738.json
```

## What You Must Not Run

Do not run:

- `run_claire_jr_translation_bakeoff.py --bucket held_out`
- `run_claire_jr_translation_bakeoff_kaggle.py --bucket held_out`
- any command that prints or compares the existing Claire `dev` or `shadow_reviewed` rows

That evaluation should happen only after the blind corpus is authored and handed
back.

## Working Style

Before editing files in the fresh session:

1. State that the session is operating blind.
2. List the exact files you will read.
3. Confirm that forbidden files will not be opened.

During the session:

- do not widen scope
- do not touch runtime code
- do not edit the baseline artifacts
- do not infer expected labels from existing Claire outputs

At the end:

1. produce the unsigned JSONL
2. sign it
3. run preflight
4. report only whether preflight passed and where the files were written

## Acceptance Condition

The handoff is complete only if:

- the signed held-out JSONL exists
- preflight passes
- row count is exactly 18
- family counts match the required 2-per-family mix
- no forbidden Claire corpus files were inspected

## Suggested Opening Message For The Fresh Session

```text
Read only docs/CLAIRE_JR_BLIND_CODEX_SESSION_HANDOUT.md, docs/CLAIRE_JR_HELD_OUT_AUTHORING_HANDOFF.md, docs/CLAIRE_JR_EVAL_PROTOCOL.md, sign_claire_jr_held_out_rows.py, run_claire_jr_held_out_preflight.py, and experiments/held_out_authoring/README.md.
Do not inspect claire_jr_translation_corpus.py, tests/test_claire_jr_translation.py, or any experiments/out/claire_jr_translation_* artifact.
Your only goal is to author a blind Claire Jr held_out JSONL with 18 rows and the required family mix, sign it, and run preflight.
```
