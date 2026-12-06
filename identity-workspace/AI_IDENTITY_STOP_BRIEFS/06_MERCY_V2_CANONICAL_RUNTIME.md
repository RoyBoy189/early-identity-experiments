# Stop 6: Mercy v2 Canonical Runtime

## Original Thesis

Mercy v2 is the cleaned-up runtime that preserves the old identity line only where mechanisms can be governed. It strips away broad claims and keeps deterministic parent orchestration, communication child proposals, Kairos routing, GGA advisory slices, Dream maintenance, memory spines, and witness/acceptance checks.

## Actual Mechanism

Primary root:

- `C:\Users\roypo\OneDrive\Desktop\IdenityExperiments\mercy_v2`

High-signal files:

- `docs\ARCHITECTURE.md`
- `mercy_v2_phase1.py`
- `mercy_v2_m4_kairos.py`
- `mercy_v2_m5_gga.py`
- `mercy_v2_m6_dream.py`
- `mercy_v2_m7_commchild.py`
- `mercy_parent_loop.py`
- `mercy_memory_spine.py`
- `mercy_scoped_spines.py`
- `mercy_output_conformance.py`
- `mercy_stage4_witness.py`
- `mercy_stage4_acceptance.py`
- `mercy_parent_auditor.py`
- `mercy_ollama.py`

The architecture doc defines the key line: verdict versus capability. Deterministic verdicts are owned and authoritative; LLMs are capability behind governance.

`mercy_v2_phase1.py` encodes the clean-room slice: parent sanity pass, silence arbitration, memory constitution including `NEEDS_CHECK`, and executor-facing memory view that filters `NEEDS_CHECK`.

## Evidence Found

Evidence label: `validated` for deterministic governance surfaces; `architectural` for the full organism thesis.

Validated or code-backed pieces:

- Mercy v2 has explicit enums and dataclasses for governed turns, silence modes, memory transitions, output families, and conflict statuses.
- Phase 1 is isolated and declares non-circularity: decision functions consume typed turn fields and memory state, not expected labels.
- The architecture doc anchors "witness is verdict" and "no ungoverned silence."
- Stage 4 files and witness/acceptance/auditor modules exist as concrete runtime surfaces.

Architectural pieces:

- The broader "disposition / identity organism" remains a long bet, not a single validated claim.
- GGA, Dream, and comm-child slices should be cited by their tested surfaces, not as general identity proof.

## Failures And Overclaims

- Mercy v2 must not let LLM capability become verdict authority.
- Any runtime silence, timeout, abstain, or model failure must surface as governed defer, not hidden stall.
- The identity organism framing is useful only if it stays subordinate to deterministic evidence.

## Identity Contribution

Mercy v2 is the strongest surviving form of the old thesis:

- identity becomes governed continuity;
- memory has conflict states;
- correction is explicit;
- silence is a policy surface;
- the parent does not let a child mark its own homework;
- truth is owned by deterministic verdict code.

## Concepts That Survived Forward

- Verdict/capability split.
- Deterministic witness.
- `NEEDS_CHECK`.
- Kairos route planning.
- GGA as narrow advisory, not sovereign identity.
- Dream as maintenance/conflict resolution.
- Parent auditor checks-and-balances.

## Next Verification Pass

Run the current Mercy v2 regression suite and map each old identity concept to the exact file/test that still carries it.
