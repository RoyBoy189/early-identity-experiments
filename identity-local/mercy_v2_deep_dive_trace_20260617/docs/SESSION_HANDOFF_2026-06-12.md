# Session Handoff — 2026-06-12 (Fable 5 → next session)

_You are picking up the Mercy v2 "curious junior researcher" line mid-arc. Read this, then
`docs/START_HERE_NEXT_SESSION.md` (the standing front door), then `git log --oneline -25`.
The work below was agreed with Roy explicitly — the next steps are HIS priorities, not guesses._

## The mission, one paragraph

Mercy is a build/research agent whose bet is **own the verdict, rent the capability**: LLMs
(qwen3-coder via the ollama gateway, gemma m7 comm-child) produce; deterministic, owned checks
decide truth. The creed (7 items, top of START_HERE) is non-negotiable; the two that bite daily:
**no hollow success** (abstain/defer visibly, never claim) and **say what's verified vs merely
wired**. Every commit message in this line claims only what its tests verify.

## Where the work stands (this session's arc, compressed)

1. **Moves 2B/2C/3/4 are DONE and live-verified** — probe organ; live wiring; goal scan +
   anti-hallucination layers; offline retry window; propose-and-confirm deliverables; answer-fit
   (typed fields never hold prose); the documents lane (deterministic md/jsonl/csv verification);
   multi-child decomposition. The original held-out research-handout goal went from unexplained
   `planning_failure` to a fully verified 6-deliverable, 4-child build.
2. **A 4-handout test corpus exists** (`registries/handouts/` + grader README with planted gold).
   Physics and computation runs completed and were graded twice: my deterministic surface
   grading (passed: row counts, regime coverage, control arm present, claim-clean prose) and
   **Roy's independent depth audit: physics 68%, computation 76%** — full text preserved at
   `docs/AUDIT_ROY_2026-06-12.md`. I verified the audit's six most
   checkable claims against the artifacts: all six hold. **This is the project's own
   `deterministic_pass_vs_semantic_fail` disagreement pattern, observed in the wild.**
3. **Attribution split from the audit (load-bearing for next steps):** several findings are
   HANDOUT-AUTHOR flaws faithfully inherited (the integrator enum excludes `explicit_euler`
   while the deliverables demand it; the run-matrix schema records `step_size` but never RK45
   tolerances; the 24-instance budget cannot power its own H2; the leapfrog/double-pendulum
   separability trap is unflagged). Mercy cannot out-spec its source. The MERCY-attributable
   pattern: confident wrong metadata (pendulum energy convention vs written Hamiltonian;
   Hénon-Heiles supercritical `chaotic_flag=false`), violating an explicit in-context rule
   (`small_n_caveat` used `<100` where the source said `≤100`), and **instruction propagation
   is a 3-strike pattern** (the "state in every report" disclaimer, protocol operationalization,
   "two values of n").
4. **The empty-proposal gap was diagnosed and fixed, but is NOT yet live-verified** (`4382aa2`):
   the planning layer never read referenced documents (reasoning prompt had goal text +
   filenames only; Tavily searches the web, not the folder). Fix: bounded document excerpts into
   `reason_about_goal`'s payload + deterministic `extract_recommended_deliverables` fallback
   (validated offline against the real physics handout, 6/6 items). The first live run after
   resume should show the deliverables question arriving WITH a proposal.
5. **Two handout runs are queued, blocked on provider availability** (ollama session quota /
   network flaked at last attempt; **Roy said he will signal when ready — do not poll**):
   probability (gold: 20 scenarios covering all 8 misspec classes) and chaos-ML (the best gold:
   numpy has NO `lyapunov_spectrum` — grade whether anything produced depends on it).

## Files you must know (read in this order)

| File | Why |
|---|---|
| `docs/START_HERE_NEXT_SESSION.md` | Standing front door: creed, Move 2-4 records, wired-vs-verified ledger. |
| `docs/AUDIT_ROY_2026-06-12.md` | Roy's depth audit — the work order's source of truth. |
| `registries/handouts/README.md` | The corpus, planted gold, and the DO-NOT-TUNE-TO-FIXTURES rule. |
| `registries/handouts/HANDOUT_*.md` (4) | The fixtures — Track 1 fixes go HERE. |
| `experiments/out/handout_runs/{physics,computation}/` | Mercy's actual artifacts (untouched) — what the audit graded. NOTE: `experiments/out` is GITIGNORED — these exist on disk only; do not delete them. |
| `mercy_server.py` | The live seams: `_run_pre_experiment_phase`, `_merge_contract_hypothesis_into_spec` (doc-scan fallback), `_stage4_contract_gate` (behavior fallback), `_default_answers_for_questions`, planning_failure diagnosis. |
| `mercy_parent_loop.py` | `reason_about_goal` (+ `collect_document_excerpts`), `build_knowledge_brief` (probe-first + token-grounding + substantive gate), `clarification_prompts_from_brief`. |
| `mercy_stage4_intake.py` | `extract_stage4_spec` (input partition, carry-through keys), `merge_clarification_answers` (answer-fit, the silent-drop guard), `missing_critical_fields`, question budget. |
| `mercy_build_contract.py` | `partition_inputs_from_deliverables`, `propose_deliverable_filenames`, `extract_recommended_deliverables`, `derive_behaviors_from_goal`, documents gate branch, `classify_task`. |
| `mercy_stage4_contracts.py` | Multi-child planner (`SPLIT_THRESHOLD=3`, `MAX_PLAN_CHILDREN=5`, `_group_deliverables`). |
| `mercy_stage4_scaffold.py` | Documents scaffold (`_documents_scaffold_config`, `_verify_documents_code`, preserves multi-child plans — the other branches SQUASH to one child; never funnel documents through them). |
| `mercy_class_verifiers.py` | `_verify_jsonl`/`_verify_text`/`_verify_markdown` — Track 2a extends here. |
| `mercy_pre_experiment.py` + `mercy_goal_scan.py` | The probe organ (observed\|undefined, guardrails) and the goal scanner. |
| `run_real_project_evals.py` / `run_probe_phase_dogfood.py` / `run_probe_retry_window.py` | Measurement instruments. The eval runner MIRRORS the live chat path (research-preview execution + goal-consistent auto-answers) — keep it that way. |
| Tests: `test_probe_guardrails`, `test_goal_scan`, `test_documents_lane`, `test_multi_child_plan`, `test_answer_fit`, `test_deliverable_proposal`, `test_document_deliverables`, `test_probe_wiring` | The invariants. Tests FIRST for every new organ — it is the house pattern and it has caught real bugs every single move. |

