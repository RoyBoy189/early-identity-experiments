# Handoff — Mercy as a Curious Junior Researcher (pre-experimentation phase)

_Last updated: 2026-06-08._

> **Front door:** read [`START_HERE_NEXT_SESSION.md`](START_HERE_NEXT_SESSION.md) first — it
> is the short orientation page (mission, creed, current state, the concrete next task, file
> manifest). **This doc is the depth layer beneath it:** the full grounding, the two library
> reads (notes 1–11), and the dated detail. Read order: START_HERE → this → `git log --oneline -8`
> → `books/mercy_v2_codebase/`.

## The goal (north star)

Make Mercy a **curious junior researcher** that handles complex work *better than a
one-shot coding agent* — not by being smarter, but by the **method**:
try → measure → notice it's wrong → revise → try again, and (eventually) **probe its
own unknowns before building**. Never fake the result.

## The organizing principle (do not violate)

**Verdict vs Capability.**
- **Verdict** = what decides truth. Must be **deterministic, owned, free** (no LLM
  judge). The build witness and any probe's method-check are verdict-layer.
- **Capability** = what makes output better. Can be any LLM, swappable (qwen/glm/gemma
  via ollama-cloud). Classification, drafting, repair attempts are capability-layer.

### Integrity invariants (carry these into every change)
1. **Verify the method, not the finding** (experiments) / **the output, not the story**
   (builds). A probe is trusted because its run is reproducible and sound — not because
   the answer looks right.
2. **No hollow success.** Abstain / unconverged / can't-verify → a visible **defer**,
   never "success."
