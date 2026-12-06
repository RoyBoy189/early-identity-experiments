# Session Handoff — 2026-06-13 (Opus, curiosity arc → next session)

_Picks up after SESSION_HANDOFF_2026-06-12B. This arc answered Roy's question — "how well is
Mercy doing as a curious junior researcher? it makes a lot of requests" — by building the
curiosity/request-volume pack (A1–A5), stealing what was worth stealing from the experimentation
fork (B1), and live-verifying the lot once quota returned. The honesty creed is unchanged; every
commit claims only what its tests (and, where stated, a live run) verify._

## What the assessment found, and what this arc did about it

Honesty organs were already strong (0 false successes across the prior arc's 7 runs); **curiosity
was shallow** — Mercy interrogated the user (≈8 questions/run, several answerable from the handout
it had already read), probed the world rarely (the chaos-ML `numpy.lyapunov_spectrum` "verify
before depending" caution sat in the handout body and **no probe fired**), and burned quota
(failed retries re-paid the full research wave). The arc closed each gap.

## Commits (main, in order)

| Commit | What | Live-verified? |
|---|---|---|
| `182d434` | **B1 steal**: Dave packet-integrity escalation (fork→main) — `describe_packet_anchor_mismatches` + routing + `FAMILY_PACKET_INTEGRITY` ×6 | unit (60); bakeoff = C2 |
| `a75daa3` | **A1**: doc-scan probe candidates — referenced-document API refs feed the probe organ, gated on an uncertainty cue | see `e9547ca` |
| `b542781` | **A2**: answer-from-evidence — a "which deliverables" substantive question renders confirm-or-correct with the proposal | **YES** (computation v2: substantive::01 carried the proposal) |
| `4cd15c2` | **A3**: cross-run preference reuse — interface_shape/review_step prefill from the project store | **YES** (C5: documents/required prefilled from C1's recording) |
| `f18c6c3` | **A4**: research-packet reuse — cache by (goal, workdir) + workdir-fingerprint + 24h TTL + fresh_research escape | **YES** (C5b repeat: `research_reused_from` marker, research gate skipped) |
| `db71ac6` | **A5 part 1**: retain Tavily `raw_content` as a fetch-failure grounding fallback | unit (live needs a fetch failure mid-search; not deterministically triggerable) |
| `3589637` | **B3 deferred**: finding + recipe (semantic-eval steal is a 2.3× merge, not a cherry-pick) | n/a |
| `680307d` | cross-artifact: 4th enum idiom ("One of `a`,`b`") — **live-bought** by the computation v2 run | **YES** (validates that run's 24 regime values) |
| `e9547ca` | **A1 completion** — **live-bought** by C5: seeded investigations now survive the executed plan merge | **YES** (C5b: `probe_findings numpy.lyapunov_spectrum observed=false`) |

All deterministic suites green: **230 passed** across every arc-touched suite as a set.

## The headline: A1 fires end-to-end, live

A fresh chaos-ML run on the fixed server produced:
`probe_findings: subject=numpy.lyapunov_spectrum status=observed object=false`.
Mercy reads the handout's "verify before depending on numpy's lyapunov_spectrum" caution and
**deterministically probes that the API does not exist — before building**, instead of dodging
by omission (which is exactly what the first chaos-ML run did last arc). That is the curious-
junior-researcher behavior the assessment asked for.

C5 also exposed the bug that `e9547ca` fixes — a pure live-verification win: the seeded
investigation reached the PREVIEW plan but the model's executed `reasoning_plan` dropped it, so
the probe never fired until the merge was made unconditional. Unit tests alone would never have
caught it (they asserted seeding, not end-to-end probe firing).

## Live runs this arc (artifacts under experiments/out/handout_runs/, gitignored — disk only)

- **computation v2** (`computation_v2/`): VERIFIED SUCCESS, all 6 deliverables. Audit dimensions:
  inclusive n≤100 `small_n_caveat` honored (all 16 small-n rows true), critical_band multiplicity
  for H1/H2 present (4 per n, 3 distinct ratios), complexity-class non-goal correctly stated as a
  disclaimer (not drift). **One honest MERCY miss**: produced THREE distinct n values (50/75/120)
  where the v2 fixture says "exactly two" — an instruction-propagation gap 2b's conservative
  extractor doesn't catch (numeric deliverable-spec, no modal). Recorded, not hidden.
- **chaos-ML C5 / C5b** (`chaos_ml_c5*/`): the A1 + A1-completion verification above.
- **m7 admission**: PASS on live quota (1 passed) — confirms the prior arc's m7 failures were the
  dead-key 429 class, exactly as classified.

## Deferred / declined (with reasons)

- **B2 (routing halt blockers) — DECLINED.** Main already has *stronger* spin-prevention than the
  fork's `hard_blocker`: an immediate deterministic setup-failure halt (routes eval-fixture
  crashes to `out_of_scope_blocker` on iteration 1, no LLM) + cross-iteration detectors. The
  fork's `hard_blocker` has no producer in main and rests on a framing-sensitive LLM flag —
  porting it would be dead code on a weaker basis.
- **B3 (semantic-eval steal) — DEFERRED.** See `docs/B3_SEMANTIC_EVAL_STEAL_DEFERRED.md`. Fork
  semantic_eval is 1491 lines vs main's 655; the repair commits add ~760 lines to the verdict
  keystone. It's a major merge needing live A/B validation, not a cherry-pick. It remains the
  single largest available improvement to the witness-pass/semantic-fail gap — headline a
  dedicated session for it (quota is live again, so the A/B is now affordable).
- **A5 part 2 (document-first investigation routing) — DEFERRED.** Touches the live gather
  orchestration (higher blast radius) and overlaps A4. Demand trigger: Tavily-searching a
  handout's own contents.

## New demand-gated candidates surfaced this arc

1. **Instruction propagation for numeric deliverable-specs** ("exactly two values of n") — 2b's
   modal extractor misses these; the computation v2 3-vs-2 miss is the demand evidence.
2. **A1 doc-scan beyond API-existence** — the doc-scan only seeds API probes; other doc-flagged
   unknowns (dataset availability, version pins) could seed probes too.

## Dave dev bakeoff (C2, fork) — ran to completion on live quota

`experiments/out/dave_packet_auditor_bakeoff_dev_20260613_132553.json` (fork). 81 dev fixtures
(now incl. the 3 dev packet_integrity rows) × 4 models. Findings:
- The new `FAMILY_PACKET_INTEGRITY` fixtures did NOT break the harness — the bakeoff completed
  clean, so the B1/fork packet-integrity additions are corpus-safe.
- **Strong baseline `gemma4:31b-cloud` holds at overall_recall 0.9672** — the corpus is still
  well-calibrated after the new family.
- Candidate `qwen2.5-coder:7b`: admitted=false, but on **0.0 schema_valid_rate** — i.e. the local
  7b produced no sanctioned output at all (almost certainly the local model unavailable/erroring,
  not a Dave finding). Re-run when the local model is pulled; do not read 0.0 as packet-integrity
  signal — that layer is DETERMINISTIC and verified by the route tests, not by model recall.

## Next session

1. **Re-run the Dave candidate bakeoff** once the local `qwen2.5-coder:7b` is actually available
   (this run's 0.0 was a missing-local-model artifact). Admission rules: critical_recall 1.0,
   schema_valid 1.0, unsanctioned 0.0.
2. **B3** — the focused semantic-eval merge with live A/B (the recipe is written).
3. Variety-pack regression (the 3 verified lanes must stay verified) + more Roy-authored held-out goals.

## Environment

Keys are env-var only and rotate; ask Roy for the current `OLLAMA_API_KEY` / `TAVILY_API_KEY`.
Restart `mercy_server.py` after any commit before a live run. Pre-existing baseline failure
`test_server_endpoints.py::test_stage4_plan_preview_keeps_scientific_software_with_readme_out_of_essay_scaffold`
fails at session-start `9be2a39` (verified) — not from this arc.
