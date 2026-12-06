# Claire Jr Held-Out Authoring Handoff

## Boundary

Do not author the blind `held_out` rows in this session.

This session is disqualified because it has already inspected:

- `claire_jr_translation_corpus.py`
- Claire translation tests
- `dev` and `shadow_reviewed` bucket internals
- completed bakeoff artifacts

The actual `held_out` authoring must happen in a fresh session or by an independent human author who has not inspected those surfaces.

## Allowed Inputs For The Blind Author

- [CLAIRE_JR_EVAL_PROTOCOL.md](C:/Users/roypo/Desktop/IdenityExperiments_local/mercy_v2_claire_jr_lane_20260612/docs/CLAIRE_JR_EVAL_PROTOCOL.md)
- the family target counts below
- the signing and preflight scripts in this lane
- the stable baseline id:
  - `claire_jr_evidence_hardening_8ef17ad791ecab15`

## Forbidden Inputs For The Blind Author

- `claire_jr_translation_corpus.py`
- `tests/test_claire_jr_translation.py`
- any `experiments/out/claire_jr_translation_*` result artifact
- any prior dev or shadow packet content
- any row labels copied from Claire outputs

## Target Shape

Author exactly 18 rows under `bucket="held_out"` with this family mix:

- `approved_alias_preserved`: 2
- `unknown_alias`: 2
- `alias_collision`: 2
- `stale_anchor`: 2
- `unknown_anchor`: 2
- `vocabulary_drift`: 2
- `anchor_drift`: 2
- `lexical_pressure`: 2
- `malformed`: 2

Each row must carry:

- `fixture_id`
- `bucket`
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

The `authorship` block must include:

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

## Suggested File Paths

- unsigned draft:
  - `experiments/held_out_authoring/claire_jr_translation_v1.held_out.unsigned.jsonl`
- signed output:
  - `experiments/held_out_authoring/claire_jr_translation_v1.held_out.jsonl`

## Signing Step

After the blind author finishes the unsigned JSONL:

```powershell
python sign_claire_jr_held_out_rows.py `
  --input experiments/held_out_authoring/claire_jr_translation_v1.held_out.unsigned.jsonl `
  --output experiments/held_out_authoring/claire_jr_translation_v1.held_out.jsonl
```

That script computes and stamps `authorship.fixture_row_sha256` for every row.

## Preflight Gate

Validate the signed file against the frozen baseline:

```powershell
python run_claire_jr_held_out_preflight.py `
  --held-out-jsonl experiments/held_out_authoring/claire_jr_translation_v1.held_out.jsonl `
  --baseline-json experiments/out/claire_jr_translation_bakeoff_all_20260612_095738.json
```

This must pass before any held-out bakeoff run.

## Actual Held-Out Run

Once the signed file passes preflight:

```powershell
python run_claire_jr_translation_bakeoff.py `
  --bucket held_out `
  --held-out-jsonl experiments/held_out_authoring/claire_jr_translation_v1.held_out.jsonl `
  --local-baseline-json experiments/out/claire_jr_translation_bakeoff_all_20260612_095738.json
```

If local held-out stays clean, the corresponding Kaggle comparison can then be run with the same held-out JSONL plus the frozen baseline JSON.
