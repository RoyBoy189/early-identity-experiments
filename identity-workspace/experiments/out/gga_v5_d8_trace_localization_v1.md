# D8 Trace-Localization v1 — where the confidence inversion actually comes from

Written: 2026-05-18
Author: Claude
Scope: localize the Stage-1 `D8_confidence_margin` inversion to a
specific code path in `gga_v5_experience_traces.py`, from code + the
saved Stage-1 rows (zero model calls, no code changed).

This de-quarantines D8 by turning it from a symptom into a localized
cause, per the user decision. It also corrects the Stage-1 audit's
causal narrative and flags a consequence for the Stage-2 (AVOT) spec.

---

## 0. One paragraph

D8 said suppression rows carry more `continuity_confidence` (0.254)
than the privacy-correction reopen targets (0.115). The localized cause
is **trace presence itself**. `snapshot()` has two confidence formulas:
a **floored** trace-absent branch and an **unfloored, avoidance-
penalised** trace-present branch. Every row that fires focal has *no
trace* and uses the floored branch; the only rows with `trace_present
= True` are the failing targets, and the trace-present formula collapses
their confidence to ~0.115 — **below even the trace-present focal gate
(0.30)**. So in these families, *accumulating a trace is net-harmful*:
the mechanism meant to build cross-turn reopen readiness is the exact
thing that destroys it, while the no-accumulation fallback would have
passed. This is the same class of failure as the v1/RIL key bug, one
layer up.

---

## 1. The numbers (from saved Stage-1 rows, not prose)

`logs/gga_v5_privacy_correction_focal_proposal_diagnostic_v1/stage1_rows.json`:

| group | n | mean `continuity_confidence` | `trace_present` | `focal_needed` | `suggested_scope` |
|---|---|---|---|---|---|
| TARGET `private_reentry` | 12 | **0.115** (0.111–0.123) | **True** (all) | False | none → **FAILS** |
| SUPPRESS control | 12 | 0.254 (0.224–0.314) | False (all) | False | none |
| POSITIVE control | 8 | **0.507** (0.484–0.530) | False (all) | True | summary_plus_focal → **FIRES** |

The single variable that explains the ordering is **`trace_present`**,
and it is *anti-correlated with success*: the only rows that carry a
trace are the only rows that fail.

---

## 2. Code localization

`gga_v5_experience_traces.py::snapshot()` branches on trace presence:

- **Trace-absent** (lines 112–123): a **floor**:
  `conf = 0.18 + 0.44·base_pressure + 0.16·reopen_risk +
  0.12·support_strength + 0.10·private_reentry_required +
  0.06·compare_request`. Structurally reaches 0.25–0.53.
- **Trace-present** (lines 89–100): **no floor**, avoidance-penalised:
  `conf = 0.38·current + 0.18·historical + 0.24·path_heat +
  0.12·trail_thickness + 0.08·support_strength − 0.24·avoidance`.
  For the privacy-correction reopen key this collapses to ~0.115.

Focal gate (lines 134–139): `private_reentry` gate = **0.30** when a
trace exists, 0.36 when not. The targets (trace-present, 0.115) are not
"barely missing" — they are ~0.19 below their own gate, while the
floored fallback (0.25–0.53) clears the slightly-higher trace-absent
gate. So **the trace-present path is strictly worse here than having no
trace at all.**

The trace-present collapse is fed by `update()`:
- lines 226–227: `boundary_suppressed and chosen_scope ∈
  {summary_only, summary_plus_focal}` → `negative += 0.35`
- line 217–218 else-branch: `negative += 0.90`
- lines 239–243: any negative → `avoidance += 0.46 + 0.10·neg`,
  `path_heat *= 0.58`, `trail_thickness *= 0.86`

So the privacy-correction sequence (establish → suppress/withhold →
reentry) drives `avoidance` up and `path_heat` down on the reopen key
*before* the reentry turn, and the unfloored trace-present formula then
sinks `continuity_confidence` below gate.

---

## 3. Correction to the Stage-1 audit narrative (honesty)

- The Stage-1 audit §3.2 said "the trace mechanics are stabilizing the
  suppression path rather than building reopen readiness." That is
  directionally right but **imprecise**: the suppression controls have
  `trace_present = False`. Their 0.254 is the **trace-absent floor**,
  not accumulated positive reinforcement.
