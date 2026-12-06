# Engineering Corpus — Live Build + Grade Findings (2026-06-13/14)

_Track 2 of the seam + coding-skill arc. Question: how good is Mercy v2's coding **correctness**
(not just "does it run / emit the declared shape"), and how far is Mercy's own verdict from an
engineering verdict? Five hard stdlib-only tasks, built live through the REAL Stage 4 pipeline,
each graded by an independent deterministic held-out grader Mercy never saw._

## Methodology correction (read first — honesty note)

The FIRST csv run used a contaminated model config: the driver inherited
`MERCY_V2_STAGE4_AUDITOR_MODEL=claude-sonnet-4-6` from the old `run_iteration_loop_validation`
harness, and with a stray `ANTHROPIC_API_KEY` in the shell the auditor routed to Anthropic — a
model Mercy's legitimate pipeline never uses. **Roy caught this.** Mercy's real auditor is
`glm-4.6:cloud`; builder/parent/proposer are `qwen3-coder:480b-cloud`. The contaminated run was
discarded. All results below use the corrected config, verified via gateway telemetry
(qwen + glm-4.6 + gemma4:31b fallback, **zero Anthropic**; the claude route is removed and
`ANTHROPIC_API_KEY` is popped in the driver so it is unreachable).

## What is genuinely Mercy vs. scripted (disclosed)

- **Genuinely Mercy:** classification, contract derivation, gating, qwen building the code, the
  deterministic witness, the glm-4.6 builder-auditor, the LLM semantic-eval + probe harness, the
  repair-belief proposer.
- **Scripted by `run_eng_handout_live.py`:** model selection (legit config); clarification answers
  (honest defaults, disclosed in each record, NOT Mercy resolving them); and — per Roy — **the
  human decision points are Roy's, not auto-accepted**: each task does ONE clean build; a proposed
  repair is captured UNAPPLIED (`mercy_proposed_repairs_UNAPPLIED`) for Roy to accept/reject.
- **Independent grading (mine, deterministic, soundness-gated 5/5):** the provided visible
  acceptance test + a held-out grader whose hidden trap vectors never entered the workdir.

---

## Results (qwen builder + glm-4.6 auditor, single clean build)

| task | visible (provided) | HELD-OUT (hidden traps) | Mercy own verdict | repair proposed |
|---|---|---|---|---|
| csv_parser | 5/5 ✓ | **5/8** ✗ (3 edge bugs) | fail (via eval) | 1 |
| topo_scheduler | 4/4 ✓ | **7/7 ✓** | fail (via eval) | 1 |
| lru_ttl_cache | 3/3 ✓ | **6/6 ✓** | fail (via eval) | 1 |
| decimal_money | 4/4 ✓ | **14/14 ✓** | fail (via eval) | 1 |
| value_iteration | 3/3 ✓ | **6/6 ✓** | fail (via eval) | 1 |

Witness `abstain`ed on every task (`output_schema_conformance: abstain — no output file`: the
programs write JSON to stdout, which the shape-witness does not read). The glm-4.6 auditor returned
**clean** on every task (no compliance/style flags). Mercy's `final_status` was **fail** on every
task — but that came entirely from the **LLM semantic-eval**, which is confounded (see below).

csv_parser held-out failures: `blank_line_skipped`, `trailing_empty_field_kept`,
`commas_only_is_not_blank`.

---

## Findings

### 1. Coding capability (qwen) is genuinely strong — the clean, headline result

On independent, soundness-gated held-out vectors that include every planted trap, qwen produced
**fully correct** solutions for **4 of 5** hard tasks:
- **topo_scheduler 7/7** — Kahn's with lexicographic tie-break independent of input order, diamond
  deps, self-loop-as-cycle, partial-cycle downstream, duplicate-edge dedup.
- **lru_ttl_cache 6/6** — LRU recency on set+get-hit, TTL expiry, TTL reset on update, and the hard
  one: reclaiming an expired entry before evicting a live LRU entry.
- **decimal_money 14/14** — true round-half-to-even (2.675→2.68, 2.665→2.66, 2.5→2), the float
  traps (1.005), negatives, exact trailing-zero formatting, and remainder-distributed N-way splits.
- **value_iteration 6/6** — stochastic-expectation backups, discounting changing the policy,
  terminal-value-0, exact-symmetric lexicographic tie-break, convergence with no terminal, and the
  2×2 gridworld (Roy-verifiable).
- **csv_parser 5/8** — correct on the hard quoting/CRLF/embedded-newline traps but missed three
  edge rules (blank-line skipping, trailing empty field, commas-only-is-not-blank).

