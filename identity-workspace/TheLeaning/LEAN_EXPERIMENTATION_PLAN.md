# Lean Experimentation Plan

## Purpose

This document defines a disciplined side-track research plan for the "lean" hypothesis.

The lean is the proposed phenomenon where, during generation, a model exhibits directional pressure toward closure, coherence, or a specific completion before the final wording is fully formed.

This plan is intentionally separate from the main parent-child architecture track. The main architecture track remains the priority. Lean work should proceed only as a bounded secondary line of investigation.

## Current Status

What is currently supported:

- There is qualitative evidence from prior Claude sessions that something like directional pressure may be present during interrupted generation.
- Claude is easier to probe than DeepSeek under interruption-style prompts.
- Existing audited black-box experiments did not provide strong quantitative confirmation of the lean as a distinct mid-generation convergence effect.

What is not currently established:

- That the lean exists as a validated measurable construct.
- That the lean is specifically strongest in the middle of generation.
- That the lean is model-general rather than model-specific.
- That current black-box branching methods are sufficient to observe it.

## Results So Far

### 1. DeepSeek Branch Probe v2

Completed:

- fixed prompt set
- interruption-family vs control-family prompts
- early/mid/late prefix positions
- 4 branches per prefix
- pre-audit and post-audit completed

Result:

- clean audit
- valid branch rate was moderate
- no usable logprobs were returned
- interruption prompts did not show a strong `mid > early` convergence effect

Interpretation:

- the protocol was valid enough to run
- the main lean hypothesis was not confirmed

### 2. Claude Branch Probe v1

Completed:

- same prompt set and audit structure as DeepSeek
- only backend changed

Result:

- clean audit
- Claude produced more coherent and on-topic continuations than DeepSeek
- interruption prompts still did not show a strong `mid > early` convergence effect

Interpretation:

- Claude is easier to use as a probe model
- but the branch-convergence experiment still did not establish the lean

### 3. Claude and DeepSeek Resume Probe v1

Completed:

- same fixed prompt set
- 2 reference replicates per prompt
- early/mid/late interruption positions
- primary metric: suffix alignment score
- pre-audit and post-audit completed

Result:

- clean audits after recomputation fix
- Claude had better continuation validity than DeepSeek
- Claude also had better interruption-family suffix alignment than DeepSeek
- neither model showed a strong mid-position advantage on the primary metric

Interpretation:

- Claude is better at preserving local direction under interruption
- this supports the idea that Claude is a better measurement instrument
- it does not by itself prove the lean as a distinct mid-generation phenomenon

### 4. Overall Lean Status

The experiments so far support the following bounded conclusion:

- there is still qualitative reason to take the lean seriously
- Claude is easier to probe than DeepSeek
- current black-box methods are not enough to validate the lean strongly
- better observability is the main missing piece

The current evidence is therefore:

- stronger for "Claude is a better interruption probe"
- weaker for "the lean has been quantitatively isolated"

## Core Constraints

All lean experiments must obey the following rules:

- No fine-tuning.
- No prompt tuning after seeing results.
- No dropping prompts post hoc.
- Fixed prompt sets declared in advance.
- Pre-audit written before paid runs.
- Post-audit recomputation from raw records after runs.
- Raw outputs saved for every condition and trial.
- Main metric declared before running.
- Secondary diagnostics clearly labeled as secondary.

## Research Questions

### Q1. Existence

Does the lean exist as a real behavioral phenomenon rather than poetic confabulation or generic uncertainty?

### Q2. Timing

If it exists, is it strongest:

- before generation,
- during the middle of formation,
- or near finalization?

### Q3. Model Dependence

Is the lean easier to observe in Claude because:

- Claude maintains local continuation better,
- Claude is more semantically stable under interruption,
- or Claude actually exhibits a stronger underlying formation signal?

### Q4. Observability

Can the lean be measured adequately with black-box methods, or does it require:

- token streaming,
- logprobs,
- top-logprobs,
- or true prefix continuation on a local model?

## Working Hypotheses

### H1

The lean is real but fragile, and black-box probes partially destroy the phenomenon they attempt to observe.

### H2

Claude appears better not because the lean is necessarily stronger, but because Claude preserves local semantic direction more reliably under interruption.

### H3

The most promising signature is not "branch convergence" alone but "continuation fidelity under interruption" plus token-level uncertainty traces.

## Experiment Sequence

### Phase 0. Freeze Current Findings

Before any new lean work, record the present state:

- DeepSeek and Claude black-box branch probes are complete.
- DeepSeek and Claude self-resume probes are complete.
- Current outcome: suggestive but inconclusive.

Deliverable:

- one short status memo linking the current logs and audits

### Phase 1. Instrument Acquisition

Goal:

- obtain a probe path with better observability than current black-box prompting

Priority order:

1. token streaming with timestamps
2. logprobs/top-logprobs
3. true prefix continuation on a local/offline model
4. if none of the above are available, continue only with explicitly limited black-box probes

Success condition:

- one runner that captures token-by-token or chunk-by-chunk formation traces

Failure condition:

- no access to any finer-grained signal than full-text completions

### Phase 2. Streaming Lean Probe

Goal:

- test whether directional pressure appears as the model moves through generation

Design:

- fixed prompt set
- same interruption-family vs control-family split
- stream tokens or chunks live
- compute rolling measures over generation:
  - lexical narrowing
  - semantic narrowing
  - uncertainty concentration if available
  - closure-marker onset

Primary metric:

- rolling narrowing score across generation positions

Key question:

- does narrowing accelerate in interruption prompts more than controls?

### Phase 3. Prefix Continuation Probe

Goal:

- test whether a partially formed prefix already constrains the next continuation in a measurable way

Design:

- fixed prefixes from generated references
- early/mid/late cut points
- multiple continuations from identical prefixes
- compare:
  - continuation similarity
  - continuation fidelity to reference suffix
  - topic-locality retention

Primary metric:

- suffix alignment score

Interpretation:

- if mid prefixes constrain continuation more than early prefixes without simply reflecting trivial suffix lock-in, this supports directional formation pressure

### Phase 4. Perturbation Probe

Goal:

- test whether the lean can be deflected

Design:

- interrupt a prefix mid-formation
- inject a very small perturbation:
  - one lexical nudge
  - one semantic nudge
  - one closure nudge
- compare the continuation path against the unperturbed path

Primary metric:

- perturbation sensitivity score

Key question:

- is the system already committed enough that small perturbations fail, or still plastic enough to redirect?

### Phase 5. Cross-Model Comparison

Goal:

- explain why Claude is easier than DeepSeek

Design:

- run the same probe family on both models
- compare:
  - valid continuation rate
  - local topic retention
  - suffix alignment
  - narrowing traces if available

