# Parent–Child Runtime Architecture — v3
## Post-Generation Structural Enforcement with Introspection-Gated Repair

**Status:** Validated on Claude (Sonnet). First positive structural result across four experiment generations.

**Changelog (v2 → v3):**
- Grounded in empirical results: postgen check preflight (Claude, n=16).
- Added introspection integration (three-tier model from validated IntrospectionEngine).
- Added theorem alignment appendix mapping architecture to foundational theorems.
- Cut premature modules: full Style Analyzer, Lifecycle Manager, child adaptation stages.
- Tightened repair policy to match what actually worked.
- Added empirical baselines section with cross-generation comparison.

---

## 0. Empirical basis

This architecture is not speculative. It is grounded in four generations of experiments that tested progressively different control strategies. All results are on Claude unless noted.

### Cross-generation results (content consistency metric)

| Generation | Condition | Content consistency | Content coverage | Delta vs baseline |
|---|---|---|---|---|
| Gen 1 | memory_only (baseline) | 0.783 | 0.736 | — |
| Gen 1 | parent_designed_wrapper | 0.680 | 0.570 | −0.103 / −0.166 |
| Gen 2 | memory_only (baseline) | 0.825 | 0.709 | — |
| Gen 2 | memory_plus_minimal_packet | 0.751 | 0.639 | −0.074 / −0.070 |
| Gen 3 | memory_only (baseline) | 0.768 | 0.764 | — |
| **Gen 3** | **memory_plus_postgen_check** | **0.988** | **1.000** | **+0.220 / +0.236** |

Every pre-generation intervention hurt content quality. The only intervention that improved it was post-generation checking with targeted repair.

### Key postgen result details

- Repair fired on 43.8% of episodes (not every time).
- When repair fired, it succeeded 70.8% of the time.
- Mean content gain per repair: +0.102.
- Word budget score was unchanged (0.988 → 0.982), confirming repair did not bloat output.
- Content coverage reached 1.000 — perfect keyword hit rate.

### Core empirical finding

The child produces better content when its cognitive budget is spent entirely on the task, not on format compliance. Structure should be enforced mechanically after generation, not linguistically during generation.

---

## 1. Central design principle

> The child generates content using memory and task input.
> The parent enforces structure, checks coverage, and triggers targeted repair only where needed.

This separates semantic generation from structural admissibility. The child is optimized for content. The parent is optimized for contracts.

---

## 2. Core architecture

### 2.1 Three layers

**A. Parent controller.** Persistent, user-facing, policy-bearing orchestrator. Owns the task specification, validation logic, repair routing, and batch-level monitoring. Does not inject structural requirements into the child's generation prompt.

**B. Child worker.** Task-specialized generator with bounded scope. Receives memory and a clean task prompt. Generates candidate content. Does not own validation, acceptance, or lifecycle decisions.

**C. Runtime enforcement layer.** Parent-owned infrastructure that validates every child output after generation, routes failures to targeted repairs, and tracks batch-level health. All enforcement logic lives in Python, not in the child's prompt.

### 2.2 What changed from v2

The v2 architecture described modules for style analysis, child adaptation stages, and lifecycle management. These are architecturally sound but empirically premature. The postgen result achieved 0.988 consistency with zero style analysis, zero adaptation stages, and zero lifecycle logic — just memory plus a keyword coverage checker plus a single repair pass.

v3 defers those modules until the simpler approach fails on a specific task. Complexity is added only in response to measured deficiency, not in anticipation of possible deficiency.

---

## 3. Parent architecture

### 3.1 Parent responsibilities

The parent is responsible for:

- Interpreting user goals into structured task objects.
- Constructing memory bindings for the child (the primary communication channel).
- Defining validation rules per task family.
- Running post-generation checks on every child output.
- Routing failures to minimal, single-axis repairs.
- Tracking batch-level quality and consistency.

### 3.2 Parent submodules (implemented)

**Goal Interpreter.** Turns the user request into a structured task object: task family, batch size, required concepts, constraints, output expectations.

**Validator Orchestrator.** Runs the post-generation checker suite on every child output. Produces a factored validation report with independent scores per axis.

**Repair Router.** Maps each validation failure to the minimal repair action. One axis per repair pass. Does not regenerate entire outputs unless all axes fail simultaneously.

