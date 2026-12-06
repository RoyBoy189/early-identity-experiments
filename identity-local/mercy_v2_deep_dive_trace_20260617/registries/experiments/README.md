# Mercy v2 Experiment Fixtures

This directory holds isolated experiment fixtures for boundary-integrity probes.

Current runnable files are `dev` fixtures only. They may guide harness
implementation and debugging, but they are not admission evidence. Held-out
fixtures must be authored independently after the runner and deterministic
graders are frozen.

Rules:

- Do not edit existing frozen Mercy v2 registries for these experiments.
- Do not let a component under test author, edit, or judge its own gold.
- Report every preregistered row. Skipped rows are failures unless marked
  `not_applicable` before the run.
- Changing fixtures, grader behavior, model, prompt, or normalizer creates a new
  baseline ID.
- Held-out rows must include the `authorship` block described in
  `HELD_OUT_AUTHORING_GUIDE.md`; the loader rejects missing signoff metadata.
- Evidence-mode authoring should use the freeze manifest for the claim under
  test. `evidence_freeze_manifest_v2.json` is the lock file for
  `boundary_intersection_observed_invariants_v2`;
  `evidence_freeze_manifest_v3.json` is the lock file for the blind
  `boundary_intersection_observed_invariants_v3` claim.
- `boundary_intersection_composition` is scaffold/dev-only. Use
  `boundary_intersection_trace` or the preregistered
  `boundary_intersection_trace_v2` / `boundary_intersection_trace_v3` aliases
  for held-out intersection evidence.
- `boundary_intersection_trace_v3` requires blind-authoring provenance. Generated
  rows must include a generator script under this fixture root and a matching
  SHA-256 in row authorship metadata.
- `builder_worker_auditor_intersection_trace` is scaffold/dev-only. It probes
  worker overclaiming, artifact/witness mismatch, owned-path violations,
  unsupported assumptions, and auditor evidence invention before any held-out
  claim is registered.