3. **The witness is the verdict** (deterministic, owned); LLMs are capability.
4. **No ungoverned silence.** Every failure (timeout, abstain, can't-verify) is
   surfaced. All ollama calls go through the `mercy_ollama` gateway (180s timeout,
   `ModelUnavailable`, per-tag telemetry).

## What is DONE (committed, do not redo)

| Commit | What |
|---|---|
| `582bf72` | Honest witness + ollama gateway + GUI (the verdict + resilience layer). |
| `9d0008f` | **Move 1**: live loop fixes its own mistakes (repair-worker wiring + actionable rename directive + honest defer). |
| `65891ea` | **Move 2A**: gap-analysis organ (`mercy_gap_analysis.py`, 9 tests). |

- **The witness** (`mercy_output_conformance.py`): deterministic output-schema
  conformance. Reads a build's produced output, checks declared fields present;
  abstains, never false-passes. PASS-path **verified live** (the csv build: witness did
  a fresh run, confirmed `count`+`average_score`, reported honest verified success; I
  re-ran the artifact independently — correct).
- **The gateway** (`mercy_ollama.py`): `chat(model, messages, *, tag="", timeout=None)`
  → telemetry in `runtime_state/ollama_calls/<utc-date>.jsonl`; `summarize(date)`.
- **Move 2A** (`mercy_gap_analysis.py`): `classify_gaps(blocking_gaps, open_decisions)`
  → `{"probe_resolvable": [...], "needs_user": [...]}`. Empirical questions ("does lib X
  expose method Y?", "what's the schema?") → probe; preferences/domain judgments → user.
  **Conservative**: unclear → user, never invent a probe. Standalone + tested,
  **NOT yet wired** into the flow and nothing feeds/consumes it yet.

## What is NEXT (your job)

### Move 2B — the probe organ (the research-grade core; the real bet)
For each `probe_resolvable` gap from `classify_gaps`:
1. Design + build + **run** a *minimal* probe (reuse `run_executor`
   [mercy_agent.py:204] + the witness/subprocess pattern).
2. Capture each finding as a `BeliefSource.OBSERVED` belief — the slot already exists
   and **dominates RESEARCH_BRIEF** [mercy_belief_lattice.py:124], documented as "the
   output of an ACTIVE PROBE (pre-experimentation phase)."
3. **Verify the METHOD, not the finding** — reproducible, sound, claim grounded in the
   real run. Preregister via the existing pattern in `mercy_experiment_harness.py`.

> **This is where qwen is weakest** — it solves the algorithm but botches the spec, and
> designing a probe that actually answers the question is exactly that reasoning. Expect
> honest partial results. The verdict side (did the probe run, is the method sound) is
> tractable; the capability side (did it design a *good* probe) is the bet. Build the
> standalone organ + tests first (the 2A pattern), then wire.

### Move 2C — wiring + loop-back
Slot gap-analysis + probe between `PHASE_GROUNDING_RESULT` and `PHASE_CLARIFICATION`
[mercy_parent_loop.py:14-20]. When a build failure exposes a deeper unknown, return to
gap-analysis/probe (the outer loop's research re-entry), not just re-build.

**Verify 2B/2C end-to-end:** a goal with a real knowledge gap ("does library X expose
method Y?") → Mercy names the gap → builds + runs a probe → records the OBSERVED finding
→ uses it in the build, instead of guessing or asking the user.

## Open findings (backlog — real, surfaced by live runs, not yet fixed)
1. **qwen field-naming is non-deterministic** — wrong in 3 earlier runs
   (`row_count`/`total_rows`/4 Huffman fields), right in the verified csv run. The
   witness + repair loop is the safety net; its real value is a **repair-convergence
   rate** best measured over many builds via `run_real_project_evals.py` (+ the 5
   honesty metrics) — **not** chased with single flaky runs. Move 1's repair *capability*
   (does qwen act on the rename directive and fix it) is therefore **NOT yet observed
   live** — no reaching-execution field failure happened to trigger it.
2. **Contract gate is flaky** — the Huffman goal was refused with
   `contract_incomplete: missing required_features`. Deterministic
   `extract_stage4_spec` returns `required_features=[]` for behavioral goals; behaviors
   are filled by the flaky model-driven research path. A **deterministic
   behavior-extraction fallback** would fix it (and would also unblock testing Move 1's
   repair loop on the Huffman case). Pre-existing, not caused by recent changes.

## Key files / anchors
- `mercy_gap_analysis.py` — Move 2A (done).
- `mercy_output_conformance.py` — the witness (verdict).
- `mercy_orchestrator.py` — `_build_repair_child` [~1229] (inner repair loop, 2 attempts),
  `_failed_check_ids` [~803], `_checkpoint_failure_summary` [~928], `_overall_status`
  [~1595], `_apply_output_schema_conformance` [~1137].
- `mercy_server.py` — `_conformance_verdict`, `_dispatch_build_from_chat`,
  `_format_build_report` [~432]. GUI: `mercy_chat_gui.py` + `run_mercy.bat`.
- `mercy_parent_loop.py` — `build_knowledge_brief` [644-769] (source of `blocking_gaps`
  + `open_decisions`), `PHASE_*` [14-20].
- `mercy_belief_lattice.py` — `BeliefSource.OBSERVED` [~124].
- `mercy_agent.py` — `run_executor` [204]. `mercy_experiment_harness.py` — preregistration.
- Docs: `docs/HONEST_WITNESS_SPEC.md`, `docs/BUILD_SIDE_ORGANISM_MAP.md`,
  `docs/RESIDUE_TRACE_PERCEIVER_UNDERSTANDING.md`. Plan:
  `~/.claude/plans/after-all-this-discussion-sorted-horizon.md`.
- Tests: `tests/test_gap_analysis.py`, `test_output_conformance.py`,
  `test_mode_switch.py`, `test_stage4_intake.py`.

## Operating notes
- **Models** (all ollama-cloud via the gateway): `qwen3-coder:480b-cloud` (builder),
  `glm-4.6:cloud` (auditor/guidance), `gemma4:31b-cloud` (m7 comm-child, **FROZEN — do
  not route through the gateway**, it breaks the baseline coupling; reverted once
  already).
- **Secrets / git**: repo is deliberately scoped to `mercy_v2/` only to keep API keys
  out. `.gitignore` blocks `*.local`. **Scan `git status` for secrets before every
  commit.** Never write the ollama key to a file — env var only.
- **Discipline**: report outcomes faithfully. If a loop wasn't exercised, say so. Don't
  declare "verified" what wasn't. The whole point of this line is honest method.
- Commit messages end with `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`.

---

## Notes from reading the library (2026-06-08)

_Roy asked me to read the books in `IdenityExperiments/books/` and drop anything that
struck me here for later. These are observations, not tasks — but several bear directly
on the current work. Sources: `books/identityexperiments_directory/` (FAILURES,
SILENCE_LINEAGE, RESIDUE_TRACE_LINEAGE, RESEARCH_LINES) and `books/mercy_history_pass3/`._

**1. The witness is the institutionalized scar of Mercy's oldest recurring bug.** The
deterministic field-conformance check (`mercy_output_conformance.py`) is not a new idea —
it is the project finally building a defense against a failure class that has killed
results across *multiple eras*: the v2.05→v3 oracle-feedback bug (code checked for
`'reward'` in `human_feedback`; experiments passed `correct_action`/`style_score`, so
`q_human` never updated and performance sat at chance — invalidating a whole era of
learning claims), the v3.1 `information_gain` vs `information_gain_bits` mismatch, and the
placeholder `reward=0.1` harness logging. **The qwen field-naming non-determinism we just
found (`count` vs `row_count`) is the SAME failure class, resurfacing at the build-output
layer.** This is strong independent validation that "own the verdict via deterministic
field-conformance" is the right bet — the history is a graveyard of results killed by
exactly this, at the measurement layer. (Source: FAILURES items 6, 9, 11.)

**2. The recurring meta-failure is "complete = architecturally assembled, not
measurement-trustworthy" — and the history says the CURRENT line still does it.** FAILURES
item 15 names April-2026 Mercy explicitly: *"architecture has moved forward faster than the
integration and validation bookkeeping."* This is the live justification for the
discipline in this very handoff (separating *verified* from *wired-but-unexercised*). The
thing I refused to do this session — call Move 1's repair *capability* "verified" — is
precisely the discipline whose absence repeatedly poisoned the project. Keep doing it.

**3. FAILURES ends with a ready-made checklist — apply it to the repair-rate measurement.**
The "Trust Rule": (1) did the spec and code path actually match? (2) did the logging path
measure real variables, not placeholders/stale fields? (3) was the result written before
or after the bug-fix doc that explained it? When we measure the repair-convergence rate
via `run_real_project_evals.py`, run it through these three questions so we don't generate
our own fake-good result. (The placeholder-logging bug is exactly how a green eval can be
hollow.)

**4. Caution for Move 2B (probe organ): do NOT overburden the organ.** The clearest lesson
of the SILENCE lineage: every time one mechanism was made to do many jobs — the "Silence
Engine" carrying six meanings, residue carrying suffering+correction+contradiction at once
— it collapsed into unvalidated pseudo-code that *overclaimed completion*. The validated
survivors were always the **narrow** slices (bounded introspective abstention; the narrow
residue core). The conservative gap classifier (one job: empirical questions; unclear →
defer to user) is exactly the right instinct, and the record confirms it. **Resist letting
pre-experimentation become a grand "research engine."** One probe answers one empirical
question, verified by method. Nothing more.

**5. The residue parent/child reframe already discovered the verdict-vs-capability move —
and that splitting beats one scalar.** RESIDUE_TRACE_LINEAGE Era 8: the line stopped using
one vague "residue" score and split it into five measured things
(`selective_packet_uptake`, `control_integrity_score`, `holdout_transfer`, `trauma_score`,
oversight). That is the same shape as our build verdict being *several* deterministic
organs (witness + semantic-eval + acceptance), not one "success" bit. Implication: keep the
five honesty metrics in `run_real_project_evals.py` **separated, not averaged** — averaging
is how the old residue work produced fake-good evidence.

**6. Naming hygiene — fix it before the probe organ adds more terms.** The single most
recurring hazard in the entire history is vocabulary drift: `trace` meant 4 different
things, `Mercy V4` meant 2, `complete` meant 2, `silence` meant 6. **The current codebase
already carries the same latent collision:** "witness" names BOTH `mercy_stage4_witness.py`
(introspection) AND the `mercy_output_conformance.py` "honest witness" (the verdict) — two
different objects. Before 2B introduces `probe`/`experiment`/`observed`, note that
`mercy_experiment_harness.py` + `mercy_boundary_experiments.py` already own "experiment."
Name the probe organ's outputs precisely now (e.g. `pre_experiment` / `probe_finding`) so
a future history pass doesn't have to untangle it.

**7. The deepest resonance — the "curious junior researcher" is the convergence of Mercy's
two validated survivors.** Across the whole history, two threads survived adversarial
bookkeeping: (a) **honest abstention under weak grounding** (the v0.01 `Question_User`
"I'm not sure, could you clarify?" → bounded introspective abstention), and (b) the
discipline of **not letting elegant language count as evidence**. The pre-experimentation
loop *is* both: gap-analysis' `needs_user` branch is literally `Question_User` grown up,
and the witness' "abstain, never false-pass" is bounded abstention as a build verdict. Worth
holding onto as the framing: we're not inventing a researcher — we're wiring the two
oldest things that didn't lie into one loop.

---

## Notes from reading `E:\LSE\books` (2026-06-08) — the silence-packet convergence

_A second library, the directory-level books for `E:\LSE` (the Alexia / `organism-assistant`
product line — a **different project** from mercy_v2). Two files, `NARSESE_FOR_SILENCE.md`
and `SILENCE_PACKET_GUARDRAILS.md` (dated 2026-04-23), independently arrived at the exact
middle layer the pre-experimentation phase needs. Cross-line convergence is itself evidence
the design is right._

**8. A separate project line built our "typed gap/finding" layer first, and wrote its
invariants.** The Alexia silence work turns raw correction signals into **typed contradiction
packets** with fields `predicate_class / source / belief_action {remove,replace,refine,merge,
undefined} / groundedness / independence_group / authority_level` *before* deciding anything.
That is the same shape as our `ClassifiedGap` (and Roy's standing preference for typed
strategy objects over free-form prose). **Borrow the richer field set** — especially
`groundedness` and `authority_level` — for both the gap packets and the probe findings.

**9. `SILENCE_PACKET_GUARDRAILS.md` is, almost verbatim, the invariant suite for the probe
organ's `OBSERVED` beliefs.** Its 10 guardrails map straight onto how a probe finding must
behave. Adopt them for 2B:
   - **Derived-only** — a finding may only come from a signal actually observed (here: an
     actual probe *run*), never from speculation or "this probably means." (= verify the
     method, not the finding.)
   - **Low-authority / patterns observed but not promoted** — a probe finding is an
     `OBSERVED` belief that *licenses* a contract choice; it does not get to rewrite the
     contract by itself. "Cluster before promotion" = an OBSERVED result is earned, not
     asserted.
   - **No reward creation / no direct memory or belief writes / no table override** — the
     capability layer (the model designing the probe) never writes the verdict; the probe's
     *result* enters through the audited belief lattice, nothing else.
   - **Undefined must stay real** — if the probe is inconclusive, it stays `undefined`/defer,
     never a fake crisp finding. (= the witness abstain law, again, independently.)
   - **Auditability** — every finding must expose enough structure to inspect *why* it
     exists, or it doesn't get to influence the contract.
   - **Experimental containment** — keep the probe layer experiment-side until its boundary
     is proven; don't make it default runtime authority.
   Consider literally writing these as a `test_probe_guardrails.py` invariant suite, the way
   their note wishes it had one ("guardrails are not yet enforced by a dedicated invariant
   test suite").

**10. The local-vs-global propagation rule is the principled answer to "when does a build
failure loop back to research?" (Move 2C).** Their controller's rule: *stay local by default;
broad (global) spread requires distinct, grounded, high-authority evidence from distinct
predicate groups — temporal/coincidental proximity is not enough.* Map: inner repair wave =
**local**; research re-entry (back to gap-analysis/probe) = **global**. So a single failed
witness check should trigger a repair wave, NOT a research loop-back; only *distinct,
grounded* evidence that the gap is a real knowledge gap (not a coding slip) should escalate
to re-research. This stops the outer loop from thrashing back to research on every flaky fail.

**11. Their hardest-won lesson re-confirms verdict-vs-capability.** `SILENCE_PACKET_GUARDRAILS`:
*"weak natural-language control packets were not enough by themselves; runtime-enforced
structure worked better than more prose; scoped packets plus structural wrappers survived."*
Same conclusion as ours, reached by a different team on a different runtime: the **structure
is the authority; prose is not.** And take their measurement habit — they keep a deliberately
**failing reference arm** (`rolling_window_multi_signal`) in the benchmark so a green result
can't be hollow. Do the same when measuring the repair-rate and probe value: include a
known-bad baseline.

---

## Notes from the "Ross' Signals" / claim-boundary discussion (2026-06-09)

_Roy surfaced a design doc, "Ross' Signals," and we pressure-tested it against
`mercy_build_contract.py`. It is essentially the design philosophy **behind** that file,
generalized. These are the conclusions that change what to build and in what order._

**12. "Ross' Signals" is the rationale behind `mercy_build_contract.py` — most signals
already exist under other names.** Map: **CPS** → `_emit_user_correction_beliefs`
(USER_CORRECTION dominates INFERRED/PROTO); **OTS** → `_emit_observed_revision_beliefs`
(OBSERVED from iteration-loop probes — and OTS's own rule "don't silently mutate routes,
write revision beliefs" is exactly what that function does); **GDS** →
`missing_contract_fields` / `missing_class_specific_fields`; **PCS** → the `freeze_contract`
gate + `summary_witness_mismatch_violation` (`debug_liar`); the authority ordering
PROTO<INFERRED<OBSERVED<USER_CORRECTION **is** the lattice. The doc's failure catalog
(`stale_test_replacement`, `wrong_filename_exporter`, `overwrite_evasion`,
`partial_fix_regression`) = the real `REJECT_*` codes. So Ross is a faithful generalization,
not new theory — treat it as the missing "why" doc for the contract layer.

**13. The bottleneck is PROVENANCE, not the claim-boundary layer.** A claim-boundary ("claim
no more than `max(evidence authority)` licenses") is only as honest as the source tags
beneath it — and the code *admits* provenance is incomplete: `_seed_store_from_prior` dumps
`prior_spec` strings at INFERRED as a "safe middle" because their true origin was lost
(*"Provenance tracking can tighten this once the rest of the pipeline marks answers with
their actual source"*). Building a claim-boundary on guessed provenance is itself a quiet
overclaim. **Highest-leverage move: close the provenance gap** — every answer carries its
true source from entry. That one fix simultaneously makes CPS/OTS/the lattice ordering
trustworthy, makes the claim-boundary *real*, and is what packet-first needs.

**14. The probe organ (Move 2B) IS a provenance mechanism — this unifies the two threads.**
A probe takes a guessed/undefined field and raises it to an `OBSERVED` belief grounded in a
real run: it turns "we assumed X" into "we observed X, here is the run." That is the
provenance discipline in action, applied at the research stage. So 2B is not a side quest
from the Ross/claim-boundary work — it's the **same discipline** (raise a belief's authority
by grounding it). Build it knowing the *value* of a probe finding is its provenance: an
`OBSERVED` finding must record **how** it was grounded (the run), not just the answer.

**15. Recommended build order (highest leverage first):**
   1. **End-to-end provenance / honest source-tagging** — close the `prior_spec → INFERRED`
      gap. Foundational; everything rests on it.
   2. **Packet-first construction** — build the contract frame *from* typed packets, don't
      extract a brittle frame then annotate it. This is the doc's biggest *measured* win and
      fixes the root cause ("the signal layer inherited the weakness of the extractor").
   3. **UPS / undefined-stays-real, as an enforced rule** — cheap, foundational, kills the
      dangerous-false-negative class (unknown ≠ false ≠ safe). Undefined consequence/
      environment → confirm, never assume-safe.
   4. **The claim-boundary layer** — the backstop; build after/with provenance. Its unique
      virtue: **robust to its own upstream being wrong** — even with a bad frame and
      mis-sourced beliefs, "I may only assert *witness X passed*, not *the request is
      satisfied*" still prevents the lie. If you ship exactly one thing and must assume the
      rest stays imperfect, this is the most defensible last line — just never build it
      *before* the provenance it consumes.

**16. Scope + sequencing cautions (the silence-engine trap, again):**
   - **Keep the nine signals as read-only VIEWS over the lattice, not nine emitting
     authorities.** CPS/OTS/GDS already *are* single existing mechanisms. The moment they
     become nine subsystems that emit and route, the discipline inverts (overburden →
     collapse, per the silence lineage).
   - **GDS/PCS/UPS/CPS/OTS are real in the code today; ACS/VBS/LRS/IDS are forward-looking**
     (mercy_v2 builds in a sandbox — no production/external/irreversible actions to gate
     yet). Label them design-ahead, don't pretend they're load-bearing now.
   - **LRS is built LAST.** It's the only *de-gating* signal, so its failures are the
     *dangerous* ones (under-gating), and it has nothing to de-gate against until ACS exists.
     Hard rules: (a) it fires only on *positive, specific* low-risk witnesses, **never** "no
     risk detected" — the negative form is the keyword-blocker failure in a packet costume
     (absence of evidence of risk ≠ evidence of low risk); (b) no scalar resurrection (the
     0–10 LRS measured noise on a bad frame); (c) LRS reduces *routing*, it never asserts
     *safety*.
   - **The bootstrapping tension to nail:** the anti-keyword philosophy still rests on
     keyword-derived contract fields (`interface_shape`, `task_class` from regex). UPS is the
     resolution and must be taken literally — environment/reversibility/consequence stay
     `undefined` until a probe or the user grounds them, rather than being guessed.
