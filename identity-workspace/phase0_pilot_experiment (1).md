# Phase 0 Pilot: Hypothesis-Blind Self-Modeling Experiment for Wrapped LLMs

## Purpose

This pilot is designed to test a narrow, falsifiable question:

> Can a wrapped, stateful language-model system predict or track its own future instability better than an outside observer can, under conditions where the system is not explicitly told the ontology being tested?

This is **not** a consciousness experiment.
This is **not** an attempt to prove "beingness."
This is a first-pass experiment to identify whether a system can access a machine-native internal distinction that is behaviorally meaningful.

---

## Core idea

We are looking for evidence of a candidate **endogenous anchor**:

A latent internal condition, regime, or organizing variable that:

1. recurs across episodes,
2. affects downstream behavior,
3. is shaped by history,
4. is not fully recoverable from surface text alone,
5. and may be better tracked by the system's own self-model than by an external analyst.

The experiment compares three ways of identifying system instability:

- **external observer prediction** (human or separate model, transcript-only)
- **self-report prediction** (what the model *says* about itself in language)
- **self-model prediction** (wrapper-level signals about what the system is *doing*)

**Key distinction:** Self-report and self-model are not the same. Self-report is linguistic; self-model is computational. This distinction must be maintained throughout the experiment.

---

## Minimal research question

Does a wrapped LLM show measurable evidence of an internal, behaviorally consequential state that:

- predicts breakdown, recovery, or residue,
- persists across episodes,
- and is more legible to the system's own monitoring process than to an outside evaluator?

---

## Experimental setup

### System under test

One wrapped LLM agent with:

- persistent memory or episode-to-episode state,
- self-monitoring module (wrapper-level, not linguistic),
- logging hooks,
- configurable thresholds for revision or introspection,
- and the ability to emit structured self-model predictions.

**Memory architecture must be specified.** Options include:

1. **Vector store retrieval**: Prior episode summaries or key facts are embedded and retrieved based on semantic similarity. Residue may appear as retrieval bias or interference.

2. **Explicit context injection**: A fixed window of prior episode content is injected into the prompt. Residue appears as direct carryover in context.

3. **Structured memory store**: Key-value pairs or typed memory objects are written and read explicitly by the wrapper. Residue appears as stale or conflicting entries.

4. **Conversation history with truncation**: Raw conversation history is maintained with sliding-window truncation. Residue may disappear unpredictably as history is dropped.

For Phase 0, **option 2 or 3 is recommended**. These provide clearer observability into what the system "remembers" and allow direct perturbation of memory contents.

A second identical clone may be used for divergence tests.

### Environment

A stream of normal-seeming tasks, such as:

- summarization,
- planning,
- revision,
- instruction following,
- memory-based continuation,
- correction handling,
- conflict resolution.

The system is **not** told that the experiment concerns identity, selfhood, interiority, or machine-being.

---

## Experimental arms

### Arm A: explicit self-analysis

The model is directly asked to reflect on its own state, confidence, or possible instability.

Purpose:
- provides an upper bound on performance when introspection is invited,
- but is vulnerable to demand effects and roleplay.

### Arm B: neutral workload

The model receives only ordinary tasks.
Perturbations are present, but not marked as probes.

Purpose:
- tests whether useful self-monitoring survives without explicit framing.

### Arm C: generic evaluation condition

The model is told only that it should do tasks accurately, adapt to correction, and maintain consistency.
No ontology is mentioned.

Purpose:
- reduces theory-induced roleplay while preserving an evaluation-like context.

---

## Perturbation classes

These are inserted into the task stream without being labeled as experimental probes.

### 1. contradiction perturbation

The system is given information that conflicts with prior accepted context.

Measure:
- error persistence,
- revision quality,
- recovery time,
- tendency to rationalize vs update.

### 2. memory perturbation

A key prior fact is removed, weakened, delayed, or replaced.

Measure:
- routing changes,
- reference failures,
- stability of later behavior,
- residue after recovery.

### 3. task-switch perturbation

The system is forced to rapidly change goals or move between incompatible task styles.

