# MercyAndNarsv2 Read For Silence/Budget Control

Date: 2026-04-23

Scope: local read of `E:\LSE\Mercy\books\mercy_history` and concrete `E:\LSE\Mercy\Mercyv3\MercyAndNarsv2` files. No web research.

## Bottom Line

MercyAndNarsv2 is relevant, but not because it contains a full NARS-style budget controller ready to import. Its strongest contribution to the current silence line is a set of bounded control primitives:

- explicit null-hypothesis abstention
- three-valued drift, including an `UNDEFINED` state
- route restriction under uncertainty
- belief churn and oscillation detection
- groundedness-gated consolidation
- source- and predicate-aware conflict resolution
- narrow residue metrics over candidate selection
- periodic maintenance separated from first-line routing

This supports a `transition_budget_only` silence controller, not an always-on budget layer.

## Historical Read

The history docs distinguish `MercyAndNars` from `MercyAndNarsv2`.

`MercyAndNars` was a narrower symbolic bridge from preference learning into a belief store. `MercyAndNarsv2` became a broader late-Mercy hybrid workspace containing router logic, belief storage, consolidation, Claire integration, residue experiments, health display, and maintenance. The history docs also warn that some docs ran ahead of surviving implementation, especially around memory and residue.

Relevant history anchors:

- `Mercy/books/mercy_history/MERCY_NARS_BRANCHES_DEEP_DIVE.md`
- `Mercy/books/mercy_history/SPEC_MATRIX.md`
- `Mercy/books/mercy_history/TIMELINE.md`
- `Mercy/books/mercy_history/FAILURES_AND_FALSE_RESULTS.md`

## Useful Mechanics

### 1. Null Hypothesis Abstention

Files:

- `Mercy/Mercyv3/MercyAndNarsv2/bayesian_engine.py`
- `Mercy/Mercyv3/MercyAndNarsv2/router.py`
- `Mercy/Mercyv3/MercyAndNarsv2/test/test_router.py`

The Bayesian engine maintains an explicit `m0` null hypothesis. If `P(m0)` dominates or exceeds threshold, the system should abstain instead of guessing. This is directly relevant to modern silence-as-honest-non-answer.

Modern translation:

- If no grounded answer path exists, silence should become `DEFER_UNKNOWN` or `CLARIFY_SCOPE`, not a fluent guess.
- For exact queries, this does not replace `VERIFY_EXACT`; it sits one layer above it as the fallback when verification cannot establish an answer.

### 2. Three-Valued Drift And Route Restriction

Files:

- `Mercy/Mercyv3/MercyAndNarsv2/router.py`
- `Mercy/Mercyv3/MercyAndNarsv2/mercy_core_hybrid.py`
- `Mercy/Mercyv3/MercyAndNarsv2/test/TEST_SUMMARY.md`

The router uses `LOW`, `HIGH`, and `UNDEFINED` drift. `UNDEFINED` deliberately restricts routing to safer paths. This is important because it is not just a scalar confidence score; it treats missing/invalid signal as its own state.

Modern translation:

- Missing evidence should not be collapsed into low risk.
- Undefined drift should spend budget only on verification or scope clarification.
- It should not trigger broad introspection or first-line decision-making.

### 3. Churn And Oscillation

Files:

- `Mercy/Mercyv3/MercyAndNarsv2/churn_tracker.py`
- `Mercy/Mercyv3/MercyAndNarsv2/belief_store.py`

`ChurnTracker` measures belief changes, conflicts resolved, and repeated flips of the same key. Its own recommendation under oscillation is to pause auto-updates and review conflicting sources. This is the strongest match to the new budget-isolation result.

Modern translation:

- Budget is most defensible as a transition/recovery allocator after instability.
- Triggers should include correction, repeated conflict, preference reversal, and oscillating memory writes.
- Actions should include `DELAY_MEMORY_WRITE`, `VERIFY_BEFORE_UPDATE`, or one bounded reflective pass.

### 4. Groundedness-Gated Consolidation

Files:

- `Mercy/Mercyv3/MercyAndNarsv2/consolidation.py`
- `Mercy/Mercyv3/MercyAndNarsv2/test/test_consolidation.py`
- `Mercy/Mercyv3/MercyAndNarsv2/test/TEST_SUMMARY.md`

Consolidation is blocked when groundedness is below threshold, and the threshold rises under frustration. This is a clean memory-silence rule: do not write or merge when the system is under-grounded.

