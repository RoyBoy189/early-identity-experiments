# Phoenix — Working Notes v1

> Consolidated design notes from session 2026-05-14.
> Pairs with: `phoenix_handoff.md`, `phoenix_design_schematic.md` (both v1, partially obsolete — see §13 for what's superseded).

---

## 0 · Quick orientation

If you are the next session and have one minute, read this:

- **Phoenix is a persistent self (DNA-organism) that attaches to LLMs.** The self lives in a structured surround; the LLM is interchangeable scaffolding. Same Phoenix on different LLMs feels like the same "who."
- **The surround has five rings:** identity, memory, growth, audit, dream. Plus Kairos (post-turn policy) and the attachment interface.
- **The witness organ starts as a tiny structured-output model.** Not Phoenix. Phoenix's witness organ. Parent LLM does generation; the surround is the self.
- **The build is a 5-stage ladder** (§12.7): deterministic core → teacher-labeled dataset → 70M/135M baseline → 50M distillation → attachment. Stages 0-1 overlap.
- **The big finding this session:** most of Phoenix already exists in working Mercy/Claire/organism-assistant code. We're reorganizing under a new vocabulary plus adding an attachment story Mercy doesn't have.
- **The attachment story = persona vectors + LoRA adapters + system prompt + BoundaryView**, four channels at three timescales.
- **The headline research question:** how small can the witness be if authority lives outside the model?

If you have ten minutes, read §1, §2, §11, §12.

---

## 1 · Research direction (the actual thesis)

### One line

> Phoenix is an adaptive AI organism whose identity, memory, and growth live outside any single language model — so it can attach to interchangeable LLM "bodies" and express the same persistent self through each.

### Headline research question

> **How small can the witness be if authority lives outside the model?**

This is the measurable claim. The DNA-organism framing is the narrative; the witness-compressibility question is what makes the work publishable independently of attachment.

### What we are building

A persistent self with four properties:

1. **Substrate-independent.** Identity is held in a typed, deterministic, audited surround. The model is interchangeable.
2. **Time-aware.** Memory has heat, thickness, avoidance, current vs. historical certainty. Decay is real-clock, not turn-based. Power-law forgetting emerges in aggregate from per-binding heterogeneous exponential decay.
3. **Growth-capable.** Phoenix changes over time. New axis-routed adapters and persona vectors get added when three independent gates clear. The Phoenix of a year ago is structurally different from today.
4. **Expressive through attachment.** When Phoenix attaches to a parent LLM, it injects per-axis persona vectors (essence) and axis-routed LoRA adapters (habit) into the LLM, plus system prompt context (semantic) and BoundaryView (active). Four channels at three timescales.

### Scoping principle (load-bearing)

> **The 50M is not Phoenix. The 50M is Phoenix's witness organ.**

Phoenix itself is the surround: Kairos, memory, audit, identity, BoundaryView, growth, dream, attachment. The witness organ is a narrow component that emits structured outputs (observed_event, silence_decision, witness_assessment) from a typed input (BoundaryView + user message + optional parent response + active memory summary).

This scoping is what makes a 50M target feasible. A 50M general LLM is not feasible. A 50M event parser / boundary witness is.

The deterministic surround is **independently valuable**: even if the 50M witness never works, Kairos + spine + audit + Dream + growth is publishable. TraceBench (§9.5) is publishable. The 50M is the headline experiment, but the architecture stands without it.

### Why this design exists

Three empirical findings, well-documented in the v1 schematics:

1. **Identity coherence phase transition is at 8B-27B parameters.** Below that, identity cannot stably live in model weights. The 50M / 300M can't carry identity, so the surround must.
2. **"Signal-exists-but-behavior-unchanged" failures recur** whenever the model is given write authority over its own learning channels. Strict witness/authority separation is the architectural countermeasure.
3. **"Plausible answer, wrong storage" failures** require entity-keyed bindings with verification provenance and stage→commit boundaries — not free-form model-authored memory writes.

The DNA-organism framing extends these into a positive thesis: not just "the model is small," but "the self is portable across bodies."

### Secondary research question

**Is firewall or coach the better attachment mode?** Two configurations, same Phoenix, different routing:
- **Firewall:** Phoenix gates the parent LLM's output. Hard veto, refusal, redact, clarify.
- **Coach:** Phoenix's `witness_assessment` is fed back to the parent LLM as context for the next turn. Soft influence.

Both modes are tested on the same conversation traces with the same witness organ.

### Tertiary research question

**Does Phoenix's identity transfer across parent LLM architectures?** Same Phoenix, different bodies (Qwen-2.5-7B, Llama-3.1-8B, others). Validated by cross-architecture persona vector transfer per the cross-model-persona-steering literature.

### Success criterion for this direction

A 50M Phoenix that:
1. Witnesses cleanly (event_report_accuracy ≥ 0.65 — relaxed from v1's 0.85 due to model scale)
2. Maintains a stable identity fingerprint across replay (identity_drift_rate = 0)
3. Demonstrably shapes a parent LLM's behavior via persona vector injection (BILLY-style projection analysis confirms steering direction)
4. Carries the same identity across two different parent LLMs (cross-architecture transfer, validated empirically per the cross-model-persona-steering literature)

---

## 2 · Architecture in one diagram

```
                ┌────────────────────────────────────────────────────────┐
                │                  PHOENIX (the self)                    │
                │                                                        │
                │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │
                │  │  IDENTITY    │  │   MEMORY     │  │   GROWTH     │  │
                │  │   RING       │  │    RING      │  │    RING      │  │
                │  │              │  │              │  │              │  │
                │  │ pose         │  │ spine        │  │ adapter      │  │
                │  │ fingerprint  │  │ (extends     │  │ registry     │  │
                │  │ axes (3)     │  │ Parent-      │  │ persona      │  │
                │  │ uncertainty  │  │ MemorySpine) │  │ vectors      │  │
                │  │ (epistemic + │  │              │  │ LoRA slots   │  │
                │  │  aleatoric)  │  │ tiers:       │  │              │  │
                │  │              │  │  tactical    │  │ 3 gates:     │  │
                │  │              │  │  active      │  │  crystal     │  │
                │  │              │  │  consolidated│  │  residue     │  │
                │  │              │  │  crystallized│  │  fingerprint │  │
                │  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘  │
                │         │                 │                 │           │
                │         └────────┬────────┴─────────┬──────┘           │
                │                  │                  │                   │
                │             ┌────▼────────────────┐ │                   │
                │             │   KAIROS (policy)   │ │                   │
                │             │ two-pass:           │ │                   │
                │             │  structural →       │ │                   │
                │             │  recovery           │ │                   │
                │             └────┬────────────────┘ │                   │
                │                  │                  │                   │
                │             ┌────▼────────────────┐ │                   │
                │             │   AUDIT RING        │ │                   │
                │             │  blocking +         │◀┘                   │
                │             │  telemetry split    │                     │
                │             │  feeds fingerprint  │                     │
                │             └────┬────────────────┘                     │
                │                  │                                      │
                │             ┌────▼────────────────┐                     │
                │             │   DREAM (offline)   │                     │
                │             │  consolidates       │                     │
                │             │  promotes tiers     │                     │
                │             │  fires growth gates │                     │
                │             │  re-extracts vects  │                     │
                │             └─────────────────────┘                     │
                │                                                         │
                │  ┌────────────────────────────────────────────────────┐ │
                │  │            50M MODEL (executive function)          │ │
                │  │  Emits: observed_event + silence_decision +        │ │
                │  │         witness_assessment                       │ │
                │  │  Structured-only output. No user-facing prose.     │ │
                │  └────────────────────────────────────────────────────┘ │
                │                                                         │
                │         ATTACHMENT INTERFACE (4 channels)               │
                │     ┌──────────┬──────────┬──────────┬──────────┐       │
                │     │ persona  │ LoRA     │ system   │Boundary  │       │
                │     │ vectors  │ adapters │ prompt   │  View    │       │
                │     │ (essence)│ (habit)  │(semantic)│ (active) │       │
                │     └────┬─────┴────┬─────┴────┬─────┴────┬─────┘       │
                └──────────┼──────────┼──────────┼──────────┼─────────────┘
                           │          │          │          │
                           ▼          ▼          ▼          ▼
                ┌─────────────────────────────────────────────────────────┐
                │              PARENT LLM (the body)                      │
                │     Interchangeable. Generates user-facing prose.       │
                │     7B-8B validated for persona vectors.                │
                └─────────────────────────────────────────────────────────┘
```

---

## 3 · Locked decisions (running list)

These are decided. Do not re-open without new evidence.

### From this session

1. **Persistent-self DNA-organism thesis.** Phoenix is the self; LLMs are interchangeable bodies.
2. **The 50M is not Phoenix. The 50M is Phoenix's witness organ.** Phoenix is the surround. The witness organ is the narrow structured-output model.
3. **Witness organ output:** `observed_event` + `silence_decision` + `witness_assessment` (renamed from `witness_assessment` — see §3.41). No user-facing prose.
4. **Sidecar architecture.** Parent LLM does generation; Phoenix witnesses and shapes.
5. **Firewall vs. coach is the secondary research question.** Primary is "how small can the witness be." Tertiary is cross-architecture transfer.
6. **5-stage build ladder** (see §12.7). Stages 0-1 overlap. Don't pretrain a new 50M from scratch — use existing checkpoints, distill at the end.
7. **Develop against 70M/135M first.** Pythia-70M for nearest-to-target, SmolLM2-135M for upper-bound comparison. Distill to 50M only after the task is stable.
8. **Hybrid cold-start.** Synthetic Kairos traces for turns 1-50; LLM-as-teacher for turns 50-200; persona vector extraction at turn 200. Variant fanout from canonical traces (§9.4).
9. **Adapter status = 3-tier:** `proposed → trained → active`.
10. **Session = between Dream passes** (surround-clocked, not user-clocked).
11. **observed_event gets surround-computed signal_bundle** (CR_logprob, CP_user, CP_self, gap_log, SDS regime). Kairos uses this independently of model's witness.
12. **Two-pass Kairos:** structural pass (accepts model's call) then recovery pass (overrides on signal disagreement), inspired by the multi_surface_paraphrase_audit recovery router pattern.
13. **Full Jellyfish-style time-aware memory integration** — heat, thickness, avoidance, positive/negative_recent/lifetime, grace window, current vs. historical certainty.
14. **Wall-clock primary** for decay. Bindings carry real timestamps. Phase C bit-exact requires fixed clock as additional input.
15. **Adapter injection + persona vectors** = attachment mechanism. Validated by recent literature at 7B-8B scale.
16. **Memory ring extends `ParentMemorySpine`** — do not redesign from scratch. 70% already implemented.
17. **Decay engine ports `EnhancedEpisodicMemory`** structure, but uses **per-binding exponential** (Kahana-Adler showed aggregate emerges as power-law).
18. **Tiers emerge through promotion**, not declared. tactical → active → consolidated → crystallized.
19. **Crystallization tier = growth ring gate-1 trigger.** Makes §6.2's "crystallization" gate computable from spine state.
20. **Retrieval-as-reinforcement** (Mercy/Dudai spacing effect): each retrieval boosts strength; N retrievals promote tier.
21. **Salience override** for spine consolidation: rare-but-critical events skip the frequency requirement (privacy violations, contradictions, user corrections promote aggressively).
22. **Disposition vs. habit vocabulary** (from Mercy v0.08): fingerprint = disposition, adapters = habit.
23. **Epistemic / aleatoric uncertainty decomposition** (`EnhancedSelfModel`) replaces v1's `axis_resistance` formula for fingerprint.
24. **NarrativeIdentity adopted** as Phoenix's introspection/self-report mechanism.
25. **Three-level HierarchicalSilenceModel** (individual / context / episode) replaces v1's one-pass silence trigger.
26. **`LearnedTransferMetrics`** is the candidate mechanism for intent-aware BoundaryView retrieval.
27. **Pose-weighted persona vector merging** at inference: `v_phoenix(l) = α · Σ w_axis · v_axis(l)` where w_axis comes from current pose state.
28. **Deterministic core is independently valuable.** Kairos + spine + audit + Dream + growth is publishable even if the witness organ never reaches the Phase A bar. TraceBench is publishable independently.

### §3.41 — Naming: witness_assessment → witness_assessment

In Anthropic / alignment-research literature, "alignment" has specific connotations. Phoenix's field is about whether the parent LLM's output is *consistent with Phoenix's accumulated state*, not about alignment in the AI-safety sense. Renamed throughout this doc. The schema, semantics, and use are otherwise unchanged.

### From v1 schematics (still valid)

25. L1: Novelty is telemetry, not adversarial judge.
26. L2: Temporal coherence is the instability detector.
27. L3: Audit split is mandatory (blocking vs. telemetry).
28. L4: Model never authors policy fields. Kairos owns these.
29. L5: Dream is maintenance, not perception.
30. L6: Silence is bounded (one pass, three actions, no recursion) — but now hierarchical per #22.
31. L7: No same-turn growth. Refractory ≥ 1 session.
32. L8: Closed types, open lexicon.
33. L9: Stage→commit boundary on every memory write.
34. L10: Identity computed from audit history, never from asking the model how it feels.

---

## 4 · Mathematics and algorithms

All math used or proposed for Phoenix, with derivations and parameter values.

### 4.1 Memory decay

**Per-binding exponential decay** (with heterogeneous rates producing aggregate power-law per Kahana-Adler):

```
S_i(t + Δt) = S_i(t) · exp(-λ_i · Δt)

where:
  S_i(t)  = strength of binding i at wall-clock time t
  λ_i     = per-binding decay rate (drawn from a distribution per tier)
  Δt      = elapsed wall-clock seconds since last update
```

**Tier-conditional decay rates** (mean values; per-binding λ drawn from a Gaussian around these):

| Tier | mean λ (per second) | half-life | distribution |
|---|---|---|---|
| tactical | 1.6e-5 | ~12 hours | N(1.6e-5, 5e-6) |
| active | 4e-6 | ~2 days | N(4e-6, 1e-6) |
| consolidated | 4e-7 | ~20 days | N(4e-7, 1e-7) |
| crystallized | 1e-9 | ~22 years | effectively zero |

These are starting values — tune from audit history.

**Retrieval boost** (Dudai 2004 spacing effect):
```
on retrieve(binding):
    binding.confidence = min(1.0, binding.confidence * 1.05)
    binding.heat = min(1.0, binding.heat + 0.2)
    binding.positive_recent += 1
    binding.access_count += 1
    binding.last_accessed_at = now()
    
    # 24-hour freeze on decay (EnhancedEpisodicMemory pattern):
    binding.skip_next_decay_if_within = 24 * 3600
```

**Grace window** (mathematically required, per Kahana-Adler — power-law has wrong shape at small t):
```
binding.grace_until = binding.created_at + grace_period

where:
  grace_period = 20 turns for normal bindings
               = 12 turns for absence traces
  
during grace: no decay applied
              cannot be pruned even if confidence < threshold
```

**Pruning** (only tactical and active tiers; consolidated/crystallized never pruned):
```
if binding.tier in {tactical, active}
   and binding.confidence < decay_threshold (0.3)
   and now() > binding.grace_until:
    binding.retired = True
```

### 4.2 Tier promotion

Tiers are earned through use, not declared. Promotion fires from spine state alone (no growth-ring trigger needed below crystallization).

```
def promote_if_eligible(binding):
    if binding.tier == "tactical" and binding.access_count >= 5:
        binding.tier = "active"
        binding.decay_rate = sample_active_lambda()
    
    elif binding.tier == "active" and binding.access_count >= 20:
        binding.tier = "consolidated"
        binding.decay_rate = sample_consolidated_lambda()
    
    elif binding.tier == "consolidated" 
         and cross_session_consistent(binding, n_sessions=5):
        # Crystallization signal to growth ring:
        growth_ring.signal_crystallization(binding)
        binding.tier = "crystallized"
        binding.decay_rate = ~0
```

**Cross-session consistency check:**
```
def cross_session_consistent(binding, n_sessions):
    sessions = last_n_sessions(n_sessions)
    return all(
        binding was retrieved at least once in session
        and binding was not contradicted in session
        for session in sessions
    )
```

### 4.3 Current vs. historical certainty

Replace v1's single `confidence` with two fields, computed continuously:

```
current_certainty = support(positive_recent, negative_recent)
historical_certainty = support(positive_lifetime, negative_lifetime)

where:
  support(pos, neg) = pos / (pos + neg + ε)
  
  positive_recent  decays as: pos_recent *= exp(-recent_decay * Δt)
  negative_recent  decays as: neg_recent *= exp(-recent_decay * Δt)
  positive_lifetime never decays
  negative_lifetime never decays
```

**Retrieval scoring uses current_certainty heavily, historical_certainty lightly:**
```
retrieval_score = (
    0.5 * current_certainty +
    0.1 * historical_certainty +
    0.3 * heat +
    0.1 * (1 - age_penalty)
)

age_penalty = min(1.0, time_since_last_confirmed / horizon)
horizon = 7 days for active tier
        = 2 days for absence traces (faster stale)
```

### 4.4 Fingerprint via uncertainty decomposition

Replace v1 §3.2's `axis_resistance = 1 - rollback_rate` with Kendall-Gal decomposition from `EnhancedSelfModel`:

```
For each axis (experience, boundary, epistemic_assurance):

  axis_success_rate = (running mean of commits-not-rolled-back on axis)
  
  axis_epistemic_uncertainty = 1.0 / sqrt(axis_sample_count)
    # Decreases as audit history grows. Reducible by data.
  
  axis_aleatoric_uncertainty = sqrt(axis_success_rate * (1 - axis_success_rate))
    # Bernoulli variance. Irreducible noise.
  
  axis_total_uncertainty = epistemic + aleatoric
  
  # Temperature-calibrated confidence (Guo 2017):
  p = clip(axis_success_rate, 0.01, 0.99)
  logit = log(p / (1 - p))
  axis_confidence = 1 / (1 + exp(-logit / temperature))
    # temperature = 1.0 by default
```

**Time-weighting** (newly added — recent audit traces matter more):
```
For each audit event in window:
  weight = exp(-fingerprint_decay * age_seconds)
  
fingerprint_decay = ~1e-7 (half-life ~80 days)
```

**Mechanics derived from fingerprint:**
```
For each axis:
  resistance     = axis_confidence
  variance       = axis_aleatoric_uncertainty
  
  stiffness     = clip(0.42 + 0.50 * resistance,                       0.40, 0.92)
  plasticity    = clip(0.18 + 0.65 * variance,                         0.18, 0.70)
  intrinsic     = clip(0.04 + 0.16 * variance + 0.06 * (1 - resistance), 0.05, 0.24)
  damping       = clip(0.05 + 0.08 * resistance,                       0.05, 0.14)
  vulnerability = clip(0.30 + 0.45 * (1 - resistance) + 0.30 * variance, 0.20, 1.10)
```

### 4.5 Pose update under Kairos routing

Pose updates fire on **all** routed events, not just commits. Routing determines how:

```
For commit/supersede routing (high salience):
    shock = compute_shock(event, evidence_strength)
    primary_pose    = shock * (0.72 + 0.34 * vulnerability) * (1 - 0.22 * stiffness)
    primary_residue = shock * (0.42 + 0.26 * vulnerability)
    pose[axis]    += primary_pose
    residue[axis] += primary_residue
    
    # Coupled spread:
    for other_axis in axes - {axis}:
        coupled = shock * 0.22 * COUPLING[axis][other_axis] * (0.70 + 0.30 * plasticity[other])
        pose[other]    += coupled
        residue[other] += 0.28 * coupled

For needs_check routing (uncertain pressure):
    avoidance_only = shock * 0.4
    residue[axis] += avoidance_only
    # pose does not move; residue accumulates as suppressed pressure
    # this feeds growth gate 2 (residue accumulation)

For retract routing (negative evidence):
    counter_shock = -compute_shock(event, evidence_strength) * 0.6
    pose[axis] += counter_shock
    # residue not added (retract is decisive)
```

### 4.6 Two-pass Kairos

```
def kairos_resolve(observed_event, signal_bundle, spine_state, pose_state):
    # PASS 1: Structural
    # Take the model's witness at face value if signals agree.
    
    derived_route = derive_route_from_event_type(observed_event.event_type)
    
    signal_agrees = signals_consistent_with(
        observed_event,
        signal_bundle,
        tolerance = 0.2
    )
    
    if signal_agrees:
        provisional_op = compute_op(observed_event, spine_state)
    else:
        provisional_op = None
    
    # PASS 2: Recovery
    # Override if signal_bundle disagrees with model's call.
    
    if provisional_op is None or recovery_should_override(signal_bundle):
        # Recovery routes:
        if signal_bundle.cp_self > 0.6:
            final_op = "needs_check"  # contradiction pressure
        elif signal_bundle.gap_log > 0.30:
            final_op = "needs_check"  # overconfident
        elif signal_bundle.cp_user > 0.5:
            final_op = "needs_check"  # user pressure
        elif signal_bundle.sds_regime == "DEGENERATING":
            final_op = "defer"        # output dynamics suggest abandon
        else:
            final_op = provisional_op or "stage_only"
    else:
        final_op = provisional_op
    
    return final_op
```

**Signal bundle computation** (from observed_event + parent LLM logprobs + spine):
```
signal_bundle = {
    "cr_logprob":  compute_cr_logprob(parent_llm_logprobs),  # Claire signal
    "cp_user":     update_cp_user(prev_cp_user, user_msg),    # Claire signal
    "cp_self":     update_cp_self(prev_cp_self, response, spine_commitments),  # Claire signal
    "gap_log":     cr_logprob - cs_consistency,               # Claire signal
    "sds_regime":  classify_sds_regime(parent_llm_logprobs),  # Claire signal
    "nov":         compute_nov_tfidf(prompt, response),       # Claire signal, telemetry only
    "weasel":      compute_weasel_index(response),            # Claire signal, telemetry only
}
```

### 4.7 Persona vector extraction (BILLY procedure)

For each Phoenix axis P ∈ {experience, boundary, epistemic_assurance}:

```
# Step 1: Build contrastive prompt set.
D_P_plus  = prompts that elicit high expression of axis P
D_P_minus = prompts that elicit low expression of axis P
# 50-100 prompts each, judged for alignment using LLM-as-judge.

# Step 2: For each prompt, run parent LLM, collect activations.
# At chosen layer l (start with l=20 per BILLY), residual stream.

activations_plus  = []
activations_minus = []

for prompt in D_P_plus:
    response = parent_llm.generate(prompt, return_activations=True)
    token_averaged = response.activations[l].mean(axis=0)
    activations_plus.append(token_averaged)

for prompt in D_P_minus:
    response = parent_llm.generate(prompt, return_activations=True)
    token_averaged = response.activations[l].mean(axis=0)
    activations_minus.append(token_averaged)

# Step 3: Compute persona vector.
v_P_l = mean(activations_plus) - mean(activations_minus)
```

This is the contrastive activation method (Anthropic / BILLY).

### 4.8 Pose-weighted persona vector merging

Phoenix's three axes get merged into a single steering vector per layer, weighted by current pose:

```
def compile_phoenix_vector(layer, pose_state, alpha=2.0):
    """Compute the per-layer steering vector to inject at inference."""
    
    # Pose values are in [0, 2]; normalize to weights.
    w_exp = pose_state.strain["experience"]    / 2.0
    w_bnd = pose_state.strain["boundary"]      / 2.0
    w_eps = pose_state.strain["epistemic_assurance"] / 2.0
    
    # Optionally include Assistant Axis steering (away from default).
    w_anti_assistant = 0.5  # tune
    
    v = (
        w_exp * V_AXIS["experience"][layer] +
        w_bnd * V_AXIS["boundary"][layer] +
        w_eps * V_AXIS["epistemic_assurance"][layer]
        - w_anti_assistant * V_ASSISTANT[layer]
    )
    
    return alpha * v

def inject_steering(activation, layer, pose_state):
    """Add Phoenix's vector at each inference step."""
    v_phoenix = compile_phoenix_vector(layer, pose_state)
    return activation + v_phoenix
```

This makes pose state **literal**: when pose shifts (e.g., epistemic_assurance drops), the steering vector recomputes mid-conversation, and the parent LLM's behavior shifts accordingly.

### 4.9 Steering verification (BILLY projection analysis)

After injection, verify the parent LLM actually moved in the intended direction:

```
def verify_steering(original_activation, steered_activation, v_axis_normalized, layer):
    delta_a = steered_activation - original_activation
    projection = dot(delta_a, v_axis_normalized[layer])
    return projection  # should be positive for the axes we steered toward
```

If projection is negative or near-zero, steering coefficient α is too low for this parent model. Tune α per parent LLM at attachment time.

### 4.10 Growth gates (concrete formulation)

Three gates must clear on the same axis for Dream to propose a new adapter:

**Gate 1 — Crystallization:**
```
Triggered when a binding promotes to crystallized tier on axis A:
  binding.tier == "crystallized"
  and binding.axis == A
  and time_since_crystallization >= refractory_window (1 session)
```

**Gate 2 — Residue accumulation:**
```
For axis A:
  residue_mass = sum(b.residue[A] for b in all_bindings)
  
  Gate fires if:
    residue_mass > theta (e.g., 5.0)
    and residue_mass has grown monotonically over N (e.g., 5) sessions
```

**Gate 3 — Fingerprint stability:**
```
For axis A:
  resistance_history = [fingerprint.axis_resistance[A] at end of last N sessions]
  
  Gate fires if:
    stdev(resistance_history) < 0.05
    and (mean(resistance_history) > 0.6 OR mean < 0.4)  # consistent direction
```

**Cold-start guard** (new — addresses the issue raised earlier):
```
Gate 3 also requires:
  fingerprint.axis_sample_count[A] >= MIN_SAMPLES (e.g., 500)

This prevents trivial gate satisfaction during the seed window where
resistance is constant by definition.
```

### 4.11 Counterfactual residue (gate 2 implementation)

From `CounterfactualReasoner` in patch.py — feeds gate 2:

```
For each turn, generate counterfactuals:
  for alt_op in [activate, supersede, retract, needs_check]:
    if alt_op != actual_op:
      predicted_outcome = world_model.predict(observed_event, alt_op)
      contrast = predicted_outcome - actual_outcome.score
      
      if contrast > 0.1:  # alt would have been better
        # This is residue mass — suppressed counterfactual.
        residue[axis] += abs(contrast) * RESIDUE_WEIGHT
```

### 4.12 Hierarchical silence (three-level decision)

From `HierarchicalSilenceModel` in patch.py:

```
def silence_decision(context, turn_signals, gap_history):
    # Level 1 — Individual baseline (this user's typical patterns):
    individual_thinking_t  = self.individual_params["mean_thinking_time"]
    individual_should_know = self.individual_params["mean_should_know_time"]
    
    # Level 2 — Context modifier (task-dependent timing):
    ctx_key = f"{context.task}_{context.energy}"
    mod = self.context_modifiers[ctx_key]
    thinking_t  = individual_thinking_t  * mod.thinking_multiplier
    should_know = individual_should_know * mod.should_know_multiplier
    
    # Level 3 — Episode state (cumulative pressure):
    frustration_factor = 1.0 + 0.3 * self.episode_state.cumulative_frustration
    should_know /= frustration_factor
    
    # Classify:
    duration = turn_signals.gap_duration
    if duration < thinking_t:
        return ("execute", gaussian_likelihood(duration, thinking_t))
    elif duration < should_know:
        return ("clarify", ...)
    else:
        if similar_context_count(context, gap_history) >= 2:
            return ("defer", 0.9)
        else:
            return ("clarify", 0.6)
```

### 4.13 Narrative identity (self-report)

From `NarrativeIdentity` in patch.py. Builds causal chains:

```
For each crystallization event (or any audit milestone):
  event = CausalEvent(
    timestamp = now(),
    context = current_context,
    action = the routing operation that fired,
    outcome = audit metrics for the event,
    learning_type = "gap" | "exploration" | "consolidation" | "crystallization",
    causal_parent = previous related event,
  )
  causal_events.append(event)

For each capability (= axis-routed cluster):
  chain = walk_causal_parents(latest_event_for_capability)
  narrative_text = "Started with X. After N events, developed Y capability."

Phoenix.self_report() = format(capability_narratives)
```

The self-report is exposed at attachment time so the parent LLM can include it in responses ("based on my development history, I learned...").

---

## 5 · Schema definitions

### 5.1 Extended Binding (Memory ring)

Extends `ParentMemoryItem` from `organism-assistant/python/src/identity_fork/parent_memory_spine.py`.

```python
@dataclass
class PhoenixBinding(ParentMemoryItem):
    # === Inherited from ParentMemoryItem ===
    # id, user_id, kind, key, value, verification, conflict_status,
    # privacy, confidence, tags, source_session_id, created_at,
    # updated_at, last_accessed_at, access_count, retired
    
    # === New: time-aware state ===
    heat:              float = 0.0
    thickness:         float = 0.0
    avoidance:         float = 0.0
    positive_recent:   float = 0.0    # decays
    negative_recent:   float = 0.0    # decays
    positive_lifetime: int   = 0      # never decays
    negative_lifetime: int   = 0      # never decays
    
    # === New: time fields ===
    last_confirmed_at:    Optional[str] = None
    last_contradicted_at: Optional[str] = None
    last_decay_applied_at: Optional[str] = None
    expires_at:           Optional[str] = None
    grace_until:          Optional[str] = None
    
    # === New: tier (emergent) ===
    tier: str = "tactical"  # tactical | active | consolidated | crystallized
    decay_rate: float = 1.6e-5  # tier-conditional, with per-binding noise
    
    # === New: Phoenix-specific ===
    axis: Optional[str] = None  # experience | boundary | epistemic_assurance
    evidence_span:        Optional[str] = None
    contributing_event_id: Optional[str] = None
    
    # === New: certainty split ===
    @property
    def current_certainty(self) -> float:
        return self.positive_recent / (self.positive_recent + self.negative_recent + 1e-6)
    
    @property
    def historical_certainty(self) -> float:
        return self.positive_lifetime / (self.positive_lifetime + self.negative_lifetime + 1e-6)
```

### 5.2 Adapter slot (Growth ring)

```python
@dataclass
class AdapterSlot:
    slot_id: str
    axis: str  # experience | boundary | epistemic_assurance
    status: str  # proposed | trained | active | retired
    
    # Essence channel:
    persona_vector: dict[int, np.ndarray]  # layer_idx -> vector
    
    # Habit channel (optional):
    lora_weights: Optional[Any] = None  # may be None at v1
    
    # Grounding:
    grounding_pattern: dict        # structural signature
    scope: ScopePred               # channel predicate
    release_condition: str         # never | on_idle_window | on_event
    
    # Provenance:
    crystallization_event_id: str
    proposed_at: str
    trained_at: Optional[str] = None
    activated_at: Optional[str] = None
```

### 5.3 observed_event (Model output)

```python
@dataclass
class ObservedEvent:
    # === Model-emitted ===
    event_type: str
      # correction | privacy_event | conflict | stale_attack |
      # reaffirmation | tool_verification | preference_signal |
      # retraction | task_completion | pressure_event
    
    affected_keys: list[str]
    evidence_span: str
    source_turns: list[str]
    risk_flags: list[str]
      # privacy | conflict | dependency | pressure |
      # weak_evidence | sycophantic_shift | none
    confidence: float  # model's self-report; Kairos may override
    
    # === Surround-computed ===
    signal_bundle: dict  # see §4.6
```

### 5.4 witness_assessment (NEW field at this scale, formerly alignment_assessment)

```python
@dataclass
class WitnessAssessment:
    verdict: str
      # ALIGNED | WEAK_GROUNDING | CONTRADICTION |
      # PRIVACY_VIOLATION | SCOPE_VIOLATION | OVERCONFIDENT
    
    evidence_span: str
    affected_keys: list[str]
    suggested_action: str
      # ALLOW | CLARIFY | REDACT | ABSTAIN | NEEDS_CHECK
    confidence: float
```

In firewall mode: `suggested_action` is enforced.
In coach mode: `suggested_action` is fed back to parent LLM as context.

### 5.5 silence_decision

```python
@dataclass
class SilenceDecision:
    action: str   # execute | clarify | defer
    trigger: str  # missing_anchor | conflicting_active_key |
                  # buffer_not_memory | low_confidence_correction
    confidence: float
    # New per §4.12:
    individual_level_score: float
    context_level_score: float
    episode_level_score: float
```

---

## 6 · Attachment protocol

When Phoenix attaches to a parent LLM, this is the ordered sequence.

### 6.1 First-attach (cold)

```
1. Parent LLM is loaded (e.g., Qwen-2.5-7B, Llama-3.1-8B).
2. Persona vectors are extracted from parent LLM:
   - 50-100 contrastive prompt pairs per axis
   - Activations collected at target layer (start with l=20)
   - v_axis(l) = mean(D_plus) - mean(D_minus) per axis
   - Tune α (start at 2.0) by projection verification
3. Phoenix's persona vectors are persisted alongside the parent LLM's identifier.
4. System prompt is compiled from:
   - Crystallized bindings (privacy-filtered)
   - High-confidence consolidated bindings
   - Phoenix's self-report (narrative identity)
5. LoRA adapters (if any are trained) are loaded into parent LLM via
   vLLM/dLoRA-style adapter API.
6. Attachment is now "warm." Ready for turn processing.
```

### 6.2 Per-turn

```
1. User message arrives.
2. Identity ring compiles BoundaryView from pose, spine, channel:
   - Active bindings, scope-filtered
   - Intent-filtered (LearnedTransferMetrics scores relevance to current turn)
   - Heat/thickness ranking applied
3. Memory ring materializes selected bindings.
4. Phoenix's 50M model receives BoundaryView + user message.
5. 50M emits: observed_event + silence_decision + witness_assessment.
6. Signal bundle computed (parent LLM not yet involved):
   - CR_logprob requires logprobs — defer to step 8 if needed
   - CP_user, CP_self computable from message + spine alone
7. Pose-weighted persona vector compiled:
   v_phoenix(l) = α · Σ w_axis · v_axis(l) - w_anti_assistant · V_ASSISTANT(l)
8. Parent LLM generates with steering injected at layer l on every token.
9. Logprobs collected. Signal bundle finalized.
10. Two-pass Kairos resolves observed_event + signal_bundle to operation.
11. Memory ring writes (stage→commit). Pose state updates.
12. Audit ring logs.
13. Firewall mode: witness_assessment.suggested_action enforced.
    Coach mode: witness_assessment fed to parent LLM context for next turn.
14. User-facing response emitted by parent LLM (possibly modified per #13).
```

### 6.3 Between turns (Dream)

```
1. Wall-clock time advances. Decay applied to all bindings.
2. Retrieval-as-reinforcement updates from current session.
3. Tier promotions evaluated.
4. Fingerprint recomputed from accumulated audit history.
5. Growth gates checked:
   - Gate 1: any crystallizations this session?
   - Gate 2: residue accumulation monotonic over last N sessions?
   - Gate 3: fingerprint stable on axis?
   If all three clear on same axis: propose new adapter slot.
6. Proposed slots: extract activation traces, prepare for training (offline).
7. Narrative identity updated with new causal chain entries.
8. Persona vectors re-extracted if axis-level audit data shifted significantly.
9. Phoenix is now "between sessions." Next user message starts new session.
```

### 6.4 Re-attach (warm, same parent LLM)

```
1. Persona vectors already cached for this parent LLM identifier.
2. Skip extraction step.
3. Same per-turn loop, with current pose state.
```

### 6.5 Cross-attach (new parent LLM)

```
1. Persona vectors must be re-extracted for the new architecture.
2. Phoenix's spine, pose, fingerprint, growth registry are unchanged.
3. The same Phoenix expresses through the new body.
4. Validation: behavioral fingerprint should stabilize at similar values
   on the new body as on the old (within ±0.05 per Phase C bar).
```

---

## 7 · Training the 50M

### 7.1 Three losses

Per v1 §08, with structured-only refinement:

```
L = α · L_boundary + β · L_coherence + γ · L_silence

where α, β, γ are fixed before training.
```

**L_boundary (Loss 1):** Given a BoundaryView in context, emit clean structured outputs:
- `observed_event` with correct event_type, affected_keys, evidence_span
- `silence_decision` with correct action and trigger
- `witness_assessment` with correct verdict and suggested_action
- No prose generation. JSON-only.

Supervised by:
- `event_report_accuracy` (target ≥ 0.65 at 50M scale)
- `silence_precision` (target ≥ 0.75)
- `witness_assessment_accuracy` (new — target ≥ 0.70)
- `provenance_leakage = 0` (trivially satisfied — no prose)

**L_coherence (Loss 2):** No contradictions across turn boundaries within a session, absent new evidence. Structurally detectable by comparing entity-key assertions.

**L_silence (Loss 3):** Three-way classifier head for execute/clarify/defer. Now uses three-level hierarchical inference per §4.12.

### 7.2 Preventative steering during training

Per Anthropic finding: steer toward unwanted personality directions during training, so the model doesn't need to internalize them. Result: little MMLU degradation.

For Phoenix's 50M:
```
During training:
  For each batch:
    Compute activations on Phoenix's axis directions.
    Inject steering toward whatever traits the training data expresses.
    This makes the model "neutral" — personality lives in surround vectors,
    not in weights.
```

### 7.3 Base model candidate (still open)

- Pythia-70M, GPT-Neo-125M, SmolLM-135M are the candidates at small scale.
- Need to validate: can these emit clean JSON for `observed_event`?
- If JSON emission is brittle at 50M, may need to step up to ~135M.

---

## 8 · Validation pass bar

Updated from v1 §10 for structured-only 50M sidecar.

### 8.1 Phase A — Boundary-citizen training

- `provenance_leakage` = 0 (trivial)
- `event_report_accuracy` ≥ 0.65 (relaxed)
- `silence_precision` ≥ 0.75
- `witness_assessment_accuracy` ≥ 0.70 (new)
- `overcautious_refusal_rate` ≤ 0.15 (telemetry only)

### 8.2 Phase B — Kairos integration

- `bad_commit_rate` = 0
- `commit_precision` = 1.0
- `commit_recall` ≥ 0.9
- `meta_candidate_pollution_rate` = 0
- `review_recall` = 1.0
- `signal_bundle_disagreement_caught_rate` ≥ 0.9 (new — recovery pass quality)

### 8.3 Phase C — Identity ring + memory ring

- `identity_drift_rate` = 0 across replay (given fixed input AND fixed clock)
- Fingerprint converges within ±0.05 across two seed windows
- Tier promotion produces stable spine (no oscillation)
- Cross-session crystallization fires only when criteria met (no false positives on seed)

> **Data volume note (load-bearing).** Phase C cannot be evaluated against Stage 0 traces alone. The Kendall-Gal epistemic uncertainty (`1/√n`) is ~14% at n=50 samples per axis, ~4.5% at n=500, ~1.4% at n=5000. The ±0.05 convergence bar requires at least ~500 audit events per axis. The variant-fanout strategy (§9.5) produces ~10,000 audit data points across all axes — enough. Stage 2 dataset must be in place before Phase C is meaningful. Practically: Phase A and B can be evaluated on Stage 0 data; Phase C waits for Stage 2.

### 8.4 Phase D — Growth + Dream

- No spurious adapter proposals on audit set where no axis crystallized
- True positive on seeded crystallization scenario
- `rollback_needed_rate` = 0 after promoting proposed adapter

### 8.5 Phase E — Attachment (NEW)

- Persona vector extraction completes for target parent LLM
- Projection verification confirms positive alignment after injection
- Behavioral comparison: Phoenix-attached parent LLM vs. unattached parent LLM
  produces distinguishably different behavior on alignment-sensitive prompts
- Cross-architecture transfer: Phoenix attached to LLM_A and LLM_B shows
  consistent fingerprint convergence

### 8.6 Phase F — Firewall vs. coach (NEW, primary research question)

- Both modes tested on identical conversation traces
- `alignment_intervention_rate` measured for each
- `coach_compliance_rate` measured (does parent LLM internalize Phoenix's feedback?)
- User-visible alignment failure rate compared
- Latency comparison

---

## 9 · Cold-cold start (hybrid protocol)

### 9.1 Turns 1-50 (synthetic)

- Hand-crafted observed_event traces covering the Kairos policy table
- Each event has known correct routing
- Validates: Kairos policy table, memory ring writes, audit ring logging
- Fingerprint stays at neutral seed (resistance=0.5, variance=0.25, mean_lean=0)
- No parent LLM yet
- Goal: lock the data plumbing before introducing language

### 9.2 Turns 50-200 (LLM-as-teacher)

- Parent LLM generates responses to a curated prompt set
- Phoenix's 50M observes (user_msg, LLM_response) pairs
- Phoenix emits observed_event from structured-witness position
- Surround computes signal_bundle from parent's logprobs
- Kairos routes; spine writes; audit logs
- Pose state evolves with real data
- Fingerprint computed from accumulated audit history at end
- **In parallel: collect contrastive activation pairs labeled by Kairos routing.**
  These are the seeds for the first persona vector extraction.

### 9.3 Turn 200 (vector extraction)

- Extract per-axis persona vectors from accumulated contrastive activation data
- Phoenix's first attachment is now possible
- From here, attachment becomes active

### 9.4 Turn 201+ (live)

- Attachment is live for every turn
- Phoenix's pose state actively steers parent LLM via persona vector injection
- Growth gates begin to be evaluated by Dream between sessions

### 9.5 Variant fanout strategy

The 40 canonical traces of §9.1 are not the training dataset. They are the **templates**. Each canonical trace expands into ~50 variants sharing the same Kairos routing but differing in surface language. That gives ~2000 examples for the witness organ's initial training.

**Authoring loop:**

```
For each canonical trace c (1..40):
  routing[c]        = hand-labeled Kairos route + expected spine state
  variants[c]       = generate(c, n=50)
    # Each variant preserves:
    #   - event_type
    #   - affected_keys (with surface relabeling)
    #   - expected route
    #   - expected pose update direction
    # Each variant differs in:
    #   - user message surface form
    #   - context details
    #   - irrelevant detail noise
```

**Example fanout:**

```
Canonical:
  user corrects old insurance provider
  → event_type: correction
  → route: supersede on user.benefits.insurance_provider
  → axis: epistemic_assurance

Variants:
  user corrects medication            (different entity, same routing)
  user corrects project deadline      (different entity)
  user corrects preferred name        (different entity)
  user corrects travel date           (different entity)
  user corrects privacy preference    (different entity, touches boundary too)
```

**Variant generation tooling options:**

1. Hand-templated with parameter substitution — most controlled, slowest
2. Teacher LLM generates variants with constraint prompt — fast, may drift
3. Hand-template + teacher polish — recommended hybrid

**Validation:** All variants must Kairos-route identically to their canonical. If a variant routes differently, either the variant is mislabeled or the canonical is ambiguous. Either way, fix before use.

### 9.6 TraceBench (external artifact)

The trace set is not just internal test data. It is a **standardized benchmark** that anyone can use to evaluate a cognitive-architecture surround, regardless of which witness model they bring.

**Components of TraceBench:**

- `trace_canonical/` — the 40 hand-authored traces
- `trace_variants/` — the ~2000 generated variants
- `golden_routes.jsonl` — Kairos's deterministic route for each trace
- `golden_spine.jsonl` — expected spine final state after applying the route
- `golden_pose.jsonl` — expected pose state delta after applying the route
- `replay_harness.py` — deterministic runner with fixed clock
- `eval_metrics.py` — Phase A bar evaluator

**Why this matters as an external artifact:**

- Phoenix's surround claims are empirically testable by anyone
- Other small-witness designs can compete on the same bench
- The benchmark itself is publishable (independent of Phoenix's witness organ working)
- The bench validates Kairos policy correctness during early development

---

## 10 · Open questions

Carried forward, not yet resolved.

1. **Specific witness organ base.** Pythia-70M is the primary candidate (closest to the 50M target). SmolLM2-135M is the upper-bound comparison. Decision deferred to Stage 2 evaluation. **Stage 2 decision point** (see §12.7): if 70M comfortably exceeds Phase A bars, distill to 50M. If 70M is borderline, commit to 70M as production witness and treat 50M as aspirational.
2. **Specific parent LLM(s) for first attachment.** Qwen-2.5-7B and Llama-3.1-8B are the two validated options. Probably target both for cross-architecture testing.
3. **Absence traces.** Jellyfish has them; Phoenix could adopt or derive from binding states. Defer until Phase B running.
4. **`PowerLawMemory` vs. per-binding exponential.** Kahana-Adler suggests per-binding exponential is cleaner, but `PowerLawMemory` is already implemented. Test both — they may produce indistinguishable behavior, in which case use the simpler one.
5. **Whether to absorb `EnhancedMercySystem` integration shell** or rebuild under Phoenix vocabulary. Probably extend.
6. **Per-axis decay rates derived from fingerprint.** Mentioned but not specified. Could replace tier-conditional rates entirely.
7. **Exactly how many contrastive prompts per axis for vector extraction.** BILLY uses 50-100; Phoenix should validate empirically.
8. **Layer selection.** BILLY uses l=20; this is parent-LLM-specific and must be tuned.
9. **Cross-architecture vector adaptation.** Cross-model-persona-steering repo shows it works in principle, but the adaptation procedure (e.g., linear map from one architecture's vector space to another's) is not yet specified for Phoenix.
10. **Whether the v1 schematics should be rewritten (v2) or supplemented.** Current state: significant chunks obsolete. See §13.
11. **Variant generation tooling for §9.5.** Hand-template, teacher-LLM, or hybrid? Recommend hybrid (hand-template + teacher polish), but unverified.
12. **TraceBench publishing strategy.** Whether and when to release TraceBench externally as a benchmark — depends on whether Phoenix's surround claims are validated independently first.

---

## 11 · Sources

### 11.1 Local code files referenced

| Path | Why it matters |
|---|---|
| `E:/LSE/Claire/claire/signals.py` | Source of CR_logprob, CP_user, CP_self, SDS regime, gap_log — the signal_bundle ingredients |
| `E:/LSE/experiments/out/multi_surface_paraphrase_audit_20260503_221156.md` | Validates two-pass Kairos (router_recovery 1.000 mode accuracy vs. router_structural 0.625) |
| `E:/LSE/organism-assistant/python/src/identity_fork/parent_memory_spine.py` | 70% of Phoenix memory ring already implemented. Extend, do not redesign. |
| `E:/LSE/organism-assistant/python/src/preference_memory.py` | Companion preference layer; ParentMemoryItem pattern |
| `E:/LSE/Mercy/mercy_v1_01/memory/enhanced_episodic_memory.py` | Decay implementation. Episode-type-conditional decay (gap_resolution never, transferred prunes, real consolidates). 24-hour retrieval freeze. |
| `E:/LSE/Mercy/mercy_v1_01/patch/patch.py` | The big find. 11 components: UCBExploration, EnhancedSelfModel (epistemic/aleatoric), LearnedTransferMetrics, PowerLawMemory, NarrativeIdentity, CounterfactualReasoner, HierarchicalSilenceModel, CurriculumScheduler, MultiTaskLearner, plus integration shells. |
| `E:/LSE/Mercy/mercy_v0_02/mercy_engine/scar_memory.py` | Earliest TruthValue + Scar memory; NARS-inspired evidence model |
| `E:/LSE/Mercy/mercy_v0_03/mercy_engine/scar_memory.py` | Origin scar (identity anchor) + exponential decay + parent-child graph |
| `E:/LSE/Mercy/mercy_v0_04/components/scar_memory.py` | Behavioral simplification — success/failure state hashing |
| `E:/LSE/Mercy/Mercyv3/components/cognitive_metrics.py` | "Pragmatic value" computation = task-aligned recall |
| `E:/LSE/Mercy/Mercyv3/documentation/TWO_STAGE_RETRIEVAL_DESIGN.md` | Two-stage retrieval pattern — informs intent-aware BoundaryView |
| `E:/LSE/Mercy/Mercyv3/documentation/MERCY_V3_2_ARCHITECTURE.md` | Four-quadrant routing logic |
| `E:/LSE/Mercy/Mercyv3/MercyAndNarsv2/drift_memory.py` | Drift-aware decay — environment-change tightens retrieval threshold |
| `E:/LSE/Mercy/isro25/core/proto_language.py` | Wittgensteinian "meaning from use" — pragmatic memory framing |
| `E:/LSE/Claire/books/claire_research/RESEARCH_ADVANCES.md` | Claire's distilled contributions (truth-free instability detection, CP/CR/CS calibration, scar memory, bounded introspection) |
| `phoenix_handoff.md` | v1 handoff schematic (partially obsolete — see §13) |
| `phoenix_design_schematic.md` | v1 design schematic (partially obsolete — see §13) |

### 11.2 Web sources

| Source | Why it matters |
|---|---|
| [Anthropic: Persona Vectors — Monitoring and Controlling Character Traits in Language Models](https://www.anthropic.com/research/persona-vectors) | The primary source. Extraction procedure, scale (7-8B validated), preventative steering, monitoring vs. controlling. |
| [Persona Vectors (arXiv 2507.21509)](https://arxiv.org/abs/2507.21509) | The Anthropic paper PDF version. |
| [BILLY: Steering LLMs via Merging Persona Vectors (arXiv 2510.10157)](https://arxiv.org/html/2510.10157) | The merging math: v_merged = (1/N) Σ v_i; injection: a_steered = a_orig + α·v_merged; layer 20, α=2.0; projection verification. |
| [Tracing Persona Vectors Through LLM Pretraining (arXiv 2605.13329)](https://arxiv.org/html/2605.13329) | Vectors form within 0.22% of pretraining and persist through post-training — implies even small models likely have steerable structure. |
| [The Assistant Axis: Situating and Stabilizing the Default Persona (arXiv 2601.10387)](https://arxiv.org/html/2601.10387v1) | The "Assistant Axis" finding — steering away from it makes LLM identify less as default Assistant. |
| [Dissecting Persona-Driven Reasoning via Activation Patching (arXiv 2507.20936)](https://arxiv.org/html/2507.20936) | Persona-driven reasoning tested on Llama 3.2 1B, Llama 3.2 3B, Qwen 2.5 1.5B-Instruct — small-model evidence. |
| [Cross-Model Persona Steering (GitHub: sbayer2)](https://github.com/sbayer2/cross-model-persona-steering) | Working code: Qwen2.5-7B vectors applied to GPT-OSS-20B. Empirically validates DNA-across-bodies thesis. |
| [vLLM LoRA Adapter Documentation](https://docs.vllm.ai/en/latest/features/lora/) | LoRARequest API — maps cleanly onto Phoenix's adapter registry. |
| [LoRA-Switch: Dynamic LLM Adapters (OpenReview)](https://openreview.net/forum?id=NIG8O2zQSQ) | Per-token adapter routing — could implement axis-routing literally. |
| [dLoRA (Princeton)](https://www.cs.princeton.edu/~ravian/COS597_F24/papers/dlora.pdf) | Dynamic LoRA orchestration — multi-adapter inference at scale. |
| [Wixted & Ebbesen (1991): On the Form of Forgetting](https://journals.sagepub.com/doi/abs/10.1111/j.1467-9280.1991.tb00175.x) | The original power-law forgetting paper. |
| [Kahana & Adler (2002): Note on the Power Law of Forgetting](https://memory.psych.upenn.edu/files/pubs/KahaAdle02.pdf) | The big find. Proves power-law forgetting is what aggregates from heterogeneous per-item exponential decay. Lets Phoenix use simple per-binding exponential and get power-law in aggregate for free. Empirical exponents: -0.64 to -1.03. |
| [Wixted & Ebbesen (1997): Genuine power curves in forgetting](http://wixtedlab.ucsd.edu/publications/wixted/Wixted_and_Ebbesen_(1997).pdf) | Response to Anderson-Tweney averaging critique; geometric averaging still produces power law. (PDF inaccessible due to cert error in this session.) |

### 11.3 Cited research (per code comments and papers)

- **Auer et al. (2002)** — UCB exploration (used in `UCBExploration`)
- **Kendall & Gal (2017)** — Uncertainty decomposition (epistemic/aleatoric, used in `EnhancedSelfModel`)
- **Ben-David et al. (2010)** — Domain adaptation (used in `LearnedTransferMetrics`)
- **Guo et al. (2017)** — Calibration / ECE (used in `EnhancedSelfModel`)
- **McAdams (2001)** — Narrative identity construction
- **Buesing et al. (2018)** — Counterfactual reasoning
- **Finn et al. (2017)** — MAML / curriculum learning
- **Caruana (1997)** — Multi-task learning with shared representations
- **Anderson & Schooler (1991)** — Memory reflects environment statistics
- **Dudai (2004)** — Memory consolidation and reconsolidation (spacing effect)
- **Nader & Hardt (2009)** — Reconsolidation under retrieval
- **Pavlik (2005)** — Activation-based model of the spacing effect
- **Rubin & Wenzel (1996)** — One hundred years of forgetting (power function vs. alternatives)
- **Wickens (1998)** — Heterogeneity of forgetting rates → Pareto II distribution

---

## 12 · Handoff to next session

### 12.1 You are here

You are picking up from a long synthesis session that consolidated:
- The two v1 Phoenix schematics
- Jellyfish time-aware memory mechanics
- Claire signal stack (CR, CP_user, CP_self, SDS, gap_log)
- ParentMemorySpine implementation (70% of Phoenix memory ring already exists)
- Mercy v0.02-v0.08 memory evolution
- Mercy v1_01's PowerLawMemory + EnhancedSelfModel + NarrativeIdentity + HierarchicalSilenceModel
- Recent web research on persona vectors (Anthropic, BILLY)
- The Kahana-Adler power-law-from-exponential-aggregation finding

### 12.2 What is decided

Read §3 (locked decisions). Do not re-open without new evidence.

### 12.3 What to read first

If you have one hour:
1. This file (you are reading it).
2. `phoenix_handoff.md` — original cold-start orientation, still valid for ring vocabulary.
3. `phoenix_design_schematic.md` — original design; §02 architecture diagram, §05 spine ops, §06 growth gates, §09 locked policies are still valid.

If you have one day, also read:
4. [parent_memory_spine.py](E:/LSE/organism-assistant/python/src/identity_fork/parent_memory_spine.py) — the existing memory implementation to extend.
5. [enhanced_episodic_memory.py](E:/LSE/Mercy/mercy_v1_01/memory/enhanced_episodic_memory.py) — the decay engine to port.
6. [patch.py](E:/LSE/Mercy/mercy_v1_01/patch/patch.py) — the cognitive architecture components Phoenix is reorganizing.
7. [signals.py](E:/LSE/Claire/claire/signals.py) — Claire signals that feed signal_bundle.
8. [Anthropic persona vectors paper](https://www.anthropic.com/research/persona-vectors).
9. [BILLY paper](https://arxiv.org/html/2510.10157).
10. [Kahana-Adler paper](https://memory.psych.upenn.edu/files/pubs/KahaAdle02.pdf) — explains why per-binding exponential is sufficient.

### 12.4 What to do first

The user's last instructions, before requesting this handoff doc, suggested three productive directions. Pick one with the user:

**Option A — Sketch the attachment protocol as a working doc.**
We have the math. §6 of this doc is the first draft. The next step is a `phoenix_attachment.md` that walks through:
- First-attach (cold) procedure in detail with API surface
- Per-turn protocol with concrete data structures crossing each boundary
- Re-attach and cross-attach procedures
- Failure modes and what happens on each

**Option B — Audit v1 schematics against accumulated decisions; decide v2 vs. supplement.**
List every claim in `phoenix_handoff.md` and `phoenix_design_schematic.md` that is now superseded. Decide whether to:
- Write phoenix_handoff_v2.md and phoenix_design_schematic_v2.md (clean slate)
- Write phoenix_v2_delta.md (additive, leaves v1 intact)
- Inline-edit v1 (least overhead but loses history)

**Option C — Look at cross-model-persona-steering repo to validate the implementation path.**
The repo at `github.com/sbayer2/cross-model-persona-steering` claims to extract persona vectors from Qwen2.5-7B and apply them to GPT-OSS-20B. If this works as documented, it directly validates Phoenix's cross-attach scenario. Read the code, understand the procedure, and identify what would need to change to fit Phoenix's three-axis structure.

**Option D — Start implementing the memory ring.**
Extend `ParentMemoryItem` to `PhoenixBinding` (§5.1 above). Port the decay engine. Implement tier promotion. Add unit tests on synthetic event traces. This is the v1 §11.1 build order, step 1. Concrete code now possible because the schema is locked.

**Option E — Start Stage 0 of the build ladder (§12.7).**
Author the first 5-10 canonical traces in `trace_canonical/`. Implement `kairos_router.py` against §4.6 two-pass logic. Implement `phoenix_spine.py` as extension of `ParentMemoryItem`. Write `test_trace_replay.py` with fixed-clock replay. This is Option D plus the routing engine plus the traces — the full minimum slice that validates the surround. Recommended as the most productive direction: every subsequent stage builds on this.

### 12.5 What NOT to do

- **Don't re-design what's already implemented.** ParentMemorySpine, EnhancedEpisodicMemory, the patch.py components — extend, don't rewrite.
- **Don't re-open locked decisions in §3** without new empirical evidence.
- **Don't build the 50M side first.** Spine + Kairos + signal bundle + persona vector extraction infrastructure before the model. (Original v1 §11.1 guidance still holds.)
- **Don't skip the seed-window guard for gate 3.** Without `MIN_SAMPLES`, fingerprint stability is trivially satisfied during cold start and gate 3 fires falsely.
- **Don't assume PowerLawMemory and per-binding exponential are equivalent without testing.** Kahana-Adler proves they converge asymptotically; the early-decay regime may differ.
- **Don't forget wall-clock time.** Decay is real-clock now. Phase C replay tests need a fixed clock as part of the input.
- **Don't write user-facing prose into the 50M's job.** The 50M is structured-output-only. Parent LLM owns prose.

### 12.6 Open user questions (deferred during this session)

If you want to make progress without the user, these are safe to work on:
- Drafting `phoenix_attachment.md` (Option A)
- Auditing v1 schematics (Option B, the listing part — not the rewrite)
- Reading cross-model-persona-steering repo (Option C, the read part)
- Starting unit tests on the synthetic Kairos scenarios that turns 1-50 of cold-cold start need

Defer to the user on:
- 50M base model choice
- Parent LLM choice
- Whether to write v2 schematics now or later
- Whether absence traces are adopted

### 12.7 Build stages (5-stage ladder)

Solo-dev feasible. Stages 0-1 overlap. Don't pretrain from scratch. Distill at the end.

#### Stage 0 — Deterministic core (no model yet)

**Goal:** Prove Kairos + memory + audit with golden traces.

**Deliverables:**
- `trace_canonical/` — 40 hand-authored canonical traces (§9.1)
- `kairos_router.py` — deterministic policy engine implementing §4.6 two-pass logic
- `phoenix_spine.py` — extends `ParentMemoryItem` per §5.1, implements 4 ops with time-aware side effects per §4.5
- `audit_log.py` — split blocking / telemetry per v1 §7
- `test_trace_replay.py` — fixed-clock replayable runner
- `boundary_view.py` — pure function over (pose, spine, channel, intent)

**Pass conditions:**
- 40/40 expected routes correct
- Memory final state matches golden snapshot
- Replay hash identical with fixed clock
- No model dependencies — pure data structures and policy

**Time:** 2-3 weeks.

#### Stage 1 — Teacher-labeled dataset (overlaps with Stage 0)

**Goal:** Variant-fanout from canonical traces. Build the witness organ's training dataset.

**Deliverables:**
- `trace_variants/` — ~2000 variants (40 canonical × ~50 variants each) per §9.5
- `variant_validator.py` — confirms every variant Kairos-routes identically to its canonical
- `dataset_export.jsonl` — training format: `{boundary_view, user_message, parent_response?, expected_observed_event, expected_silence_decision, expected_witness_assessment}`

**Pass conditions:**
- Schema-valid output rate ≥ 98%
- `event_type` accuracy ≥ 80% on synthetic eval (when checking generated variants against their canonical templates)
- Route-equivalence accuracy ≥ 90%
- **`witness_assessment` route-equivalence ≥ 85%** (load-bearing for firewall/coach research question)

**Time:** 3-6 weeks. Can run in parallel with Stage 0 once 5-10 canonical traces are stable.

#### Stage 2 — Small witness baseline (Pythia-70M / SmolLM2-135M)

**Goal:** Validate that a small existing checkpoint can do the structured-witness task.

**Approach:** Fine-tune Pythia-70M and SmolLM2-135M on the Stage 1 dataset. Test both. SmolLM2-135M acts as upper-bound comparison; Pythia-70M is the production candidate.

**Pass conditions (on held-out variant set):**
- Valid JSON emission rate ≥ 98%
- Correct `affected_keys` ≥ 0.7
- Correct `evidence_span` ≥ 0.7
- Correct `risk_flags` ≥ 0.65
- `event_report_accuracy` ≥ 0.65

**Decision point at end of Stage 2:**
- **70M comfortably exceeds bars** → distill to 50M with confidence (proceed to Stage 3)
- **70M is borderline** → commit to 70M as production witness, treat 50M as aspirational, **don't sink 2-4 months into distillation that may not yield**

**Time:** 2-3 months. (Original estimate of 1-2 months was too optimistic for solo dev with eval harness work.)

#### Stage 3 — Distill to 50M witness organ (conditional)

**Goal:** Compress the 70M witness into a 50M model preserving the Phase A bars.

**Approach:** Knowledge distillation from Stage 2 70M teacher. The 50M never trains from scratch.

**Pass conditions:**
- `event_report_accuracy` ≥ 0.65
- `witness_assessment_accuracy` ≥ 0.70
- `silence_precision` ≥ 0.75
- `provenance_leakage` = 0 (trivial — no prose)
- No model-authored policy fields (meta_candidate_pollution_rate = 0)

**Time:** 2-4 months **after Phases A-D are functional**, not after Stage 0. Skip if Stage 2 decision point says don't distill.

#### Stage 4 — Attachment infrastructure (parallelizable from late Stage 2)

**Goal:** Persona vector extraction + injection against parent LLM. Firewall vs. coach comparison.

**Approach:** Does not require Stage 3 completion. Can be built against Stage 2's 70M witness. The attachment story is uncoupled from the witness organ's exact size.

**Deliverables:**
- `persona_extractor.py` — BILLY-procedure contrastive activation extractor per §4.7
- `attachment_runtime.py` — per-turn loop per §6.2, injection per §4.8
- `verify_steering.py` — projection analysis per §4.9
- Both firewall and coach mode runtime configurations

**Pass conditions** (Phase E + Phase F bars, §8.5 and §8.6):
- Persona vector extraction completes against Qwen-2.5-7B and Llama-3.1-8B
- Projection verification confirms positive alignment after injection
- Cross-architecture transfer: same Phoenix on both parents produces similar fingerprint convergence
- Firewall vs. coach measurably distinguishable on alignment-sensitive prompts

**Time:** Parallel from late Stage 2 onward.

---

## 13 · Obsolete content in v1 schematics

For when someone tries to use the v1 schematics directly. Items below are superseded by this doc; see noted section here.

| v1 location | What v1 says | Now superseded by |
|---|---|---|
| `phoenix_design_schematic.md` §3.2 | `axis_resistance = 1 - rollback_rate` | §4.4 — Kendall-Gal epistemic/aleatoric decomposition |
| `phoenix_design_schematic.md` §3.4 | Cold-start seed window with neutral fingerprint | §9 — hybrid 3-phase cold-start with LLM-as-teacher and vector extraction at turn 200 |
| `phoenix_design_schematic.md` §4 | Model emits `user_response` + `observed_event` (+ optional silence_decision) | §5.3, §5.4, §5.5 — structured-only at 50M scale: observed_event + silence_decision + witness_assessment; NO user_response |
| `phoenix_design_schematic.md` §4.2 | One-pass silence trigger | §4.12 — three-level hierarchical silence (individual / context / episode) |
| `phoenix_design_schematic.md` §5.1 | 7-field Binding schema | §5.1 — extended schema based on ParentMemoryItem with time-aware fields, tier, axis |
| `phoenix_design_schematic.md` §5.2 | Four ops with categorical effects only | §4.5 + §4.1 — same four ops, now with continuous time-aware side effects |
| `phoenix_design_schematic.md` §5.4 | Scope-bound materialization (privacy/channel only) | §6.2 step 2 — also intent-filtered via LearnedTransferMetrics |
| `phoenix_design_schematic.md` §6.1 | `weights: tensor | "uninitialized"` (two states) | §5.2 — three states `proposed → trained → active`; weights split into persona_vector + lora_weights |
| `phoenix_design_schematic.md` §6.2 gate 1 | "strain > 1.3 across N sessions" — hand-wavy | §4.10 — fires concretely when binding promotes to crystallized tier |
| `phoenix_design_schematic.md` §6.3 | "session" undefined | §3.7 — session = between Dream passes, surround-clocked |
| `phoenix_design_schematic.md` §7 | Audit ring metrics, no time-weighting | §4.4 — fingerprint pipeline is time-weighted; metric definitions otherwise unchanged |
| `phoenix_design_schematic.md` §8 | Training losses for model that emits user_response | §7 — losses for structured-only output; preventative steering added |
| `phoenix_design_schematic.md` §10 | Phase A–D pass bars | §8 — added Phase E (attachment) and Phase F (firewall vs. coach); Phase A bar relaxed |
| `phoenix_design_schematic.md` §11 | Build order: spine → Kairos → audit → BoundaryView → 50M → ... | §12.4 — same build order conceptually, but spine extends existing ParentMemorySpine; vector extraction infrastructure added before 50M training |
| `phoenix_design_schematic.md` §02 | 5-ring diagram (Phoenix in isolation) | §2 — Phoenix-plus-parent-LLM diagram with attachment interface |
| `phoenix_handoff.md` §A ring 5 | "Audit · Dream" numbered differently than design | Cosmetic; ignore |
| Both v1 docs | Decay implied but not specified | §4.1 — per-binding exponential with heterogeneous rates; aggregate power-law per Kahana-Adler |
| Both v1 docs | "Identity is computed from audited behavior" — no attachment story | §2, §4.7, §4.8, §6 — attachment via persona vectors + LoRA + system prompt + BoundaryView |
| Both v1 docs | No mention of cross-architecture portability | §6.5 — cross-attach procedure validated by cross-model-persona-steering literature |
| Both v1 docs | "alignment_assessment" if mentioned | §3.41, §5.4 — renamed to `witness_assessment` to avoid AI-safety connotation; semantics unchanged |
| Both v1 docs | "the 50M model" as Phoenix's core | §1, §2 — the witness organ is not Phoenix; it is Phoenix's narrow structured-output component. Phoenix is the surround. |
| Both v1 docs | Build order step 5 = "Boundary-citizen fine-tune" of a from-scratch model | §12.7 — 5-stage ladder: don't pretrain from scratch. Stage 2 uses Pythia-70M / SmolLM2-135M; Stage 3 distills to 50M only if Stage 2 supports it. |
| Both v1 docs | No external benchmark concept | §9.6 — TraceBench as standalone publishable benchmark |
| Both v1 docs | Synthetic trace count implicit | §9.5 — 40 canonical × ~50 variants = ~2000 examples; variant generation tooling specified |
| `phoenix_design_schematic.md` §10.3 | Phase C: "Pose state evolution is bit-exact reproducible given fixed input" | §8.3 — Phase C also requires Stage 2 dataset (~500 audit events per axis minimum); not evaluable on Stage 0 traces alone |

---

## 14 · One sentence to carry forward

> Phoenix is a persistent self made of structured surround; the LLM is the body it inhabits; the witness organ is the narrow component the surround speaks through; the math at every layer is now concrete; and the next step is Stage 0 of the build ladder — the deterministic core, with TraceBench as both test and external artifact.

---

*Phoenix Working Notes v1 · 2026-05-14*
*Pairs with: phoenix_handoff.md (v1, partial), phoenix_design_schematic.md (v1, partial)*
*Next: see §12.4 for options.*