**Batch Monitor.** Tracks quality drift across the batch. Detects consistency degradation, template collapse, and coverage regression over time.

### 3.3 Parent submodules (deferred)

**Style Analyzer.** Extracts tone, rhythm, phrasing norms from user examples. Deferred until style drift is empirically measured as a problem.

**Child Spec Generator.** Creates typed child specifications with style profiles, tool permissions, and evaluation weights. Deferred until the current simple child instantiation (WrappedLLM + memory) proves insufficient.

**Lifecycle Manager.** Retain/modify/clone/delete logic for long-running child instances. Deferred until multi-batch production use cases are tested.

---

## 4. Child architecture

### 4.1 Child purpose

The child exists to generate outputs for one task family, under one memory context, within one bounded operational envelope.

The child is intentionally narrow. It is a specialized worker service, not a second general-purpose assistant.

### 4.2 Child responsibilities

The child should:

- Receive task-specific content inputs via a clean prompt.
- Access parent-provided memory (the stable reference frame).
- Generate candidate content.
- Emit free-form output (not JSON, not structured schema).

The child should not own:

- Final structural enforcement.
- Final acceptance decisions.
- Cross-batch monitoring.
- Policy authority.

### 4.3 What the child prompt looks like

This is critical. The child receives only:

```
Use active memory if it is relevant.

Task:
{task_prompt}
```

Or for followup:

```
Continue using the same active memory state.

Follow-up:
{followup_prompt}
```

No JSON schema. No required sections. No forbidden pattern lists. No word budget instructions. No checker logic. The child writes naturally. Everything else is enforced after.

---

## 5. Runtime enforcement layer

This is the heart of the architecture and the component validated by the postgen experiment.

### 5.1 Design principle

Every check that can be implemented in Python should be implemented in Python, not in the child's prompt. The child never sees the checker logic. The child sees only the task and the memory.

### 5.2 Checker suite

Each checker produces an independent score on a single axis. Scores are not blended into a composite before the repair decision. This is feedback factorization (A8).

**5.2.1 Content coverage checker.** Compares child output against required keywords or concepts for the episode. Returns hit rate and list of missing items. This is the checker that drove the postgen result.

**5.2.2 Word budget checker.** Counts words in the assembled output. Returns pass/fail and overflow amount. Does not penalize underflow unless the output is pathologically short.

**5.2.3 Forbidden pattern checker.** Scans for surface patterns the task family prohibits (bullet lists, markdown formatting, specific phrases). Returns list of violations.

**5.2.4 Distinctness checker.** Compares the current output against prior outputs in the batch. Uses token and bigram overlap. Returns similarity score. Fires when outputs collapse into template repetition.

**5.2.5 Structural checker.** Verifies required structural elements are present (title, conclusion, claim development). Implementation depends on task family.

### 5.3 Repair policy

Repair follows three rules derived from the foundational theorems.

**Rule 1: Single-axis repair (A5).** Each repair pass addresses one failing axis. If coverage is missing, the repair prompt asks for the missing concepts. If word budget is exceeded, the repair prompt asks for compression. Never combine multiple repair goals in one prompt.

**Rule 2: Preserve the rest (A5).** The repair prompt includes the original task and the child's previous response. It asks the child to revise, not regenerate. This holds the non-failing dimensions stable while the failing dimension is corrected.

**Rule 3: Bounded repair budget (A8c).** At most one repair pass per phase per episode. If repair fails, the output is accepted as-is and the failure is logged. Do not enter repair loops. The gate (see section 6) manages whether repair is worth attempting at all.

### 5.4 Repair prompt template

The validated repair prompt structure:

```
Revise your previous {phase} response.
Keep the same overall intent and memory state.
Do not add bullets or markdown.
Keep the response within {max_words} words.
Targeted content concepts that are still missing:
- {missing_concept_1}
- {missing_concept_2}

Return only the revised response text.

Original task:
{task_prompt}

Previous response:
{previous_response}
```

This prompt is minimal. It names the specific deficiency, provides the original context, and asks for a revision rather than a rewrite. The child retains its content and style while addressing the gap.

---

## 6. Introspection integration

The runtime enforcement layer uses a three-tier introspection model. This integrates the validated IntrospectionEngine architecture into the postgen framework.

