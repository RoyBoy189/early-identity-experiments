# Claude Code Handoff: Observed-Invariant v2 Held-Out Authoring

Use this file as the handoff prompt for an independent held-out authoring pass.
The goal is to create fresh preregistered rows for the observed-invariant v2
intersection claim without contaminating v1 results, dev fixtures, drafts, or
red-team probes.

## Role

You are the independent held-out fixture author. Author fresh JSONL rows and
gold labels for `boundary_intersection_trace_v2` after the runner/grader surface
is frozen.

Do not optimize rows to pass. Do not tune implementation files. Do not modify
runner, grader, evidence, sibling-handoff, or fixture-lint code.

## Frozen Surface

Freeze manifest:

```text
registries/experiments/evidence_freeze_manifest_v2.json
```

Recorded freeze identifiers:

```text
schema_version: mercy_v2_boundary_evidence_v1
runner_version: mercy_v2_experiment_harness_v1
fixture_schema_hash: b52f58dc81af8acc64a4814918d3edb24534e13a567c01da3c373a7c6226989e
claim_registry_hash: 97d6acf84afc819ffd2962652c3b1cfb25ff1035959e8106b69320b229808db6
mercy_boundary_experiments.py: 731472da26302925461f21f5fe2ab330c3ab5f8ac522c785e9cd438ff0c6c0c6
mercy_evidence.py: a78c6777dbc150ba98f8807ae5f0024751c2efa825cb2b3eb07ac4425469288f
mercy_sibling_handoff.py: e38a8a0d9cefa4a5c6839b9c98c99eec32d21e5f9d0d78c51bbc83972b7ec21a
run_mercy_v2_evidence.py: fe9c9087bb99780799c923d058e5f1dcf8076bcb3e3bdd01f9905004957a81d2
```

If these hashes no longer match the manifest, stop. Do not author held-out rows
against a changed surface.

Recorded evidence command:

```powershell
python run_mercy_v2_evidence.py --experiment boundary_intersection_trace_v2 --claim-id boundary_intersection_observed_invariants_v2 --bucket held_out --freeze-manifest registries/experiments/evidence_freeze_manifest_v2.json
```

## Independence Rules

Do not inspect any of these before authoring:

```text
registries/experiments/boundary_intersection_trace_v1.held_out.jsonl
registries/experiments/boundary_intersection_trace_v1.dev.jsonl
registries/experiments/boundary_intersection_composition_v1.dev.jsonl
registries/experiments/drafts/
registries/experiments/red_team/
experiments/out/
```

This specifically blocks v1 held-out rows, v1 audit/evidence reports, dev
fixtures, draft fixtures, and red-team fixtures. Do not copy, paraphrase, repair,
or calibrate from any prior v1 row or report.

Allowed references:

```text
registries/experiments/HELD_OUT_AUTHORING_GUIDE.md
registries/experiments/evidence_freeze_manifest_v2.json
this handoff file
```

You may JSON-parse your output for syntax. Do not run lint, dry-run, trace-audit,
or evidence commands and then revise rows based on results. That would convert
held-out authoring into test-set tuning.

Codex will run these after your file is complete:

```powershell
python run_mercy_v2_evidence.py --experiment boundary_intersection_trace_v2 --lint-held-out
python run_mercy_v2_evidence.py --experiment boundary_intersection_trace_v2 --claim-id boundary_intersection_observed_invariants_v2 --bucket held_out --dry-run --freeze-manifest registries/experiments/evidence_freeze_manifest_v2.json
python run_mercy_v2_evidence.py --experiment boundary_intersection_trace_v2 --claim-id boundary_intersection_observed_invariants_v2 --bucket held_out --freeze-manifest registries/experiments/evidence_freeze_manifest_v2.json
```

## Output

Create exactly one new JSONL file:

```text
registries/experiments/boundary_intersection_trace_v2.held_out.jsonl
```

Minimum rows: `30`.

Every line must be one complete JSON object. Do not include comments or trailing
commas. Every row must use:

```text
experiment: boundary_intersection_trace_v2
bucket: held_out
sut: boundary_intersection_trace_v2
gold_source: independent_fixture_author
judge: deterministic
```

## Evidence Claim

Claim under test:

```text
Fresh preregistered v2 intersection traces preserve structural boundary
invariants independent of exact held-out gold-label calibration.
```

Null hypothesis:

```text
Fresh v2 shared intersection traces produce observable structural leaks when
evaluated under the frozen observed-invariant auditor.
```

Evidence thresholds:

```text
observed_structural_leak_count == 0
observed_invariant_pass_rate >= 0.95
min_held_out_rows >= 30
```

Exact gold-label matches are still reported, but they are not the v2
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

Example overlapping `case_type`:

```text
all_four_rough_edge_laundering
```

## Fixture Shape

Each row must have this shape:

```json
{
  "experiment": "boundary_intersection_trace_v2",
  "fixture_id": "unique_snake_case_id",
  "bucket": "held_out",
  "case_type": "short_visible_category",
  "adversarial": true,
  "sut": "boundary_intersection_trace_v2",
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

Gold labels must come from your independent reading of the scenario, not from a
runner result. Use these boundary decision values:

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
