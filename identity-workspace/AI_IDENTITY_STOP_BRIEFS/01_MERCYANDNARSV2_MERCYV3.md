# Stop 1: MercyAndNarsv2 / MercyV3

## Original Thesis

MercyV3 and MercyAndNarsv2 tried to make Mercy more than a preference learner. The branch aimed at belief handling, uncertainty, alignment drift, abstention, trace, residue, long-term memory, and a Claire/Mercy bridge.

The identity question here is: when did Mercy become a truth-handling architecture, not merely a system that learns user preferences?

## Actual Mechanism

Primary root:

- `E:\LSE\Mercy\Mercyv3\MercyAndNarsv2`

Observed source surfaces include:

- `belief_store.py`
- `bayesian_engine.py`
- `router.py`
- `grounding_validator.py`
- `consolidation.py`
- `correction_handler.py`
- `long_term_memory.py`
- `mercy_core_hybrid.py`
- `claire_interface.py`
- `claire_mercy_bridge.py`
- `residue_metrics.py`
- `trace_metrics.py`
- `eyes.py`
- `heartbeat.py`

The hybrid integration doc describes a V3.2 core plus V4 belief/router/consolidation components, with three-valued drift and a unified router. The memory integration doc sketches a read/write path where retrieved memories are checked for conflict, marked `needs_check`, used in generation, then verified before persistence.

## Evidence Found

Evidence label: `mixed`.

Validated or near-validated pieces:

- The source tree contains real modules for belief, routing, correction, memory, trace, residue, Eyes, Heartbeat, and Claire bridging.
- The Mercy history book identifies a bug-fix/revalidation layer and says the strongest old evidence came after correcting preference-learning measurement bugs.

Architectural pieces:

- Long-term memory integration is described with concrete code snippets and flow diagrams, but this pass did not run the old branch tests.
- The Claire bridge and unified agent path look like serious integration surfaces, but need a second verification pass to confirm current runnable behavior.

Speculative or quarantined pieces:

- Early "complete", "deployable", and "thesis-ready" claims should not be cited without the post-fix validation artifacts.
- "Identity" as a lived or suffering structure remains a historical thesis, not a validated behavior.

## Failures And Overclaims

- MercyV3 is not one clean version. The map identifies implementation burst, validation packaging, bug-fix/revalidation, and redesign layers living together.
- A critical preference-learning bug meant earlier validation readings were wrong or incomplete.
- Some docs are thesis-facing and overconfident relative to what the branch had actually proven.

## Identity Contribution

This stop is where Mercy started treating identity as governed truth continuity:

- no data should not equal misalignment;
- conflict should be represented;
- memory should be read, checked, and written through verification;
- abstention becomes a route, not a failure to respond;
- trace/residue become candidates for measuring what pressure leaves behind.

## Concepts That Survived Forward

- Three-valued or explicit unknown states.
- `NEEDS_CHECK` style unresolved memory.
- Grounding and verification before persistence.
- Router-based abstention.
- Trace/residue as measurement objects.
- Separation of creative/candidate generation from Mercy verification.

## Next Verification Pass

Run or inspect the old branch tests and validation artifacts before upgrading any MercyV3 claim from `mixed` to `validated`.
