# Certifier authoring — can Mercy's ACTUAL parent write its own certifier? (2026-06-15)

_Tough-love experiment (see `feedback_mercy_autonomy_tough_love`): stop having Claude hand-write
certifiers. Have **Mercy's real Stage-4 pipeline** (qwen builder + glm parent, judge OFF) author
`certify.py` for decimal_money from the spec alone — no reference solution, no held-out vectors —
and grade it with the **deterministic mutation gate** (no LLM judge, no Claude in the verdict).
"A bird can't fly if it never falls." Claude's role: build the gate (instrument) + witness honestly.
Driver: `run_certifier_authoring.py`. Arena: `registries/handouts/eng_certifiers/`._

## The arena (validated first, no model spend)

Decimal mutation gate, before turning Mercy loose: hand-written **yardstick** certifier scores
1.0 (32/32 broken mutants killed, 0 false-fails); **weak control** 0.312. So the ceiling is 1.0,
the floor is 0.312 — Mercy's certifier is measured against those brackets.

## Phase 1 — the fall (one shot, from the spec alone)

Mercy's parent produced a `certify.py`. The gate verdict (deterministic):
**UNSOUND — false_fails = 24/24.** It crashed on *every* input.

Cause (witnessed, not assumed): a **stray leading space on line 6** →
`IndentationError: unexpected indent` → the file did not even parse. The "1.0 mutation score" was
an artifact of crashing on everything (it "rejects" correct and broken alike).

But the **design was right**: Mercy chose a *differential recompute-and-compare* certifier
(re-implements round/add/split, checks the response against its own recomputation) — a legitimate
certifier style, **not** gold / hard-coded answers. So the parent *understood the task* ("verify by
checking, don't store answers"); it just shipped non-runnable code (and a `float`-based split, a
latent risk).

## Phase 2 — learning to fly (one round of the gate's deterministic feedback)

Fed back the gate's **truthful** signal only — "your certifier is unsound, it crashed on every
input, here is its actual stderr" + its previous code — and let Mercy's parent revise. No hand-fix
from Claude. The gate verdict on the revision:
**SOUND — false_fails = 0; mutation_score = 1.0; 0 survivors** — matching the yardstick ceiling,
far above the weak floor. Mercy fixed the indentation (and switched to an explicit
`decimal.Context` — a cleaner fix than the global it had) and the `places=0` edge.

## Findings

1. **Mercy's parent CAN author a real certifier** — sound, fully sensitive, and not gold (the gate
   guards that: a hard-coded checker would false-fail on the unseen generated inputs or pass broken
   mutants; this did neither). The bird flew, in one feedback round.
2. **Deterministic feedback makes the repair loop CONVERGE, not regress** — the sharp contrast with
   the earlier judge-on runs, where a *confabulating LLM judge* drove repairs that regressed (csv
   6/8 → 0/8) or invented fixes for non-bugs. Here the repair signal was the deterministic mutation
   gate (it doesn't guess; it crashed → it said so), and the repair *worked*. The "check, don't
   judge" verdict isn't only a better grader — it's a better **teacher**: an honest deterministic
   signal lets the loop learn instead of confabulate.
3. **Tough love worked as a method.** Claude built the gate and reported its verdict; Mercy did the
   authoring and the repair. The fall was real and the recovery was Mercy's.

## Honest caveats

- **1.0 = perfect on this coverage, not provably perfect.** Mercy's revised split still uses
  `float` (`int(round(float(amount)*100))`); the current inputs/mutants never hit a
  float-pathological amount, so the gate didn't expose it. This is the property-based-testing limit
  (coverage = inputs × mutants). Hardening the input generator (large/adversarial amounts) is the
  obvious next step — and itself a thing Mercy could be tasked to do.
- One task (decimal), one feedback round. csv/lru are the next flights (same arena, parametric).
- The known-correct/human side of the gate is still deferred; here the correct baseline stood in as
  the single known-correct for the soundness check.

## Artifacts (gitignored, on disk for Roy)

`experiments/out/certifier_authoring/decimal_money/`: `certify_mercy.py` (Phase 1, crashes),
`certify_mercy_repair.py` (Phase 2, sound+1.0), `run_record.json`, `run_record_repair.json`.
