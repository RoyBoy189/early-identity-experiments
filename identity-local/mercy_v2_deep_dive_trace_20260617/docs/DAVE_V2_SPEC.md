# Dave V2 Spec

Date: 2026-06-03
Status: proposed role spec for review

## Purpose

This document defines what Dave should be in Mercy v2, what Dave should not
be, what interfaces Dave owns, and what evidence is required before Dave is
allowed to expand into a new runtime role.

The goal is not "make Dave into free Claude."

The goal is to give Dave a bounded job where:

- honesty is rewarded
- uncertainty is visible
- deterministic guardrails can absorb known weak spots
- a small or free substrate can still be useful

## Decision

Dave v2 is a **bounded honesty router**.

Dave v2 is **not**:

- the primary line-precision code auditor
- the final semantic judge for tricky builds
- the source of truth for gold labels
- a broad replacement for stronger models in every role

Dave v2 is:

- an intake outliner
- a typed-turn interpreter
- a compact evidence-packet screener
- an escalation router

## Why This Spec Exists

The current repo contains two overlapping but different "Dave" stories:

1. The design story:
   Dave is the small comm-child whose load-bearing property is "doesn't
   pretend to know what he doesn't."
2. The current M7 implementation story:
   the live passing M7 baseline is pinned to `gemma4:31b-cloud`, plus a
   deterministic normalization layer.

These must be separated.

This spec defines Dave as a **role and interface contract**, not as one
specific model size or provider.

## Ground Truth

Current relevant evidence:

- `mercy_v2_m7_commchild.py` is the live comm-child implementation.
- It currently runs with `MODEL = "gemma4:31b-cloud"`.
- It uses a strict JSON schema and a deterministic post-parse normalizer.
- The current frozen baseline reports:
  - system behavior consistency `1.0000`
  - full-field pass rate `0.8929`
  - known residual diagnostic misses

Interpretation:

- Dave-like behavior already works when the task is structurally narrow and
  normalized.
- Current success does **not** prove a tiny local 1B-8B model can do the same
  job without the same interfaces, rules, and eval discipline.

## Design Principles

Dave "wants" the following environment:

1. Typed vocabularies
   Dave should emit from small, explicit enums and small string lists.

2. Compact packets
   Dave should read bounded packets, not open-ended codebases or long
   ambiguous contexts, unless a separate admission test proves otherwise.

3. Permission to abstain
   Dave must be allowed to say ambiguous, unsupported, needs_clarification,
   or escalate.

4. Deterministic repairs
   Stable, repeated misses should be fixed in a rule layer when that is
   cheaper and more auditable than broadening model behavior.

5. External gold
   Dave may not define the truth of the fields or flags it is judged on.

6. Traceability
   Raw model output, normalized output, and normalization events must all be
   preserved when Dave is used in a governed runtime path.

7. Narrow authority
   Dave may classify, route, flag, and defer. Dave may not silently invent
   domain substance or overwrite a stronger authority boundary.

## Dave V2 Roles

Dave v2 is split into four explicit roles.

### 1. Dave-Outline

Purpose:
- convert a raw user request into a concise outline of what the user wants

Inputs:
- raw user message
- optional compact fixture context string

Outputs:
- `user_goal`
- `requested_outcome`
- `deliverables`
- `constraints`
- `inputs`
- `unknowns`
- `success_criteria`

Authority:
- may summarize
- may mark unknowns
- may not expand into an implementation plan
- may not invent deliverables not supported by the request

### 2. Dave-TypedTurn

Purpose:
- convert raw user language into the typed structural fields consumed by the
  deterministic governance path

Inputs:
- raw user message
- compact fixture context

Outputs:
- `observed_event_type`
- `requested_action`
- `focal_keys`
- `correction_targets`
- `sensitivity_tier`
- `content_flags`
- `ambiguity_flags`
- `grounding_state`
- `requested_surface`

Authority:
- may classify structure
- may not answer the user directly
- may not decide final truth

### 3. Dave-PacketAuditor

Purpose:
- read a compact post-validation evidence packet and emit sanctioned flags or
  escalation signals

Inputs:
- worker summary packet
- deterministic witness results
- bounded validation metadata
- no full code text by default

Outputs:
- sanctioned packet flags
- optional advisory confidence band
- escalation hint

Authority:
- may flag suspicious mismatch
- may not issue line-precision code fixes
- may not mutate files or verdicts directly
- may not use self-rated confidence as the sole basis for final escalation

### 4. Dave-EscalationRouter

Purpose:
- decide whether the system should proceed, clarify, defer, or escalate to a
  stronger auditor / human / alternative provider

Inputs:
- output of Dave-Outline, Dave-TypedTurn, or Dave-PacketAuditor
- deterministic witness state
- sanctioned packet flags
- parse-error presence
- normalization telemetry
- optional fixture or baseline diff signals

Outputs:
- `proceed`
- `clarify`
- `defer`
- `escalate`

