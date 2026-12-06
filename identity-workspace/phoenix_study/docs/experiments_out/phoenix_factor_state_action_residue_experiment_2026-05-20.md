# Phoenix Factor-State Action Residue Experiment

Written: 2026-05-20

## Purpose

Test a speculative action layer that keeps residue explicit rather than
forcing the compiler to be perfectly decisive on entangled seam cases.

## Requested-Act-Only Replay

- base accuracy: `0.822757`
- provisional accuracy: `0.881838`
- guarded accuracy: `0.826039`
- kairos-final accuracy: `0.858862`
- residue distribution: `{'LOW': 635, 'MID': 228, 'HIGH': 51}`
- stop-and-recheck count: `51`

## Closure-Op-Enriched Replay

- base accuracy: `0.731947`
- provisional accuracy: `0.791028`
- guarded accuracy: `0.738512`
- kairos-final accuracy: `0.771335`
- unsafe provisional loosenings on denied-op rows: `45`
- unsafe guarded loosenings on denied-op rows: `0`
- unsafe kairos-final loosenings on denied-op rows: `0`

## Seam Registry v2

- provisional improved seams: `5/5`
- guarded improved seams: `3/5`
- kairos-final improved seams: `2/5`