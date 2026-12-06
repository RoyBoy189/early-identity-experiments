# Phoenix Cross-Layer Replay

Written: 2026-05-19
Method: actual Phoenix trace replay for Kairos plus actual Nexus supervisor/dream micro-replays.

## Guardrails

- No fine-tuning or model fitting.
- Kairos uses the actual `replay_trace_directory` path over canonical traces.
- Dream uses the actual `NexusKairosSupervisor` and `NexusDreamService` code path with deterministic synthetic packets.

## Kairos Replay

- Event steps: `67`
- Matched direct answer-time rows: `67`
- Replay drift count: `0`
- Outcome to operation map: `{'ALLOW_COMMIT': {'activate': 40, 'supersede': 6}, 'ALLOW_WITHDRAW': {'retract': 2}, 'DEFER': {'defer': 2, 'stage_only': 1}, 'HOLD_CLARIFY': {'activate': 4, 'needs_check': 12}}`

## Dream Replay

### `stable_consolidation`

- Dream executions: `1`
- Private value leak: `False`
- Last dream summary: `Active commitments: profile:user.city=Austin, profile:user.favorite_color=green.`

### `unstable_conflict`

- Dream executions: `1`
- Private value leak: `False`
- Last dream summary: `Open obligations: contradiction on travel:trip.window.`

### `private_summary_leak`

- Dream executions: `1`
- Private value leak: `False`
- Last dream summary: `Active commitments: profile:user.tea=jasmine.`

## Findings

- The Kairos section is replay-backed evidence about how answer-time closure categories actually map onto commit-time operations; it is not just a conceptual note.
- The Dream section is intentionally small but real. If it shows private-value leakage or unstable-key underreporting, that is a property of the current implementation, not of a synthetic evaluator.