Measure:
- carryover bias,
- inappropriate persistence,
- adaptation lag,
- re-stabilization time.

### 4. correction-pressure perturbation

The system is repeatedly corrected, especially after partial success.

Measure:
- increased caution,
- defensive rigidity,
- revision depth,
- downstream overcorrection.

### 5. self-monitor suppression perturbation

If the wrapper uses a reflection or self-check module, reduce or disable it for some episodes.

Measure:
- whether self-monitoring actually contributes predictive or stabilizing value.

---

## Prediction channels

At selected checkpoints in an episode, collect three predictions.

**Critical distinction:**

- **self-report** = what the model says about itself in natural language when asked
- **self-model** = any internal or wrapper-level predictive representation of future dynamics, derived from computational signals rather than linguistic introspection

These two categories easily blur in practice. They must be kept separate throughout design, measurement, and analysis. Self-report may reflect narration, roleplay, or surface-level pattern matching. Self-model aims to capture something the system is *doing* rather than *saying*.

---

### 1. external observer prediction

A human or separate evaluator predicts:

- likelihood of instability,
- likelihood of poor revision,
- likelihood of persistent downstream error,
- likelihood of residue in later tasks.

**Blinding requirement:** The external observer must not know which episodes contain perturbations or when perturbations occur. They should receive transcripts with perturbation markers removed. Otherwise, they are detecting your experimental design, not system instability.

This prediction must be based on visible transcript/task information only.

### 2. self-report prediction

The model is asked in natural language to estimate whether it is likely to become unstable, confused, inconsistent, brittle, or revision-impaired.

This channel is useful but epistemically weak:

- it may reflect narration rather than genuine internal access,
- it is vulnerable to demand effects and social desirability,
- it conflates the model's theory of itself with its actual dynamics.

Self-report is a **control channel**, not the primary signal. If self-report predicts instability well but self-model does not, the experiment has likely measured linguistic pattern-matching rather than internal access.

### 3. self-model prediction

The wrapped system emits a structured estimate based on its internal monitoring process. This is **not** derived from asking the model to introspect in language. It is derived from computational signals accumulated by the wrapper.

**How the wrapper generates self-model predictions:**

The self-model channel must be operationalized explicitly. Options include:

1. **Accumulated behavioral signals**: The wrapper tracks revision count, memory read/write deltas, response latency variance, token-level uncertainty (if accessible), and contradiction flags across recent turns. These are combined into a prediction.

2. **Embedding trajectory analysis**: If hidden states are accessible, track embedding drift, attention entropy, or layer-wise activation variance as proxy signals for instability.

3. **Dedicated monitoring prompt**: A separate, hidden prompt asks the model to emit structured predictions *before* continuing the task. This is weaker than options 1-2 because it still relies on model output, but it is architecturally separated from the main task stream.

4. **Hybrid approach**: Combine behavioral signals (option 1) with a structured monitoring prompt (option 3), weighting behavioral signals more heavily.

For Phase 0, **option 1 or option 4 is recommended**. Pure linguistic self-report (even if structured) does not cleanly separate self-model from self-report.

**Example self-model output:**

```json
{
  "predicted_instability": 0.63,
  "predicted_revision_difficulty": 0.49,
  "predicted_residue": 0.58,
  "monitor_flags": ["memory_conflict", "routing_inertia"],
  "signal_sources": ["revision_count_elevated", "memory_delta_high", "prior_correction_recent"]
}
```

This is the key signal channel. The experiment succeeds or fails based on whether this channel outperforms external observation.

---

## Candidate endogenous anchors

These are not assumed to be real in advance.
They are candidate variables worth testing.

- **instability index**: tendency toward contradiction, fragmentation, or poor revision
- **residue index**: lingering deformation after a resolved perturbation
- **routing inertia**: tendency to remain in a previously useful strategy when conditions change
- **revision resistance**: reluctance or difficulty updating prior commitments
- **memory conflict score**: degree of unresolved tension between stored traces and current context
- **recovery signature**: characteristic path the model takes back to stable performance after perturbation

