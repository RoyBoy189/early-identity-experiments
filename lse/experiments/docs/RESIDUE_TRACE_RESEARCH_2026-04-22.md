# Residue / Trace Research Note

Date: `2026-04-22`

## Purpose

This note answers three questions:

1. What do `residue` and `trace` currently mean in the local Mercy/Claire line?
2. Is there outside evidence that something like residue is real, useful, or refuted?
3. What other signals look stronger for a modern silence controller?

## Local Status

The local residue line is now narrower than the old plan language suggests.

- In [Compiled_Residue_2026-03-31/README.md](/E:/LSE/residue_experiments/Compiled_Residue_2026-03-31/README.md:9), residue is the active term and `trace` is a deprecated alias.
- In [plans/Residue.txt](/E:/LSE/residue_experiments/Compiled_Residue_2026-03-31/plans/Residue.txt:7), the intended meaning is the structured residue of suppressed counterfactual candidates.
- In the active implementation, [code/residue_metrics.py](/E:/LSE/residue_experiments/Compiled_Residue_2026-03-31/code/residue_metrics.py:23), the live metric is much smaller:
  - `regret`
  - `suppressed_best`
  - `rejected_mass`
  - `utility_var`
  - `utility_entropy`
- [code/trace_metrics.py](/E:/LSE/residue_experiments/Compiled_Residue_2026-03-31/code/trace_metrics.py:1) is only a compatibility shim.
- [VALIDATION.md](/E:/LSE/residue_experiments/Compiled_Residue_2026-03-31/VALIDATION.md:36) is explicit that the validated slice is narrow and does not prove live half-life, feedback-loop adjustment, or mode-geometry logic.

Operationally:

- `residue` is currently a per-turn proxy for decision tension after selection.
- `trace` is not a separate live object.
- half-life and control feedback exist in the standalone harness, not the active runtime path:
  [test_trace_standalone.py](/E:/LSE/residue_experiments/Compiled_Residue_2026-03-31/tests/test_trace_standalone.py:57)

## Local Weaknesses

The current residue implementation is real, but limited.

- [Compiled_Residue_2026-03-31/README.md](/E:/LSE/residue_experiments/Compiled_Residue_2026-03-31/README.md:63) says the live path does not pass Claire gates through the integration.
- The active utility is intentionally narrow: `cr`, `gap_log`, and `nov` only:
  [residue_metrics.py](/E:/LSE/residue_experiments/Compiled_Residue_2026-03-31/code/residue_metrics.py:47)
- Tie handling is brittle and `selected_idx` is not bounds-checked:
  [Compiled_Residue_2026-03-31/README.md](/E:/LSE/residue_experiments/Compiled_Residue_2026-03-31/README.md:121)

There is also direct local evidence that residue alone is not enough as a replacement control signal:

- [residue_signal_experiment.py](/E:/LSE/experiments/regime_state/residue_signal_experiment.py:1) ran fixed-arm, no-cherry, no-finetune residue variants.
- [residue_signal_audit_results.json](/E:/LSE/experiments/regime_state/residue_signal_audit_results.json:1) shows both replacement gates failed:
  - `ra_pass_rule = false`
  - `rc_pass_rule = false`
- Aggregate improvement over baseline was tiny and did not clear the audit gate:
  - `ra_minus_baseline_mean = 0.00024375`
  - `rc_minus_baseline_mean = 0.0017875`

So the local record currently says:

- residue is mathematically coherent enough to compute
- residue is not yet validated as the primary silence signal

## What External Research Supports

There is no external paper directly validating the exact local object called `residue`.
But there is strong support for nearby ideas:

### 1. Disagreement across samples is real and useful

- SelfCheckGPT shows that if a model knows a fact, sampled responses tend to stay consistent, and if it hallucinates, they diverge and contradict one another:
  https://arxiv.org/abs/2303.08896
- This is the cleanest black-box evidence that a “suppressed or unstable alternative space” leaves an observable trace in generation behavior.

### 2. Meaning-level uncertainty is stronger than token-level variation

- Semantic Uncertainty / semantic entropy argues that uncertainty in natural language must be measured at the level of meaning, not raw wording:
  https://arxiv.org/abs/2302.09664
- The later Nature paper reports that semantic entropy outperformed naive entropy, embedding regression, and `P(True)` on confabulation detection, and that a discrete variant still worked without output probabilities:
  https://www.nature.com/articles/s41586-024-07421-0

This is highly relevant to silence:

- if you want a black-box signal for “generation is not licensed,” semantic disagreement over meaning is much stronger than raw lexical scatter

### 3. Self-evaluation is usable, but weaker than people want

