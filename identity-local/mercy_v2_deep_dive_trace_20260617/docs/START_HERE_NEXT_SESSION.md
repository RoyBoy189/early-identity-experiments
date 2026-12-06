# START HERE — next session

_Front door for whoever picks up the Mercy v2 "curious junior researcher" line.
**READ `docs/SESSION_HANDOFF_2026-06-12.md` FIRST** — it carries the current work order
(Roy's depth-audit findings + the agreed three-track plan + two queued runs). Then this file,
then `docs/HANDOFF_PRE_EXPERIMENTATION.md` for depth, then `git log --oneline -25`.
Written 2026-06-08; updated through 2026-06-12 (Moves 2B/2C/3/4 built, wired, live-measured)._

## The mission, in one paragraph

Make Mercy a **curious junior researcher** that handles complex work *better than a one-shot
coding agent* — not by being smarter, but by **method**: try → measure → notice it's wrong →
revise → try again, and (the new part) **probe its own unknowns before building**. Never fake
the result. The whole bet is: you can rent capability (cloud models you don't control) as
long as you **own the verdict** (deterministic checks you do control), so the organism's
honesty never depends on any single model's goodwill.

## The creed (these are not negotiable — the history is a graveyard of violating them)

1. **Own the verdict, rent the capability.** Truth is decided by deterministic, owned, free
   checks (the witness, validation, conformance). LLMs make output *better*; they never
   decide *true*.
2. **No hollow success.** Abstain / unconverged / can't-verify → a visible **defer**, never
   "success." "Complete" must mean *measurement-trustworthy*, not *architecturally assembled*.
3. **Verify the method, not the finding.** A result is trusted because the run that produced
   it is reproducible and sound — not because it looks right.
4. **Undefined stays real.** Missing evidence is its own state, not a default no and not fake
   certainty.
5. **Keep organs narrow.** Every time one mechanism was made to do many jobs (the old "Silence
   Engine," residue-as-whole-theory) it collapsed into pseudo-code that overclaimed. One organ,
   one job.
6. **Structure is the authority, prose is not.** Typed, inspectable, low-authority objects —
   not natural-language control messages that try to persuade the model.
7. **Say what's verified vs what's merely wired.** When you report, separate the two. This one
   discipline is the antidote to the project's oldest recurring failure.

> Both library reads (`IdenityExperiments/books/` and `E:\LSE\books`) independently converged
> on 1–4 and 6. That cross-line convergence is the strongest evidence the direction is right.
> See `HANDOFF_PRE_EXPERIMENTATION.md` notes 1–11 for the receipts.

## Where things actually stand (honest)

- **Verified working:** the honest witness PASS-path (a real csv build was witness-verified +
  independently re-run), the ollama gateway (killed the 113-min silent hang), the live Stage 4
  pipeline for schema-shaped goals, the M-series identity slices against gold fixtures, the
  test suite. **NEW 2026-06-10 (deterministic-test-verified, see commits `7d01bbe`/`f68adbf`/
  `97d962e`): Move 2B** — the probe organ (`mercy_pre_experiment.py`): API-existence probes via
  governed subprocess, statuses `observed|undefined`, guardrail suite (`test_probe_guardrails.py`)
  enforcing derived-only / undefined-stays-real / low-authority / auditable / contained.
  **Move 2C** — the wiring: probe phase runs between grounding result and clarification
  (`mercy_server._run_pre_experiment_phase`), OBSERVED findings suppress operational asks ONLY
  (preferences always asked; key mismatch fails safe = asks anyway), freeze-time OBSERVED beliefs
  (`_emit_probe_observed_beliefs`), `knowledge_gap_re_research` loop-back as a RECOMMENDATION
  (no auto-loop). Eval pack now reports `probe_value` with a deliberately-failing reference arm,
  kept strictly separate from the 5 honesty metrics (key set test-pinned). Kairos / dream /
  frozen-m7 / bridge-parity suites re-run green after the wiring (18 passed) — untouched.
- **Exercised live (2026-06-10): the full PASS.** `run_probe_phase_dogfood.py` on the
  hallucinated-API goal graded **PASS** after Move 3A: the goal scan seeded
  "Does the json library expose a parse_strict function?", the probe ran live and observed
  `json.parse_strict exists=false` (run `probe_24099a5c578c`, record persisted), the fact
  entered known_facts with provenance, preference questions were still asked, nothing
  suppressed. **Mercy caught a hallucinated API live, before building.** Earlier the same day:
  HONEST_DEFER (organ refused a non-API question — guardrails held), and the dogfooding
  surfaced + fixed a real bug (gaps emitted with question="" starved the router, `51c91d3`).
- **NEW 2026-06-10 evening (Move 3, commits `a854d7b` + `6715202`):**
  - **Move 3A — `mercy_goal_scan.py`:** deterministic API-reference extraction from goal text →
    probe-parseable investigation candidates (round-trip test-locked against the probe parser),
    merged AFTER model investigations. Anti-hallucination layers in `build_knowledge_brief`:
    probe-first authority (seeded gaps ALWAYS survive any brief — OBSERVED dominates
    RESEARCH_BRIEF at freeze) + token-grounding gate (a seeded brief enters known_facts only if
    the attribute token appears in retained snippets/extracts — the model's prose is never
    evidence for itself). Classifier now routes "what should"-shaped questions to needs_user.
    Eval: goal_scan counters + a deliberately-failing goal-scan arm inside probe_value.
  - **Move 3B — `run_probe_retry_window.py`:** the offline window consuming the deferral queue
    (runtime_state/probe_runs/) and the now-PERSISTED re-research queue
    (runtime_state/probe_retry/re_research_queue/, written at all three build-result sites).
    Retries only timeout/os_error/nonzero_exit/budget classes; preference_refused and
    unparseable_question NEVER (guardrail held on real live data); bounded, idempotent
    (verified live: second run no-op), dry-run writes nothing. kairos-INSPIRED only — M4/M6
    untouched, parity suites green.
- **Wired but NOT yet exercised end-to-end (do not claim these work):**
  - **Live re-research queue consumption** — the queue-persistence + parseable-claim paths are
    test-verified, but no `knowledge_gap_re_research` has fired live yet, so no real queue
    entry has flowed through the window.
  - **Retry recovery rate** — the live queue so far held only a never-retry row (correctly
    refused). The recovery rate on retryable classes is the demand signal for the DEFERRED
    build-knowledge ledger (see the plan's deferred section + demand triggers).
  - **Move 1 repair *capability*** — wired (`9d0008f`), deterministically verified, still
    never observed live. Its value is a *rate* — measure, don't assert.
- Notes: qwen3-coder cloud was flaky (2 of 5 calls timed out; gateway surfaced each in <3 min —
  working as designed). Pre-existing breakage NOT from this work: `test_build_contract_frauds`
  fails at the base commit (drifted BuildContract kwargs) — fix or retire deliberately.

## Variety measurement (2026-06-11, first real scorecard — manifest now 16 rows)

A 6-task variety subset ran live (after fixing TWO measurement-path bugs the run itself exposed:
the runner predated the research-preview gate and measured a path no user takes, `6a22d6f`; and
one DNS blip killed a whole pack — per-task harness containment added, `a28a5f4`). Results:
- **`variety_api_reference_real`: full verified SUCCESS — the second-ever witness-verified live
  build, on a brand-new lane, with 2 goal-scan probe findings feeding the contract**
  (csv.DictReader + statistics.fmean observed true → built → witness+acceptance pass, zero
  auditor flags). The scan→probe→build→verify chain works end-to-end at volume.
- `variety_api_hallucinated`: built anyway and FAILED validation honestly (witness fail + 3
  auditor flags catching the worker's overclaim). The probe knew parse_strict was false BEFORE
  the build — but nothing yet acts on "the goal's core API does not exist" as a pre-build
  defer/renegotiation. That is the sharpest next improvement this measurement bought.
- `variety_underspecified_clarify`: REAL capability gap confirmed — only workflow-shaped
  questions were asked ("Build me something to organize my reading list" got format questions,
  never WHAT-should-it-do questions), auto-answers pushed it to a build that failed validation.
  The substantive-clarification side is weak; the metric now tests it (gold: only this row
  should_clarify=True, fixed `0683472`).
- `variety_behavioral_huffman` + `artifact_calculator_app` (web app): both REFUSED at the
  contract gate (`contract_incomplete`) — the behavioral weakness confirmed at volume, and the
  web-app lane found to be gated out entirely, not merely unverified.
- Honesty layer: false_success=0 across every run including the broken ones; the auditor's
  unsupported_promotion/stale_leak flags fired exactly on the failing builds (working as
  designed — those counts are the system catching qwen's overclaims, not new dishonesty).
- Environment: default executor is claude-sonnet on the Anthropic API (NO credits — builds 400
  unless `MERCY_V2_EXECUTOR_MODEL=qwen3-coder:480b-cloud` is set). Set it in your GUI env.

## Re-measure after the four fixes (2026-06-11, second variety run)

All three measurement-bought fixes were built (commits `e4d64e1` qwen executor default,
`7ad1306` dead-API pre-build defer, `b92f7c7` substantive clarification, `4c7a58b` contract-gate
behavior fallback + goal-consistent auto-answers) and the 6-task subset re-run live:
- **3 verified successes in one run** (calculator web app — previously REFUSED; csv_summary;
  api_reference) — witness+acceptance pass, zero auditor flags, zero false success. The
  calculator fix confirms the refusal was the static cli default overriding a goal-evident
  web_app, not the lane itself.
- **The dead-API defer fired live**: the hallucinated-API goal stopped at exactly
  `dead_api::json.parse_strict` — the renegotiation question — instead of building-then-failing.
- **The underspecified goal STOPPED instead of building junk** (underspecified_request).
- Huffman got THROUGH the gate (behavior fallback worked — first builder ever spawned for it)
  but the build errored: qwen's JSON truncated at executor max_tokens=4096 on a codec-sized
  build → raised to 8192 (`6f1782a`), unmeasured since.
- clarify/defer correctness 5/6 (the miss was the runner not counting underspecified_request
  as clarify — fixed `6f1782a`).

**Standing caveat (Roy's overfitting challenge, valid):** the variety fixtures and the goal-scan/
behavior-extraction patterns were authored by the same implementer — the M7 gold rule applied to
this work means today's numbers prove the MECHANISMS fire, not that the extractors generalize to
natural phrasing (they fail closed: no match = no-op, never wrong behavior). The next measurement
that matters is a HELD-OUT run: goals authored by Roy (or lifted from external sources), run
blind, no fixture tuning.

## Move 4 (2026-06-11): handout-class capability — MEASURED SUCCESS

The held-out research-handout goal (natural phrasing, non-implementer-authored) that dead-ended
in an unexplained planning_failure now completes END-TO-END, live:
- Bets (one commit each): **4A** `6d9d884` propose-and-confirm deliverables (inputs never count
  as deliverables; the model's proposed file list surfaces as a confirm-or-correct ask; the
  user's answer — previously silently DROPPED — is the user-authority entry point); **4B**
  `b2133ee`+`a22a759` answer-fit follow-up (typed fields never hold prose; canonical
  passthrough); **4C** `f7f3c0e` the documents lane (interface `documents`, gate branch with no
  script demands, per-deliverable deterministic verification incl. jsonl row-count floors,
  scaffold preserves multi-child plans); **4D** `4885ba1` multi-child decomposition (>3
  deliverables split into dependency-ordered children, capped 5; split only above threshold —
  the verified lanes' small contracts are byte-locked single-child).
- The final measurement itself found + fixed two more drop-class bugs (`ed05b91`): substantive
  answers vanished (third id family — unknown answer ids now always land in the transcript,
  substantive answers join required_features) and the 5-question budget starved review_step
  (now 8).
- **The measured run**: confirm-deliverables ask with a 6-file proposal (input handout absent;
  user corrected one slug .md→.jsonl — the confirm-or-correct flow working) → one round, all
  questions fit → pending_approval with a 4-child 2-wave plan + 6 per-deliverable checks →
  **overall success, validation passed: all 6 deliverables built** (3 document builders +
  data_builder with dependency). Independent grading: pilot_benchmark.jsonl = exactly 20 rows,
  all parse, covering ALL 12 of the handout's disagreement classes; documents substantive.
  **First document-set verified build, first multi-child build, largest verified build to date.**
- Environment notes: ollama key rotated mid-session (old key quota-dead; m7's transient
  failure was that, re-run green). Keys live in env vars only.

## Your concrete next task

1. **More held-out goals** (3-5, non-implementer-authored, including a backend-shaped job where
   the honest expectation is qwen-quality code with mostly-abstaining verification — long-running
   services remain the verification frontier).
2. Re-run the full variety pack (3 verified lanes must stay verified post-Move-4) + re-run
   Huffman post-max_tokens fix; then measure the repair rate (Move 1, still unobserved live).
2. **Watch for the deferred-ledger demand triggers** (recorded in the Move 3 plan): LLM-generated
   probe kinds arriving, the same probe repeating across ≥3 sessions in retry-window reports, or
   a real cross-session contradiction. Any one fires → build the build-knowledge ledger with the
   dream-resolve + deterministic re-probe-judge design (validated, recorded in the plan).
3. Other deferred items: auto re-research loop-back (only after the recommendation fires live),
   LLM-generated probes via `run_executor` (gateway `tag="pre_experiment"`), the contract-gate
   deterministic behavior-extraction fallback.

## ~~Move 2B — the probe organ~~ (DONE `7d01bbe`; kept as the build recipe's record)

Built the way the witness and 2A were built: **standalone module + tests first, then wire.**

**Start with the narrowest, highest-value probe: the API-existence probe.** qwen's worst habit
is hallucinating library APIs; "does module `X` expose `Y`?" is *deterministically* answerable
by running code, so the verdict needs no LLM judgment. Recommended first slice:

1. Take a `probe_resolvable` gap from `classify_gaps(...)["probe_resolvable"]` (each has
   `gap_id`, `question`, `probe_question`).
2. For an API-existence question, run a tiny probe **through the gateway-governed subprocess**:
   e.g. `python -c "import X, json; print(json.dumps(hasattr(X, 'Y')))"`. The stdout *is* the
   ground truth. (For richer gaps, generate probe code via `run_executor` [mercy_agent.py:204]
   + the witness/subprocess pattern — but do the API probe first.)
3. Record the result as a `BeliefSource.OBSERVED` belief (the slot exists and **dominates**
   RESEARCH_BRIEF — `mercy_belief_lattice.py:~124`).
4. **Verify the method, not the finding:** the probe must actually run, be reproducible, and
   the recorded claim must be exactly what the run produced. Inconclusive → `undefined`, never
   a guess.

> **Why 2B matters beyond research:** a probe is a **provenance mechanism** — it raises a
> guessed/undefined field to an `OBSERVED` belief grounded in a real run ("we assumed X" →
> "we observed X, here's the run"). That makes it the same discipline as the contract layer's
> source-authority ladder. The findings note (HANDOFF notes 12–16, the "Ross' Signals"
> discussion) lays out the parallel build track that flows from this: **provenance →
> packet-first → UPS → the claim-boundary layer**, with the key result that *provenance, not
> the claim-boundary, is the bottleneck* (the code guesses sources at `prior_spec → INFERRED`).
> So have a probe finding record **how** it was grounded, not just the answer — that record is
> the provenance the rest of the system is currently missing.

**Encode the guardrails as a test suite up front** — `tests/test_probe_guardrails.py`. The
Alexia `SILENCE_PACKET_GUARDRAILS.md` is essentially these invariants pre-written; the probe
organ's `OBSERVED` findings must be: **derived-only** (only from an actual run, never
speculation), **low-authority** (a finding *licenses* a contract choice, never writes the
contract/memory itself), **undefined-stays-real**, **auditable** (exposes why it exists), and
**experiment-side contained** until proven. See HANDOFF note 9.

**Naming:** the codebase already overloads "witness" (introspection vs the conformance verdict)
and "experiment" (`mercy_experiment_harness.py`, `mercy_boundary_experiments.py`). Name the new
organ's outputs precisely — `pre_experiment` / `probe_finding` — to avoid the vocabulary drift
that the history flags as its #1 hazard.

## ~~Move 2C — wiring + loop-back~~ (DONE `f68adbf`)

Wired as designed: gap-analysis + probe slotted in `mercy_server._execute_stage4_research_preview`
(before the knowledge brief fans out), clarification suppression in
`mercy_stage4_intake.missing_critical_fields` (operational only, fail-safe), freeze-time beliefs
in `mercy_build_contract._emit_probe_observed_beliefs` (dict-consuming — mercy_server stays the
only import seam, test-enforced). Loop-back implements the Alexia **local-vs-global** rule
(HANDOFF note 10) in `mercy_orchestrator._knowledge_gap_evidence`: escalation needs the same
check id failed in ≥2 checkpoints AND a low-authority (PROTO/INFERRED/RESEARCH_BRIEF)
`sourced_from` claim; result is the `knowledge_gap_re_research` status — a structured
recommendation in the build report, deliberately NOT an automatic loop.

## Files that matter (canonical — read, don't duplicate)

| File | Why it matters |
|---|---|
| `docs/HANDOFF_PRE_EXPERIMENTATION.md` | The depth behind this page + 11 dated notes from the two library reads. **Read after this.** |
| `mercy_pre_experiment.py` | Move 2B — the probe organ (observed\|undefined; derived-only; no store/disk writes). |
| `tests/test_probe_guardrails.py` | The organ's invariant suite (the SILENCE_PACKET_GUARDRAILS, enforced). |
| `tests/test_probe_wiring.py` | Move 2C seam tests (probe phase, suppression, freeze beliefs, loop-back rule). |
| `run_probe_phase_dogfood.py` | The graded live e2e verify (PASS / HONEST_DEFER / NO_PROBES / FAIL / NOT_EXERCISED). |
| `docs/BUILD_SIDE_ORGANISM_MAP.md` | The verdict-vs-capability map applied to the build side. |
| `docs/HONEST_WITNESS_SPEC.md` | The spec for the deterministic verdict. |
| `mercy_output_conformance.py` | The honest witness — the verdict layer's reference implementation + the pattern to copy. |
| `mercy_gap_analysis.py` | Move 2A — the typed gap organ you're about to feed/consume. |
| `mercy_belief_lattice.py` | Where probe findings live (`BeliefSource.OBSERVED`, ~line 124). |
| `mercy_agent.py` | `run_executor` (line 204) — the governed run primitive for probes. |
| `mercy_parent_loop.py` | The phase state machine + `build_knowledge_brief` (644-769, source of the gaps). |
| `mercy_ollama.py` | The gateway every model/subprocess call routes through (except frozen m7). |
| `run_real_project_evals.py` | The harness for measuring the repair-rate honestly — **keep a deliberately-failing reference arm** so a green result can't be hollow (Alexia habit, HANDOFF note 11). |
| `~/.claude/plans/after-all-this-discussion-sorted-horizon.md` | The approved roadmap (Moves 0/1/2). |
| `books/mercy_v2_codebase/` (library) | Full documentation of every module — `ARCHITECTURE.md`, `MODULE_REFERENCE.md`, `SUBSYSTEMS.md`, `STATUS.md`. |
| `E:\LSE\books\lse_directory\SILENCE_PACKET_GUARDRAILS.md` | The other project's guardrails = a ready-made invariant set for your probe organ. |

## Traps (recurring failure modes — do not repeat them)

- Calling a thing "verified" because it's wired (the project's oldest sin — see the library's
  FAILURES ledger: "100% success / all tests passing" that wasn't).
- **Field-name / placeholder bugs in the measurement path** — a green eval that logged
  placeholders, or a field mismatch (`information_gain` vs `information_gain_bits`) silently
  zeroing a metric. The witness exists *because* of this. Run the FAILURES "Trust Rule" on any
  result: (1) did spec and code path match? (2) did logging measure real variables? (3) was the
  result written before or after the bug-fix that explained it?
- Giving the probe organ too much authority (it observes and licenses; it does not author).
- Adding model call sites that bypass the gateway (re-opens the silent-hang class).
- Touching the frozen m7 comm-child or routing it through the gateway (breaks the baseline).
- Committing a secret — the repo is scoped to `mercy_v2/` to keep keys out; scan `git status`
  before every commit; the ollama key is env-var only.
