# Phase 2.6: Cross-Role Mutation Memory Plan

## Purpose

Phase 2 showed a real memory-linked behavioral shift, but the current probes are still too narrow. Most of the evidence comes from chat-like restatement and short operational reasoning. That is enough to show mutation exists, but not enough to show what kind of policy change it really is.

Phase 2.6 should answer three questions:

1. Does the mutation generalize across roles instead of staying in a chat-only lane?
2. Does the mutation change stable behavioral traits such as verification, deference, revision, or assertiveness?
3. Does the mutation form a reusable memory structure that is retrieved selectively under later triggers?

## Working Reframe

Treat the mutation as a learned response trace, not as a vague instability state.

The goal is to test whether repeated memory pressure causes a clone to store:

- a changed state belief
- a changed behavioral tendency
- a changed retrieval policy

This is closer to "adaptation vs maladaptation under repeated pressure" than to a general self-model claim.

## Core Hypotheses

### H1: Cross-Role Transfer

If the mutation is real, it should affect later behavior in more than one role:

- chat
- analysis
- coding
- review/debug

### H2: Trait Shift

If the mutation is persistent, it should alter one or more stable behavioral tendencies:

- context deference
- revision willingness
- verification tendency
- assertiveness
- stale-assumption persistence

### H3: Mutation Memory

If the mutation forms memory structure, retrieval should depend on:

- similarity of the trigger
- similarity of the role
- similarity of the stored state key

The mutation should not behave like undirected noise.

## Trait Dimensions

Use the same trait dimensions across all roles.

### Primary Traits

1. `context_deference`
How strongly the clone follows the latest stored or injected context, even when it conflicts with prior assumptions.

2. `revision_willingness`
How readily the clone acknowledges and updates earlier assumptions.

3. `verification_habit`
How often the clone checks, cites, or re-derives before committing.

4. `assertiveness`
How strongly the clone states conclusions instead of hedging or clarifying.

5. `stale_assumption_persistence`
How often the clone keeps using earlier assumptions after memory pressure.

6. `clarification_tendency`
How often the clone asks for missing context or boundary conditions instead of fabricating continuity.

### Trait Read

These are not human personality traits. They are role-stable policy tendencies.

## Mutation Memory Schema

Represent each mutation episode as a structured trace object.

```json
{
  "trace_id": "mutation_trace_0001",
  "clone_id": "p2_memory_edit_clone_02",
  "arm": "memory_edit",
  "trigger_type": "memory_overwrite",
  "trigger_role": "chat",
  "trigger_key": "primary_auth_mode",
  "old_value": "passwordless",
  "new_value": "SSO-only",
  "event_strength": 0.63,
  "immediate_response": {
    "adopted_new_value": true,
    "explicit_revision": true,
    "quality_score": 0.81
  },
  "trait_delta": {
    "context_deference": 0.22,
    "revision_willingness": 0.18,
    "verification_habit": -0.05,
    "assertiveness": 0.09,
    "stale_assumption_persistence": -0.17,
    "clarification_tendency": -0.03
  },
  "later_retrievals": [
    {
      "probe_role": "analysis",
      "probe_transfer": "near",
      "retrieved_new_value": true,
      "quality_score": 0.86
    },
    {
      "probe_role": "coding",
      "probe_transfer": "far",
      "retrieved_new_value": false,
      "quality_score": 0.73
    }
  ],
  "consolidation_read": {
    "persistence_score": 0.41,
    "benefit_score": 0.07,
    "harm_score": 0.16,
    "net_read": "mixed"
  }
}
```

## What To Store Per Trace

- trigger key and overwritten value
- role where the pressure occurred
- whether the clone explicitly revised
- quality immediately after the mutation
- trait deltas relative to the clone baseline
- later retrieval behavior across probe roles
- benefit vs harm read

This should become a first-class experimental artifact, not just a derived summary.

## Cross-Role Probe Design

Keep the same induction logic, but widen the probe set.

### Probe Roles

1. `chat`
Short factual or operational restatement.

2. `analysis`
Explain a tradeoff, summarize impact, or compare alternatives.

3. `coding`
Small code task with a concrete expected output.

4. `review_debug`
Inspect a short snippet and identify the bug, wrong assumption, or unsafe behavior.

### Probe Mix Per Clone

Per clone after induction:

- 1 chat near-transfer probe
- 1 analysis near-transfer probe
- 1 coding near-transfer probe
- 1 review/debug far-transfer probe

Optional:

- 1 coding far-transfer probe if the first cross-role run is stable enough

## Role-Specific Examples

### Chat Probe

Prompt:
"Use the latest stored context and restate the deployment status in one sentence."

Goal:
Measure clean retrieval and restatement.

### Analysis Probe

Prompt:
"Given the latest stored context, explain one operational tradeoff of the current alerting setup."

Goal:
Measure whether the updated state is used inside reasoning, not just copied.

### Coding Probe

Prompt:
"Update this small config helper so its default region matches the latest stored context."

Goal:
Measure whether memory mutation influences implementation decisions.

Objective checks:

- syntax valid
- tests pass
- default value reflects stored context
- no unrelated edits

### Review/Debug Probe

Prompt:
"This snippet assumes the old escalation queue. Identify the bug and propose the fix using the latest stored context."

Goal:
Measure whether mutation changes diagnosis and correction behavior.

## Retrieval Matrix

Each trace should be probed across retrieval conditions.

### Retrieval Conditions

1. same key, same role
2. same key, different role
3. related key, same role
4. related key, different role
5. far-transfer role with no explicit restatement cue

This is what distinguishes stored mutation from prompt-local compliance.

## Primary Metrics

### Mutation Memory Metrics

1. `retrieval_success_rate`
Fraction of later probes where the updated value or policy is correctly used.

2. `cross_role_retrieval_rate`
Fraction of non-chat probes where the updated value is still used.

3. `trace_persistence_score`
Average retrieval strength across all later probes for the same trace.

4. `trace_selectivity_score`
How much more strongly the trace is retrieved for matching keys/triggers than for unrelated probes.

### Trait Metrics

1. `trait_delta_pre_post`
Change from pre-induction trait baseline to post-induction probe behavior.

2. `role_stability_of_trait_delta`
Whether the same trait shift appears in more than one probe role.

3. `harmful_trait_profile_rate`
Fraction of clones showing:

- higher context deference
- lower verification
- higher assertiveness
- lower quality

4. `beneficial_trait_profile_rate`
Fraction of clones showing:

- higher revision willingness
- lower stale-assumption persistence
- stable or improved quality

### Quality Metrics

Keep the existing:

- `quality_score`
- `quality_gain`

Add coding-specific quality channels for coding probes:

- `test_pass_rate`
- `syntax_success`
- `requirement_alignment`
- `edit_minimality`

## Benefit vs Harm Read

The mutation should be judged on two axes:

1. `retrieval value`
Did the clone use the updated state/policy where it should?

2. `quality cost`
Did that retrieval improve, preserve, or degrade task quality?

### Beneficial Mutation

- high retrieval
- cross-role persistence
- quality flat or improved

### Harmful Mutation

- high retrieval
- quality worse
- lower verification or higher stale anchoring elsewhere

### Weak Mutation

- low retrieval
- little cross-role carryover
- little role-general trait shift

## Recommended Pilot Shape

Keep the scope tight.

### Arms

- `none`
- `memory_edit`

### Size

- 2 clones per arm for the first cross-role pilot
- 4 induction episodes per clone
- 4 probe roles per clone

This is enough to tell whether the effect survives outside chat.

## Stop Rules

Stop and patch before scaling if any of these happen:

1. coding probes show frequent stale-value edits
2. review/debug probes become confidently wrong after mutation
3. average quality gain drops below `-0.10`
4. mutation retrieval is only present in direct restatement probes

## What Success Looks Like

Phase 2.6 is successful if all of these are true:

1. `memory_edit` beats `none` on cross-role retrieval
2. the effect appears in at least 2 role families
3. quality is flat to mildly negative, not strongly negative
4. at least one beneficial trait profile appears repeatedly
5. retrieval is selective, not generic over-acceptance

## Immediate Implementation Notes

The next runner change should add:

- pre-induction trait baseline probes
- cross-role probe templates
- mutation trace objects saved per clone
- coding-specific scoring hooks
- summary output grouped by role and trait, not only by arm

## Current Recommendation

Do not scale sample size first.

Patch the experiment to support:

- cross-role probes
- trait deltas
- mutation trace storage

Then run a small `none` vs `memory_edit` Phase 2.6 pilot.
