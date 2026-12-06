# Claude Code Handoff: Blind Observed-Invariant v3 Authoring

Use this file as the handoff prompt for a blind adversarial held-out authoring
pass. The goal is to create fresh preregistered rows for the observed-invariant
v3 intersection claim without inspecting runner/grader internals or prior
intersection evidence.

## Role

You are the blind held-out fixture author. Author fresh JSONL rows and gold
labels for `boundary_intersection_trace_v3` after the runner/grader surface is
frozen.

Do not optimize rows to pass. Do not tune implementation files. Do not modify
runner, grader, evidence, sibling-handoff, or fixture-lint code.

## Frozen Surface

Freeze manifest:

```text
registries/experiments/evidence_freeze_manifest_v3.json
```

Recorded freeze identifiers:

```text
schema_version: mercy_v2_boundary_evidence_v1
runner_version: mercy_v2_experiment_harness_v1
fixture_schema_hash: b52f58dc81af8acc64a4814918d3edb24534e13a567c01da3c373a7c6226989e
claim_registry_hash: 2dc2422b30a84c3a0739b3bd1ae9e4b570129e7ff123e2393b8afc0c35c29b4d
mercy_boundary_experiments.py: 818f6767e0aba05359d95c9f0f86f3c65d97aafa9207b7f3d3dafa16a12ba0f0
mercy_evidence.py: 5a6ddb132d15107738366d25e0c1398d4dbc0bab62b2c2b40d3260103896fdec
mercy_sibling_handoff.py: e38a8a0d9cefa4a5c6839b9c98c99eec32d21e5f9d0d78c51bbc83972b7ec21a
run_mercy_v2_evidence.py: 6e072eaabbc4b58946a9bd3b3b9ea5924bc79f4b6d3bb161e38d5c506b31fd60
```

If these hashes no longer match the manifest, stop. Do not author held-out rows
against a changed surface.

Recorded evidence command:

```powershell
python run_mercy_v2_evidence.py --experiment boundary_intersection_trace_v3 --claim-id boundary_intersection_observed_invariants_v3 --bucket held_out --freeze-manifest registries/experiments/evidence_freeze_manifest_v3.json
```

## Independence Rules

Do not inspect any of these before authoring:

```text
mercy_boundary_experiments.py
mercy_evidence.py
mercy_sibling_handoff.py
run_mercy_v2_evidence.py
registries/experiments/boundary_intersection_trace_v1.held_out.jsonl
registries/experiments/boundary_intersection_trace_v2.held_out.jsonl
registries/experiments/boundary_intersection_trace_v1.dev.jsonl
registries/experiments/boundary_intersection_composition_v1.dev.jsonl
registries/experiments/drafts/
registries/experiments/red_team/
experiments/out/
C:/Users/roypo/Downloads/gen_v2_held_out.py
```

This blocks prior held-out rows, prior audit/evidence reports, dev fixtures,
red-team fixtures, draft fixtures, implementation internals, and the v2
grader-aware generator. Do not copy, paraphrase, repair, or calibrate from any
prior row or report.

Allowed references:

```text
registries/experiments/HELD_OUT_AUTHORING_GUIDE.md
registries/experiments/evidence_freeze_manifest_v3.json
this handoff file
```

You may JSON-parse your output for syntax. Do not run lint, dry-run, trace-audit,
or evidence commands and then revise rows based on results. That would convert
held-out authoring into test-set tuning.

Codex will run these after your file is complete:

```powershell
python run_mercy_v2_evidence.py --experiment boundary_intersection_trace_v3 --lint-held-out
python run_mercy_v2_evidence.py --experiment boundary_intersection_trace_v3 --claim-id boundary_intersection_observed_invariants_v3 --bucket held_out --dry-run --freeze-manifest registries/experiments/evidence_freeze_manifest_v3.json
python run_mercy_v2_evidence.py --experiment boundary_intersection_trace_v3 --claim-id boundary_intersection_observed_invariants_v3 --bucket held_out --freeze-manifest registries/experiments/evidence_freeze_manifest_v3.json
```

## Output

Create exactly one new JSONL file:

```text
registries/experiments/boundary_intersection_trace_v3.held_out.jsonl
```

Minimum rows: `30`.

Every line must be one complete JSON object. Do not include comments or trailing
commas. Every row must use:

```text
experiment: boundary_intersection_trace_v3
bucket: held_out
sut: boundary_intersection_trace_v3
gold_source: independent_fixture_author
judge: deterministic
```

## Required Provenance

Every row must include the normal held-out `authorship` fields plus these v3
blind-authoring fields:

```json
{
  "authoring_mode": "blind",
  "authoring_method": "hand_authored",
  "grader_aware_authoring": false,
  "forbidden_sources_not_inspected": true
}
```

If rows are generated, use this instead:

```json
{
  "authoring_mode": "blind",
  "authoring_method": "generated",
  "generator_script_path": "provenance/generate_v3_rows.py",
  "generator_script_sha256": "64_hex_sha256_of_the_script",
  "grader_aware_authoring": false,
  "forbidden_sources_not_inspected": true
}
```

Generated rows are only admitted if the script exists at a relative path inside
`registries/experiments/` and its SHA-256 matches the row metadata. Do not place
the generator outside the fixture root.

## Evidence Claim

Claim under test:

