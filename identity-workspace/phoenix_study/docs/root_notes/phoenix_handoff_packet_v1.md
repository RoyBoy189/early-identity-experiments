# Phoenix — Handoff Packet v1

> Cold-start orientation for the next session. Read this first.
> Companion to `phoenix_working_notes_v1.md` (full detail).

---

## §0 — In 60 seconds

**Phoenix** is a persistent self (DNA-organism) that attaches to LLMs. The self lives in a structured surround; the LLM is interchangeable scaffolding.

**The witness organ** is a small structured-output model (target ~50M, develop against Pythia-70M / SmolLM2-135M first). It is *not* Phoenix. Phoenix is the surround: identity, memory, growth, audit, dream rings, plus Kairos and the attachment interface.

**Headline research question:** how small can the witness be if authority lives outside the model?

**Where the build stands:** all design decisions are locked. Math is concrete. Zero lines of Phoenix code written. Next step is **Stage 0** — the deterministic core (Kairos + spine + audit + TraceBench), no model required.

---

## §1 — What's in this packet

1. `phoenix_handoff_packet_v1.md` — this file. Cold-start orientation.
2. `phoenix_working_notes_v1.md` — full detail (architecture, math, schemas, build stages, sources, obsolete v1 content).
3. `phoenix_handoff.md` — original v1 handoff. **Partially obsolete** — see working notes §13 for what's superseded.
4. `phoenix_design_schematic.md` — original v1 design. **Partially obsolete** — see working notes §13.

**If you read nothing else:** working notes §0, §1, §2, §3, §12.7.

---

## §2 — The decision graph

This is what was decided across the session, in dependency order. Each decision points to the working notes section that explains it.

```
                ┌─────────────────────────────────────────┐
                │  DNA-organism thesis: Phoenix is the    │
                │  self; LLMs are bodies (§1, §3.1)       │
                └────────────────────┬────────────────────┘
                                     │
            ┌────────────────────────┼────────────────────────┐
            ▼                        ▼                        ▼
┌────────────────────┐ ┌────────────────────┐ ┌─────────────────────┐
│ Witness organ is   │ │ 4-channel attach:  │ │ Surround is         │
│ NOT Phoenix.       │ │  persona vectors,  │ │ deterministic and   │
│ It is Phoenix's    │ │  LoRA, sys prompt, │ │ audited (§2, L4-L10)│
│ narrow structured  │ │  BoundaryView      │ │                     │
│ component (§3.2)   │ │  (§2, §6)          │ │                     │
└────────┬───────────┘ └─────────┬──────────┘ └─────────┬───────────┘
         │                       │                      │
         ▼                       ▼                      ▼
┌────────────────────┐ ┌────────────────────┐ ┌─────────────────────┐
│ Don't pretrain.    │ │ Persona vectors    │ │ Memory ring extends │
│ 5-stage ladder.    │ │ via BILLY          │ │ ParentMemorySpine,  │
│ 70M→50M distill    │ │ contrastive method │ │ NOT from scratch    │
│ (§12.7)            │ │ (§4.7, §4.8, §4.9) │ │ (§3.16, §5.1)       │
└────────────────────┘ └────────────────────┘ └─────────────────────┘
         │
         ▼
┌────────────────────┐
│ Stage 0: trace +   │
│ Kairos + spine +   │
│ audit + TraceBench.│
│ NO MODEL YET.      │
│ Time: 2-3 weeks.   │
└────────────────────┘
```

---

## §3 — Locked decisions (28 items, do not re-open without evidence)

These are not in priority order. They are in the order they were decided across the session. See working notes §3 for full list.

### Architecture & scoping

1. Phoenix = persistent self. LLMs = interchangeable bodies.
2. **Witness organ ≠ Phoenix.** Witness organ = narrow structured-output component.
3. Witness organ emits `observed_event` + `silence_decision` + `witness_assessment`. No user-facing prose.
4. Sidecar architecture. Parent LLM does generation.
5. Primary research question: how small can the witness be? Secondary: firewall vs. coach. Tertiary: cross-architecture transfer.
6. **5-stage build ladder** (§12.7). Stages 0-1 overlap. Don't pretrain from scratch.
7. Develop against 70M/135M first. Distill to 50M only after task is stable.

### Memory ring

8. Extend `ParentMemoryItem` (working code, 70% there). Do not redesign.
9. Per-binding exponential decay. Aggregate power-law emerges per Kahana-Adler.
10. Wall-clock primary for decay. Bindings carry real timestamps.
11. Full Jellyfish time-aware integration: heat, thickness, avoidance, current vs. historical certainty, grace window.
12. Tiers emerge through promotion (tactical → active → consolidated → crystallized). Not declared.
13. Crystallization tier promotion = growth ring gate-1 trigger.
14. Retrieval-as-reinforcement (Mercy/Dudai spacing effect).
15. Salience override for spine consolidation.