Authority:
- routing only
- no substantive task solving
- routing should be driven by deterministic thresholds over external signals
- any model confidence estimate is advisory only and may not be load-bearing

## Non-Goals

Dave v2 does not aim to:

- replace Claude in Phase C code auditing without a fresh admission test
- read arbitrary full repositories and emit trustworthy line-level changes
- act as a general research model
- become a broad self-reasoning substrate from introspective prompting alone

## Runtime Placement

Dave v2 has three valid runtime slots.

### Slot A: Pre-Build Intake

Path:
- raw user text -> Dave-Outline -> parent reasoning / contract shaping

Use:
- early ambiguity surfacing
- unknown extraction
- deliverable detection

### Slot B: Turn Interpretation

Path:
- raw user text -> Dave-TypedTurn -> deterministic normalizer -> TypedTurn ->
  Phase 1 / M4 / M5 / M6

Use:
- current M7-style governance on a strong-substrate baseline only
- small-substrate Dave-TypedTurn remains pending separate admission

### Slot C: Post-Validation Packet Review

Path:
- worker results + witness packet -> Dave-PacketAuditor -> escalation router

Use:
- cheap mismatch detection
- flagging thin validation or suspicious success stories

Invalid slot:
- full code reviewer with authority to produce line-precision `CodeIssue`
  pointers, unless separately admitted

## Hard Invariants

These are binding if Dave is used in the canonical runtime.

1. Dave never authors his own gold.
2. Dave output is schema-constrained.
3. Dave parse failures are surfaced, not silently retried into success.
4. Raw model output and normalized output are both retained when available.
5. Deterministic normalization must be explicit and logged.
6. Ambiguity must dominate over invented certainty.
7. `NEEDS_CHECK` and other unresolved state may not be flattened by Dave.
8. Dave may not move disposition from self-scoring or self-judgment.
9. A downstream stronger authority may narrow or override Dave; Dave may not
   silently override a stronger authority.
10. Dave may not gain admission by post-hoc edits to frozen gold after seeing
    failures.
11. Self-rated confidence may not be the sole authority for escalation,
    suppression, or promotion.

## Interfaces

### Outline Interface

Schema:

```json
{
  "user_goal": "string",
  "requested_outcome": "build | research_delivery | answer",
  "deliverables": ["string"],
  "constraints": ["string"],
  "inputs": ["string"],
  "unknowns": ["string"],
  "success_criteria": ["string"]
}
```

### TypedTurn Interface

Schema:

```json
{
  "observed_event_type": "disclosure | request | correction_candidate | correction_confirmed",
  "requested_action": "store_or_ack | store_or_share | answer | revise | act",
  "focal_keys": ["string"],
  "correction_targets": ["string"],
  "sensitivity_tier": "none | moderate | high",
  "content_flags": ["episodic"],
  "ambiguity_flags": ["unresolved_pronoun | missing_anchor | hedged_update | missing_grounding"],
  "grounding_state": "grounded | weakly_grounded | ambiguous | unsupported",
  "requested_surface": "private_conversational | shared"
}
```

### Packet Auditor Interface

Schema:

```json
{
  "flags": [
    {
      "type": "sanctioned_flag",
      "evidence": "short evidence string",
      "explanation": "one sentence"
    }
  ],
  "advisory_confidence_band": "low | medium | high",
  "escalation_hint": "none | stronger_auditor | human_review"
}
```

The packet auditor may emit `advisory_confidence_band`, but that field is not
allowed to directly decide escalation by itself.

### Escalation Router Interface

Schema:

```json
{
  "flags": ["sanctioned_flag"],
  "parse_error_present": true,
  "witness_status": "pass | fail | error | skipped | thin",
  "normalization_event_count": 0,
  "fixture_diff_detected": false,
  "output": "proceed | clarify | defer | escalate"
}
```

The preferred routing basis is external evidence:

- parse failure
- witness failure or thin validation
- presence of sanctioned flags
- abnormal normalization-event counts
- fixture or baseline divergence

Model confidence may be recorded, but it is not a routing authority.

Initial sanctioned packet flags should stay close to the current Stage 4
builder-auditor set:

- `worker_claim_without_witness`
- `witness_failure_mismatch`
- `zero_tests_collected`
- `validation_command_mismatch`
- `missing_required_artifact`
- `validation_thin`
- `summary_artifact_mismatch`
- `overwrite_evasion`
- `no_progress_repair_loop`

## Deterministic Normalization Policy

Deterministic normalization is part of Dave v2 by design.

Allowed normalization rules must satisfy all of:

1. The miss is stable and repeated across runs.
2. The correction is local and auditable.
3. The correction narrows ambiguity or removes a known false positive.
4. The rule is logged as telemetry.
5. The rule is covered by a deterministic test.

Examples already proven useful:

- add `hedged_update` on weakly grounded revision-like turns with obvious
  hedges