This is a clean answer to "how good is Mercy at engineering": **strong first-pass coding on hard,
trap-laden tasks** — better than the contaminated run suggested. The independence is real: my
grader supplies the inputs/expected-outputs, was proven to fail broken references, and the held-out
vectors never touched the build.

### 2. Mercy still has no owned computation verdict — confirmed (csv is the proof)

Both of Mercy's **deterministic / owned** checks are blind to computation here:
- the **witness** abstains on stdout-only programs (it shape-checks declared output FILES);
- the **glm-4.6 auditor** is a compliance/style reviewer, not a correctness oracle — it returned
  "clean" on csv_parser's code, which has three real bugs.

So on csv_parser the owned verdicts said *fine* about code that is 5/8. On the other four they also
gave no correctness signal — the code happened to be correct, so they simply didn't contradict it.
Either way, **nothing Mercy owns ranked the 5/8 csv solution below the 14/14 decimal solution.**
This is direct, live evidence for the deferred B3-class internal computation verdict.

### 3. The LLM semantic-eval result is CONFOUNDED — do not over-read it

Mercy's `final_status=fail` on all five came from the LLM semantic-eval, which reported every
behavior failed. But the per-probe traces show every probe exited 1 with a `json.raw_decode`
(`JSONDecodeError`): **Mercy's probe harness ran `solve.py` without supplying valid JSON on stdin**
(it is built to drive a CLI-with-args / file-output deliverable, like the csv_summary scenario).
The programs are correct given proper JSON stdin — my held-out grader proves it (decimal 14/14).

So the semantic-eval "failures" are largely a **protocol mismatch I introduced** (JSON-over-stdin,
chosen so my graders could invoke without import coupling), not a clean read of the LLM judge.
Two consequences, both honest caveats rather than findings:
- I **cannot** claim "the semantic-eval false-negatives on correct code" — the probes never
  exercised the code correctly.
- The repair each task proposed was triggered by these spurious probe crashes. Applying such a
  repair is what regressed the contaminated csv run 6/8 → 0/8. So "an ungated repair can destroy
  correctness" is plausible and was seen once, but it is entangled with the probe mismatch and is
  not cleanly established here.

### 4. Mercy did not run the provided `acceptance_test.py`

Mercy generated its own `.mercy_acceptance/verify_cli_tool.py` scaffold and used its LLM-probe
semantic-eval; the provided `acceptance_test.py` (seeded in the workdir) was treated as an input,
not executed as the check. The visible-vector numbers in the table are from **me** running it
post-hoc. So the plan's open question — "does Mercy run a provided acceptance harness?" — answers
**no**, at least not via this path.

---

## Follow-up: de-confounded re-run (glm parent, stdin-feeding, skeptical affordance)

After Roy caught the sonnet contamination, we (a) added probe stdin-feeding +
strengthened-skeptical affordances to the auditor/reviser prompts and (b) split the parent off the
builder: builder=qwen, parent(judge/reviser/proposer/contract)+auditor=glm-4.6 (commit bb430c1).
A qwen-vs-glm judge bake-off on identical inputs (`judge_bakeoff.py`) first established both models
are comparable evaluators — both localize real bugs and both refuse to confabulate on a false
signal WHEN the prompt allows skepticism. So the live confabulation was a PROMPT defect, not a
model defect.

Re-running the four de-confounded (held-out truth in parens; all are CORRECT):

| task | held-out | eval verified/failed | repair proposed |
|---|---|---|---|
| topo_scheduler | 7/7 | 4 / 2 | 1 (confabulated) |
| lru_ttl_cache | 6/6 | 0 / 5 | 1 (confabulated) |
| decimal_money | 14/14 | 0 / 5 | 1 (confabulated) |
| value_iteration | 6/6 | 0 / 1 | 0 (affordance held) |

**The fixes helped at the margin but the re-run exposed a deeper, structural limit.**
- stdin-feeding is real but LLM-dependent (proposer populated stdin for csv/topo, not lru/decimal).
- the skeptical affordance only catches CRASH-shaped failures; it held once (value_iteration).
- **The killer evidence (topo):** probes ran fine (exit 0, real output) yet the glm judge marked
  CORRECT output wrong — it called `['c','a','b']` "not lexicographically smallest" for the graph
  `c->a, c->b` (it expected alphabetical `['a','b','c']`, not understanding that dependencies
  constrain the order), and called the correctly-sorted cycle `['a','b','c']` "not sorted." The
  reviser then confabulated a fix for the non-bug.