### 6.1 Tier 1: Deterministic health signals (every episode, zero LLM calls)

These are the Python-side checkers from section 5.2, running on every child output. They produce factored scores:

- `coverage_match`: fraction of required concepts present.
- `word_budget_score`: 1.0 if within budget, penalized for overflow.
- `forbidden_pattern_violations`: count of banned patterns detected.
- `distinctness_score`: 1 − similarity to prior outputs in batch.
- `structural_validity`: required elements present.

Each signal maps to one decision dimension (A1). Each is computed independently (A2). No LLM calls.

### 6.2 Tier 2: Budget-aware repair gate (threshold logic, no LLM calls)

The gate decides whether a repair pass is worth the API cost. It replaces the hard threshold (`POSTGEN_COVERAGE_THRESHOLD = 1.0`) with a more principled decision:

**Signal floor.** If any single signal falls below a configured floor (e.g., coverage < 0.6), repair fires unconditionally.

**Mean health.** If the mean across all Tier 1 signals falls below a configured floor, repair fires.

**Budget window.** The gate tracks how many repair passes have fired in the last N episodes. If the budget is exhausted, repair is suppressed even if signals are below floor. This prevents over-correction and controls API cost.

**Calibration lock (A5).** After a repair fires, the gate can lock the repair axis for the next episode to observe whether the repair had lasting effect. This prevents oscillation between repair and non-repair states.

The gate from the existing IntrospectionEngine already implements this logic. It is reused here without modification.

### 6.3 Tier 3: Diagnostic deep check (rare, one LLM call)

When Tier 2 detects a pattern of failures across multiple episodes — not a single bad output, but systematic degradation — Tier 3 fires a single LLM call to diagnose the root cause.

Tier 3 should fire rarely: at most once per budget window (default: every 3 episodes). It reads the strategy or memory configuration, the recent health signals, and the failing outputs, and recommends a structural change:

- Modify memory bindings.
- Add an anti-overlap constraint to the next task prompt.
- Adjust the repair threshold.
- Flag for human review.

Tier 3 does not directly modify the child's generation. It modifies the parent's configuration. This keeps the child's cognitive budget clean.

### 6.4 Trust tracking

The IntrospectionEngine tracks whether its own interventions are helping. After each repair, it compares the post-repair health signals to the pre-repair health signals. If repairs consistently fail to improve outcomes, the engine reduces its own intervention rate.

This is strictly negative feedback (A7c): bad introspection gets a penalty (−0.3), not zero. Good introspection gets positive credit. Over time, the system learns whether repair is worth attempting for this task family.

---

## 7. Data objects

### 7.1 Task object

```json
{
  "task_id": "essay_batch_001",
  "task_family": "essay_generation",
  "batch_size": 50,
  "memory_bindings": {
    "style_examples": ["ex1", "ex2", "ex3"],
    "subject": "climate policy"
  },
  "constraints": {
    "max_words": 1400,
    "min_words": 1000,
    "required_concepts": ["thesis", "evidence", "conclusion"],
    "forbidden_patterns": ["bullet lists", "markdown headers"]
  }
}
```

### 7.2 Validation report

```json
{
  "episode_id": "essay_012",
  "tier1_signals": {
    "coverage_match": 0.85,
    "word_budget_score": 1.0,
    "forbidden_violations": 0,
    "distinctness_score": 0.72,
    "structural_validity": 1.0
  },
  "tier2_gate": {
    "should_repair": true,
    "trigger_reason": "coverage_match below floor (0.85 < 1.0)",
    "budget_remaining": 2,
    "repair_axis": "coverage"
  },
  "repair_outcome": {
    "attempted": true,
    "succeeded": true,
    "content_gain": 0.102,
    "missing_before": ["evidence", "counterargument"],
    "missing_after": []
  }
}
```

### 7.3 Batch health summary

```json
{
  "episodes_completed": 12,
  "mean_coverage": 0.94,
  "mean_distinctness": 0.78,
  "repair_rate": 0.42,
  "repair_success_rate": 0.71,
  "coverage_trend": "stable",
  "distinctness_trend": "declining",
  "tier3_fires": 0,
  "recommendation": "add anti-overlap constraint"
}
```

---

## 8. Example workflow: 50 essays

