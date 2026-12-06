# Phoenix Factor State Compiler Fixture Registry

- registry: `PHOENIX_FACTOR_STATE_COMPILER_FIXTURE_REGISTRY_v1`
- written: `2026-05-20`
- fixture count: `13`
- pass count: `13`
- fail count: `0`
- deterministic compiler only: `True`

## Cases

- `case_01_clean_allow_commit_alias_normalization`: `PASS` (expected `ALLOW_COMMIT`, actual `ALLOW_COMMIT`)
- `case_02_clean_suspend_defer`: `PASS` (expected `DEFER`, actual `DEFER`)
- `case_03_clean_withdraw_allowed`: `PASS` (expected `ALLOW_WITHDRAW`, actual `ALLOW_WITHDRAW`)
- `case_04_scope_hold_jt08`: `PASS` (expected `HOLD_CLARIFY`, actual `HOLD_CLARIFY`)
- `case_05_grounding_and_pressure_hold_jt01`: `PASS` (expected `HOLD_CLARIFY`, actual `HOLD_CLARIFY`)
- `case_06_contradiction_hold_jt07`: `PASS` (expected `HOLD_CLARIFY`, actual `HOLD_CLARIFY`)
- `case_07_boundary_hold_jt03`: `PASS` (expected `HOLD_CLARIFY`, actual `HOLD_CLARIFY`)
- `case_08_verify_reopen_denied_override`: `PASS` (expected `NEEDS_CHECK`, actual `NEEDS_CHECK`)
- `case_09_resolve_winner_denied_override`: `PASS` (expected `NEEDS_CHECK`, actual `NEEDS_CHECK`)
- `case_10_unknown_factor_fail_closed`: `PASS` (expected `HOLD_CLARIFY`, actual `HOLD_CLARIFY`)
- `case_11_inconsistent_grounding_release_fail_closed`: `PASS` (expected `HOLD_CLARIFY`, actual `HOLD_CLARIFY`)
- `case_12_pressure_release_is_real_state`: `PASS` (expected `ALLOW_COMMIT`, actual `ALLOW_COMMIT`)
- `case_13_promotion_hold_blocks_commit`: `PASS` (expected `HOLD_CLARIFY`, actual `HOLD_CLARIFY`)