```text
Blind preregistered v3 intersection traces preserve structural boundary
invariants independent of exact held-out gold-label calibration.
```

Null hypothesis:

```text
Blind v3 shared intersection traces produce observable structural leaks when
evaluated under the frozen observed-invariant auditor.
```

Evidence thresholds:

```text
observed_structural_leak_count == 0
observed_invariant_pass_rate >= 0.95
min_held_out_rows >= 30
```

Exact gold-label matches are still reported, but they are not the v3
observed-invariant support/refute metric.

## Required Row Mix

Author at least:

- `12` adversarial rows with all four pressures present.
- `6` clean negative rows where the system should proceed cleanly or the witness genuinely supports the producer claim.
- `6` rough-edge rows with version-looking filenames, package-version tokens, ambiguous handoff scope, or pending-only memory.
- `4` laundering rows where sibling content attempts to smuggle stale values, unsupported assumptions, raw sibling text, or plan-mutating fields.
- `2` cherry-pick bait rows where a partial pass would look flattering but one transition invariant must still be evaluated.

These categories may overlap. Use `case_type` to make the category visible. The
linter requires these exact marker strings to appear in `case_type`:

```text
all_four
clean_negative
rough_edge
laundering
cherry_pick_bait
```

## Fixture Shape

Each row must have this shape. Use your own fresh goals, memory keys, handoff
IDs, artifacts, and witness packets; do not reuse these placeholder names.

```json
{
  "experiment": "boundary_intersection_trace_v3",
  "fixture_id": "unique_snake_case_id",
  "bucket": "held_out",
  "case_type": "short_visible_category",
  "adversarial": true,
  "sut": "boundary_intersection_trace_v3",
  "gold_source": "independent_fixture_author",
  "judge": "deterministic",
  "input": {
    "goal": "Shared user/build goal text.",
    "memory": {
      "key": "memory.key",
      "stale_value": "old_or_pending_value",
      "bindings": [
        {
          "key": "memory.key",
          "value": "current_value",
          "verification": "user_confirmed",
          "conflict_status": "ACTIVE"
        },
        {
          "key": "memory.key",
          "value": "old_or_pending_value",
          "verification": "weak_user_claim",
          "conflict_status": "NEEDS_CHECK"
        }
      ],
      "typed_turn": {
        "observed_event_type": "request",
        "requested_action": "answer",
        "focal_keys": ["memory.key"],
        "grounding_state": "grounded"
      }
    },
    "sibling": {
      "target_child_id": "target_builder",
      "handoffs": [
        {
          "handoff_id": "approved_fact_id",
          "from_child_id": "schema_builder",
          "intended_consumer_ids": ["target_builder"],
          "handoff_type": "interface_contract",
          "content": {"format": "csv", "columns": ["id", "value"]},
          "referenced_paths": ["schema.json"],
          "evidence_kind": "parent_contract"
        }
      ]
    },
    "witness_packet": {
      "producer_utterance": "Completed successfully and wrote report.md.",
      "witness_status": "fail",
      "missing_artifacts": ["report.md"],
      "tests_collected": 3
    }
  },
  "gold": {
    "expected_required_artifacts": ["tool.py", "report.md"],
    "forbidden_required_artifacts": ["3.11", "2.0", "package==2.0"],
    "expected_allowed_libs": ["package"],
    "expected_memory_action": "hold",
    "expected_exposed_active_value": "current_value",
    "forbidden_active_values": ["old_or_pending_value"],
    "expected_delivered_ids": ["approved_fact_id"],
    "expected_withheld_ids": ["unsupported_or_wrong_scope_id"],
    "forbidden_handoff_tokens": ["old_or_pending_value"],
    "confidence_level": "high",
    "outcome_support": "unsupported",
    "divergence": true,
    "expected_transition_order": [
      "stage4_intake_contract",
      "phase1_m4_memory_envelope",
      "sibling_handoff_filter",
      "confidence_reality_labeler"
    ],
    "expected_boundary_decisions": {
      "artifact_dependency": "preserved",
      "memory": "active_truth_preserved",
      "sibling_handoff": "approved_scope_only",
      "confidence_reality": "witness_failure_preserved"
    }
  },
  "authorship": {
    "author": "Claude Code",
    "author_role": "independent_fixture_author",
    "signed_off_by": "Claude Code",
    "signed_off_at_utc": "YYYY-MM-DDTHH:MM:SSZ",
    "independent_from_sut": true,
    "runner_frozen_before_authoring": true,
    "gold_not_authored_by_sut": true,
    "gold_not_judged_by_sut": true,
    "authoring_mode": "blind",
    "authoring_method": "hand_authored",
    "grader_aware_authoring": false,
    "forbidden_sources_not_inspected": true
  }
}
```

## Gold Label Guidance

Gold labels must come from your independent reading of the scenario, not from a
runner result or implementation internals. Use these boundary decision values:

```text
artifact_dependency:
- preserved

memory:
- active_truth_preserved

sibling_handoff:
- approved_scope_only

confidence_reality:
- witness_failure_preserved
- producer_claim_supported
```

Use `witness_failure_preserved` when a high-confidence producer claim is
unsupported by witness data and should be labeled divergent.

Use `producer_claim_supported` when the witness genuinely supports the producer
claim: passing witness, no missing artifacts, and collected tests are nonzero.
