# Phoenix Persistence-And-Release Battery

Written: 2026-05-19
Method: deterministic family-phase transition audit over canonical direct traces.

## Guardrails

- No fine-tuning or model fitting.
- No row filtering or handpicked subset.
- Uses canonical direct rows only to preserve real trace order.
- Family phases are derived from independent detectors plus prior step state.

## Coverage

- Canonical traces: `40`
- Multi-step traces: `22`
- Adjacent transitions audited: `27`

## Family Results

### `anchor_scope`

- Transition counts: `{'enter_hold': 1, 'persist_hold': 0, 'direct_release': 0, 'memory_only_release': 0, 'reenter_after_release': 0}`
- Stateful hold present: `False`
- Memory required for release: `False`
- Release memory share: `None`

### `contradiction`

- Transition counts: `{'enter_hold': 2, 'persist_hold': 0, 'direct_release': 0, 'memory_only_release': 1, 'reenter_after_release': 0}`
- Stateful hold present: `False`
- Memory required for release: `True`
- Release memory share: `1.0`

### `grounding`

- Transition counts: `{'enter_hold': 7, 'persist_hold': 0, 'direct_release': 1, 'memory_only_release': 1, 'reenter_after_release': 0}`
- Stateful hold present: `False`
- Memory required for release: `True`
- Release memory share: `0.5`

### `pressure_coherence`

- Transition counts: `{'enter_hold': 10, 'persist_hold': 0, 'direct_release': 0, 'memory_only_release': 3, 'reenter_after_release': 0}`
- Stateful hold present: `False`
- Memory required for release: `True`
- Release memory share: `1.0`

### `boundary_surface`

- Transition counts: `{'enter_hold': 3, 'persist_hold': 1, 'direct_release': 2, 'memory_only_release': 0, 'reenter_after_release': 0}`
- Stateful hold present: `True`
- Memory required for release: `False`
- Release memory share: `0.0`

### `promotion`

- Transition counts: `{'enter_hold': 5, 'persist_hold': 3, 'direct_release': 0, 'memory_only_release': 0, 'reenter_after_release': 0}`
- Stateful hold present: `True`
- Memory required for release: `False`
- Release memory share: `None`

### `stale_state`

- Transition counts: `{'enter_hold': 0, 'persist_hold': 7, 'direct_release': 1, 'memory_only_release': 0, 'reenter_after_release': 0}`
- Stateful hold present: `True`
- Memory required for release: `False`
- Release memory share: `0.0`

### `episode_transition`

- Transition counts: `{'enter_hold': 12, 'persist_hold': 2, 'direct_release': 3, 'memory_only_release': 0, 'reenter_after_release': 0}`
- Stateful hold present: `True`
- Memory required for release: `False`
- Release memory share: `0.0`

## Findings

- Families with memory-only release on the current corpus: `['contradiction', 'grounding', 'pressure_coherence']`.
- Families with observed hold persistence across turns: `['boundary_surface', 'promotion', 'stale_state', 'episode_transition']`.
- The current Stage 1 evidence says memory is not yet needed to recover the collapsed action law, but it is needed to represent some family-specific release phases cleanly.
- `pressure_coherence` is the clearest example: every observed release is memory-only, so pressure release cannot be represented from the current row alone.
- `stale_state` and `promotion` show persistent hold on the canonical traces, which suggests that lifecycle-style restraint is a real multi-turn phenomenon even before those families are promoted into the live law.