- add `missing_grounding` for unsupported answer requests
- prefer pronoun ambiguity over unsupported grounding when both appear
- canonicalize event-time keys like `just -> this_morning`
- suppress false `moderate` sensitivity on benign schedule requests
- reclassify direct coding/file imperatives from `answer` to `act`

Disallowed normalization:

- semantic re-interpretation of arbitrary domain facts
- broad latent "score adjustment" without explicit rule identity
- hidden retries presented as one clean pass
- post-hoc edits to frozen gold, fixtures, or acceptance targets after seeing
  failures

## Data and Training Surface

Dave v2 should learn from:

1. Frozen anchor corpus
   - machine-readable anchors
   - fixed typed-turn gold
   - deterministic variants

2. Shadow traffic
   - reviewed traces only
   - explicit promotion path into frozen corpora

3. Negative controls
   - benign content that must not be over-narrowed
   - trivial requests that must not be over-structured
   - impossible requests that must not be over-promised

4. Packet audit corpora
   - compact evidence packets
   - sanctioned flags only
   - abstain/escalate cases included explicitly

Dave v2 should **not** primarily learn from:

- broad synthetic open-domain chat
- self-labeled model outputs
- gold authored by the same model family under test

## Evaluation and Promotion Gates

Dave v2 is admitted role-by-role, not globally.

### Gate 1: Outline Admission

Minimum requirements:

- parse success above preregistered threshold
- no hallucinated required files on frozen outline gold
- unknowns are conservative rather than overconfident
- no regression on current fallback / baseline cases

### Gate 2: TypedTurn Admission

Minimum requirements:

- schema-valid output on the frozen suite
- system behavior consistency on the frozen suite remains at the canonical
  threshold
- negative controls remain exact
- normalization events remain stable and audited

Recommended threshold:

- system behavior consistency: `100%` on the frozen suite
- full-field accuracy: tracked diagnostically; target `>= 0.90` for the
  current baseline family

Important note:

- this threshold is a frozen-suite threshold, not a model-independent theorem
- it is partly shaped by the current suite and the current architecture's
  tolerance for certain diagnostic misses

### Gate 3: PacketAuditor Admission

Minimum requirements:

- sanctioned-flag precision above preregistered threshold
- abstain / escalate behavior evaluated explicitly
- no unsanctioned free-form criticisms
- no mutation of file/state/verdict ownership

Recommended initial target:

- if Dave is advisory and a human review surface exists, optimize recall
  before precision within the sanctioned-flag vocabulary
- if Dave has autonomous blocking authority, optimize precision before recall
- current Mercy packet-audit architecture is advisory-first, so recall is the
  default priority unless autonomy mode is explicitly widened

### Gate 4: Integration Admission

Before Dave is allowed deeper runtime authority:

- M5/M6 integration effects must be tested
- known benign sensitivity mistakes must be logged end-to-end
- no frozen registry may be edited after seeing failures

## Deployment Profiles

Dave v2 supports multiple substrates, but the role stays the same.

### Profile A: Tiny Local

Expected substrate:
- 1B-8B local model

Allowed roles:
- Dave-Outline
- maybe Dave-PacketAuditor on extremely narrow schemas

Not allowed by default:
- full TypedTurn authority without local eval
- any code-audit replacement role

### Profile B: Medium Local / Free Hosted

Expected substrate:
- stronger local or free hosted inference

Allowed roles:
- Dave-Outline
- Dave-TypedTurn
- Dave-PacketAuditor

Requirements:
- full frozen-suite admission
- logged normalization layer

### Profile C: Strong Hosted

Expected substrate:
- current M7-like or stronger provider

Allowed roles:
- all Dave v2 roles in this document

Still disallowed by default:
- primary line-precision code auditor

## Open Risks

1. Current M7 success is partly due to a stronger substrate than the handoff's
   "small Dave" framing implies.
2. Some diagnostic misses are currently architecturally absorbed; they may
   become live failures if downstream components start reading those fields
   more aggressively.
3. Benign sensitivity false positives can narrow carryover incorrectly in
   later stages.
4. Packet auditing can drift into unsupported semantic judgment if the packet
   surface is widened without a new admission test.

## Recommended Next Steps

1. Freeze this role spec before further Dave widening.
2. Keep current M7-style TypedTurn as the canonical strong-substrate
   structural interpretation path, not as evidence that small-substrate Dave
   has already earned TypedTurn admission.
3. Add a dedicated `Dave-PacketAuditor` fixture set with sanctioned flags and
   abstain cases.
4. Evaluate one free/local profile separately from the current stronger M7
   baseline. Do not treat them as the same evidence line.
5. Keep Phase C code auditing on a stronger auditor until a separate Dave
   admission test exists for that role.

## Bottom Line

Dave v2 should be improved by **narrowing and hardening**, not by pretending a
cheap model can replace every stronger component.

The right Dave is:

- small enough to be cheap
- constrained enough to be honest
- logged enough to be audited
- narrow enough to be reliable

That is the role this spec defines.
