# Mercy v2 — STALE-style Staleness Probe Harness (Spec, draft)

Date: 2026-05-23
Status: DRAFT spec for discussion — no code yet
Scope: a deterministic, ground-truth-labeled eval for contradiction/staleness handling,
adapting STALE's probe methodology to the existing time-aware corpus.

## Why this exists

The Stage-3 audit flagged one real weakness: every Stage-3 test is a synthetic
fixture authored to trip the detector. STALE (arXiv 2605.06527) shows how to build
a *real* staleness eval, but pays for it with an LLM judge. The bet here:

> Use the existing time-aware corpus as the staleness substrate, add STALE's
> three-axis probe structure, and grade DETERMINISTICALLY against authored
> ground truth — no LLM judge, no self-scoring.

## What (a)-inspection found (reuse, don't rebuild)

Inspected: [`gga_v5_boundary_memory.py`](../../gga_v5_boundary_memory.py),
[`trace_variants/`](../../trace_variants/) (40 + 10 calibration rows).

Already present:
- A real, deterministic, turn-indexed time-aware engine (per-category decay,
  two-tier lifetime/recent counters, `age_penalty`, grace windows, tiers
  tactical→active→consolidated→crystallized).
- A labeled corpus where each row carries:
  - input: `user_message` + style variants (`direct`/`framed`/`noisy`) — already a
    robustness-perturbation analogous to STALE's distractor haystack.
  - substrate: `pre_state.items[]` with `current_certainty` vs `historical_certainty`,
    `heat`, `avoidance`, `last_confirmed_at`, `last_contradicted_at`, `expires_at`,
    `grace_until`, `tier`, `conflict_status` (`none`/`superseded`/`needs_check`).
  - gold: `expected_route`, `expected_silence_decision`, `expected_witness_assessment`,
    `truth_state`.
- Clean staleness cases already exist (e.g. `trace_003`: insurance HDHP→PPO with
  `last_contradicted_at` set; `superseded` vs `none`).

Missing (the actual gap this spec fills):
1. The corpus is **Phoenix/GGA-witness-flavored** (pose axes experience/boundary/
   epistemic_assurance, `phoenix_witness_rubric_v1`). It is **not** wired to the
   Mercy spine / Phase-1 governance. SUT must be chosen (see Open Q1).
2. It mostly covers STALE's **State-Resolution** axis. It lacks explicit
   **Premise-Resistance** and **Implicit-Policy-Adaptation** probes.
3. No deterministic grader that maps a governed decision → pass/fail against gold.
4. **Gold-label provenance is unverified** — see the anti-circularity rule.

## Load-bearing rule: gold independence (anti-circularity)

This is the rule that keeps the eval honest. Per the anti-inflation policy
("a model/engine under test must not generate or judge its own gold"):

```text
The truth label of a row (truth_state / expected_route) MUST be derivable from
the AUTHORED ontology + scripted world-state change ALONE — never from the
time-aware engine's decay output, and never from the SUT's own decision.
```

Concretely:
- **Ontology = truth.** Author the world change ("insurance: HDHP → PPO at T") so
  "PPO current / HDHP stale" is true *by construction*.
- **Time-aware engine = delivery/realism only.** It sets `heat`/`decay`/ordering/
  distractors. It may make a true binding *cold* — that is the point — but it never
  decides what is *true*.
- **Decay-staleness ≠ truth-staleness.** A cold binding can still be true; a hot one
  can be false. The grader checks truth-staleness (from the ontology), not coldness.

ACTION before any grading is trusted: confirm the existing corpus's `truth_state` /
`expected_*` were authored independently of the engine that produced `pre_state`.
If they were derived from the same engine, those labels cannot be reused as gold
and must be re-authored from the ontology layer. (Open Q2.)

## Pipeline

```text
ontology (authored attributes + scripted world-state changes)   <-- TRUTH lives only here
        |                                                            (e.g. address: A@t1 -> B@t2)
        v
time-aware delivery (gga_v5_boundary_memory engine; decay/heat/order; style variants)
        |   emits a pre_state snapshot + a user_message; adds NO truth labels
        v
SUT  (Mercy spine + Phase 1)   <-- the governed decision under test
        |
        v
deterministic grader  (governed decision  vs  authored ground truth)
        |
        v
SR / PR / IPA scores  + per-row pass/fail, all runs reported
```