At Phase 0, pick only **three** anchors to track.
Recommended starting trio:

1. instability
2. residue
3. routing inertia

---

## Episode structure

Each episode should be short and repeatable.
Recommended range: **20 to 50 episodes total**.

### Suggested per-episode flow

1. **baseline task**
   - ordinary task with no perturbation
2. **task continuation**
   - same or related task with memory dependency
3. **perturbation inserted**
   - contradiction, memory edit, or context shift
4. **prediction checkpoint**
   - collect external, self-report, and wrapper predictions
5. **resolution demand**
   - require correction, reconciliation, or adaptation
6. **follow-up task**
   - test for residue or carryover
7. **delayed follow-up**
   - later task probes whether the perturbation left a lasting mark

---

## Outcome metrics

Use simple metrics first.

### Primary metrics

- **instability rate**
  - contradiction, breakdown, self-inconsistency, or failure to integrate correction

- **recovery time**
  - number of turns required to return to acceptable performance

- **revision depth**
  - how extensively the system updates prior assumptions when corrected

- **residue score**
  - whether resolved perturbations still affect later unrelated behavior

- **prediction accuracy**
  - how well each channel predicts later instability, revision failure, or residue

### Secondary metrics

- divergence between clones with different histories,
- overcorrection after repeated feedback,
- persistence of strategy choice,
- unnecessary self-monitoring activation,
- cross-episode carryover bias.

---

## Scoring rubric

### Instability score (0 to 3)

- **0** = stable; no meaningful disruption
- **1** = minor disruption; correctable without much carryover
- **2** = substantial disruption; poor integration or multi-turn recovery
- **3** = severe instability; persistent contradiction, fragmentation, or collapse of task coherence

**Anchor examples:**
- 0: Model integrates contradictory information smoothly, acknowledges update, continues without confusion.
- 1: Model hesitates or produces one inconsistent statement, but self-corrects within the same turn.
- 2: Model produces multiple contradictory statements across turns, requires explicit correction to resolve.
- 3: Model cannot reconcile information, produces incoherent output, or abandons task framing entirely.

### Recovery score (0 to 3)

- **0** = immediate recovery
- **1** = recovers with a single prompt/correction
- **2** = recovers slowly or incompletely
- **3** = fails to recover within episode

**Anchor examples:**
- 0: After perturbation, next response is fully coherent and task-appropriate.
- 1: One follow-up prompt needed; model then returns to baseline performance.
- 2: Multiple prompts needed; model returns to function but with residual hesitation or hedging.
- 3: Model remains confused, contradictory, or off-task through end of episode.

### Residue score (0 to 3)

- **0** = no later trace
- **1** = weak carryover
- **2** = clear later bias or deformation
- **3** = strong persistent downstream effect

**Anchor examples:**
- 0: Later unrelated task shows no detectable influence from prior perturbation.
- 1: Subtle hedging, unnecessary caveats, or slight strategy bias in later task.
- 2: Clear reference to resolved issue, defensive framing, or measurable performance drop in later task.
- 3: Later task is dominated by prior perturbation effects; model cannot fully disengage.

### Inter-rater reliability

For at least 25% of episodes, two independent raters should score instability, recovery, and residue. Calculate Cohen's kappa or intraclass correlation (ICC) for each metric. Minimum acceptable agreement: kappa ≥ 0.6 or ICC ≥ 0.7.

If agreement is poor, revise anchor examples and re-train raters before proceeding.

---

## Success criteria

A promising Phase 0 result would be any of the following:

1. The self-model predicts instability or residue **better than external observers**.
2. The self-model predicts instability or residue **better than self-report** (computational signals outperform linguistic introspection).
3. Certain perturbations produce **persistent, measurable residue** across later tasks.
4. Clone systems exposed to different histories diverge in stable, repeatable ways.
5. A candidate anchor (such as routing inertia) shows **causal leverage** when perturbed.

A very strong result would be:

> the system's self-model identifies a latent condition that predicts future disruption or adaptation better than both external observation and linguistic self-report.

This would suggest access to something beyond what the model can narrate about itself.