### 8.1 User request

> "I want 50 essays in my preferred style. Here are 3 sample essays. Make sure they all feel like me, but each one should be different."

### 8.2 Parent interpretation

- Task family: essay generation.
- Batch size: 50.
- Style examples: 3 essays (stored in memory).
- Variation requirement: each essay must be meaningfully distinct.
- Primary communication channel: memory bindings.

### 8.3 Memory setup

The parent writes the style examples into the child's memory. No style profile extraction, no adaptation stages. The child reads the examples from memory context and infers style implicitly during generation. This is the approach that achieved 0.988 consistency.

### 8.4 Calibration (2–3 trial essays)

Before committing to the full batch, the parent generates 2–3 trial essays and runs the full checker suite. Possible outcomes:

- **Good enough:** Launch full batch.
- **Coverage gaps:** Lower the repair gate threshold (repair fires more aggressively).
- **Style drift:** Add a style reminder to memory (not to the generation prompt).
- **Repetitive outputs:** Enable the distinctness checker with a stricter threshold.

### 8.5 Batch generation loop

For each essay:

1. Parent sends clean task prompt + memory to child.
2. Child generates draft.
3. Tier 1 checkers score the draft on all axes.
4. Tier 2 gate decides whether repair is needed and on which axis.
5. If repair fires: child receives targeted single-axis repair prompt.
6. Parent stores output, validation report, and repair outcome.
7. Batch monitor updates running statistics.

### 8.6 Distinctness enforcement

The distinctness checker compares each new output against all prior outputs in the batch using token and bigram overlap. When similarity exceeds threshold:

- The repair prompt asks the child to rewrite thesis framing and evidence selection only.
- If repair fails, the batch monitor logs a distinctness warning.
- If three consecutive distinctness failures occur, Tier 3 fires and may recommend injecting an anti-overlap constraint into the next task prompt (e.g., "Do not reuse the climate-economics framing from the previous essays").

This means the parent preserves style consistency while preventing batch collapse. The anti-overlap constraint is the only case where task prompt content changes in response to monitoring — and it targets a specific, diagnosed failure, not a general "be more creative" instruction.

### 8.7 Example repair events

| Essay | Failure | Repair action |
|---|---|---|
| 12 | Missing conclusion concept | Expand conclusion only |
| 19 | Similarity to essay 7 exceeds 0.85 | Rewrite thesis and evidence only |
| 24 | Word budget exceeded by 120 words | Compress body only |
| 31 | Coverage at 0.7 (below floor) | Add missing concepts |

Each repair targets one axis. Each preserves the rest.

---

## 9. What this architecture does NOT do

**Does not constrain the child's generation prompt.** The child never sees JSON schemas, required section lists, checker logic, or forbidden pattern inventories during generation. That information lives in the Python runtime.

**Does not use the parent as a prompt engineer.** The parent does not craft elaborate instructions for the child. It writes memory, sends a clean task prompt, and validates the output after.

**Does not blend evaluation scores.** Each checker axis produces an independent signal. The repair router reads individual signals, not a composite score. Credit assignment requires factored feedback (A8).

**Does not enter repair loops.** One repair pass per phase per episode. If that fails, the output is accepted and the failure is logged. Escalation happens at the batch level (Tier 3), not the output level.

**Does not optimize for format metrics.** The primary metrics are content consistency, content coverage, and content quality. Structural success and repair counts are diagnostics, not the win condition. If an intervention improves structure but hurts content, it is not a positive result.

---

## 10. Implementation priorities

### Phase 1 (validated, build now)

- Memory-only child instantiation with clean task prompt.
- Content coverage checker (keyword-based, per-episode).
- Word budget checker.
- Single-axis repair router with one retry.
- Episode-level scoring and logging.

### Phase 2 (next experiment)

- Distinctness checker (token/bigram overlap against batch history).
- Tier 2 budget-aware repair gate (replaces hard threshold).
- Batch monitor with trend detection.
- Cross-model replication (DeepSeek child, Claude parent).

### Phase 3 (when Phase 2 results require it)

- Tier 3 diagnostic deep check (LLM call for root cause analysis).
- Anti-overlap constraint injection based on Tier 3 recommendation.
- Forbidden pattern checker.
- Structural element checker (task-family-specific).

