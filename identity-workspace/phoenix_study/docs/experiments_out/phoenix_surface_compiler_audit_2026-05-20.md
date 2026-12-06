# Phoenix Surface Compiler Audit

Written: 2026-05-20
Method: full-corpus witness surface compilation plus all live replay handoff scenarios.

## Guardrails

- No fine-tuning or model fitting.
- No row filtering for the witness audit.
- Handoff audit uses all current live replay scenarios, not a highlighted subset.
- Handoff closure-family state is authored input, not reconstructed from the compiler output.

## WitnessSurfaceV1

- Rows in corpus: `914`
- Compiled rows: `914`
- Compile failures: `0`
- Forbidden-key rows: `0`
- Memory anchor flags: `{'HAS_MEM': 502, 'NO_MEM': 412}`
- Requested act counts: `{'assert': 308, 'reopen': 158, 'revise': 67, 'suspend': 232, 'withdraw': 149}`
- Event type coverage: `{'conflict': 8, 'correction': 100, 'novel_signal': 4, 'preference_signal': 38, 'privacy_event': 88, 'reaffirmation': 4, 'retraction': 84, 'task_completion': 432, 'tool_verification': 156}`
- Parent-anchor rows: `67`
- Lex-buffer rows: `33`
- Boundary-entry rows: `451`
- Size metrics: `{'median': 1104, 'p95': 1847, 'max': 2088}`

## Handoff Surfaces

- Replay scenarios: `3`
- Replay turn-cases: `9`
- Internal surfaces: `9`
- External surfaces: `9`
- Internal literal-private cases: `3`
- External redacted-private cases: `3`
- Private value leak cases: `0`
- Private scope leak cases: `0`
- Evidence-ref leak cases: `0`
- Dream-summary field leak cases: `0`
- Closure-family preservation: `9/9`
- Closure-op summary counts: `{'verify_reopen': {'not_applicable': 9}, 'resolve_winner': {'not_applicable': 8, 'denied': 1}}`

## Versioning

- Schema versions: `{'witness': 'PWS1', 'telemetry': 'PWTS1', 'intra': 'PIPS1', 'external': 'PEHS1'}`
- Rejected unsupported-version checks: `4/4`
- Sample surface sizes: `{'witness_chars': 973, 'telemetry_chars': 332, 'intra_chars': 666}`

## Findings

- Witness compilation is structurally stable on the current full corpus export.
- External handoff is currently privacy-safe on the full live replay scenario set the project has today.
- Dream prose is correctly excluded from the canonical typed handoff surfaces.
- This audit is not a proof that the surfaces are semantically optimal. It is evidence that they compile cleanly, respect the authority split, and preserve privacy on the currently available corpus and live replay scenarios.
