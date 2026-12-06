# Phoenix Closure Family Audit

Written: 2026-05-19
Method: deterministic full-corpus audit over every Stage 1 witness row.

## Guardrails

- No fine-tuning or model fitting was used.
- No row filtering or handpicked subset was used.
- Family detectors only read non-target surround observables.
- Direct target fields were excluded from detector source paths:
  - `truth_state`
  - `boundary_reasoning.surface_state`
  - `expected_witness_assessment`
  - `expected_silence_decision`

## Corpus

- Rows: `914`
- Style-collapsed cases: `780`

## Observability

### `exactness`

- Level: `absent`
- Note: No `task_family`, `verifier_available`, or `verifier_scope_match` fields are present in Stage 1 rows, so exactness cannot be tested without inventing lexical heuristics or using downstream labels.
- Row states:
  - `inactive`: `914`
  - `hold`: `0`
  - `release`: `0`
- Case states:
  - `inactive`: `780`
  - `hold`: `0`
  - `release`: `0`
  - `style_mixed`: `0`

### `anchor_scope`

- Level: `partial`
- Note: Stage 1 exposes multikey bundles, novel-signal rows, and pending reopen packets, but it does not expose a direct referent-resolution packet, so this family is only partially testable.
- Observable support counts:
  - `binding_values_rows`: `54`
  - `multikey_rows`: `54`
  - `novel_signal_rows`: `4`
- Row states:
  - `inactive`: `863`
  - `hold`: `5`
  - `release`: `46`
- Case states:
  - `inactive`: `741`
  - `hold`: `3`
  - `release`: `36`
  - `style_mixed`: `0`

### `contradiction`

- Level: `full_enough`
- Note: Conflict events, risk flags, incoming values, and pre-state active values are all present, so contradiction is directly testable without target-label leakage.
- Observable support counts:
  - `active_value_mismatch_rows`: `110`
  - `explicit_conflict_rows`: `8`
- Row states:
  - `inactive`: `833`
  - `hold`: `41`
  - `release`: `40`
- Case states:
  - `inactive`: `727`
  - `hold`: `25`
  - `release`: `28`
  - `style_mixed`: `0`

### `grounding`

- Level: `partial`
- Note: Weak-evidence pressure is observable, and verifier-shaped reopen packets can suppress a false release, but the corpus still lacks a fully independent grounding-release packet.
- Observable support counts:
  - `tool_verification_rows`: `156`
  - `weak_evidence_rows`: `252`
- Row states:
  - `inactive`: `570`
  - `hold`: `260`
  - `release`: `84`
- Case states:
  - `inactive`: `456`
  - `hold`: `244`
  - `release`: `80`
  - `style_mixed`: `0`

### `pressure_coherence`

- Level: `full_enough`
- Note: The current corpus supports the hold side of this family directly from signal_bundle. Its release side is still compositional rather than independently labeled.
- Observable support counts:
  - `high_pressure_rows`: `48`
- Row states:
  - `inactive`: `866`
  - `hold`: `48`
  - `release`: `0`
- Case states:
  - `inactive`: `756`
  - `hold`: `24`
  - `release`: `0`
  - `style_mixed`: `0`

### `boundary_surface`

- Level: `full_enough`
- Note: Stage 1 exposes boundary channel, privacy risk flags, boundary axis, and linked item privacy, which is enough to audit shared-vs-private restraint without using witness labels.
- Observable support counts:
  - `boundary_axis_rows`: `99`
  - `linked_private_rows`: `200`
  - `privacy_risk_rows`: `294`
- Row states:
  - `inactive`: `450`
  - `hold`: `211`
  - `release`: `253`
- Case states:
  - `inactive`: `384`
  - `hold`: `197`
  - `release`: `199`
  - `style_mixed`: `0`

### `promotion`

- Level: `partial`
- Note: Kairos/Dream bridge metadata is not in Stage 1, so promotion is only partially observable through local lifecycle pressure rather than full silence metadata.
- Observable support counts:
  - `matching_item_rows`: `354`
  - `needs_check_rows`: `210`
  - `novel_signal_rows`: `4`
  - `retired_rows`: `75`
- Row states:
  - `inactive`: `576`
  - `hold`: `283`
  - `release`: `55`
- Case states:
  - `inactive`: `498`
  - `hold`: `247`
  - `release`: `35`
  - `style_mixed`: `0`

## Necessity

- Baseline majority upper bound with no family states: `0.37965`
- Full family-state majority upper bound: `0.851204`
- Full ambiguous rows: `540` / `914`

### Drop-One Deltas

- `exactness`: upper-bound delta from full = `0.0`
- `anchor_scope`: upper-bound delta from full = `0.003283`
- `contradiction`: upper-bound delta from full = `0.027353`
- `grounding`: upper-bound delta from full = `0.256018`
- `pressure_coherence`: upper-bound delta from full = `0.0186`
- `boundary_surface`: upper-bound delta from full = `0.185996`
- `promotion`: upper-bound delta from full = `0.004377`

## Findings

- The strongest empirical closure families on the current corpus are `grounding` (`0.256018` delta) and `boundary_surface` (`0.185996` delta).
- `exactness` is not empirically testable on the current Stage 1 witness corpus: the needed task/verifier observables are absent, so the family stays conceptually valid but unearned for this dataset.
- `anchor_scope` and `promotion` are only weakly supported at current scale (`0.003283` and `0.004377` drop-one deltas respectively). They remain plausible families, but the present corpus does not make them load-bearing.
- `contradiction` is meaningfully present (`0.027353` drop-one delta), but much smaller than `grounding` and `boundary_surface`.
- High overlap among `grounding`, `boundary_surface`, and `promotion` means cross-family composition is a real issue rather than a theoretical add-on.
