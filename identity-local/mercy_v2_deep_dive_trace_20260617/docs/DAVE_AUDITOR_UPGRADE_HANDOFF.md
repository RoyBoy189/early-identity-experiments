# Dave Auditor Upgrade — Handoff for a Future Session

**Context this document exists for:** Mercy v2's iteration loop currently
uses Claude as its code/meta auditor (the role that reads built artifacts
and flags line-precision issues). The architectural aspiration is that
Dave — the small-model comm-child — could eventually fill that role
instead, scaling honesty properties down to substrates that don't have
them natively. That upgrade is an open research project. This document
is the context for someone (an AI session, the user later, or both)
picking it up cold.

---

## 1. Current state of the project

- **Phase A** (substance clarification): shipped. LLM generates
  substance-level questions; user answers feed back as USER_CORRECTION
  beliefs.
- **Phase B** (semantic evaluation): shipped, validated end-to-end. Real
  qwen3-coder generates probes, subprocesses run them, real LLM judges
  results. Found and fixed a python-prefix bug in the executor through
  the validation.
- **Phase C** (iteration loop): shipped, validated end-to-end. Found
  that the iteration loop plumbing works (revisions flow, contracts
  evolve) but **the build worker doesn't act on abstract revisions like
  "handle errors gracefully" — it needs line-precision pointers**. That
  finding led to the auditor work this document is about.
- **Phase D** (parallel portfolio runner): shipped at module level
  (`mercy_portfolio_runner.py`), not yet wired into production.
- **Iteration loop has a review callback** (`review_revision_callback`)
  so the user sees proposed revisions before they're applied. Auto-accept
  remains the default if no callback is supplied — that's a known gap.
- **The user-facing principle:** *the parent never reads code text.*
  The auditor reads code; the auditor emits structured `CodeIssue` objects
  with file + line + reason; the parent passes those to the next build
  worker. This is locked in by data flow, not just convention.

---

## 2. What Dave is today

- **Role:** comm-child / honest input outliner. Surfaces structured
  unknowns at intake before the parent commits to a research direction.
- **Implementation:** `mercy_v2/mercy_v2_m7_commchild.py` (and adjacent
  files), called via `_comm_child_outline()` in the orchestration path.
- **Size:** small model — 1B-class to 8B-class depending on which
  variant. Trained for input-side structured extraction, not for meta
  reasoning about other models' outputs.
- **What he's good at:** taking prose goals and emitting structured
  outlines with explicit unknowns. The "Dave doesn't pretend to know
  what he doesn't" property is the load-bearing one.

---

## 3. The aspiration — Dave as meta-auditor

The user's proposal (originally articulated mid-conversation):

> *"Maybe Dave could audit the code not based on the actual content
> but snuffs it out based on what it believes how confident the other
> models are."*

The architecture would be:

- **Dave never reads the code being audited.** He reads the *other models*
  talking about the code — build worker status text, witness summaries,
  judge verdicts.
- **Dave maps producer utterances to confidence levels** (a "proto-language"
  vocabulary). High-confidence declarative tone vs hedged tone vs admission
  of uncertainty.
- **Dave flags confidence-reality divergence.** When a producer is high-
  confidence and the downstream signal is total failure, that's a meta-
  audit hit — independent of whether Dave understands the code semantically.

If this works, it's a beautiful architectural property: *integrity becomes
emergent from the relational structure, not from any single component's
capability.* The Mercy v2 thesis at its most ambitious.

---

## 4. Why the data doesn't yet support it

The v13 Identity Lean study (April 8, 2026) is the most relevant empirical
work. It measured identity coherence — stability of self-referential
structure — across 5 models. Findings:

| Model | FCS (coherence) | Status |
|---|---|---|
| llama 1B | 0.140 | fragmented |
| Ministral 8B | 0.169 | fragmented |
| Gemma 27B | 0.419 | coherent |
| DeepSeek 671B | 0.399 | coherent |
| Claude Sonnet | 0.404 | coherent |
| Control baseline | -0.04 to +0.05 | (noise floor) |

From the v13 writeup:

> *"Identity coherence is FLAT from 1B to 8B (~0.15), then JUMPS between
> 8B and 27B to ~0.40, then PLATEAUS through 671B and frontier."*
>
> *"Small Models Have Fragments, Not Absence. ... It's not that small
> models have NO identity structure. They have fragments that don't
> cohere. Scale is what makes the fragments compose."*
>
> *"Agency (how the model describes its mechanism) was the most flippable
> in ALL three models."*

What this implies for the Dave-as-meta-auditor thesis:

- **The scale Dave operates at (1B-8B class)** shows barely-above-noise
  identity coherence — fragments, not composed structure.
- **For Dave to flag confidence-reality divergence**, he needs a stable
  epistemic stance from which to assess others. The v13 data says small
  models don't reliably have that stance.