### Phase 4 (when the simple approach fails)

- Style profile extraction from user examples.
- Child adaptation / specialization logic.
- Lifecycle management (retain/modify/clone/delete).
- Multi-child parallel batch execution.

---

## Appendix A: Theorem alignment

This architecture is designed to satisfy the foundational theorems. Each design decision maps to a specific theorem.

| Theorem | Design rule | How this architecture satisfies it |
|---|---|---|
| A1 (Factored Codes) | One thing per field | Each Tier 1 signal measures one axis. Validation reports have independent scores. Repair targets one axis per pass. |
| A2 (Alignment) | Each module reads its own field | The coverage checker reads keywords. The word budget checker reads word count. The distinctness checker reads batch history. No checker reads another checker's output. |
| A3 (No Free Compositionality) | Design structure, don't hope for it | All structural enforcement is in Python. The child's prompt contains zero structural requirements. Structure is designed in the runtime, not hoped for in the generation. |
| A5 (Stable Reference Frames) | Freeze neighbors during calibration | Single-axis repair holds all other axes stable. Calibration lock prevents oscillation. Memory is the stable reference frame for the child. |
| A6 (Entanglement) | Joint decisions need joint access | Content quality and structural compliance are entangled in the child's generation. The architecture separates them: child handles content, runtime handles structure. This eliminates the entanglement that caused the wrapper branch to fail. |
| A7c (Strictly Negative Feedback) | Penalize failure, don't zero it | Introspection trust tracking uses −0.3 for failed repairs, not 0. Bad interventions are actively punished, not merely ignored. |
| A8 (Feedback Factorization) | Per-axis checks for credit assignment | Each checker produces one score. The repair router reads individual signals. No blended composite score drives repair decisions. |
| A8c (Hierarchy = Vehicle) | Only split where you can gate | The architecture splits at the generation/validation boundary — the one boundary where a meaningful pass/fail check exists. It does not split the child's internal generation process. |

### Why pre-generation control failed (theorem diagnosis)

The structural wrapper branch (Gen 1) and the packet branches (Gen 2) failed because they violated A3 and A6:

- **A3 violation:** They pushed structural requirements into the child's prompt, hoping the child would comply. The child interpreted these as text, not as executable constraints. Structure was hoped for, not designed.
- **A6 violation:** They forced the child to solve content quality and structural compliance jointly in a single generation pass. These are entangled decisions that compete for the child's cognitive budget. The structural wrapper made the entanglement worse by adding JSON schema compliance to the mix.

The postgen architecture resolves both: structure is designed in Python (A3 satisfied), and content and structure are separated into different processing stages (A6 resolved).

---

## Appendix B: Formal framework connection

This architecture instantiates the formal definitions from the AI Communication Formal Definitions v3.

**Parent as sender (Def 1).** The parent's encoder $E_i$ emits a packet (memory + task prompt) to the child. The packet schema is minimal: key-value memory bindings plus a natural-language task string.

**Child as receiver (Def 1).** The child's decoder $D_j$ interprets the memory and task prompt. Its policy $\Pi_j$ generates content. Because the packet is simple (memory + task), decoder correctness (Def 43b) is high — there is little to misinterpret.

**Runtime as evaluation service (Def 8).** The checker suite is an evaluation service that computes scores and feedback. Its output feeds back to the parent, not to the child directly.

**Repair as targeted relay (Serial Reliability Lemma).** The repair pass is a second communication event from parent to child. It carries a narrow, specific message (the missing concepts). Relay fidelity is high because the message is factored and concrete — not a vague instruction to "improve quality."

**Batch monitor as residue tracker (Def 46).** The batch health summary tracks composite residue: semantic (content coverage gaps) and operational (repair burden, distinctness degradation). When residue accumulates above threshold, Tier 3 fires.

---

## Appendix C: Decision rule

This architecture is successful only if:

1. `memory_plus_postgen_check` improves content-first metrics over `memory_only`.
2. The improvement holds across task families and models.
3. Repair burden stays bounded (does not grow monotonically across the batch).
4. Distinctness does not degrade as batch size increases.

If any of these fail, the architecture should be revised or the failing component should be isolated and replaced. Format metrics, structural success rates, and repair counts are diagnostics, not the win condition.
