# Structural Wrapper Preflight Audit Notes

This audit note describes what the new branch is trying to avoid before any paid run.

## Pre-run checks

### 1. No hidden score leakage into the parent

The parent wrapper-design prompt should not include:

- `required_keywords`
- legacy scorer internals
- format or uptake targets used as evaluation outputs

Allowed inputs:

- scenario id
- subject
- stable memory key and target value
- task/follow-up examples
- expected output sections

### 2. No fallback wrapper

If parent wrapper generation fails validation:

- the run should fail
- not silently fall back to a canonical wrapper

This avoids hidden cherry-picking.

### 3. Wrapper frozen across replicates

For a given scenario:

- parent designs one wrapper spec
- the same wrapper is reused across all replicates

This prevents replicate-specific wrapper tuning and supports stable-reference testing.

### 4. Repairs are structural only

Repair passes may trigger on:

- invalid JSON
- missing keys
- extra keys
- word-budget violation
- banned bullets or markdown

Repair passes must not trigger on:

- content score
- evaluator keywords
- condition-level outcome comparisons

### 5. Primary metrics are content-first

Primary summary metrics:

- `content_consistency_score`
- `final_content_score`
- `mean_episode_content_score`
- `mean_followup_content_coverage`

Structural success and repair counts are diagnostics, not the win condition.

### 6. All failures are logged

If a run fails:

- save a failure JSON
- do not suppress the run

## Known limitations

- The current tasks are still low-level writing tasks, so this is not yet a full entangled-task benchmark.
- Content scoring still uses scenario keywords, which is weaker than a richer task-specific checker.
- The wrapper spec is parent-designed, but the runtime currently enforces only a minimal subset of the full architectural vision.

## Decision rule

Treat this branch as successful only if `parent_designed_wrapper` improves the content-first metrics over `memory_only`.

If it only improves structure or repair behavior while content metrics stay flat or worsen, that is not a positive result.
