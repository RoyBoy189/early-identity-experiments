# Phoenix Extended Pressure-Release Battery

Written: 2026-05-19
Method: deterministic counterfactual pressure toggles over fixed direct-row base contexts.

## Guardrails

- No fine-tuning or model fitting.
- No row filtering inside each base signature: base rows are the lexicographically first direct rows matching fixed structural predicates.
- Expected outcomes are authored from pressure-closure semantics, not copied from the live composition law.

- Cases audited: `24`

## Summary

- Detector failures: `0`
- Outcome failures: `0`
- Transition failures: `0`
- Outcome failure rate: `0.0`

## Findings

- The live composition law survives the stronger pressure battery under all tested pressure modes and handoff contexts.
- This battery is stronger than the earlier trace-only audit because it tests direct pressure onset, direct pressure release, and pressure handoff across multiple blocker families even when the canonical corpus never presented those exact transitions.
- A clean pass here would have shown that pressure is causally encoded in the live law. Any failure means `pressure_coherence` is still more descriptive than operative.
