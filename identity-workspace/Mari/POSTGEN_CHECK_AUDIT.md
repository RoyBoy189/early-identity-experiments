# Postgen Check Preflight Audit Notes

This audit note covers the narrow two-condition experiment:

- `memory_only`
- `memory_plus_postgen_check`

The purpose is to test one structural mechanism only: a fixed Python-side content check plus at most one targeted repair pass.

## Pre-run checks

### 1. Baseline generation path is identical

Both conditions use the same child, the same prompts, the same memory write, and the same initial generation path.

The only difference is:

- `memory_plus_postgen_check` may trigger one repair turn after generation

### 2. Fixed trigger rule

The repair trigger is pre-declared and global:

- attempt repair only when `content_coverage < 1.0`

No per-scenario or per-run threshold tuning is allowed.

### 3. One repair pass only

Each phase may get:

- zero repairs
- or exactly one repair

There is no multi-step refinement loop.

### 4. Repair prompt is narrow

The repair prompt may include:

- the previous response
- the episode word budget
- the missing content concepts detected by the checker

The repair prompt must not include:

- condition-level comparisons
- any summary statistics
- any cross-run adaptation

### 5. All initial and final outputs are logged

For every episode, save:

- initial text and metrics
- final text and metrics
- whether repair was attempted
- whether repair improved coverage

This keeps the intervention auditable.

### 6. All failures are logged

If a run fails:

- save a failure JSON
- do not suppress it

## Known limitations

- The repair trigger and the primary content checker share the same keyword-coverage axis. That is deliberate for this narrow mechanism test, but it means this experiment measures whether post-generation repair can improve that axis, not whether it improves all notions of content quality.
- The tasks are still the standard writing-style benchmark scenarios, not the harder entangled tasks.
- This experiment tests runtime structural correction only. It does not test parent-designed wrappers.

## Decision rule

Treat this branch as successful only if `memory_plus_postgen_check` improves the content-first summary over `memory_only`.

If it only increases repair activity while leaving content metrics flat or worse, that is not a positive result.
