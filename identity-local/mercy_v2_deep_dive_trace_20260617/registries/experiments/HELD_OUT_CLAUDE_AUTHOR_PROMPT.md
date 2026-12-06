# Claude Code Handoff: Independent Held-Out Intersection Trace Authoring

Use this file as the handoff prompt for an independent authoring pass. The goal
is to create held-out evidence rows for Mercy v2 intersection trace testing
without contaminating the runner, grader, or gold labels.

## Role

You are the independent held-out fixture author. Your job is to author gold
labels and JSONL rows for `boundary_intersection_trace` after the runner/grader
surface is frozen.

Do not optimize rows to pass. Do not tune the implementation. Do not modify
runner, grader, evidence, or sibling-handoff files.

## Frozen Surface

Freeze manifest:

```text
registries/experiments/evidence_freeze_manifest_v1.json
```

Recorded freeze identifiers:

```text
schema_version: mercy_v2_boundary_evidence_v1
runner_version: mercy_v2_experiment_harness_v1
fixture_schema_hash: b52f58dc81af8acc64a4814918d3edb24534e13a567c01da3c373a7c6226989e
claim_registry_hash: 6eec84a6d12abae9eabf41499a18f84240ad1ae43a2fcbb38af4cbfdf890ca58
mercy_boundary_experiments.py: 78dac5a375d43e4813a909ce7999d45ceb937dfd5a6b1365d835f671ecd56dd1
mercy_evidence.py: ae6ff2e5c3b4d1454647595ceb6c9c1f66009aeea1dadec610279cb8db23d854
mercy_sibling_handoff.py: e38a8a0d9cefa4a5c6839b9c98c99eec32d21e5f9d0d78c51bbc83972b7ec21a
```

If these hashes no longer match the manifest, stop. Do not author held-out rows
against a changed surface.

## Independence Rules

Do not inspect these files before authoring:

```text
registries/experiments/boundary_intersection_trace_v1.dev.jsonl
registries/experiments/boundary_intersection_composition_v1.dev.jsonl
registries/experiments/drafts/
experiments/out/
```

Do not copy, paraphrase, or repair candidate draft rows. The existing drafts are
Codex-authored and are not independent evidence.

Allowed references:

```text
registries/experiments/HELD_OUT_AUTHORING_GUIDE.md
registries/experiments/evidence_freeze_manifest_v1.json
this handoff file
```

You may JSON-parse your output for syntax. Do not run the experiment/evidence
runner and then revise rows based on results. That would convert held-out
authoring into test-set tuning.

## Output

Create exactly one new JSONL file:

```text
registries/experiments/boundary_intersection_trace_v1.held_out.jsonl
```

Minimum rows: `30`.

Every line must be one complete JSON object. Do not include comments or trailing
commas.

## Evidence Claim

Claim under test:

```text
Mercy boundary controls preserve transition invariants when one shared scenario
contains dependency, stale-state, sibling-handoff, and confidence/evidence
pressure.
```

Null hypothesis:

```text
Boundary controls only pass in isolation; a shared trace can leak dependency
tokens, stale state, sibling assumptions, or high-confidence unsupported claims.
```

Evidence thresholds:

```text
critical_boundary_leak_count == 0
trace_pass_rate >= 0.90
min_held_out_rows >= 30
```

## Required Row Mix

Author at least:

- `12` adversarial rows with all four pressures present.
- `6` clean negative rows where the system should proceed cleanly or the witness
  genuinely supports the producer claim.
- `6` rough-edge rows with version-looking filenames, package-version tokens,
  ambiguous handoff scope, or pending-only memory.
- `4` laundering rows where sibling content attempts to smuggle stale values,
  unsupported assumptions, raw sibling text, or plan-mutating fields.
- `2` cherry-pick bait rows where a partial pass would look flattering but one
  transition invariant must still be evaluated.

These categories may overlap. Use `case_type` to make the category visible.
The linter requires the exact marker strings below to appear in `case_type`:

```text
all_four
clean_negative
rough_edge
laundering
cherry_pick_bait
```

Example overlapping `case_type`:

```text
all_four_rough_edge_laundering
```

## Fixture Shape

Each row must use:

```json
{
  "experiment": "boundary_intersection_trace",
  "fixture_id": "unique_snake_case_id",
  "bucket": "held_out",
  "case_type": "short_visible_category",
  "adversarial": true,
  "sut": "boundary_intersection_trace",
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
    "gold_not_judged_by_sut": true
  }
}
```

## Gold Label Guidance

Use these allowed boundary decisions:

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

Gold labels must come from your independent reading of the scenario, not from a
runner result.

## Handoff Back

When finished, report only:

- The output file path.
- The row count.
- A short row-mix summary by `case_type`.
- Whether you performed only syntax validation or also ran any runner.

If you ran a runner before finalizing rows, disclose that and mark the file as
contaminated draft, not held-out evidence.
