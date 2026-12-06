# Seam-Audit Findings — 2026-06-13

_Phase 1 of the seam-integrity arc: instrument the organ seams, run the handout corpus, and
get a falsifiable count of how often parent-OWNED payloads are silently dropped at handoffs —
before building any enforcement. The whole point was to test my own claim ("the seams are the
dominant failure class") against real data instead of ~5 hand-found anecdotes._

## Setup (verified, not asserted)

- Observe-only taps on the two seams with live evidence: **gather→brief**
  (`mercy_server._execute_stage4_research_preview`, audited BEFORE the `e9547ca` reconcile so
  the count is the raw model leak) and **clarify→merge**
  (`mercy_stage4_intake.merge_clarification_answers`).
- Detector: `mercy_seam_audit.py`, 10 deterministic tests green, including a **deliberately-lossy
  reference arm that MUST trip** — so a "zero drops" result can't be hollow. (`audit_seam`,
  `seam_pressure` = Claire CP_user kernel, `summarize`.)
- Live arm: 4 handouts (probability, computation, physics, chaos-ml) each driven on a FRESH
  workdir (so A4 research-reuse can't skip the gather seam) through research-approve (crosses
  gather→brief) + one honest clarify round (crosses clarify→merge). Rows in
  `runtime_state/seam_audit/20260613.jsonl`, commit `c8c57ed`/`603fb36`.

## The count (denominator-aware)

| Seam | crossings | at-risk crossings | drops | drop rate (of at-risk) |
|---|---|---|---|---|
| gather→brief | 4 | **1** | **1** | **1/1** |
| clarify→merge | 4 | 4 | 0 | 0/4 |

"At-risk" = the crossing actually carried a parent-owned payload that *could* be dropped (a
seeded investigation; ≥1 answer id). The single at-risk gather→brief crossing was chaos-ml, and
the dropped payload was exactly `api_existence::numpy.lyapunov_spectrum` — the C5 finding,
reproduced here as a *counted event* rather than a hand-found anecdote.

## The honest verdict — my theory was PARTLY right and PARTLY overclaimed

**gather→brief is a real, reproducible leak.** Every time the parent seeds an investigation, the
model's executed `reasoning_plan` drops it (1/1 here, consistent with C5). This is genuine and
load-bearing: without the `e9547ca` reconcile, the lyapunov probe would not fire. The seam DOES
leak, and the fix is justified by evidence, not theory.

**But it is NOT pervasive.** My framing was "the seams are the dominant failure class." The data
says something narrower and more honest: **one seam reliably drops owned payloads (and the
existing reconcile already catches it); the other is currently clean.** clarify→merge leaked
0/4 — the 5 historical silent-drop instances were real bugs that got *fixed*; there is no active
leak in the current answer-id vocabulary. The blanket "seam-guard everywhere" I was leaning
toward is **not** justified by this measurement.

## What this means for Phase 2 (the DECISION POINT)

The measure-then-decide gate did its job — and it argues *against* over-building:

1. **gather→brief enforcement is effectively already done** (`e9547ca` reconcile) and now proven
   load-bearing. No new enforcement needed there; the audit's value is as a standing **regression
   tripwire** (if a future change breaks the reconcile, the drop count climbs visibly).
2. **clarify→merge enforcement: defer.** 0 active drops. Building heavy enforcement on a dormant
   seam would be exactly the brittle "second controller" the guardrails warn against. Keep the
   audit as a tripwire; revisit only if it fires.
3. **No blanket seam-guard.** The general enforcement organ I planned in Phase 2 is not warranted
   by the evidence. Keep the two observe-only taps + the reference arm running; let the count, not
   my theory, decide if/when more is needed.

So my recommendation to Roy: **stop at the instrument.** Keep the audit (it's cheap, observe-only,
and now a live tripwire on both seams), keep the proven gather→brief reconcile, and do NOT build
the general seam-guard or clarify→merge enforcement. The honest result of measuring is that the
connective tissue is leakier in exactly one spot that's already patched — not pervasively broken.

## Honest caveats (do not over-read this)

- **Small corpus.** 8 crossings; only 1 at-risk gather crossing. The gather→brief "1/1" is n=1
  at-risk — reproducible (matches C5) but not a rate over many goals. A larger corpus (more
  handouts that seed investigations, more clarify variety) would strengthen both numbers.
- **clarify→merge "0" is a dormancy finding, not a proof of impossibility** — it's 0 *in the
  current answer-id vocabulary*. New answer-id families (the historical drop pattern) would be
  caught by the tap going forward; that's the tripwire's job.
- **Still implementer-run.** The corpus and the detector are mine; this counts real events in
  real runs (more independent than a unit test), but a held-out goal you author would be the
  stronger signal — same standing caveat as the rest of the line.