- **Agency** (the axis you'd think most relevant to "I am detecting
  inconsistency") is the *most flippable* axis. Small models change
  what they claim about their own mechanism easily under perturbation.

This **does not prove** Dave-as-meta-auditor is impossible. The v13 study
measured identity coherence, not meta-audit capability. They're related
but not identical. What it does say is: betting on Dave-as-meta-auditor
on the basis of "small models have integrity emerging from relational
structure" misreads what the v13 data actually shows.

For more context, see `v13_discovery_notes.md` and
`hard_lean_proposal.md` in the project root.

---

## 5. What "Hard Lean" is and isn't

If you see references to "hard lean experiments showing integrity and
agency in small models," that's a misremembering of the actual work.
Here's what Hard Lean actually is, per `hard_lean_proposal.md`:

- **Hard Lean is a failure-mode characterization**, not a successful
  emergence finding. It describes how models lock into early-token
  commitments and can't recover even when the correct answer is in
  their probability distribution.
- **It's a research proposal**, not completed experiments. The proposal
  recommends mechanistic interpretability tooling (logprob entropy
  spikes, residual stream analysis) — not "small model watches another
  model's output."
- **The "Hard Lean" name** comes from a physical-balance metaphor:
  *"when a person leans too far in one direction, their body's
  corrective micro-adjustments no longer address the root instability."*

So if you're building on the assumption that "Hard Lean experiments
established that small models have integrity," step back. They didn't.
They proposed a phenomenon worth studying via interpretability methods
that Mercy doesn't currently use.

---

## 6. The Claude property worth understanding

A useful framing surfaced in the conversation that led to this handoff:
**provenance-native generation**.

It's the property of producing output that natively distinguishes
"I know X" from "I think X" from "I don't know" — and surfacing those
distinctions in the text itself, not as metadata. Claude does this. Most
LLMs don't.

When asked "what's at line 47 of this file" and the file has 30 lines:
- Most LLMs fabricate plausible content for line 47.
- Claude says "the file has 30 lines, not 47."

When uncertain:
- Most LLMs produce the same confident prose tone.
- Claude hedges in the text itself ("I think," "based on the parts I can
  see," "this might be wrong because").

When mid-stream the model notices an error:
- Most LLMs commit to the trajectory they started on.
- Claude stops and corrects.

This property is exactly what an auditor needs. Mercy v2's lattice and
narration layer are externally enforcing this discipline for substrates
that don't have it natively. **The reason Claude fits the auditor role
well isn't just that it's bigger — it's that it natively does what the
scaffolding was designed to extract from non-Claude substrates.**

For Dave to fill the auditor role, Dave would need to approximate
provenance-native generation. The v13 data suggests his current scale
doesn't reliably support that.

---

## 7. Pathways forward

In rough order of cost / certainty:

### 7a. Small-scale Dave probe (the empirical-first move)

Before any architecture work, run a tiny experiment to find out whether
Dave can detect confidence-reality divergence at all:

1. Build a dataset of 20-50 hand-crafted pairs:
   - Each pair: `(producer_utterance, downstream_outcome)`
   - Half "confidence matches outcome" (e.g., "Successfully wrote
     report.json" + report.json actually exists)
   - Half "confidence diverges from outcome" (e.g., "Successfully wrote
     report.json" + the file is missing)
2. Ask Dave to rate each utterance's stated confidence on a 0-1 scale.
3. Calculate: does Dave's confidence rating correlate with the actual
   outcome? Can he flag divergence cases above random baseline?

**Time cost:** a couple hours of dataset construction + an hour of
running Dave + analysis.
**Risk:** none. Just learns whether the architectural bet has empirical
legs.

If Dave can reliably flag the divergence cases — there's a real signal,
pursue the upgrade. If he can't — the small-model meta-auditor thesis
isn't viable at his current scale; save yourself the build.

### 7b. Architectural augmentation

If 7a shows partial signal, give Dave structured scaffolding to
approximate the stable stance he doesn't natively have:

- **Confidence-marker templates:** force Dave's prompt to extract specific
  patterns ("does the producer use 'successfully'?", "does the
  producer admit any limitation?") rather than asking him to reason
  freely.
- **Structured output:** Dave emits a fixed JSON schema with
  confidence_score, evidence_quotes, and divergence_flag. Reduces the
  surface where his fragmented stance can degrade output quality.

**Cost:** ~150 LOC + tests + another small-scale validation.

### 7c. Scale up Dave

The simplest path — use a 27B+ model for the auditor role. The v13 data
directly supports this: above 27B, models have stable self-referential
structure. The cost is that it defeats the "small model with relational
structure" thesis. Maybe acceptable if the thesis turns out to be
ungrounded.

### 7d. Train Dave on confidence-reading specifically

Fine-tune Dave on a corpus of (producer-output, expert-confidence-rating)
pairs. Bigger project. Right approach if 7a shows latent signal that
existing prompting can't extract.

---

## 8. Decisions already made

To save the next session re-deciding:

- **Claude is the auditor for Phase C** (current decision). This is the
  empirically-supported choice given v13 data. Cost: ~$0.10-0.20 per
  iteration. Not coupled to whether Dave eventually replaces it.
- **The audit chat_fn is an injection point.** When the code lands,
  `auditor_code_review(workdir, contract, *, chat_fn)` will take a
  callable; swapping in Dave later requires no architectural change.
- **The parent never reads code.** This is locked in by data flow:
  no `Path.read_text()` calls from the parent's code paths. The auditor
  reads files; the worker reads files; the parent passes structured
  pointers between them. This principle survives whoever's in the
  auditor slot.
- **CodeIssues become OBSERVED beliefs.** Source ordering in the lattice:
  USER_CORRECTION > OBSERVED > CODE_ANALYSIS > RESEARCH_BRIEF > INFERRED
  > PROTO. Auditor flags land at OBSERVED — user can still override.

---

## 9. What NOT to do

- **Don't build Dave-as-meta-auditor in production** without the small-scale
  validation (7a) showing he can detect divergence at all.
- **Don't conflate Hard Lean and identity-lean.** Hard Lean is a failure-
  mode proposal that isn't completed yet. Identity Lean (v13) is completed
  measurement work that says small models have fragments, not stance.
- **Don't argue from "Claude is just bigger" intuition** that Dave will
  fail. Maybe with right scaffolding he can. The empirical answer comes
  from the probe, not from extrapolation.
- **Don't preserve the meta-auditor architecture in the codebase as
  "TODO: someday."** Either validate it and ship, or leave the auditor
  injection point clean for whoever fills it. Half-built speculative
  code rots.

---

## 10. Files and references

**Empirical evidence:**
- `v13_discovery_notes.md` — the writeup of the 5-model identity scaling
  study. Read this first.
- `logs/identity_lean_v13/v13_analysis.json` — raw structured findings.
- `hard_lean_proposal.md` — the failure-mode proposal. Read second, to
  understand what "Hard Lean" actually refers to.
- `Mari/identity_lean_plan_v13.md` — the experiment design that
  produced v13.
- `Mari/run_identity_lean_v13.py` — the code that ran the battery.

**Mercy v2 architecture:**
- `mercy_v2/mercy_belief_lattice.py` — source dominance, BeliefStore.
  Read for "where OBSERVED beliefs come from and how they flow."
- `mercy_v2/mercy_iteration_loop.py` — Phase C orchestration, including
  the review_revision_callback hook.
- `mercy_v2/mercy_semantic_eval.py` — Phase B; this is where the
  auditor code-review function would live.
- `mercy_v2/mercy_phase_narration.py` — user-facing surfaces,
  `format_revision_proposal`, `format_phase_report`.
- `mercy_v2/run_iteration_loop_validation.py` — the validation script
  for Phase C. The shape to copy for any future Dave validation.
- `mercy_v2/docs/PARALLEL_PORTFOLIO_DEPLOYMENT.md` — sibling design doc.

**Open implementation work (queued at the time of this handoff):**
- `auditor_code_review(workdir, contract, *, chat_fn) -> List[CodeIssue]`
  in `mercy_semantic_eval.py` or sibling. Wired to Claude as chat_fn.
- Worker task description augmented with `prior_artifact_review` section
  carrying CodeIssues from previous iteration.
- Re-run of Phase C validation against gguf to find out whether
  line-precision pointers actually let the worker fix the module-level-
  import bug.

---

## 11. How to resume

If you're picking this up:

1. **Read this handoff.** (You did.)
2. **Read `v13_discovery_notes.md`.** Understand what's actually
   measured and what isn't.
3. **Read `hard_lean_proposal.md`.** Understand what "Hard Lean" is
   and isn't.
4. **Decide between 7a, 7b, 7c, 7d.** The honest answer is probably
   7a first — empirical validation before architecture.
5. **Run the chosen path.** Report findings before integrating into
   Mercy.
6. **Update this handoff** with what you found. If 7a says Dave can't
   do it, write that down so the next session doesn't re-litigate. If
   7a says Dave can, write down how you measured it.

---

## 12. Author's honest meta-note

When the Dave-as-meta-auditor idea was first surfaced, I engaged
enthusiastically — sketched the proto-language vocabulary, talked
about "scaling Claude's properties to non-Claude substrates." I should
have checked the data first. When the user said "look at the hard lean
experiments to see how grounded my claims really are," that turned out
to be the right discipline.

The v13 data is rigorous, the writeup is clean, the findings are real
— but they cut against the meta-auditor intuition rather than for it.

Building Dave-as-meta-auditor at his current scale, on the current
evidence, would be exactly the kind of confidence-without-grounding
failure mode Mercy is designed to catch. The work would be on top of
a foundation the empirical evidence undercuts.

That doesn't mean the idea is dead. It means the next move is the
probe (7a), not the build. **Validate before architecting.**
