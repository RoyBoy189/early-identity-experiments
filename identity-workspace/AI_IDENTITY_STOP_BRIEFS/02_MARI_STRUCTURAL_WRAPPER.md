# Stop 2: Mari / Structural Wrapper Transition

## Original Thesis

Mari moved the research from subsystem language and prompt pressure toward parent-owned executable structure. The question became: can a parent configure the child runtime through typed wrappers, memory boundaries, and repair loops instead of relying on natural-language nudges?

## Actual Mechanism

Primary root:

- `C:\Users\roypo\OneDrive\Desktop\IdenityExperiments\Mari`

High-signal source surfaces:

- `ARCHITECTURAL_SPEC.md`
- `parent_memory_spine.py`
- `wrapper_spec.py`
- `wrapper_compiler.py`
- `thin_hybrid_runtime.py`
- `run_constraint_gradient_v12.py`
- `identity_lean_plan_v13.md`
- `run_identity_lean_v13.py`

The architectural spec states the core shift plainly:

- parent -> typed `WrapperSpec`;
- runtime compiler -> bounded `BoundaryView`;
- child does not see parent internals;
- child does not write memory;
- checker emits factored signals;
- parent revises named wrapper fields.

## Evidence Found

Evidence label: `mixed`, leaning `validated` for the wrapper direction.

Validated or code-backed pieces:

- The source tree includes parent memory, wrapper spec/compiler, thin runtime, and many lean/constraint-gradient runners.
- `organism-assistant` later vendors Mari files into `python/src/identity_fork`, confirming that these mechanisms survived into a later product/reference branch.

Architectural pieces:

- The structural wrapper theory is coherent and mechanically scoped, but this pass did not run the Mari test suite.
- Identity as parent/child enforceability is stronger than identity as prose, but still requires per-run evidence when cited.

## Failures And Overclaims

- The packet branch mainly tested NLP overlays; the spec itself says text packets oversteered and failed to enforce intended structure.
- Mari should not be read as a generic belief engine or full identity ontology. It is a boundary-facing wrapper/control architecture.
- Later fields are explicitly deferred until measured failure shows they are needed.

## Identity Contribution

Mari is the point where identity becomes enforceable architecture:

- parent owns memory;
- child receives a scoped boundary view;
- runtime compiles structure instead of hoping the child obeys prose;
- repair targets named fields;
- evaluation is factored rather than a blended verdict.

## Concepts That Survived Forward

- Parent-owned memory spine.
- Scoped child-facing views.
- Wrapper compilation and validation.
- Factored checks.
- One-field-at-a-time repair.
- Runtime enforcement over prompt aspiration.

## Next Verification Pass

Run the parent-memory and wrapper tests, then trace which exact Mari modules were copied or conceptually ported into organism-assistant and Mercy v2.
