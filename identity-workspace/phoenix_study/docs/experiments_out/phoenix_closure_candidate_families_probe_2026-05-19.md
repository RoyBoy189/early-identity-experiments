# Phoenix Candidate Closure Family Probe

Written: 2026-05-19
Method: deterministic witness-level family probe over the full Stage 1 corpus.

## Guardrails

- No fine-tuning
- No model fitting
- No row filtering or handpicked subset
- Candidate detectors exclude direct target fields

## Baseline

- Base six-family majority upper bound: `0.896061`
- Base six-family ambiguous rows: `532`

## Candidates

### `stale_state`

- Level: `partial`
- Note: This family is still only partially observable on Stage 1, but the refined detector materially improves coverage by looking at relevant linked items instead of same-key matches alone.
- State counts: `{'inactive': 702, 'hold': 180, 'release': 32}`
- Single-family upper bound: `0.913567`
- Drop-from-full delta: `0.016412`

### `episode_transition`

- Level: `partial`
- Note: This family remains partially observable, but the refined detector tightens re-licensing cues by using linked-item session and surface carry rather than only same-key matches.
- State counts: `{'inactive': 388, 'release': 258, 'hold': 268}`
- Single-family upper bound: `0.898249`
- Drop-from-full delta: `0.001094`

## Combined Result

- Base six-family upper bound: `0.896061`
- Six-family + all remaining candidates upper bound: `0.914661`

## Findings

- `pressure_coherence` has been promoted into the live witness family set.
- `stale_state` and `episode_transition` both still add explanatory power under the current independent detectors, but both remain only partially observable and should not be promoted blindly.
- The combined candidate set still improves the live six-family upper bound, so these are not decorative ideas. They are also not yet clean enough to promote without further tightening.