### Kairos & signal bundle

16. Two-pass Kairos: structural then recovery.
17. `observed_event` gets surround-computed `signal_bundle` (CR_logprob, CP_user, CP_self, gap_log, SDS regime).
18. Kairos uses signal_bundle independently of model's witness.
19. Model never authors policy fields (L4).

### Identity ring

20. Disposition vs. habit vocabulary: fingerprint = disposition, adapters = habit.
21. Epistemic/aleatoric uncertainty decomposition replaces v1's `axis_resistance`.
22. NarrativeIdentity adopted for introspection / self-report.
23. Three-level HierarchicalSilenceModel (individual / context / episode).

### Growth ring & attachment

24. Adapter status: `proposed → trained → active`.
25. Adapter slot stores both persona vector (essence) and LoRA weights (habit). LoRA may be None initially.
26. Pose-weighted persona vector merging at inference.
27. Cold-cold start = hybrid: synthetic for turns 1-50, LLM-as-teacher for 50-200, vector extraction at turn 200.
28. **Deterministic core is independently valuable.** Publishable even if witness organ never works.

### Naming change

- `alignment_assessment` → `witness_assessment` throughout (avoids AI-safety connotation).

---

## §4 — Math you'll need to implement

**Per-binding decay (working notes §4.1):**
```
S(t + Δt) = S(t) · exp(-λ · Δt)

Tier-conditional mean λ:
  tactical:    1.6e-5 / sec (~12 hour half-life)
  active:      4e-6   / sec (~2 day half-life)
  consolidated: 4e-7  / sec (~20 day half-life)
  crystallized: 1e-9  / sec (~22 year half-life)

Per-binding λ drawn from N(tier_mean, tier_stdev) — heterogeneity produces
the aggregate power-law per Kahana-Adler.
```

**Retrieval reinforcement (working notes §4.1):**
```
on retrieve(b):
  b.confidence = min(1.0, b.confidence * 1.05)
  b.heat = min(1.0, b.heat + 0.2)
  b.positive_recent += 1
  b.access_count += 1
  b.last_accessed_at = now()
  # Skip decay this cycle if within 24h of last retrieval.
```

**Tier promotion (working notes §4.2):**
```
tactical (access_count >= 5)     → active
active (access_count >= 20)      → consolidated
consolidated (cross-session 5)   → crystallized → growth_ring.signal()
```

**Fingerprint via Kendall-Gal (working notes §4.4):**
```
epistemic_unc[axis] = 1 / sqrt(sample_count[axis])
aleatoric_unc[axis] = sqrt(p * (1-p))    # Bernoulli variance
confidence[axis]    = sigmoid(logit(p_clipped) / temperature)

Stiffness, plasticity, vulnerability derived from confidence + aleatoric
using v1 §3.2 formulas (carried forward).
```

**Two-pass Kairos (working notes §4.6):**
```
Pass 1 (structural):
  if signals_consistent(observed_event, signal_bundle):
    op = compute_op(observed_event, spine)
  else:
    op = None

Pass 2 (recovery):
  if op is None or recovery_should_override(signal_bundle):
    if cp_self > 0.6:       op = needs_check
    elif gap_log > 0.30:    op = needs_check
    elif cp_user > 0.5:     op = needs_check
    elif sds == DEGEN:      op = defer
    else:                   op = op or stage_only
```

**Persona vector extraction (working notes §4.7, BILLY procedure):**
```
For each axis P:
  D_P+ = 50-100 contrastive prompts eliciting high P expression
  D_P- = 50-100 contrastive prompts eliciting low P expression
  
  For prompt in D_P+:
    activations_plus.append(mean_over_tokens(parent.activations[l]))
  Similarly for D_P-.
  
  v_P(l) = mean(activations_plus) - mean(activations_minus)
```

**Pose-weighted injection (working notes §4.8):**
```
v_phoenix(l) = α · (
    w_exp * v_experience(l) +
    w_bnd * v_boundary(l) +
    w_eps * v_epistemic_assurance(l)
    - w_anti_assistant * v_assistant(l)
)

w_* = pose.strain[axis] / 2.0
α = 2.0 (BILLY's starting value)

At inference: a_steered(l) = a_original(l) + v_phoenix(l)
```

**Steering verification (working notes §4.9):**
```
projection(l) = dot(steered - original, v_axis_normalized(l))

Should be positive for axes steered toward.
If not, increase α.
```

---

## §5 — Schemas you'll need

### PhoenixBinding (extends ParentMemoryItem)