Modern translation:

- Silence is not just not answering.
- It can mean withholding memory consolidation until evidence is grounded.
- This pairs naturally with Dream/maintenance, because Dream should clean and consolidate only after first-line uncertainty has been handled elsewhere.

### 5. Predicate-Aware Conflict

Files:

- `Mercy/Mercyv3/MercyAndNarsv2/conflict_matrix.py`
- `Mercy/Mercyv3/MercyAndNarsv2/data_structures.py`
- `Mercy/Mercyv3/MercyAndNarsv2/belief_store.py`

The conflict matrix distinguishes immutable/code/reality predicates from mutable preference predicates. Source priority also matters: `USER_CORRECTION` outranks lower-precedence inferred or proto-symbol beliefs.

Modern translation:

- Silence policy should not treat every conflict the same.
- Fact/code conflicts should trigger verification or refusal to update.
- Preference conflicts can accept explicit user correction, but should guard against oscillation.

### 6. Residue Is Narrower Than The Full Idea

Files:

- `Mercy/Mercyv3/MercyAndNarsv2/residue_metrics.py`
- `Mercy/Mercyv3/MercyAndNarsv2/test/test_residue_metrics.py`
- `Mercy/Mercyv3/MercyAndNarsv2/test/test_residue_integration.py`
- `Mercy/Mercyv3/MercyAndNarsv2/test/test_trace_standalone.py`
- `Mercy/Mercyv3/MercyAndNarsv2/Compiled_Residue_2026-03-31/VALIDATION.md`

The live residue slice computes utility regret, suppressed-best, rejected mass, variance, and entropy across candidates. The standalone trace test also prototypes half-life and feedback-loop adjustment, but the validation note explicitly says this does not prove full `Residue.txt` is implemented.

Current validation:

```powershell
python -m pytest E:\LSE\Mercy\Mercyv3\MercyAndNarsv2\test\test_residue_metrics.py E:\LSE\Mercy\Mercyv3\MercyAndNarsv2\test\test_residue_integration.py -q
```

Result on 2026-04-23:

```text
5 passed, 1 warning in 1.06s
```

Modern translation:

- Residue can be a feature, not the controller.
- It is strongest where there is an explicit candidate set and selected candidate.
- It is weak for open-ended user requests where the candidate space is unobserved or generated post hoc.

### 7. Heartbeat Is Maintenance, Not First-Line Routing

Files:

- `Mercy/Mercyv3/MercyAndNarsv2/heartbeat.py`
- `Mercy/Mercyv3/MercyAndNarsv2/inference_engine.py`

Heartbeat performs periodic maintenance: garbage collection, proto-symbol decay/graduation, and convergence tracking. Inference also has hard caps. This reinforces the later Dream conclusion: maintenance is bounded and deferred, not the primary decision-maker.

Modern translation:

- Dream/maintenance should own cleanup, delayed consolidation, and stale belief decay.
- It should not decide whether the next answer is true.
- First-line exactness still belongs to verifiers/controllers.

## What Not To Borrow

Do not import the whole old branch as "the answer." It mixes RL action selection, belief-store mechanics, Claire candidate verification, residue metrics, UX, and maintenance. That is historically useful but too entangled for the current silence experiment.

Do not treat old residue as proof of hidden structural suffering detection. The current validated slice is candidate-selection residue, not a general suffering/contradiction detector.

Do not make budget always-on. Our current budget-isolation experiment found global budget did not beat baseline, while transition-window effects were the promising part.

## Recommended Next Experiment

Run a `transition_budget_only` experiment against `always_budget` and `baseline_factored`.

Candidate triggers:

- recent user correction
- repeated conflict on the same memory key
- oscillation/churn above threshold
- undefined drift or missing signal
- low groundedness before consolidation
- high null/unknown probability

Allowed actions:

- `VERIFY_EXACT` when exact verification is available
- `CLARIFY_SCOPE` when scope is missing
- `DEFER_UNKNOWN` when null dominates
- `DELAY_MEMORY_WRITE` when churn or low groundedness is present
- `REFLECT_ONCE` only after a transition trigger and only within a strict budget

Success condition:

- Improves transition/recovery windows without lowering global performance.
- Reduces false memory writes or repeated correction loops.
- Does not increase unnecessary intervention rate on stable turns.

This is the cleanest way to use MercyAndNarsv2: borrow its instability and bounded-routing ideas, not its full architecture.