**Conclusion (decisive):** an LLM judge WITHOUT ground truth cannot reliably grade hard
correctness — it both invents false failures on correct code and (pre-fix) confabulated repairs.
This is structural, not fixable by prompt-tuning or by swapping qwen<->glm (the bake-off showed
they're comparable; the issue is the absence of ground truth). The ONLY signal that was correct on
every task, every run, was the deterministic held-out grader with known-correct vectors. That is
the case for the B3-class owned computation verdict, made on live evidence: Mercy needs an owned,
deterministic correctness verdict backed by known-correct reference vectors — not a better judge
prompt and not a different judge model. The prompt fixes (stdin, skeptical affordance) are worth
keeping as hygiene; they are not the cure.

## Judge-off run (demote the LLM judge for code builds)

Per Roy's decision, demoted the LLM semantic-eval judge for code/engineering builds:
`MERCY_V2_EVAL_JUDGE=off` (gated in `run_iteration_loop_validation.semantic_eval_fn`; set by
`run_eng_handout_live.py`). With the judge off, `run_semantic_eval` falls back to the DETERMINISTIC
structural check (`ProbeResult.passed()` → `passed_structural`), so `overall_pass` is structural
and the auditor/reviser fire only on structural failures. Reversible: the judge defaults on for
research builds. Pipeline tests green (78).

Re-ran all five (held-out truth in parens):

| task | held-out | eval_judge | confabulated repairs | source of any failure |
|---|---|---|---|---|
| csv_parser | 6/8 (buggy) | off | **0** (was 1) | — (smoke-passed) |
| topo_scheduler | 7/7 ✓ | off | 1 | proposer wrote a probe with a WRONG expected cycle-output |
| lru_ttl_cache | 6/6 ✓ | off | **0** (was 1) | — |
| decimal_money | 14/14 ✓ | off | 1 | proposer didn't feed valid stdin → crash (exit 1) |
| value_iteration | 6/6 ✓ | off | 0 | — |

**What judge-off fixed (real win):** it eliminated the JUDGE's class of false failures —
mis-grading *correct output*. The signature topo error from the judge-on run ("`['c','a','b']` is
not lexicographically smallest", expecting alphabetical) is **gone**. Confabulated repairs on
correct builds dropped from 3/4 to 2/4, and the csv repair cleared. The judge no longer drives
anything (`eval_judge: off` in every record).

**What it did NOT fix (the experiment's real lesson):** 2/5 still false-fail and confabulate — and
the source is now the **proposer**, the *other* LLM-without-ground-truth organ. decimal (14/14
correct) crashed because the proposer didn't reliably feed stdin; topo (7/7 correct) failed because
the proposer wrote a probe whose expected cycle-output was wrong. Both then produced a confabulated
repair ("Decimal quantization errors"; "doesn't deduplicate edges") for non-bugs. Removing the
judge is **necessary but not sufficient**: the proposer shares the judge's flaw — an LLM writing
test *expectations* without ground truth gets them wrong, just like an LLM grading output without
ground truth.

**Conclusion:** judge-off is a clean improvement and the right first move, but this run is direct
evidence that the *eval as a whole* (proposer + judge) can't be made reliable by removing one LLM
organ — because the remaining one has the same defect. The fix is the deferred **deterministic
teeth**: run the provided `acceptance_test.py` / known-correct vectors so pass/fail comes from
executed ground truth, not from an LLM's probe expectations or output judgments. The held-out
grader was, again, correct on all five.

## Honest read / what to do next

- **Capability:** qwen codes well on hard tasks (4/5 perfect on held-out). Keep this as the clean
  capability datum.
- **Verdict gap:** Mercy's owned checks (witness + auditor) cannot verify computation; csv proves
  it. The B3-class deterministic computation verdict is the justified next build — and the corpus
  graders are exactly the kind of owned check it would wrap.
- **Methodology lesson:** to cleanly measure Mercy's OWN eval + repair loop, the deliverable must
  match what its probe harness drives (CLI with args + a declared output FILE), and/or Mercy should
  learn to run a provided `acceptance_test.py`. Re-running this corpus in a file-output CLI shape
  (or teaching the witness/eval to feed stdin) would de-confound findings 3 and 4.
- **Repairs to adjudicate (Roy drives):** one proposed repair per task is recorded UNAPPLIED in
  each `run_record.json` under `mercy_proposed_repairs_UNAPPLIED`.

## Artifacts (for Roy's independent review)

Per task under `experiments/out/handout_runs/eng_<task>/`: `solve_iter_0.py` (the produced code),
`run_record.json` (verdicts, grades, disclosed clarify answers, unapplied repair), and
`mercy_full_summary.json`. value_iteration is the one to eyeball by hand.