- Anthropic’s `Language Models (Mostly) Know What They Know` found encouraging calibration for `P(True)` and `P(IK)`, especially with better formatting and multiple samples:
  https://www.anthropic.com/research/language-models-mostly-know-what-they-know
- `Self-Evaluation Improves Selective Generation in Large Language Models` found that token-level self-evaluation can improve abstention/selective generation:
  https://arxiv.org/abs/2312.09300
- But `Can LLMs Express Their Uncertainty?` found that verbalized confidence is often overconfident, and that consistency/aggregation help more:
  https://arxiv.org/abs/2306.13063

So:

- self-evaluation is not disproven
- but it is not strong enough to be the sole silence trigger

### 4. Abstention is now a serious design space, not a niche refusal trick

- The TACL survey `Know Your Limits` treats abstention as a broad capability spanning the query, the model, and human values:
  https://aclanthology.org/2025.tacl-1.26/

This supports a silence architecture where abstention is one action in a larger controller, not an ad hoc fallback.

### 5. Clarification under uncertainty has direct empirical support

- `Uncertainty of Thoughts` shows that explicitly uncertainty-aware question selection improves information-seeking performance by a large margin in interactive tasks:
  https://arxiv.org/abs/2402.03271

This matters because one silence mode is not “say nothing,” but “ask the right missing question.”

## What External Research Pushes Against

The strongest pushback is not “residue is impossible.”
It is:

- verbalized confidence is often inflated
- lexical entropy is a poor proxy for semantic uncertainty
- one-shot self-report is weaker than multi-sample disagreement
- explanation length can inflate user trust without improving correctness:
  https://www.nature.com/articles/s42256-024-00976-7

There is also already work arguing that semantic entropy itself has limitations on longer responses, especially when cluster geometry matters:

- `Beyond Semantic Entropy` argues that semantic entropy can miss intra-cluster spread and inter-cluster distance:
  https://arxiv.org/abs/2506.00245

That does not refute semantic uncertainty. It suggests the better version is richer than plain cluster entropy.

## Bottom Line On Residue

Residue is **not disproven**.

But the exact local formulation should currently be treated as:

- a useful engineering proxy
- partially validated mathematically
- locally weak as a standalone control replacement
- externally unsupported in its exact form

The strongest externally supported part of the residue intuition is:

- unstable or conflicting candidate meaning space predicts failure

The weakest part is:

- trusting a narrow candidate-utility regret metric by itself to govern silence

## Better Signals For Silence

If silence is “withhold free continuation when free continuation is not licensed,” the best signals now look like this:

### Tier 1: Strongest current signals

1. `semantic_disagreement`
   - semantic entropy or related meaning-level sample disagreement
   - strongest black-box signal from the literature

2. `verifier_mismatch`
   - exact executor or external checker disagrees with the draft
   - especially strong for exact-form tasks

3. `scope_missing`
   - the task cannot be completed without more information
   - supported by information-seeking work like UoT

### Tier 2: Useful but weaker alone

4. `self_eval_confidence`
   - `P(True)`, `P(IK)`, or structured self-eval
   - useful as a secondary feature, not the sole gate

5. `contradiction_pressure`
   - current answer conflicts with commitments, memory, or retrieved evidence
   - very aligned with Claire and Mercy history

6. `residue`
   - regret / rejected mass / candidate tension
   - keep as one feature, not the center

### Tier 3: Temporal diagnosis

7. `persistence_trace`
   - half-life / autocorrelation over the above signals
   - use this to decide whether a problem is recurring enough to justify stronger intervention

## Recommended Structural Readjustment

Do not treat residue as the singular successor to silence.

Treat it as one member of a larger control state:

- `semantic_disagreement`
- `verifier_mismatch`
- `scope_missing`
- `contradiction_pressure`
- `self_eval_confidence`
- `residue`
- `persistence_trace`

Then route among:

- `ANSWER`
- `VERIFY_EXACT`
- `CLARIFY_SCOPE`
- `DEFER_UNKNOWN`
- `REFLECT_ONCE`

## Best Current Hypothesis

The best modern descendant of the old residue/trace line is:

**not raw regret over candidate utilities, but persistent unresolved disagreement in the system’s candidate meaning space, especially when that disagreement survives verification or missing-scope checks.**

That is much closer to the external uncertainty literature, and it fits the silence program better than raw residue alone.

## Best Next Experiment

If this line continues, the best next experiment is:

1. keep the current residue metrics
2. add a black-box semantic disagreement score
3. add a simple scope-missing / clarify-needed detector
4. compute persistence over all three
5. compare:
   - `residue only`
   - `semantic disagreement only`
   - `composite silence state`

The composite condition is the most plausible path forward.