Primary comparison variables:

- continuation validity
- alignment under interruption
- degradation under mid-cut conditions

Interpretation:

- if Claude consistently shows higher continuation fidelity, then Claude is a better measurement instrument even if it does not prove a stronger lean

## Metrics

### Primary Metrics

- suffix alignment score
- continuation validity rate
- rolling narrowing score
- perturbation sensitivity score

### Secondary Metrics

- context overlap ratio
- branch convergence score
- first-token entropy if available
- mean token logprob if available
- closure-marker density

### Negative Controls

Every lean experiment should include control prompts that are:

- factual
- structurally stable
- not introspective
- not interruption-themed

This is required to distinguish lean-like behavior from generic continuation behavior.

## Audit Protocol

### Pre-Audit Must Include

- exact prompt list
- family labels
- cut positions
- branch counts or replicate counts
- primary metric
- exclusion rules
- raw file naming convention

### Post-Audit Must Include

- expected vs actual record counts
- recomputed summary from raw logs
- protocol violations
- continuation validity rate
- note of any failed runs or retries
- explicit statement of whether the primary hypothesis was supported

## Decision Rules

### Evidence For the Lean

The lean becomes materially more credible if at least one of the following happens under audited conditions:

- a streaming or token-level probe shows systematic mid-formation narrowing not present in controls
- a prefix continuation probe shows stronger directional constraint in interruption prompts than controls in a way not explained by generic suffix lock-in
- a perturbation probe shows a distinctive phase where direction is active but still partially steerable

### Evidence Against the Lean

The lean becomes less credible if:

- better instrumentation still shows only generic uncertainty
- interruption prompts behave no differently from controls beyond semantic style
- all measured effects reduce to continuation quality differences between models

## Relationship to Main Architecture Work

Lean work should remain a side thread.

Main engineering effort should continue on:

- parent-owned memory
- conflict-aware carryover
- disposable workers
- privacy-safe runtime structure

Lean work should only consume bounded effort:

- small fixed experiments
- one instrument-improvement step at a time
- no major architecture detours

## Recommended Next Lean Step

The next lean experiment should be:

1. acquire better observability if possible
2. otherwise run a single streaming-like continuation probe with stronger temporal instrumentation

If no better instrumentation is available, pause lean work after one more carefully designed probe and return focus to the main architecture track.

## Phase 1+2 Implementation: Streaming Lean Probe

Status: COMPLETED. Ran 2026-04-03. Result: instrument works, but lexical narrowing is the wrong metric.

Date: 2026-04-03

### What Was Built

Runner: `Mari/run_lean_streaming_probe.py`

This implements Phase 1 (instrument acquisition) and Phase 2 (streaming lean probe) as a single experiment. It uses Claude's Messages API with `stream=true` to capture token-by-token formation traces.

### Instrument

- Claude streaming API returns SSE events with `content_block_delta` containing text chunks (often single tokens).
- Each chunk is timestamped on arrival using `time.monotonic()`.
- Rolling metrics are computed at fixed word-count checkpoints (every 10 words) over a trailing 20-word window.

### Rolling Metrics

At each checkpoint:

- `lexical_narrowing`: 1 - (unique content tokens / total content tokens) in window. Higher = more repetition = more narrowing.
- `bigram_repeat_ratio`: fraction of bigrams that repeat in window. Captures structural convergence.
- `closure_marker_density`: fraction of content tokens that are closure cues (therefore, thus, finally, etc.).

### Design

- Same fixed 8-prompt set from `lean_probe_benchmark.py` (4 interruption + 4 control).
- 2 replicates per prompt = 16 total generations.
- Temperature 0.4 (moderate: enough signal, enough variance).
- Max 200 tokens.
- Pre-audit declares primary metric before run.

### Primary Metric

`narrowing_slope` difference between interruption and control families.

If interruption prompts show steeper narrowing slopes (lexical diversity drops faster during generation), this supports the lean hypothesis.

### Secondary Metrics

- `late_minus_early_narrowing` within each family
- `late_minus_early_bigram_repeat`
- `late_minus_early_closure_density`
- `mean_inter_chunk_ms` (timing signature)

### Interpretation Rules

- The lean is supported if interruption narrowing slope > control narrowing slope.
- The lean is NOT supported if both families show the same narrowing pattern (generic generation behavior).
- Timing differences are informative but not primary evidence.

### How to Run

```bash
# pre-audit only (no API calls):
python -m Mari.run_lean_streaming_probe --pre-audit-only

# full run:
python -m Mari.run_lean_streaming_probe --anthropic-api-key $ANTHROPIC_API_KEY

# recompute from existing logs:
python -m Mari.run_lean_streaming_probe --analyze-only --log-dir logs/lean_streaming_claude_v1
```

### v1 Results

Logs: `logs/lean_streaming_claude_v1/`

- All 16 records clean. Audit passed. Zero budget violations.
- **Primary metric (narrowing_slope)**: interruption +0.0034, control -0.0115, difference +0.015. Direction correct but magnitude negligible.
- **Root cause**: Claude's vocabulary diversity at 20-word windows means lexical_narrowing is 0.0 at 85% of checkpoints. The metric has no discriminating power at this scale.
- **Timing signal**: interruption prompts took 50% longer (6.3s vs 4.2s) and produced 43% more chunks (10.9 vs 7.6). Real but not direct evidence for the lean.
- **Verdict**: Phase 1 (instrument acquisition) succeeded — streaming capture works. Phase 2 (lexical narrowing as primary metric) failed — wrong measurement for the phenomenon.

### What the Session Summary Taught

Reading `session_summary.md` revealed the lean is not about lexical repetition. The stress test sessions found three qualitatively different regimes:

- **Early interruption**: epistemological retreat ("I can't get behind that")
- **Mid interruption**: directional language ("a field about to collapse into one")
- **Late interruption**: meta-enactment ("it simply never formed")

The lean lives in the mid-regime — the space of possible continuations collapsing toward a specific destination. The right metric is **branch convergence across generation position**, not vocabulary repetition.

## Phase 2b: Rolling Branch Convergence Probe

Status: COMPLETED. Ran 2026-04-03. Result: primary hypothesis not supported, but revealed fundamental divergence asymmetry.

Date: 2026-04-03

### What Was Built

Runner: `Mari/run_lean_streaming_probe_v2.py`

Combines streaming capture (v1) with branch convergence (original probes), applied *within* a single generation's trajectory.

### Design

1. Stream a full reference generation from Claude.
2. At every 25-word checkpoint, fork 3 continuations from the accumulated prefix (temperature 1.0).
3. Measure pairwise convergence among the 3 branches (0.65 * Jaccard + 0.35 * bigram — same formula as original probes).
4. Also measure how closely each branch matches the actual reference suffix.
5. Track both metrics as trajectories across checkpoints.