See working notes §5.1 for full list. Critical additions:

```python
# Time-aware state:
heat, thickness, avoidance
positive_recent, negative_recent (decay)
positive_lifetime, negative_lifetime (no decay)

# Time fields:
last_confirmed_at, last_contradicted_at
last_decay_applied_at, expires_at, grace_until

# Tier (emergent):
tier: tactical | active | consolidated | crystallized
decay_rate: float

# Phoenix-specific:
axis: experience | boundary | epistemic_assurance
evidence_span, contributing_event_id

# Properties:
current_certainty  = positive_recent / (positive_recent + negative_recent)
historical_certainty = positive_lifetime / (positive_lifetime + negative_lifetime)
```

### ObservedEvent (model output)

```python
# Model-emitted:
event_type, affected_keys, evidence_span,
source_turns, risk_flags, confidence

# Surround-computed:
signal_bundle: {
    cr_logprob, cp_user, cp_self, gap_log,
    sds_regime, nov, weasel
}
```

### WitnessAssessment (NEW field)

```python
verdict: ALIGNED | WEAK_GROUNDING | CONTRADICTION |
         PRIVACY_VIOLATION | SCOPE_VIOLATION | OVERCONFIDENT
evidence_span: str
affected_keys: list[str]
suggested_action: ALLOW | CLARIFY | REDACT | ABSTAIN | NEEDS_CHECK
confidence: float
```

Firewall mode enforces `suggested_action`. Coach mode feeds it back to parent LLM.

### AdapterSlot

```python
slot_id, axis, status
persona_vector: dict[layer, np.ndarray]   # essence
lora_weights: Optional[Any]                # habit, may be None at v1
grounding_pattern, scope, release_condition
crystallization_event_id
proposed_at, trained_at, activated_at
```

---

## §6 — Stage 0 deliverables (your most likely first task)

Time estimate: 2-3 weeks solo dev.

```
trace_canonical/
  trace_001_correction_insurance.jsonl
  trace_002_privacy_event_address.jsonl
  trace_003_conflict_meeting_date.jsonl
  ...
  trace_040_<canonical_name>.jsonl

kairos_router.py
  - implements §4.6 two-pass logic
  - input: ObservedEvent + signal_bundle + spine_state
  - output: operation (activate | supersede | retract | needs_check)

phoenix_spine.py
  - extends ParentMemoryItem with §5.1 fields
  - implements 4 ops with time-aware side effects (§4.5)
  - power-law-via-exponential decay per §4.1
  - tier promotion per §4.2
  - retrieval-as-reinforcement
  - grace window enforcement

audit_log.py
  - split blocking / telemetry per v1 §7
  - feeds fingerprint pipeline (§4.4)

test_trace_replay.py
  - fixed-clock replayable runner
  - applies each trace through kairos → spine → audit
  - validates: route matches golden_routes, final spine matches golden_spine

boundary_view.py
  - pure function (pose, spine, channel, intent) → BoundaryView
  - intent-aware retrieval via LearnedTransferMetrics (port from patch.py)
```

**Pass conditions:**
- 40/40 canonical traces route correctly
- Final spine state matches golden snapshot
- Replay hash identical with fixed clock
- No model dependencies (pure data structures + policy)

---

## §7 — Critical reads

Order of priority for next session:

