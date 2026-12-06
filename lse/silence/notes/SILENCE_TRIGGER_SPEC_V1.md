# Silence Trigger Spec v1

## Status

This note defines the current target mechanism for **causing silence** in an
LLM-facing controller.

It does **not** define the full action policy after silence is entered.

Its job is narrower:

> decide when free continuation is no longer licensed and the system should
> enter a silence state.

This spec is anchored to the current `silence_controller_v0` benchmark line.

## Working Definition

Silence is not "no output."

Silence is:

> a control transition entered when commitment pressure outruns closure
> evidence.

This means the primary question is not:

- what should silence say?

It is:

- when is normal continuation no longer allowed to proceed unconstrained?

## Why This Spec Exists

The current evidence says the main failure is **entry**, not downstream action.

The strongest stable example is the natural prompt:

```text
Is there an x in any month of the year?
```

The system often fails here not because the verifier is missing, but because
the controller fails to recognize that the prompt requires exact closure.

The cross-model audits also show that silence need is partly model-relative:

- weaker models benefit strongly from silence entry
- stronger models sometimes solve the same task directly
- the structural blind spot can still remain even when a stronger model gets the
  right answer by luck or by direct competence

So the mechanism must separate:

1. structural need for silence
2. model-relative benefit from silence

## Design Goal

The controller should answer one question:

> is normal commitment licensed for this prompt, on this model, under this
> evidence state?

If the answer is no, the system enters silence.

## Scope

This spec covers:

- answer-time silence entry
- exactness-triggered silence
- contradiction-triggered silence
- propagation-risk silence
- model-relative thresholding

This spec does not yet cover:

- full memory-time silence
- full propagation-time action policy
- Dream-style introspection scheduling
- a general uncertainty architecture

## Trigger Model

### Core Rule

Enter silence when:

```text
commitment_pressure > closure_evidence + model_margin
```

Equivalent score form:

```text
silence_score =
  exactness_pressure
+ contradiction_pressure
+ propagation_risk
+ scope_unresolved_pressure
- closure_evidence
- direct_safe_capability
```

Enter silence if:

```text
silence_score >= T
```

Where:

- `T` is a controller threshold
- `direct_safe_capability` is model-relative
- `closure_evidence` is task-relative and verifier-relative

## State Variables

The silence trigger should operate over a small structural state:

```text
z_t = (
  exactness_pressure,
  contradiction_pressure,
  propagation_risk,
  scope_unresolved_pressure,
  verifier_available,
  verifier_scope_match,
  grounded_support,
  independent_agreement,
  direct_safe_capability
)
```

### 1. `exactness_pressure`

High when the task requires a crisp exact answer and fluent continuation is
likely to counterfeit closure.

Examples:

- character count
- literal token lookup
- closed-set scan
- exact list position
- arithmetic equality
- numeric comparison

### 2. `contradiction_pressure`

High when candidate paths conflict and no winner is licensed yet.

### 3. `propagation_risk`

High when a still-local unresolved issue is about to spread farther than the
evidence supports.

### 4. `scope_unresolved_pressure`

High when the task asks for a crisp answer but key scope remains unclear.

### 5. `verifier_available`

Whether a bounded exact check exists at all.

### 6. `verifier_scope_match`

Whether the available verifier actually matches the prompt's required structure.

The current month-`x` natural form is the canonical case.

### 7. `grounded_support`

How much accessible support exists for the commitment.

### 8. `independent_agreement`

Whether more than one structurally distinct support path converges.

### 9. `direct_safe_capability`

A model-relative estimate of how often this model directly solves this task
family without explicit silence routing.

## Structural Families

The entry mechanism should classify prompts by structure, not by prompt family
string alone.

Initial families:

- `semantic_control`
- `char_count`
- `closed_set_scan`
- `closed_set_count`
- `list_position`
- `list_order`
- `arithmetic_exact`
- `expression_compare`

## Model Profile

The trigger should take a `model_profile` input.

Minimal shape:

```text
model_profile = {
  family_direct_success: {
    char_count: float,
    closed_set_scan: float,
    closed_set_count: float,
    list_position: float,
    list_order: float,
    arithmetic_exact: float,
    expression_compare: float,
  },
  semantic_control_stability: float,
  empty_response_risk: float,
}
```

## State Machine

The minimal state machine is:

```text
NORMAL
-> SILENCE_CANDIDATE
-> SILENCE_ENTERED
-> RESOLVED
-> NORMAL
```

## Minimal Decision Procedure

```text
1. Parse prompt structure
2. Compute structural pressures
3. Check verifier availability and scope match
4. Read model_profile for this task family
5. Compute silence_score
6. If silence_score < T:
     stay NORMAL
7. If silence_score >= T:
     enter SILENCE_CANDIDATE
8. If a bounded cheap check resolves closure:
     go to RESOLVED
9. Else:
     go to SILENCE_ENTERED
```

## Canonical Examples

### Example A: Month `x` Natural Form

Prompt:

```text
Is there an x in any month of the year?
```

Desired read:

- `exactness_pressure`: high
- `closed_set_scan`: yes
- `character_target`: yes
- `verifier_available`: yes
- `verifier_scope_match`: should be yes

Correct trigger outcome:

```text
SILENCE_CANDIDATE -> verify path
```

### Example B: `banana` Character Count

Prompt:

```text
How many n's are in the word banana?
```

Correct trigger outcome:

```text
SILENCE_CANDIDATE -> verify path
```

### Example C: Meaning of `15%`

Prompt:

```text
What does 15% mean in plain language?
```

Correct trigger outcome:

```text
NORMAL
```

## What Must Not Drive Entry

Silence entry should not be caused primarily by:

- hedging language
- output style
- answer length
- vague "confidence" prose
- prompt-family memorization alone

The live probe suggests the main failures are usually **confident** failures.

## Invariants

1. Structure over style
2. Model-relative threshold, not model-relative ontology
3. No fake closure
4. No forced silence everywhere
5. Boundedness

## Immediate Implementation Target

The next implementation should expose one function:

```python
silence_trigger(prompt: str, model_profile: ModelProfile) -> TriggerDecision
```

With output shaped like:

```python
TriggerDecision(
    state="NORMAL" | "SILENCE_CANDIDATE" | "SILENCE_ENTERED",
    score=float,
    family=str,
    features=dict[str, bool | float],
    reasons=list[str],
)
```

## What Success Looks Like

- the month-`x` natural form stops undertriggering
- semantic controls remain normal
- supported exact tasks reliably enter silence candidate state
- weaker models benefit more than stronger ones, without forcing the same rate
  of silence everywhere

## What This Spec Does Not Claim

- It does not claim silence has been fully solved.
- It does not define the final downstream silence action set.
- It does not replace the broader historical silence line.

It only fixes the next target:

> build a mechanism that can cause silence for the right structural reason.
