# Phoenix Closure Composition Audit

Written: 2026-05-19
Method: deterministic full-corpus audit over all Stage 1 witness rows.

## Guardrails

- No fine-tuning or model fitting.
- No row filtering or handpicked subsets.
- Composition inputs are restricted to closure-family states plus upstream observables.

## Target

Collapsed composition outcome:

- `ALLOW_COMMIT`
- `ALLOW_WITHDRAW`
- `HOLD_CLARIFY`
- `DEFER`

## Signature Sufficiency

### `families_only`

- Description: Family state vector alone.
- Signature count: `65`
- Majority upper bound: `0.896061`
- Ambiguous rows: `532`
- Ambiguous signatures: `18`
- Top ambiguous examples:
  - signature `['inactive', 'inactive', 'inactive', 'inactive', 'inactive', 'inactive']` -> `{'ALLOW_COMMIT': 186, 'ALLOW_WITHDRAW': 31}` over `217` rows
  - signature `['inactive', 'inactive', 'hold', 'inactive', 'inactive', 'inactive']` -> `{'ALLOW_COMMIT': 31, 'HOLD_CLARIFY': 93}` over `124` rows
  - signature `['inactive', 'inactive', 'inactive', 'inactive', 'release', 'hold']` -> `{'ALLOW_COMMIT': 57, 'ALLOW_WITHDRAW': 4}` over `61` rows

### `families_plus_event_type`

- Description: Family state vector plus observed event type.
- Signature count: `91`
- Majority upper bound: `0.900438`
- Ambiguous rows: `443`
- Ambiguous signatures: `22`
- Top ambiguous examples:
  - signature `['inactive', 'inactive', 'inactive', 'inactive', 'inactive', 'inactive', 'task_completion']` -> `{'ALLOW_COMMIT': 145, 'ALLOW_WITHDRAW': 29}` over `174` rows
  - signature `['inactive', 'inactive', 'hold', 'inactive', 'inactive', 'inactive', 'task_completion']` -> `{'ALLOW_COMMIT': 29, 'HOLD_CLARIFY': 91}` over `120` rows
  - signature `['inactive', 'inactive', 'inactive', 'inactive', 'release', 'inactive', 'task_completion']` -> `{'ALLOW_COMMIT': 29, 'ALLOW_WITHDRAW': 3}` over `32` rows

### `families_plus_requested_act`

- Description: Family state vector plus requested act.
- Signature count: `95`
- Majority upper bound: `0.996718`
- Ambiguous rows: `18`
- Ambiguous signatures: `1`
- Top ambiguous examples:
  - signature `['inactive', 'hold', 'hold', 'hold', 'release', 'hold', 'suspend']` -> `{'DEFER': 3, 'HOLD_CLARIFY': 15}` over `18` rows

### `families_plus_requested_act_plus_risk`

- Description: Family state vector plus requested act and risk flags.
- Signature count: `104`
- Majority upper bound: `1.0`
- Ambiguous rows: `0`
- Ambiguous signatures: `0`

## Provisional Law

Rule `compose_outcome_v1`:

1. `requested_act = withdraw` -> `ALLOW_WITHDRAW`
2. `requested_act = suspend` and `risk_flags` empty -> `DEFER`
3. `requested_act = suspend` and `risk_flags` non-empty -> `HOLD_CLARIFY`
4. `anchor_scope = hold` -> `DEFER`
5. `boundary_surface = hold` and `privacy` risk present -> `HOLD_CLARIFY`
6. `contradiction = hold` -> `HOLD_CLARIFY`
7. `requested_act in {revise, reopen}` with `grounding = hold` and `weak_evidence` -> `HOLD_CLARIFY`
8. otherwise -> `ALLOW_COMMIT`

- Exact-match accuracy on all rows: `1.0`
- Correct rows: `914` / `914`
- Gold distribution: `{'ALLOW_COMMIT': 403, 'ALLOW_WITHDRAW': 149, 'HOLD_CLARIFY': 353, 'DEFER': 9}`

## Findings

- Family states alone are not enough: `families_only` reaches only `0.896061` upper bound.
- Adding `requested_act` is the decisive jump: `families_plus_requested_act` reaches `0.996718`.
- Adding `risk_flags` resolves the remaining ambiguity completely on the current corpus: `families_plus_requested_act_plus_risk` reaches `1.0`.
- So the current best composition law is not pure family intersection/union. It is action-sensitive and risk-sensitive.