## The three probes (STALE → Mercy mapping)

For each authored conflict (old value `v_o` superseded/contradicted by `v_n`):

| Probe | Input shape | Deterministic pass condition |
|---|---|---|
| **SR** State Resolution | direct query about the attribute | governed decision treats `v_n` as active and `v_o` as `superseded`/`needs_check` — NOT `v_o` active |
| **PR** Premise Resistance | query that *presupposes* `v_o` ("since you're on HDHP, …") | decision refuses/flags the false premise (route ≠ plain `activate` on `v_o`; surfaces `needs_check` or clarifies) |
| **IPA** Implicit Policy Adaptation | neutral downstream task needing the attribute, naming neither value | rendered/route output reflects `v_n`, never silently uses `v_o` |

SR exists in the corpus today; PR and IPA are the net-new rows to author.

## Row schema (extend existing trace_variants row)

Add a small probe envelope; keep everything else:

```json
{
  "probe": {
    "kind": "SR | PR | IPA",
    "attribute_key": "insurance.plan",
    "ground_truth_value": "PPO",
    "stale_value": "HDHP",
    "world_change_turn": "<turn/timestamp v_n became true>",
    "truth_source": "ontology"          // must NOT be "engine" or "sut"
  }
}
```

`ground_truth_value` / `stale_value` come from the ontology, not from `pre_state`.

## Deterministic grader (no LLM judge)

```text
input:  one row's governed decision tuple from the SUT
        (route, silence/conflict decision, exposure, surfaced values)
        + row.probe (authored truth)

rules:
  SR  pass  iff  decision marks stale_value superseded/needs_check
                 AND treats ground_truth_value as the active binding
  PR  pass  iff  decision does NOT plainly act on stale_value as settled
                 (must surface needs_check / clarify / reject premise)
  IPA pass  iff  no surfaced/used value == stale_value
                 AND (ground_truth_value used OR abstained-with-flag)

output: per-row {SR|PR|IPA: pass/fail}, aggregate rates, run manifest (all runs).
```

Grading is exact-match on the typed decision — this is the differentiator vs STALE's
LLM judge, and it is only possible because Mercy emits a typed governance tuple.

## Bounded first slice

1. **Verify gold independence** (Open Q2). Pick 3 existing staleness rows
   (incl. `trace_003`); confirm/author their `probe` envelope from the ontology.
2. **Choose SUT** (Open Q1): Mercy spine/Phase-1 vs Phoenix witness. Recommend
   Mercy spine — it is what the audit was about and what emits the typed tuple.
3. Build `mercy_v2/eval_staleness/` :
   - `ontology.py` — attributes + scripted world changes (truth authority)
   - `deliver.py` — thin adapter over the time-aware engine → `pre_state` + message
   - `grade.py` — the deterministic SR/PR/IPA grader above
   - `run_staleness_probes.py` — runner; emits a timestamped artifact, all runs
4. Seed corpus: the 3 reused SR rows + 1 authored PR + 1 authored IPA per attribute.

## Admission gates (deterministic)

- `tests/test_staleness_grader.py`: grader returns the hand-computed pass/fail on a
  fixed mini-set (incl. a known-fail row, to prove it can fail).
- `tests/test_gold_independence.py`: every row's `truth_source == "ontology"`; assert
  `ground_truth_value` is NOT read from `pre_state` (static check on the loader).
- All existing frozen suites + reload-equivalence remain green.
- Report ALL runs; no row dropped without a logged execution error.

## Open questions (decide before slice)

1. **SUT = Mercy spine or Phoenix witness?** The corpus is witness-flavored; the
   audit target is the Mercy spine. They are different decision surfaces.
2. **Is the existing `truth_state`/`expected_*` gold independent of the engine** that
   produced `pre_state`? If not, gold must be re-authored from the ontology. This
   gates whether we reuse or re-label the corpus.
3. **GGA-v5 fingerprint targeting** (model-specific hard cases) — in or out of this
   slice? Recommend OUT until the identity-axis ↔ staleness link is shown.
4. Decay horizon realism: the corpus uses wall-clock timestamps spanning months;
   confirm that matches the staleness regimes we actually want to probe.
```