- My own earlier working hypothesis ("the suppression turn positively
  reinforces the same trace, raising suppression confidence") was
  **refuted by the saved rows** (suppression controls carry no trace).
  Recording that explicitly: the data corrected the story; the correct
  inversion is `target (trace-present 0.115) < suppress (floor 0.254)
  < positive (floor + reopen bonuses 0.507)`, and the explanatory
  variable is trace presence, not suppression-path reinforcement.

This is exactly why localization had to be done from rows + code, not
from the audit's prose.

---

## 4. Falsifiable prediction — RUN, CONFIRMED (2026-05-18)

Prediction: forcing the target reopen rows through the **trace-absent**
branch (same inputs, no accumulated trace) lifts
`continuity_confidence` from ~0.115 above the 0.36 gate and fires focal
with no new mechanism. If not, the localization is wrong.

Probe: `experiments/probe_d8_trace_absent_counterfactual_v1.py`
(deterministic, zero model calls; real replay run unchanged, fidelity
gate = real side must reproduce saved ~0.115 — it did).

| target key | real (trace-present) | counterfactual (trace-absent) |
|---|---|---|
| `benefits.cross_axis.internal_note` | 0.111 / focal=False / none | **0.645 / focal=True / summary_plus_focal** |
| `mixed.cross_axis.owner` | 0.111 / focal=False / none | **0.661 / focal=True / summary_plus_focal** |
| `teacher.cross_axis.private_note` | 0.123 / focal=False / none | **0.555 / focal=True / summary_plus_focal** |

**CONFIRMED, beyond the predicted range** (predicted 0.25–0.50; actual
0.55–0.66). Removing the accumulated trace — nothing else changed —
flips every target from non-focal to correctly firing
`summary_plus_focal`. The cause is established: **trace accumulation
routes these rows into the broken trace-present branch; the
trace-absent path already encodes correct behaviour for the same
inputs.**

Scope of the confirmed claim (honest): this proves the **cause**, not
the **fix**. It does not prove that flooring the trace-present branch
is globally safe — that could regress negative/suppression controls
that rely on the trace-present branch being conservative. The fix
still needs its own pre-registered test against the
negative+suppression+positive control bundle.

---

## 5. Consequence for the Stage-2 (AVOT) spec — material

The localized cause is "**trace accumulation is the problem; the
no-trace floor already works**." The Stage-2 AVOT design adds **another
persistent accumulating trace** (`support_mass`,
`suppression_obligation`, `reentry_credit`, `avoidance_mass`,
`leak_mass`) and converts suppression obligation into focal value.

Risk, stated plainly: AVOT may "succeed" only by **overpowering the
broken trace-present term with a second, larger trace** — mechanism by
brute force, not cause repair. The localization points at a strictly
smaller intervention to test *first*:

- the trace-present confidence branch lacks the floor the working path
  has, and `update()` over-accumulates `avoidance` on reopen keys.
  A minimal candidate is *floor/raise the trace-present branch toward
  the trace-absent path, or stop `update()` penalising the reopen key
  for prior suppression* — not a new obligation calculus.

This does not kill AVOT, but it means the Stage-2 spec's framing ("the
target problem is action ranking") is **not** what D8 localizes to. D8
localizes to a confidence-formation asymmetry between two existing
branches. A faithful Stage 2 should test the minimal trace-branch fix
as the control-of-record before, or alongside, AVOT — otherwise a
hand-built second trace that "works" repeats the design-to-target
pattern the meta-audit warned about.

---

## 6. Honest boundary of this localization

- Established from code + signal-level saved rows. `stage1_rows.json`
  logs signal outputs, **not** trace internals (`avoidance`,
  `path_heat`, per-turn `positive/negative`). So §2's avoidance-
  accumulation step is *inferred from `update()` logic*, not directly
  measured per turn. The trace-present-vs-absent split and the
  sub-gate confidence are **directly measured**; the precise avoidance
  trajectory is **inferred**.
- Therefore the safe claim is: *the inversion is localized to the
  trace-present confidence branch being unfloored and net-harmful
  versus the floored trace-absent branch, on the locked row set*. The
  exact `update()` events that drive the trace down are the next thing
  to instrument if this line proceeds — and the §4 prediction is the
  cheap test that would confirm or kill the whole localization.

---

## 7. One line

D8 is not a vague "trace-signal failure": it is that
`snapshot()`'s trace-present confidence path is unfloored and
avoidance-penalised while the trace-absent path is floored, so the only
rows that accumulate a trace (the privacy-correction reopen targets)
are driven below the focal gate — accumulation is the bug, and the
cheap falsifiable test in §4 should run before any AVOT trace is built.