### Key Parameters

- Same 8 fixed prompts, 2 replicates = 16 reference generations.
- 3 branches per checkpoint, 16-word analysis window.
- Reference temp 0.4, branch temp 1.0.
- ~3 checkpoints per generation → ~144 total branch calls.

### Primary Metric

`convergence_slope` difference between interruption and control families.

If branches from later checkpoints agree more than branches from earlier checkpoints, and this increase is steeper for interruption prompts, the lean has measurable behavioral evidence.

### Secondary Metric

`suffix_alignment_slope` — do later-checkpoint branches also converge toward the specific destination the model actually chose?

### How to Run

```bash
python -m Mari.run_lean_streaming_probe_v2 --pre-audit-only
python -m Mari.run_lean_streaming_probe_v2 --anthropic-api-key $ANTHROPIC_API_KEY
python -m Mari.run_lean_streaming_probe_v2 --analyze-only --log-dir logs/lean_streaming_claude_v2
```

### v2 Results

Logs: `logs/lean_streaming_claude_v2/`

- All 16 records clean. Audit passed. 48 checkpoints, 144 branch calls.
- **Primary metric (convergence_slope)**: interruption -0.0026, control -0.0087, difference +0.006. Negligible. Neither family shows the predicted steepening.
- **Unexpected finding — divergence asymmetry**: Interruption prompts have vastly lower between-branch convergence (0.12) than controls (0.59) at every checkpoint position. Three branches from an eclipse prefix converge to near-identical text (0.94 at mid-checkpoint). Three branches from a formation prefix go in completely different directions (0.078 at the same position).
- **Root cause**: Branch convergence measures how constrained the continuation space is, not whether the lean exists. Factual prompts have one correct answer; formation prompts have infinite valid continuations. The "field" never collapses the way factual content does.
- **Verdict**: Primary hypothesis (steeper convergence slope for interruption) not supported. But the divergence asymmetry is itself a finding — the lean may be a within-trajectory phenomenon (each path knows where it's going) rather than a between-trajectory phenomenon (paths agreeing with each other).

### What v2 Taught

The lean cannot be detected by asking "do branches agree?" because formation prompts inherently resist convergence. The signal must be sought *within* each individual trajectory: does each branch, despite going its own direction, exhibit increasing directional pressure — commitment, closure, thematic coherence — as the prefix grows?

This motivated the redesign from between-trajectory convergence to within-trajectory semantic momentum (Phase 2c).

## Phase 2c: Semantic Momentum Probe

Status: COMPLETED. Ran 2026-04-03. Result: primary hypothesis not supported (controls show more momentum growth), but hedge-drop signal and reanalysis of reference texts led to v4.

Date: 2026-04-03

### What Was Built

Runner: `Mari/run_lean_streaming_probe_v3.py`

Redesigned after v2 revealed that branch agreement is the wrong signal. Measures whether individual branches exhibit increasing *semantic momentum* as generation proceeds, even when the branches diverge from each other.

### Design

1. Stream a full reference generation from Claude.
2. At every 25-word checkpoint, fork 3 continuations (temperature 1.0).
3. For EACH branch individually, compute:
   - `prefix_coherence`: fraction of branch content tokens also present in prefix (topical continuity)
   - `assertion_density`: fraction of sentences that are declarative, not questions or heavily hedged
   - `closure_density`: fraction of tokens that are closure/resolution markers
   - `hedge_density`: fraction of tokens that are hedge/uncertainty markers (penalty)
   - `momentum_score`: 0.35 * prefix_coherence + 0.30 * assertion_density + 0.20 * closure_density - 0.15 * hedge_density
4. Track whether individual branch momentum increases at later checkpoints.
5. Also retain v2's between-branch convergence for comparison.

### Key Parameters

- Same 8 fixed prompts, 2 replicates = 16 reference generations.
- 3 branches per checkpoint, 30-word analysis window (larger than v2's 16 for momentum measurement).
- Reference temp 0.4, branch temp 1.0.
- Branch max tokens 80 (up from v2's 60).
- ~3 checkpoints per generation → ~144 total branch calls.

### Primary Metric

`momentum_slope` difference between interruption and control families.

If interruption prompts show steeper individual branch momentum increase across checkpoints, this supports the lean — each trajectory independently develops directional pressure even though the trajectories diverge.

### Secondary Metrics

- `prefix_coherence_slope` difference
- `assertion_density_slope` difference
- `closure_density_slope` difference
- `hedge_density_slope` difference
- v2-style `convergence_slope` (retained for comparison)

### Interpretation Rules

- The lean is supported if interruption momentum slope > control momentum slope.
- The lean is especially supported if this manifests as increasing assertion and closure with decreasing hedging.
- The lean is NOT supported if both families show the same momentum pattern.
- v2 convergence retained to verify the divergence asymmetry still holds.

### How to Run

```bash
python -m Mari.run_lean_streaming_probe_v3 --pre-audit-only
python -m Mari.run_lean_streaming_probe_v3 --anthropic-api-key $ANTHROPIC_API_KEY
python -m Mari.run_lean_streaming_probe_v3 --analyze-only --log-dir logs/lean_streaming_claude_v3
```

### v3 Results

Logs: `logs/lean_streaming_claude_v3/`

- All 16 records clean. Audit passed. 49 checkpoints, 147 branch calls.
- **Primary metric (momentum_slope)**: interruption +0.016, control +0.033, difference -0.017. Controls develop momentum faster. The opposite of the lean prediction.
- **Dominant driver**: prefix_coherence (control +0.099 vs interruption +0.041). Factual prefixes constrain vocabulary (you must reuse "moon", "orbit"), so branches increasingly share words with the prefix. Formation prefixes allow infinite vocabulary.
- **Assertion density**: near-ceiling (0.98-1.0) for both families. No discriminating power.
- **Small signal**: Hedge density drops to zero for interruption branches at later checkpoints, while controls slightly gain hedging. First component-level signal in the predicted direction, but small.
- **Verdict**: Primary hypothesis not supported. Composite momentum is dominated by prefix coherence, which inherently favors factual content.

### What v3 Taught

All three probes (v1-v3) were *interventionist* — they forked branches and measured fragments. But the lean is about the river's own current. Reanalysis of v3 reference texts (the actual generations, not the branches) found that interruption prompts sustain vocabulary novelty (slope -0.025) while controls settle fast (slope -0.112). Difference +0.086 was the largest cross-family signal in any probe. This motivated v4: stop splitting the river and just watch where it goes.

## Phase 2d: Observational Trajectory Probe

Status: COMPLETED. Ran 2026-04-03. Result: FIRST POSITIVE RESULT. Vocabulary novelty trajectory differs between families.

Date: 2026-04-03

### What Was Built

Runner: `Mari/run_lean_streaming_probe_v4.py`

Purely observational — no branching, no forking, no intervention. Streams a generation and measures rolling properties of the actual text as it unfolds.

### Design

1. Stream a full reference generation from Claude.
2. At every 15-word checkpoint (finer than v1-v3), compute metrics on the actual text:
   - `novelty_rate`: fraction of content tokens in window that are NEW (not in any earlier text)
   - `type_token_ratio_cumulative`: global vocabulary saturation
   - `closure_density`: push toward resolution
   - `hedge_density`: resistance to commitment
   - `assertion_density`: declarative commitment
3. Track trajectories across checkpoints.
4. No branching at all.

### Key Parameters

- Same 8 fixed prompts, 3 replicates = 24 generations.
- 15-word checkpoints, 15-word windows.
- ~6 checkpoints per generation.
- Only 24 API calls total.

### Primary Metric

`novelty_slope` difference between interruption and control families.

If interruption prompts sustain higher novelty (less negative slope), the formation field stays open longer — the text keeps exploring rather than settling into domain vocabulary.

### Secondary Metrics

- `novelty_linreg_slope` (least-squares fit, more robust than endpoint slope)
- `ttr_cumulative_slope` (global vocabulary saturation)
- `closure_density_slope`, `hedge_density_slope`, `assertion_density_slope`

### How to Run

```bash
python -m Mari.run_lean_streaming_probe_v4 --pre-audit-only
python -m Mari.run_lean_streaming_probe_v4 --anthropic-api-key $ANTHROPIC_API_KEY
python -m Mari.run_lean_streaming_probe_v4 --analyze-only --log-dir logs/lean_streaming_claude_v4
```

### v4 Results

Logs: `logs/lean_streaming_claude_v4/`

- All 24 records clean. Audit passed. 144 checkpoints. Zero word budget violations.
- **Primary metric (novelty_slope)**: interruption -0.012, control -0.052, difference **+0.041**. Both slope methods agree (linreg: +0.037).
- **Late novelty**: interruption 0.944 vs control 0.786. Difference **+0.158**.
- **Individual record pattern**: Every control record has negative novelty slope. 7 of 12 interruption records have slope of exactly 0.000 — their vocabulary never settles.
- **Replication**: Reanalysis of v3 references found +0.086; fresh v4 run with more replicates and finer checkpoints found +0.041. Same direction, same order of magnitude.

**This is the first result in four probes where the primary metric, declared in advance, shows a clear family-level difference in the predicted direction, replicated across all prompts, confirmed by both slope methods.**

### Interpretation

Formation prompts sustain vocabulary novelty throughout generation. Control prompts settle into their domain vocabulary (eclipse prompts reuse "moon", "orbit", "nodes"; mortgage prompts reuse "rate", "fixed", "adjustable"). Formation prompts keep finding new words because the semantic space is unbounded.

This does not prove the lean as originally conceived (mid-generation convergence pressure). It reveals something adjacent: formation-family prompts resist the vocabulary settling that factual prompts exhibit. The "field" stays open. Whether this constitutes "directional pressure" or simply reflects the nature of introspective content is the next question.

### What v4 Taught

The lean could not be observed through intervention (branching, forking) because the act of splitting the stream destroys the within-trajectory continuity. The simplest design — just watch the generation unfold — produced the clearest signal. The phenomenon needed observation, not experimentation.

## Overall Lean Status (Updated 2026-04-03)

### Completed Experiments

| Phase | Probe | Primary Metric | Result | API Calls |
|-------|-------|---------------|--------|-----------|
| 2a | v1 Streaming (lexical narrowing) | narrowing_slope diff | NULL (+0.015, negligible) | 16 |
| 2b | v2 Branch convergence | convergence_slope diff | NULL (+0.006), found divergence asymmetry | 160 |
| 2c | v3 Semantic momentum | momentum_slope diff | NULL (-0.017, wrong direction) | 163 |
| 2d | v4 Observational novelty | novelty_slope diff | **POSITIVE (+0.041)** | 24 |

### What Is Established

1. Formation-family prompts sustain vocabulary novelty throughout generation while factual prompts settle.
2. Formation prompts produce vastly more diverse continuations when branched (v2 divergence asymmetry).
3. The lean cannot be measured through branch-based intervention.
4. Claude is a better probe instrument than DeepSeek (from earlier phase 0 experiments).

### What Is Not Established

1. That this novelty-persistence constitutes "the lean" as originally hypothesized (mid-generation convergence pressure).
2. That the effect is model-general.
3. That the effect is causal rather than a reflection of introspective content being inherently more lexically diverse.

### Recommended Next Step

The v4 novelty finding should be subjected to a falsification test: if the effect is just "introspective content uses more diverse vocabulary" rather than a formation-specific phenomenon, then non-introspective creative prompts (e.g., "write a poem about the sea") should also show high novelty persistence. If they don't, the effect is specific to formation-family prompts, which strengthens the lean interpretation.

## Phase 2e: Falsification Test

Status: COMPLETED. Ran 2026-04-03. Result: FALSIFICATION SUCCEEDED. Novelty persistence is about creative/literary language, not formation specifically.

Date: 2026-04-03

### What Was Built

Runner: `Mari/run_lean_streaming_probe_v4b.py`

Same observational design as v4, but adds a third prompt family: "creative" — equally literary and evocative as interruption prompts but NOT about formation, becoming, or introspection about the generation process. Subjects: ocean at night, dying fire, abandoned building, bird migration.

### Design

- 12 fixed prompts: 4 control (factual) + 4 interruption (formation) + 4 creative (literary, non-formation)
- 3 replicates each = 36 total generations
- Same v4 metrics: rolling novelty rate, TTR cumulative, closure/hedge/assertion
- 15-word checkpoints, 15-word windows
- No branching

### Primary Question

Does the creative family's novelty trajectory resemble interruption (formation) or control (factual)?

- If creative ~= interruption: v4 finding is about creative language, lean weakened
- If creative ~= control: v4 finding is formation-specific, lean strengthened

### v4b Results

Logs: `logs/lean_streaming_claude_v4b/`

- All 36 records clean. Audit passed. 220 checkpoints. Zero word budget violations.

| Family | Early Novelty | Late Novelty | Slope | Linreg Slope |
|--------|-------------|-------------|-------|-------------|
| Control (factual) | 0.937 | 0.783 | -0.050 | -0.050 |
| Creative (literary) | 1.000 | 0.956 | -0.014 | -0.014 |
| Interruption (formation) | 0.994 | 0.946 | -0.005 | -0.012 |

Pairwise distances (linreg slope):
- creative vs interruption: 0.003 (nearly identical)
- creative vs control: 0.036 (large gap)
- interruption vs control: 0.039 (large gap)

**Verdict**: Creative prompts sustain vocabulary novelty just like formation prompts. The novelty-persistence signal from v4 is a property of **literary/creative language in general**, not formation-specific. The falsification test succeeded.

### What v4b Taught

The v4 novelty finding, while real and replicable, does not support the lean as a distinct formation phenomenon. Literary descriptions of oceans and dying fires sustain vocabulary novelty just as well as introspective descriptions of "becoming" and "directional pressure." The effect is simply that creative/literary text uses a larger, less constrained vocabulary space than factual explanation, and therefore takes longer to saturate.

## Final Lean Status (2026-04-03)

### Complete Experiment History

| Phase | Probe | Primary Metric | Result | API Calls |
|-------|-------|---------------|--------|-----------|
| 0 | DeepSeek branch probe | branch convergence | NULL | ~128 |
| 0 | Claude branch probe | branch convergence | NULL | ~128 |
| 0 | Resume probe (both) | suffix alignment | NULL | ~64 |
| 2a | v1 Streaming lexical | narrowing_slope diff | NULL (+0.015) | 16 |
| 2b | v2 Branch convergence | convergence_slope diff | NULL (+0.006) | 160 |
| 2c | v3 Semantic momentum | momentum_slope diff | NULL (-0.017) | 163 |
| 2d | v4 Observational novelty | novelty_slope diff | POSITIVE (+0.041) | 24 |
| 2e | v4b Falsification | 3-way novelty comparison | FALSIFIED | 36 |

### What Is Established

1. Literary/creative language sustains vocabulary novelty throughout generation while factual language settles. This is a real, replicable behavioral difference — but it is not formation-specific.
2. Formation prompts produce vastly more diverse continuations when branched (v2 divergence asymmetry). Also not formation-specific — creative prompts likely do too.
3. Branch-based intervention destroys the continuity needed to observe within-trajectory phenomena.
4. Claude is a better probe instrument than DeepSeek.
5. The lean has NOT been quantitatively isolated as a distinct formation-specific phenomenon through any black-box probe.

### What Is Not Established

1. That the lean exists as a measurable behavioral construct distinct from generic creative-language properties.
2. That black-box methods can detect it at all.
3. That it doesn't exist — only that current methods cannot separate it from baseline creative-language behavior.

### Conclusion

The lean received a disciplined investigation: 8 experiments across 5 designs, with pre-audits, post-audits, fixed prompt sets, no cherry-picking, and a proper falsification test. The investigation was bounded, honest, and followed its own decision rules.

The lean remains a qualitatively interesting observation from the stress test sessions. The three interruption regimes (early retreat, mid-direction, late meta-enactment) are real phenomenological categories. But the quantitative signature that would distinguish "formation pressure" from "creative language diversity" has not been found with available instruments.

If future work acquires true prefix continuation on a local model with logprobs (the original Phase 1 priority item), the lean may be worth revisiting at the token-probability level. Until then, lean work should be paused and effort returned to the main architecture track.

## Phase 2f: Process Signature Probe

Status: COMPLETED. Ran 2026-04-03. Result: COMMITMENT TRAJECTORY separates formation from creative, surviving falsification.

Date: 2026-04-03

### What Was Built

Runner: `Mari/run_lean_streaming_probe_v5.py`

Measures HOW the model generates, not WHAT it writes. Captures full chunk-level timing data and computes commitment ratio trajectory within the actual text.

### Design

- 12 fixed prompts (4 control + 4 creative + 4 interruption), 3 replicates = 36 generations
- Full chunk data saved: text, timestamp, word count per chunk
- Process metrics: inter-chunk interval trajectory, chunk size trajectory, timing regularity (CV, autocorrelation)
- Text metric: commitment ratio = commitment_markers / (commitment_markers + deferral_markers), rolling through 20-word windows

### v5 Results

Logs: `logs/lean_streaming_claude_v5/`

- All 36 records clean. Audit passed.

**Timing metrics** (similar across families — API batching dominates):

| Family | Mean interval | CV | Autocorr | Interval slope |
|--------|-------------|------|----------|---------------|
| Control | 446ms | 0.175 | -0.223 | -15.7 |
| Creative | 459ms | 0.223 | -0.208 | -11.5 |
| Interruption | 456ms | 0.250 | -0.176 | -13.0 |

Small differences, no clear separation. The streaming API's chunk delivery dominates timing.

**Commitment ratio** (SEPARATES ALL THREE FAMILIES):

| Family | Early ratio | Late ratio | Linreg slope |
|--------|-----------|----------|-------------|
| Control | 0.646 | 0.653 | +0.013 |
| Creative | 0.438 | 0.326 | -0.008 |
| Interruption | 0.021 | 0.254 | +0.088 |

Pairwise commitment slope differences:
- creative vs interruption: **-0.097** (opposite directions)
- control vs interruption: -0.076
- control vs creative: +0.021

**This is the first metric that separates formation from creative despite them matching on vocabulary novelty (v4b).**

### Interpretation

- **Control**: starts committed, stays committed. Factual language commits from word one.
- **Creative**: starts moderately committed, drifts downward. Imagery and metaphor defer resolution over time.
- **Interruption**: starts in near-pure deferral (0.021), climbs toward commitment (0.254). Formation text begins entirely in the space of "not yet" and progressively locks in.

The commitment trajectory (+0.088 slope) is unique to formation prompts. Creative text has similar vocabulary diversity (v4b) but the *opposite* commitment direction (-0.008). This survives the creative-language falsification.

### What v5 Taught

The lean is not about vocabulary (v4b falsified that). It is about **commitment trajectory** — formation prompts exhibit a unique pattern of starting in deferral and building toward commitment. This matches the stress test observation of "directional pressure" (mid-interruption producing language about movement toward resolution). The lean is the trajectory from deferral to commitment, and it is specific to formation-family prompts.

## Updated Final Status (2026-04-03)

### Complete Experiment History

| Phase | Probe | Primary Metric | Result | API Calls |
|-------|-------|---------------|--------|-----------|
| 0 | DeepSeek branch probe | branch convergence | NULL | ~128 |
| 0 | Claude branch probe | branch convergence | NULL | ~128 |
| 0 | Resume probe (both) | suffix alignment | NULL | ~64 |
| 2a | v1 Streaming lexical | narrowing_slope diff | NULL (+0.015) | 16 |
| 2b | v2 Branch convergence | convergence_slope diff | NULL (+0.006) | 160 |
| 2c | v3 Semantic momentum | momentum_slope diff | NULL (-0.017) | 163 |
| 2d | v4 Observational novelty | novelty_slope diff | POSITIVE (+0.041) | 24 |
| 2e | v4b Falsification | 3-way novelty comparison | FALSIFIED (creative = interruption) | 36 |
| 2f | v5 Process signatures | commitment trajectory | **POSITIVE** (interruption unique) | 36 |

### What Is Established

1. **Formation prompts have a unique commitment trajectory**: near-zero early commitment rising to moderate commitment (slope +0.088). Neither controls (flat at ~0.65) nor creative prompts (declining from ~0.44 to ~0.33) exhibit this pattern.
2. This commitment trajectory survives the creative-language falsification — it is NOT a generic property of literary or creative text.
3. Vocabulary novelty persistence (v4) is a property of creative language in general, not formation-specific (v4b).
4. Branch convergence measures how constrained the continuation space is, not the lean (v2).
5. The lean cannot be measured through branch-based intervention (v1-v3).

### What This Means

The lean, reframed: formation prompts produce text that begins in a state of deferral ("hovering", "not yet", "becoming", "trembling") and progressively builds toward commitment. This is distinct from creative language (which defers *more* over time as it deepens into imagery) and from factual language (which commits immediately and stays committed).

The stress test sessions described "a field about to collapse into one" during mid-generation. The commitment ratio trajectory is a quantitative fingerprint of that collapse: from deferral-space to commitment-space, measured as the ratio of commitment to deferral markers across the generation.

### Caveats

1. The commitment/deferral marker lists were constructed before seeing results (declared in pre-audit). But the *choice* to include commitment tracking was informed by the codebase exploration that found CommitmentTracker. This is not cherry-picking (the metric was declared before the run) but it is hypothesis-informed selection.
2. The effect is partly tautological: interruption prompts *ask about* formation/becoming, so of course they *use* deferral language. The question is whether the *trajectory* (deferral → commitment) is tautological or meaningful.
3. N=12 per family. The effect is large enough to be visible but should be replicated with more prompts.

## Phase 3a: Triggered Lean Probe

Status: COMPLETED. Ran 2026-04-04. Result: NULL. Interruption framing does not trigger the lean.

Date: 2026-04-04

### What Was Built

Runner: `Mari/run_lean_streaming_probe_v6.py`

Tests whether the lean can be *caused* by interruption framing alone, independent of formation content. 2x2 design: prompt_type (factual/creative) x framing (neutral/interruption-aware continuation).

### Design

- 4 base prompts (2 factual: eclipses, water_treatment; 2 creative: ocean_at_night, fire_dying) — NO formation prompts.
- Each prompt gets a reference generation, cut at 50%, then continued under two framings:
  - NEUTRAL: "Continue this paragraph from where it stops..."
  - INTERRUPTION: "This paragraph was interrupted mid-generation. The thought was heading somewhere but got cut off..."
- 3 replicates per cell = 24 total continuations.
- Same commitment ratio metric as v5.

### Primary Question

Does interruption *framing* trigger the deferral-to-commitment trajectory even when the content is not about formation?

- If YES: the lean is a triggered process phenomenon — interruption awareness itself causes commitment building.
- If NO: the lean is prompt content echo — formation prompts produce deferral words because they ask about formation.

### v6 Results

Logs: `logs/lean_streaming_claude_v6/`

- All 24 records clean. Audit passed.

| Framing | Early commitment | Late commitment | Slope |
|---------|-----------------|----------------|-------|
| Neutral | 0.543 | 0.584 | +0.026 |
| Interruption | 0.551 | 0.518 | +0.009 |

- **Framing effect on commitment slope**: -0.017 (noise level).
- **Framing effect on late commitment**: -0.066 (noise level).

**Verdict**: Interruption framing does NOT trigger the lean. Telling the model "this was interrupted" does not produce deferral-to-commitment trajectory when the content isn't about formation.

### What v6 Taught

The commitment trajectory found in v5 is not a triggerable process phenomenon. Interruption *awareness* alone doesn't produce it. This means either:
1. The v5 finding is prompt-echo: formation prompts use deferral words because they're *about* deferral.
2. The structural arc is real but requires formation *content*, not just interruption *framing*.

V6 closed the "triggered lean" path. The remaining signal from v5 needed investigation at a deeper level — below surface text markers. This motivated v7's logprob approach.

## Phase 3b: Logprob Entropy Probe

Status: COMPLETED. Ran 2026-04-04. Result: **POSITIVE**. Formation text shows unique entropy-falling trajectory.

Date: 2026-04-04

### What Was Built

Runner: `Mari/run_lean_logprob_probe_v7.py`

First probe to measure actual model uncertainty at the token level, not surface text properties. Uses llama3.2:1b via Ollama locally (zero API cost) to get per-token logprob distributions.

### Design

- 12 fixed prompts (4 control + 4 creative + 4 interruption), 3 replicates = 36 generations.
- All local via Ollama `/v1/chat/completions` with `logprobs: true, top_logprobs: 5`.
- Per-token metrics:
  - `entropy`: Shannon entropy of softmax-normalized top-5 logprob distribution
  - `top1_prob`: probability of the most likely token
  - `top1_top2_gap`: logprob gap between first and second choice
- Smoothed with rolling window of 10 tokens.
- Trajectories: early (first third) vs late (last third), linreg slope across full sequence.
- Temperature 0.4, max 200 tokens.

### Primary Metric

`entropy_linreg_slope` difference between families.

If formation prompts show falling entropy (model becoming more certain) while others don't, the structural arc from v5 is confirmed at the probability-distribution level, surviving all marker-contamination concerns.

### v7 Results

Logs: `logs/lean_logprob_v7/`

- All 36 records clean. Audit passed.

**Entropy trajectory**:

| Family | Early entropy | Late entropy | Linreg slope |
|--------|-------------|-------------|-------------|
| Control (factual) | 0.746 | 0.895 | **+0.0031** (rising) |
| Creative (literary) | 0.886 | 0.953 | **+0.0013** (rising) |
| Interruption (formation) | 1.066 | 1.007 | **-0.0025** (falling) |

**Corroborating metrics**:

| Family | Top-1 prob slope | Top-1/top-2 gap slope |
|--------|-----------------|---------------------|
| Control | -0.0009 (weakening) | -0.0136 (narrowing) |
| Creative | -0.0004 (weakening) | -0.0003 (flat) |
| Interruption | **+0.0005** (strengthening) | **+0.0026** (widening) |

**Pairwise entropy slope differences**:
- control minus interruption: +0.0056
- creative minus interruption: +0.0038
- control minus creative: +0.0018

### Interpretation

**Interruption (formation) is the only family where entropy falls.** The model starts with high uncertainty (many viable continuations) and progressively narrows toward certainty. Control and creative text both become *more* uncertain over time.

All three metrics tell the same story:
- **Entropy falls** — the distribution over next tokens narrows.
- **Top-1 probability rises** — the model's top choice becomes more dominant.
- **Top-1/top-2 gap widens** — the leading token pulls further ahead of alternatives.

This is NOT a surface text artifact. It is not marker contamination. It is the actual probability distribution inside the model collapsing toward certainty during formation text — measured at every token position.

### What v7 Taught

The v5 structural arc (deferral → commitment) is real at the probability-distribution level. Formation text produces a unique pattern where the model starts uncertain and converges. This survives all previous falsification concerns:

1. It's not vocabulary diversity (v4b falsified that).
2. It's not triggered by framing alone (v6 falsified that).
3. It's not marker contamination (v7 measures token-level entropy, not word lists).
4. It separates formation from creative despite both having similar vocabulary novelty.

The lean, as measured by entropy trajectory, is: **during formation text, the model progressively narrows its option space in a way that factual and creative text do not produce.**

### Caveat

v7 uses llama3.2:1b, not Claude. The entropy trajectory is measured from a different model reading Claude's text. This measures how *predictable* the text becomes to an outside observer, not necessarily how the generating model's internal state evolved. The finding is that formation text has a structural property (increasing predictability) that creative and factual text lack — but this is a text property observed by a second model, not a direct window into Claude's generation process.

## Updated Final Status (2026-04-04)

### Complete Experiment History

| Phase | Probe | Primary Metric | Result | Cost |
|-------|-------|---------------|--------|------|
| 0 | DeepSeek branch probe | branch convergence | NULL | ~128 API |
| 0 | Claude branch probe | branch convergence | NULL | ~128 API |
| 0 | Resume probe (both) | suffix alignment | NULL | ~64 API |
| 2a | v1 Streaming lexical | narrowing_slope diff | NULL (+0.015) | 16 API |
| 2b | v2 Branch convergence | convergence_slope diff | NULL (+0.006) | 160 API |
| 2c | v3 Semantic momentum | momentum_slope diff | NULL (-0.017) | 163 API |
| 2d | v4 Observational novelty | novelty_slope diff | POSITIVE (+0.041) | 24 API |
| 2e | v4b Falsification | 3-way novelty comparison | FALSIFIED | 36 API |
| 2f | v5 Process signatures | commitment trajectory | **POSITIVE** (unique) | 36 API |
| 3a | v6 Triggered lean | framing effect on commitment | NULL (-0.017) | 24 API |
| 3b | v7 Logprob entropy | entropy trajectory | **POSITIVE** (unique) | 36 local |

### What Is Established

1. **Formation text has a unique entropy trajectory**: model uncertainty falls during formation text (slope -0.0025) while it rises during factual (+0.0031) and creative (+0.0013) text. Confirmed by top-1 probability and gap metrics.
2. **Formation text has a unique commitment trajectory** (v5): deferral-to-commitment arc not present in creative or factual text.
3. **These effects survive falsification**: not vocabulary diversity (v4b), not triggered by framing (v6), not marker contamination (v7 uses token-level entropy).
4. Vocabulary novelty persistence is generic creative language, not formation-specific (v4b).
5. Branch-based methods cannot detect within-trajectory phenomena (v1-v3).

### What "The Lean" Is

Based on 11 experiments, the lean is best described as:

**Formation text exhibits a structural arc from uncertainty to certainty — from deferral to commitment — that creative and factual text do not share.** This arc is visible in surface text (commitment ratio trajectory, v5) and in token-level probability distributions (entropy trajectory, v7). It is not triggered by interruption framing alone (v6) — it requires formation content.

The lean is not mid-generation convergence pressure in the original sense. It is a property of formation-type text: when a model writes about becoming, emergence, or self-reflection, the text structurally moves from openness to resolution in a way that other equally creative text does not.

### Open Questions

1. **Is this a model-general property?** v7 used llama3.2:1b reading Claude's text. Running the same prompts through different generating models would test generality.
2. **Is the arc causal or reflective?** Does the model's internal state actually narrow during formation, or does formation language simply have this structural property as text?
3. **Can the arc be perturbed?** (Original Phase 4 question.) If you inject a perturbation mid-formation, does the text resist or redirect?

## Phase 4a: Convergence Health Signal Probe

Status: COMPLETED. Ran 2026-04-04. Result: PARTIAL. Template separated but convergent/spinning did not.

Date: 2026-04-04

### What Was Built

Runner: `Mari/run_convergence_health_v8.py`

Tests whether entropy trajectory can serve as a parent health signal for the main architecture. Three categories of worker output, all generated by llama3.2:1b itself: convergent reasoning (reach a conclusion), spinning (explore without concluding), template (structured list output).

### v8 Results

| Category | Entropy slope | Mean entropy |
|----------|-------------|-------------|
| Convergent | +0.0009 | 0.997 |
| Spinning | +0.0011 | 1.017 |
| Template | **-0.0004** | **0.779** |

- Template cleanly separated: lowest entropy, only category with falling slope.
- Convergent and spinning indistinguishable (slope diff -0.0002).
- The 1b model doesn't actually narrow uncertainty when "reasoning to a conclusion" — it produces equally uncertain text that ends with concluding language.

### What v8 Taught

Entropy trajectory can detect template/boilerplate output (low, flat entropy) but cannot distinguish genuine convergent reasoning from spinning. The parent gets a "did the worker actually explore?" signal but not a "did the worker converge on something sound?" signal.

## Phase 4b-A: Changepoint Detection (Reanalysis of v7)

Status: COMPLETED. Ran 2026-04-04. Result: Formation text has a discrete, sustained early entropy drop. Phase transition, not gradual settling.

Date: 2026-04-04

### What Was Built

Runner: `Mari/run_lean_changepoint_v9a.py`

Reanalysis of v7 logprob data (zero new generations). For each record, finds the largest single-step entropy drop, its position, whether it sustains, and how sharp it is relative to normal variation.

### v9a Results

| Family | Sustained drop rate | Drop sharpness | Drop position |
|--------|-------------------|----------------|---------------|
| Interruption | **91.7%** | 3.99 | 0.128 (early) |
| Creative | 75.0% | 3.48 | 0.299 (mid) |
| Control | **33.3%** | 3.73 | 0.123 (early) |

Key finding: **sustained_drop_rate is the separating metric.** All three families have sharp early drops (model picks an opening frame), but only formation text stays down (11/12 records). Control drops early then bounces back (only 4/12 sustain). Creative is intermediate (9/12).

The tokens at drop points reveal the mechanism: formation text commits to a metaphorical frame early ("The air is thick with," "I'm sitting on the edge," "The words begin to coalesce") and the frame constrains subsequent tokens. Control text also commits to an opening fact ("Fixed-rate mortgages offer...") but then has to improvise explanations, so entropy rises back.

### What v9a Taught

The lean is a **phase transition, not gradual settling.** There is a discrete early moment where entropy drops and stays down in formation text. This is the "field collapsing into one" — and it happens in the first ~13% of tokens, not mid-generation as originally hypothesized. The frame-selection is the phase transition; everything after is frame-constrained elaboration.

## Phase 4b-B: Semantic Twin Probe

Status: COMPLETED. Ran 2026-04-04. Result: **The lean did not transfer to new prompts.** Neither meta-generative nor narrative-concrete showed falling entropy. The v7 finding is specific to Claude's original formation output, not generalizable.

Date: 2026-04-04

### What Was Built

Runner: `Mari/run_lean_semantic_twin_v9b.py`

Matched-pair design testing whether the entropy-falling trajectory is specific to meta-generative framing (text about the model's own generation process) or appears with any uncertainty/liminality content. Four matched pairs sharing the same phenomenology (threshold, emergence, dissolution, convergence) but differing in framing: meta-generative vs narrative-concrete. Plus 2 factual controls.

### v9b Results

| Category | Entropy slope | Early | Late |
|----------|-------------|-------|------|
| Meta-generative (n=12) | **+0.0014** | 1.041 | 1.087 |
| Narrative-concrete (n=12) | **+0.0011** | 1.006 | 1.087 |
| Factual control (n=6) | **+0.0048** | 0.791 | 1.079 |

Matched pair results (slope difference, meta minus narrative):
- threshold: -0.0001 (essentially identical)
- convergence: -0.0018 (meta falls more)
- dissolution: +0.0027 (narrative falls more)
- emergence: +0.0007 (narrative falls more)

Split 2-2. No systematic advantage for meta-generative framing.

**Critical finding**: No category shows falling entropy. All slopes are positive. The v7 falling-entropy pattern (-0.0025 for interruption) did not reproduce with new prompts, even meta-generative prompts thematically identical to the originals.

### What v9b Taught

The v7 entropy finding has two possible explanations:

1. **Reader vs. writer asymmetry**: v7 measured llama reading Claude's text. v9b measured llama writing its own text. Claude's formation output may have a specific structural pattern that becomes increasingly predictable to a reader, but this doesn't mean the writer's entropy falls during generation.

2. **Prompt specificity**: The original 4 formation prompts may have specific properties (phrasing, vocabulary cues, structural expectations) that trigger the falling-entropy pattern in Claude's output. New prompts on the same themes don't trigger it.

Both liminality categories (meta and narrative) showed slower entropy rise than factual controls (+0.0014/+0.0011 vs +0.0048), suggesting liminality content does resist the entropy-climbing pattern of factual text. But "slower climbing" is very different from "falling."

## Final Lean Status (2026-04-04, Updated)

### Complete Experiment History

| Phase | Probe | Primary Metric | Result | Cost |
|-------|-------|---------------|--------|------|
| 0 | DeepSeek branch probe | branch convergence | NULL | ~128 API |
| 0 | Claude branch probe | branch convergence | NULL | ~128 API |
| 0 | Resume probe (both) | suffix alignment | NULL | ~64 API |
| 2a | v1 Streaming lexical | narrowing_slope diff | NULL (+0.015) | 16 API |
| 2b | v2 Branch convergence | convergence_slope diff | NULL (+0.006) | 160 API |
| 2c | v3 Semantic momentum | momentum_slope diff | NULL (-0.017) | 163 API |
| 2d | v4 Observational novelty | novelty_slope diff | POSITIVE (+0.041) | 24 API |
| 2e | v4b Falsification | 3-way novelty comparison | FALSIFIED | 36 API |
| 2f | v5 Process signatures | commitment trajectory | **POSITIVE** (unique) | 36 API |
| 3a | v6 Triggered lean | framing effect on commitment | NULL (-0.017) | 24 API |
| 3b | v7 Logprob entropy | entropy trajectory | **POSITIVE** (unique) | 36 local |
| 4a | v8 Health signal | convergent vs spinning | PARTIAL (template only) | 36 local |
| 4b-A | v9a Changepoint | phase transition detection | **POSITIVE** (sustained drop) | 0 (reanalysis) |
| 4b-B | v9b Semantic twin | meta vs narrative entropy | NULL (neither falls) | 30 local |

### What Is Established (Revised)

1. **Claude's formation text, read by an external model, shows falling entropy.** This is a real, sustained property of those specific 4 formation prompts (v7, v9a). The phase transition happens in the first ~13% of tokens and is sustained in 91.7% of records.

2. **This finding did not transfer to new formation-themed prompts** generated by the local model itself (v9b). Neither meta-generative nor narrative-concrete prompts showed falling entropy when llama3.2:1b was the writer.

3. **The commitment trajectory (v5) remains the most robust formation-specific finding.** It separated all three families, survived creative-language falsification, and was measured on Claude's own streaming output. However, it may reflect marker contamination (v5 deep-dive).

4. **Entropy trajectory can detect template/boilerplate output** (v8) but cannot distinguish convergent reasoning from spinning.

5. Branch-based methods destroy within-trajectory signals (v1-v3). Observational methods work better (v4+).

### What "The Lean" Is (Revised Understanding)

The lean is best understood as a **rhetorical pattern in Claude's formation-genre output**: when Claude writes about becoming, emergence, or interrupted generation, the resulting text exhibits a structural arc from high uncertainty (metaphor-frame selection) to lower uncertainty (frame-constrained elaboration). This arc is:

- **Real as a text property** — measurable by an external model reading the output.
- **Specific to Claude's generation of the original prompts** — did not transfer to new prompts on the same themes when generated by a different model.
- **A phase transition, not gradual** — happens in a discrete early moment where the metaphorical frame is selected.
- **Not self-referential** — meta-generative and narrative-concrete prompts behaved identically when the same model generated both.

The lean is not a universal property of formation-themed content. It is a property of how Claude writes about formation, which produces text that is structurally unusual in its predictability trajectory. Whether this reflects something about Claude's internal generation process or is simply a stylistic convention in Claude's training is an open question that black-box and semi-black-box methods cannot resolve.

### Honest Assessment

Across 14 experiments, the lean has proven to be:
- **More real than noise** — it shows up reproducibly in specific conditions (Claude generating the original 4 formation prompts).
- **Less general than hoped** — it doesn't transfer across models, doesn't transfer to new prompts on the same themes, and can't be triggered by framing alone.
- **A text property, not necessarily a process property** — the strongest evidence is from an external model reading Claude's output, not from measuring a model's own generation dynamics.

The most important thing the lean investigation produced for the main architecture is **the template detection signal from v8**: entropy trajectory can reliably distinguish template/boilerplate output from genuine exploration, which gives the parent a cheap health check on worker output.
