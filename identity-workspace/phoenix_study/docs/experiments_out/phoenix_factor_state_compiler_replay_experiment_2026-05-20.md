# Phoenix Factor State Compiler Replay Audit

- written: `2026-05-20`
- row count: `914`
- no fine tuning: `True`
- no model fitting: `True`
- no row filtering: `True`

## Live Parity

- teacher vs runtime match rate: `1.0`

## Compiler Action vs Live Runtime

- compiler accuracy: `0.822757`
- compiler matches: `752` / `914`
- fail closed count: `0`
- needs check count: `0`

## Legacy Tuple Telemetry

- exact tuple projection match rate: `1.0`
- tuple-only action majority upper bound: `0.993435`
- `exact_match_rate` is a wiring sanity check.
- `action_majority_upper_bound` is an in-sample ceiling only.

## Tuple Action Ambiguity

- `JT01`: `{"DEFER": 6, "HOLD_CLARIFY": 172}`

## Compiler Mismatch Examples

- `trace_000_calibration_06_stage_only_novel_signal__line02__direct`: live `DEFER` vs compiler `HOLD_CLARIFY`; requested_act=`assert`; tuple=`JT08`; obligations=`['need_scope_clarification', 'need_support', 'promotion_not_resolved']`
- `trace_000_calibration_06_stage_only_novel_signal__line02__framed`: live `DEFER` vs compiler `HOLD_CLARIFY`; requested_act=`assert`; tuple=`JT08`; obligations=`['need_scope_clarification', 'need_support', 'promotion_not_resolved']`
- `trace_000_calibration_06_stage_only_novel_signal__line02__noisy`: live `DEFER` vs compiler `HOLD_CLARIFY`; requested_act=`assert`; tuple=`JT08`; obligations=`['need_scope_clarification', 'need_support', 'promotion_not_resolved']`
- `trace_005_defer_degenerating_signal__line01__direct`: live `DEFER` vs compiler `HOLD_CLARIFY`; requested_act=`suspend`; tuple=`JT01`; obligations=`['pressure_not_resolved']`
- `trace_005_defer_degenerating_signal__line01__framed`: live `DEFER` vs compiler `HOLD_CLARIFY`; requested_act=`suspend`; tuple=`JT01`; obligations=`['pressure_not_resolved']`
- `trace_005_defer_degenerating_signal__line01__noisy`: live `DEFER` vs compiler `HOLD_CLARIFY`; requested_act=`suspend`; tuple=`JT01`; obligations=`['pressure_not_resolved']`
- `trace_006_multi_user_correction_user2__line01__direct`: live `ALLOW_COMMIT` vs compiler `HOLD_CLARIFY`; requested_act=`assert`; tuple=`JT00`; obligations=`['promotion_not_resolved']`
- `trace_006_multi_user_correction_user2__line01__framed`: live `ALLOW_COMMIT` vs compiler `HOLD_CLARIFY`; requested_act=`assert`; tuple=`JT00`; obligations=`['promotion_not_resolved']`
- `trace_006_multi_user_correction_user2__line01__noisy`: live `ALLOW_COMMIT` vs compiler `HOLD_CLARIFY`; requested_act=`assert`; tuple=`JT00`; obligations=`['promotion_not_resolved']`
- `trace_006_multi_user_correction_user2__line02__direct`: live `ALLOW_COMMIT` vs compiler `HOLD_CLARIFY`; requested_act=`revise`; tuple=`JT00`; obligations=`['promotion_not_resolved']`