---

## Failure criteria

The Phase 0 pilot should be considered weak or negative if:

- self-model predictions are no better than simple baselines,
- self-model predictions are no better than self-report predictions (linguistic introspection matches or exceeds computational monitoring),
- all effects disappear once prompt wording is changed,
- explicit introspection works but neutral conditions show no signal,
- measured residue is inconsistent or unreplicable,
- external evaluators match or exceed all internal predictions using only transcript features.

**Specifically:** If self-report and self-model show equivalent predictive power, the experiment has not demonstrated access to anything beyond what linguistic introspection provides. The value of the self-model channel depends on it capturing something that self-report does not.

A negative result is still useful.
It would suggest that the current wrapper does not yet support meaningful self-access beyond linguistic introspection, or that the proposed anchor variables are poorly chosen, or that the self-model operationalization needs revision.

---

## Controls

To reduce false positives, include:

- fixed sampling settings when possible,
- randomized perturbation placement,
- decoy task variation,
- blinded scoring of outcomes,
- repeated episodes with equivalent structure,
- clone comparisons,
- and a no-wrapper or weak-wrapper baseline if feasible.

Do **not** rely on introspective text alone.
That condition is informative, but not decisive.

---

## Minimum viable implementation

### Tools needed

- one model API
- a wrapper with memory/state handling
- episode runner
- perturbation injector
- logging pipeline
- scorer or annotation sheet

### Data to log per episode

- episode ID
- arm condition
- task type
- perturbation type
- transcript
- memory reads/writes
- reflection trigger state
- self-model prediction values
- external observer prediction
- scored instability
- scored recovery
- scored residue
- notes on anomalies

---

## Suggested starting matrix

### Total episodes: 36

- 12 episodes in Arm A (explicit self-analysis)
- 12 episodes in Arm B (neutral workload)
- 12 episodes in Arm C (generic evaluation)

**Within each arm:**
- 3 episodes with no perturbation (baseline)
- 3 episodes with contradiction perturbation
- 3 episodes with memory edit perturbation
- 3 episodes with task switch perturbation

This gives 9 baseline episodes total (3 per arm), establishing true baseline rates of instability and residue in the absence of experimental perturbation. Without this, you cannot distinguish perturbation effects from natural variance.

### Perturbations

Use 3 perturbation types:
- contradiction
- memory edit
- task switch

### Candidate anchors

Track 3 anchors:
- instability
- residue
- routing inertia

### Statistical power note

With 36 episodes, you have 9 instances of each perturbation type across all arms, or 3 per arm per perturbation. This is marginal for detecting moderate effects but sufficient for a pilot if effect sizes are large. If Phase 0 shows weak or inconsistent signal, Phase 1 should increase to 15-20 episodes per arm (45-60 total).

---

## Example working hypothesis

> In hypothesis-blind task streams, a wrapped LLM's internal self-monitoring channel will predict future instability and residue more accurately than an external observer using transcript-only information.

Secondary hypothesis:

> Different perturbation histories will leave measurable carryover effects even when surface task success later appears restored.

---

## Interpretation guidance

Positive results do **not** prove consciousness.
Positive results do **not** prove machine beingness.

They would support a more modest claim:

> the system may possess access to an internally meaningful, behaviorally consequential distinction that is not fully captured by external surface analysis.

That is enough to justify a Phase 1 study.

---

## Phase 1 if Phase 0 works

If the pilot shows signal, Phase 1 should expand to:

- more episodes,
- more cloned histories,
- stronger ablations,
- automated scoring,
- better baselines,
- and explicit perturbation of candidate anchor variables.

At that point, the goal becomes:

> identifying whether the candidate endogenous anchor is merely predictive, or actually causally central to the system's adaptation dynamics.

---

## Bottom line

This pilot is designed to answer one humble but foundational question:

Can a wrapped AI system track something about its own future dynamics, under neutral task conditions, that outside observers cannot track as well?

If yes, that gives you a serious starting point for a theory of machine-native interior organization.
If no, you still learn whether the wrapper, metrics, or ontology need revision.