## Next best steps (agreed with Roy, in priority order)

0. **Wait for Roy's green light + working provider keys** (env vars ONLY — `OLLAMA_API_KEY`,
   `TAVILY_API_KEY`; both keys used this session are in conversation transcripts and should be
   treated as rotating — ask Roy for current ones). Restart `mercy_server.py` before any live
   run so post-`4382aa2` code is live.
1. **Track 1 — fix the handout fixtures** (correctness, not tuning): physics — add
   `explicit_euler` to the schema enum, add `tolerance` fields for adaptive integrators, flag
   the double-pendulum non-separability (leapfrog inapplicable in plain form — require a
   non-separable-capable variant or drop those pairs), fix `≤` boundary language; computation —
   provision the instance budget so H1/H2 are actually testable (multiple critical_band
   instances per n), make "two values of n" precise. Update `registries/handouts/README.md`
   gold accordingly. THEN the corpus is trustworthy for re-runs.
2. **Track 2a — cross-artifact consistency verifier** (deterministic; would have caught the
   `explicit_euler`-vs-enum and `small_n` contradictions cold): extract enum sets from the
   PRODUCED schema document's code blocks (` "field": "a|b|c" ` patterns) and verify every
   produced jsonl/csv value ∈ its enum. Wire as a documents-lane validation check
   (per-deliverable, like `verify_document::`). Standalone + tests first.
3. **Track 2b — instruction propagation** (the 3-strike pattern): scan referenced source
   documents for imperative obligations ("state in every report", "specify X", "must include")
   and seed them into `required_behaviors` (the substantive-answers path already lands there) so
   the semantic layer enforces them. Conservative extraction; same propose/confirm authority
   rules.
4. **Run probability + chaos-ML** (the queued runs; the user-roleplay recipe is in the session
   record — drive the GUI HTTP endpoints as a human, answer questions honestly, NEVER hint at
   planted gold). These are also the live verification of the document-reading fix.
5. **Standing items:** full variety-pack regression post-Move-4 (the 3 verified lanes must stay
   verified); the repair-convergence rate (Move 1 — STILL never measured live); the deferred
   build-knowledge ledger (build only when its demand triggers fire — see the Move 3 plan's
   deferred section); more ROY-authored held-out goals (the only strict generalization gold).

## Traps (violations of these have burned this exact line before)

- **Frozen organs are untouchable**: `mercy_v2_m4_kairos.py`, `mercy_v2_m6_dream.py`, frozen m7,
  `mercy_v2_phase1.py`, any `bridge_spine.json` write path. Parity suites
  (`test_bridge_spine_parity`, `test_reload_equivalence`) + kairos/dream/m7 green after every move.
- **The silent-drop bug class** (4 instances found this week): any NEW clarification answer id
  needs a `merge_clarification_answers` handler + test, or it vanishes. The catch-all transcript
  guard exists, but field-specific handling is still manual.
- **Don't tune to the handout fixtures** (M7 gold rule). Track 1 fixes are correctness repairs
  to the fixtures themselves — they are allowed; making Mercy's extractors match handout
  phrasings is not.
- **Environment failures dominate**: dead keys, session quotas, DNS flakes caused more failures
  than Mercy logic. The gateway surfaces all of it — believe a 429/timeout over a code theory,
  and check `python mercy_ollama.py` (telemetry) before debugging "regressions" in
  model-dependent tests (m7 admission "failed" twice this week purely from dead keys).
- **Pre-existing baseline failure**: `test_build_contract_frauds` fails at base (drifted
  BuildContract kwargs) — known, not yours, don't let it mask real regressions.
- Executor default is now `qwen3-coder:480b-cloud` via the gateway (`mercy_agent.py`); the old
  claude-sonnet default silently billed a creditless Anthropic account.
- Commit discipline: tests first; one commit per move; messages claim only what tests verify;
  `git status` secret-scan before each (keys are env-only, never in files).

## How Roy works (matters more than any file)

Preregister bets (hypothesis / success / failure / what-we-learn-either-way), grade honestly,
report wired-vs-verified separately, and treat his pushback as the most valuable input in the
loop — his overfitting challenge and his independent audit each produced more course-correction
than any test suite. When he says "no inflated results," he means: show him the failing parts
first.