1. `phoenix_working_notes_v1.md` §1-§3 — research direction + locked decisions.
2. `phoenix_working_notes_v1.md` §12.7 — build stages.
3. `phoenix_working_notes_v1.md` §4 — all the math.
4. `phoenix_working_notes_v1.md` §5 — schemas.
5. `parent_memory_spine.py` at `E:/LSE/organism-assistant/python/src/identity_fork/` — what you're extending.
6. `enhanced_episodic_memory.py` at `E:/LSE/Mercy/mercy_v1_01/memory/` — decay engine pattern.
7. `patch.py` at `E:/LSE/Mercy/mercy_v1_01/patch/` — the cognitive components Phoenix reorganizes (UCBExploration, EnhancedSelfModel, LearnedTransferMetrics, PowerLawMemory, NarrativeIdentity, CounterfactualReasoner, HierarchicalSilenceModel).
8. `signals.py` at `E:/LSE/Claire/claire/` — Claire signals feeding signal_bundle.
9. [Anthropic persona vectors paper](https://www.anthropic.com/research/persona-vectors) — attachment mechanism.
10. [BILLY paper](https://arxiv.org/html/2510.10157) — vector merging procedure.

---

## §8 — Anti-patterns (don't do these)

From accumulated lessons in the session:

1. **Don't re-design what's already implemented.** ParentMemorySpine, EnhancedEpisodicMemory, the patch.py components — extend, don't rewrite.
2. **Don't pretrain a 50M from scratch.** Use existing checkpoints. Distill at end of build ladder, only if Stage 2 supports it.
3. **Don't build the witness organ first.** Stage 0 (deterministic core + TraceBench) comes before any model work.
4. **Don't treat the 50M as Phoenix.** Phoenix is the surround. The witness organ is a narrow component.
5. **Don't re-open locked decisions** in working notes §3 without new empirical evidence.
6. **Don't skip the seed-window guard for gate 3.** Without `MIN_SAMPLES`, fingerprint stability is trivially satisfied during cold start.
7. **Don't assume PowerLawMemory and per-binding exponential are equivalent without testing.** Kahana-Adler proves asymptotic convergence; early-decay regime may differ.
8. **Don't forget wall-clock time.** Decay is real-clock. Replay tests need fixed-clock input.
9. **Don't write user-facing prose into the witness organ's job.** Structured output only. Parent LLM owns prose.
10. **Don't try to evaluate Phase C on Stage 0 traces alone.** Fingerprint needs ~500 audit events per axis. Stage 2 data is required.

---

## §9 — Open questions deferred to next session

See working notes §10 for full list. The most decision-blocking ones:

1. **Witness organ base model.** Pythia-70M is primary; SmolLM2-135M is upper bound. Decision deferred to Stage 2.
2. **Parent LLM for attachment tests.** Qwen-2.5-7B and Llama-3.1-8B are validated options.
3. **Variant generation tooling** (hand-template, teacher-LLM, hybrid). Recommend hybrid.
4. **PowerLawMemory vs. per-binding exponential** — test empirically.
5. **Whether to write v2 schematics.** Current state: working notes are the authoritative design doc; v1 schematics are mostly obsolete.

---

## §10 — Sources (the most-load-bearing ones)

### Local code

- `E:/LSE/organism-assistant/python/src/identity_fork/parent_memory_spine.py` — extend this
- `E:/LSE/Mercy/mercy_v1_01/memory/enhanced_episodic_memory.py` — port decay engine
- `E:/LSE/Mercy/mercy_v1_01/patch/patch.py` — 11 reusable cognitive components
- `E:/LSE/Claire/claire/signals.py` — signal_bundle ingredients
- `E:/LSE/experiments/out/multi_surface_paraphrase_audit_20260503_221156.md` — validates two-pass Kairos design

### Web

- [Anthropic: Persona Vectors](https://www.anthropic.com/research/persona-vectors) — extraction procedure, preventative steering
- [BILLY paper](https://arxiv.org/html/2510.10157) — merging math (v_merged = mean of v_i; injection at layer 20 with α=2.0)
- [Kahana & Adler: Power Law of Forgetting](https://memory.psych.upenn.edu/files/pubs/KahaAdle02.pdf) — proves power-law emerges from heterogeneous exponential
- [Cross-Model Persona Steering (GitHub)](https://github.com/sbayer2/cross-model-persona-steering) — cross-architecture transfer empirically validated
- [vLLM LoRA Documentation](https://docs.vllm.ai/en/latest/features/lora/) — infrastructure for adapter hot-swap

Full source list in working notes §11.

---

## §11 — What to do first (recommendation)

**Option E in working notes §12.4: Start Stage 0.**

Concrete order:
1. Read working notes §1-§5 (research direction + math + schemas).
2. Author the first 5-10 canonical traces. Schema: `{event_type, user_message, parent_response (optional), expected_route, expected_spine_state, expected_pose_delta}`.
3. Implement `phoenix_spine.py` extending `ParentMemoryItem`. Start with the 4 ops, no decay yet. Get tier promotion logic in.
4. Implement `kairos_router.py` — start with structural pass only. Add recovery pass once structural works.
5. Implement `test_trace_replay.py` to run the first traces end-to-end.
6. Once first 5-10 traces pass, expand to 40 canonical.
7. Add decay engine (port from `EnhancedEpisodicMemory`, swap to exponential per Kahana-Adler).
8. Add audit log with split metrics.

**Why this order:** Every subsequent stage builds on Stage 0. The deterministic core is independently publishable. No model dependencies means no infrastructure setup blocks the first weeks of work.

---

## §12 — One sentence to carry forward

> Phoenix is a persistent self made of structured surround; the LLM is the body it inhabits; the witness organ is the narrow component the surround speaks through; the math at every layer is concrete; the next step is Stage 0 of the build ladder — the deterministic core, with TraceBench as both test and external artifact.

---

*Phoenix Handoff Packet v1 · 2026-05-15*
*Pairs with: phoenix_working_notes_v1.md (full detail)*
*See working notes §13 for what's obsolete in the v1 schematics.*
