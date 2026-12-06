# Phoenix Commitment / Crystallization Replay Battery

Written: 2026-05-19
Method: deterministic external ledger replay over canonical direct Phoenix traces.

## Guardrails

- No fine-tuning or model fitting.
- No row filtering or handpicked slice.
- Uses canonical direct traces only.
- Ledger state is built from replay order, observable family states, pre-state memory structure, and post-decision route updates.
- Current-row gold witness labels are not used as ledger inputs.

## Coverage

- Canonical traces: `40`
- Multi-step traces: `22`
- Adjacent transitions: `27`
- Direct rows replayed: `67`

## Pressure Release

- Baseline transition counts: `{'enter_hold': 10, 'memory_only_release': 3}`
- Ledger transition counts: `{'enter_hold': 10, 'direct_release': 2, 'persist_hold': 1}`
- Unexplained disappear reduction: `3`

## Contradiction Persistence

- Baseline transition counts: `{'enter_hold': 8, 'memory_only_release': 3}`
- Ledger transition counts: `{'enter_hold': 8, 'direct_release': 3}`
- Unexplained disappear reduction: `3`

## Promotion Restraint

- Baseline metrics: `{'confusion': {'tp': 5, 'fn': 12, 'fp': 4, 'tn': 30}, 'recall': 0.294118, 'precision': 0.555556}`
- Ledger metrics: `{'confusion': {'tp': 17, 'fn': 0, 'fp': 4, 'tn': 30}, 'recall': 1.0, 'precision': 0.809524}`
- Band distribution: `{'easy|activate|clarify': 2, 'easy|activate|execute': 28, 'guarded|activate|clarify': 2, 'guarded|activate|execute': 8, 'guarded|stage_only|defer': 1, 'guarded|supersede|execute': 5, 'resistant|activate|execute': 4, 'resistant|supersede|execute': 1}`

## Findings

- The ledger helps most where current row-local Phoenix state loses cross-turn continuity: pressure and contradiction release.
- For pressure, the ledger can turn row-local disappearance into either explicit release or lawful handoff persistence.
- For contradiction, the ledger cleanly converts current memory-only release into explicit release on the resolving row.
- Promotion is different. The ledger does not mainly help by inventing more binary holds; it helps by exposing `easy / guarded / resistant` bands tied to prior commitment depth and unresolved self-pressure.
- The promotion restraint gold here is still a prior-state structural gold, not an independent human adjudication packet. Those numbers should be read as observability improvement, not as a final architecture proof.
