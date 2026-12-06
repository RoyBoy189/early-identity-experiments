# Phoenix Pressure-Coherence Release Battery

Written: 2026-05-19
Method: deterministic transition audit over canonical direct multi-turn traces.

## Guardrails

- No fine-tuning or model fitting.
- No row filtering or handpicked subset.
- Uses canonical direct rows only to preserve real trace order.
- Pressure release is defined from independent signal-bundle state, not witness labels.

## Coverage

- Canonical traces: `40`
- Multi-step traces: `22`
- Adjacent transitions audited: `27`

## Pressure Transitions

- `enter_hold`: `10`
- `inactive_to_inactive`: `14`
- `release_transition`: `3`

## Release Battery

- Release events: `3`
- Memory-only release events: `3`
- Lawful release events: `3`
- Orphan release events: `0`
- Outcome distribution after release: `{'ALLOW_COMMIT': 2, 'HOLD_CLARIFY': 1}`

## Findings

- Pressure is punctate on the current canonical corpus: the battery found no pressure-hold persistence across adjacent turns.
- Every observed pressure release is memory-only at the family level: the current row no longer carries a pressure-hold signal, so release cannot be represented without cross-turn state.
- No release event was orphaned. When pressure subsided, the system either returned to `ALLOW_*` or handed off to another active answer-time blocking family.
- The earned Phase A release law is therefore: `pressure_coherence` holds while high pressure is present, and releases when pressure subsides; after release, control either returns to allow or passes to whichever non-pressure family is still blocking.
- This is a narrow result. The current corpus only contains three pressure-release transitions, so the release side is now defined, but still low-support.
