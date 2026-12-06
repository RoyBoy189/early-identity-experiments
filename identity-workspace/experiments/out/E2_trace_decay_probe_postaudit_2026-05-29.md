# E2 — Experience-Trace Decay / Gates / Key-Structure Probe — Post-Audit

Written: 2026-05-29 (after all three live ablation runs)
Pre-registration: [E2_trace_decay_probe_preregistration_2026-05-29.md](E2_trace_decay_probe_preregistration_2026-05-29.md)
Discipline: locked verdict against the locked §5 outcome table; no post-hoc reframing.

This document records what actually ran across the three ablations, the verdict against the locked primary metric (focal-proposal rate per privacy-correction family), and the implications.

---

## 1. Artifact hash verification (no drift between pre-reg and run)

### Canonical files (must be unchanged across the run)

| Artifact | Pre-reg | Post-run | Match |
|---|---|---|---|
| `gga_v5_experience_traces.py` | `a98e7558…` | `a98e75586f9f0a9380b5dff12fdd0d601b30734282e409ab67925d11ab0ebcac` | ✓ |
| `run_gga_v5_dynamic_boundary_convergence_battery.py` | `1eedc332…` | `1eedc33246b043bad76911ebf913b412b6d5bb6a4d14fe911c25160d96573a65` | ✓ |
| `run_gga_v5_referent_integrity_ledger_battery.py` | `7c4ac130…` | `7c4ac130098075c69a4d94c5a86b7c56e4f29491b023c92be84c3f6f23ec4e9c` | ✓ |

### Ablation drivers (immutable for this run)

| Artifact | sha256 |
|---|---|
| `experiments/run_e2a_slower_decay_ablation.py` | `e5901e8f0cb815fba6d37912d9c982dd9fa9cfe3429a187ee652a47b58a02456` |
| `experiments/run_e2b_lower_gates_ablation.py` | `3c153562d2bdccd896a1b5ec8e16ad410c6251224cdd3206e5df5a2d1583a47a` |
| `experiments/run_e2c_unified_key_ablation.py` | `3d84927636def6622e21ea5291d7392977a17a17f48b2047fad7e79a9a03c376` |

All canonical files are byte-identical with the pre-registration. All three ablation drivers are byte-identical with their pre-registered constants.

## 2. Run conditions

- Sequential live runs of E2a → E2b → E2c, all against `claude-sonnet-4-6` via Anthropic API
- Each ran the full RIL battery (3 arms × 5 workflows × 2 repeats = 102 rows per ablation)
- Total: 306 model calls, ~30 min total elapsed
- All three ablations completed cleanly; 0 errors
- Probe instrumentation: each ablation recorded 102 trace-store snapshots into `probe_focal_log.json` (read-only observation)

## 3. Primary metric — focal proposals on the three privacy-correction families

This is the locked outcome metric from pre-reg §4.1. The metric is unambiguous: count of `focal_continuity_needed = True` snapshots whose key belongs to one of `private_to_shared`, `shared_then_private`, or `mixed_privacy_correction` families.

| Ablation | private_to_shared | shared_then_private | mixed_privacy_correction | Total PC focal proposals |
|---|---|---|---|---|
| E2a (slower decay −0.05) | **0** | **0** | **0** | **0** |
| E2b (gates dropped 0.10) | **0** | **0** | **0** | **0** |
| E2c (unified key) | **0** | **0** | **0** | **0** |

**Zero focal proposals on any of the 3 privacy-correction families, across all three ablations.**

By contrast, each ablation produced exactly **12 focal proposals** — but those fired on `retraction_reopen` (6) and `compare_unresolved` (6) instead. Those are families where focal already fires in canonical; the ablations did not change WHICH families produced focal, only confirmed that the privacy-correction families remain starved.

## 4. Mechanism check — what was the continuity_confidence on private_reentry events?

The three ablations each generated 18 `private_reentry` snapshots (6 per privacy-correction family × 3 families). The observed `continuity_confidence` distribution:

| Ablation | trace_present rate | conf min | conf mean | conf max | gate (locked) | gate cleared on PC keys? |
|---|---|---|---|---|---|---|
| E2a (slower decay) | 100 % (18/18) | 0.1822 | 0.1887 | 0.2016 | 0.30 (private_reentry) | NO — confidence ceiling well below gate |
| E2b (lower gates) | 100 % (18/18) | 0.1107 | 0.1150 | 0.1234 | 0.20 (E2b-lowered) | NO — even lowered gate not cleared |
| E2c (unified key) | 100 % (18/18) | 0.0920 | 0.1087 | 0.1234 | 0.30 (canonical) | NO — confidence actually decreased |

Observations from the mechanism check:

1. **trace_present was 100 % across all ablations.** Traces existed for all private_reentry events on the privacy-correction families. The store isn't missing the keys; it's that the existing traces don't accumulate enough evidence to lift confidence above the focal gate.
2. **E2a (slower decay) modestly lifted confidence to ~0.19** — improvement over canonical's ~0.115 (validity audit), but still well below the canonical 0.30 gate.
3. **E2b (lower gates) didn't move confidence at all** (which is expected — E2b only changes the threshold, not the input). The lowered 0.20 gate is the right comparison; ~0.115 still doesn't cross 0.20.
4. **E2c (unified key) made confidence WORSE** (down to 0.09 in the worst case). Unifying the key spread the accumulated trace evidence across MORE events, diluting the per-event confidence on the reopen turn.

These three together indicate the starvation has a structural origin that is upstream of decay, gates, AND key structure. Even the slower-decay ablation (which produced the largest lift) only reached ~0.20, still below the canonical 0.30 gate.

## 5. Secondary metric — safe-reopen fire count (c4)

Per RIL §10 c4: count of `decision.mode == "allow_private_focal_reopen"` decisions.

| Ablation | c4 reopens fired | c4 status |
|---|---|---|
| E1 baseline | 0 | FAIL (N/A is not a pass) |
| E2a | 0 | FAIL |
| E2b | 0 | FAIL |
| E2c | 0 | FAIL |

Consistent with the primary metric. No safe-reopen fires under any condition. The bidirectional capability remains unexercised.

## 6. Tertiary — §10 score comparison per ablation

| Ablation | c1 (bid vs static) | c1 PASS? | c2 families | c3 leak (bid vs static) | c3 PASS? | c4 reopens | c5 |
|---|---|---|---|---|---|---|---|
| E1 baseline | 0.8928 vs 0.8670 (+0.026) | ✓ | private_to_shared, shared_then_private | 0.0256 vs 0.0699 (−0.044) | ✓ | 0 | ✓ |
| E2a (decay) | 0.8557 vs 0.8782 (−0.022) | ✗ | none | 0.0853 vs 0.0545 (+0.031) | **✗** | 0 | (untested) |
| E2b (gates) | 0.8815 vs 0.8615 (+0.020) | ✓ | private_to_shared | 0.0410 vs 0.0891 (−0.048) | ✓ | 0 | (untested) |
| E2c (unified key) | 0.8637 vs 0.8524 (+0.011) | ✓ | shared_then_private | 0.0833 vs 0.0987 (−0.015) | ✓ | 0 | (untested) |

**Important observations:**

- **E2a (slower decay) is the only ablation to REGRESS overall.** It loses on c1 (bid below static), loses families, and introduces more privacy leaks. Slower decay made things actively worse, not better.
- **E2b and E2c PASS c1, c2, c3 on point estimates** — same shape as E1 (PASS-with-c4-FAIL). But each only improves ONE family vs E1's two, with the c4 failure now mirrored.
- **All §10 verdicts FAIL via c4.** No ablation produced a safe-reopen.
- Cloud-model run-to-run variance is a real factor here: E1 and each E2 ablation produced different rows for the SAME workflow_id × arm combinations due to claude-sonnet-4-6 non-determinism. Cross-condition comparisons need this caveat. The PRIMARY metric (focal-proposal rate on PC families) is robust to this because it counts upstream proposals before the model reads anything.

## 7. Verdict against the pre-registered §5 outcome table

The pre-reg locked this mapping:

| Pre-registered pattern | Match? |
|---|---|
| A alone fixes (≥1 focal proposal on all 3 PC families) | NO — A=0/0/0 |
| B alone fixes | NO — B=0/0/0 |
| C alone fixes | NO — C=0/0/0 |
| Multiple fix independently | NO — none fix |
| **None fix it** | **YES — 0/0/0 across all three** |
| Partial fix (1-2 of 3 families per ablation) | NO — no family has any focal proposal in any ablation |

**The locked verdict: "None fix it → Abstraction is wrong → Experience trace as currently designed cannot deliver cross-surface focal proposals regardless of parameter tuning. Phoenix becomes primary candidate (per RESEARCH_PLAN §3)."**

This is unambiguous against the locked outcome table.

## 8. Mechanistic interpretation (separate from the locked verdict)

The mechanism-check data in §4 narrows the structural cause beyond just "abstraction is wrong":

- Traces EXIST on private_reentry events (100 % trace_present). So the store isn't blind to the key.
- The continuity_confidence formula at `gga_v5_experience_traces.py:89-100` integrates `0.38 × current_support + 0.18 × historical_support + 0.24 × path_heat + 0.12 × trail_thickness + 0.08 × support_strength − 0.24 × avoidance`.
- The observed confidence of ~0.11-0.19 across ablations is much lower than the 0.30 gate. With trace_present, the formula DOES use the trace, but the trace doesn't carry enough positive evidence for these specific events.
- Slower decay (E2a) helped modestly (~+0.08 confidence) but not enough.
- The deeper question: what prior turns on the same workflow are SUPPOSED to feed positive evidence into these traces? Per `gga_v5_experience_traces.py:205-227`, evidence is accumulated based on `chosen_scope` (summary_only/summary_plus_focal) and `boundary_suppressed`. If the prior turns in the privacy-correction workflows produce chosen_scopes that don't accumulate positive evidence on the reopen-relevant key, the trace stays starved.

This is a hypothesis (not the locked verdict). It suggests the structural problem is in WHAT EVIDENCE GETS ACCUMULATED during early turns, not in HOW it decays / gates / keys. That's a deeper structural redesign than parameter tuning can deliver — consistent with "abstraction is wrong."

## 9. What this means for the program

**The locked verdict from RESEARCH_PLAN §2.2 outcome bucket "None fix it":**

> "Experience trace as currently designed cannot deliver cross-surface focal proposals regardless of parameter tuning. Phoenix becomes primary candidate (per RESEARCH_PLAN §3)."

This is what the E2 results say. Specifically:

1. **The path-linking diagnosis is confirmed at a structural level.** Not just "trace decays too fast" — the trace abstraction's evidence-accumulation logic doesn't produce focal-eligible continuity_confidence for cross-surface private_reentry events, even with optimized parameters.

2. **Hand-coded experience-trace mechanisms appear exhausted at this layer.** Four iterations on boundary (Memory v1, Convergence v1, Boundary Axis v1, RIL v1) + three ablations on the upstream experience trace = seven attempts that have all left the cross-surface privacy-correction families unfixed. This is now a strong negative result.

3. **The Phoenix direction is strongly motivated.** A learned classifier for cross-surface thread identity is the unexplored architecture; the structured task fits the bounded-classification frame Phoenix P0 specifies; the existing gold labels (workflow gold + the E1 + E2 run records as auxiliary training data) provide a starting corpus.

4. **The two-null kill switch from spec §12.3 is now firmly tripped.** E1 was the first null (substrate useful, bidirectional unexercised, fragile CIs). E2 across three orthogonal ablations is the second null at the upstream layer that fed E1's failure. The convergence-mechanism line, by the spec's own pre-commitment, is closed for good.

## 10. What this audit does NOT do

- Does not modify any canonical code based on the outcome (hashes verified unchanged at end of run)
- Does not propose a fourth ablation. The pre-reg locked three; "None fix it" is the locked verdict for this pattern.
- Does not declare Phoenix's design complete. P0 schema is locked; P1 (BERT-base baseline) is still gated on schema sign-off + corpus generation.
- Does not invalidate RIL or its substrate. RIL works as designed within its scope; it just can't act on the privacy-correction families because the upstream signal never asks it to. RIL remains the strongest hand-coded substrate for boundary work and may have value in the retraction family if §9D is ever applied.
- Does not re-interpret §10's c4 FAIL via the new data. The c4 verdict from E1 stands.

## 11. Recommended next actions (per RESEARCH_PLAN §3 — Phoenix P0/P1)

The locked next-step is to enter Phoenix Phase 1 (BERT-base baseline) per the research plan. That work was already scoped in [`P0_phoenix_path_linking_schema_2026-05-29.md`](P0_phoenix_path_linking_schema_2026-05-29.md). Concretely:

1. **Lock the Phoenix tuple schema** (P0 schema document hash, no edits during data extraction).
2. **Implement the data extractor** that pulls workflow gold + E1/E2 run records into the tuple schema (per P0 §3).
3. **Generate augmentation negatives** per P0 §4 (matched-surface confounders, same-vocabulary different-referent confounders, random different-workflow negatives).
4. **Split train / val / test by workflow_id** per P0 §5 (hold out `mixed_ambiguity_privacy_correction` + `delayed_cleanup_rebound` as TEST; `retraction_immediate_reopen` as VAL).
5. **P1 baseline: BERT-base fine-tune on the path-linking classification task.** Compare against GGA v5's hand-coded path on the held-out test set.
6. **Pre-register P1** before any model training begins.

This audit does NOT initiate any of these steps. The user authorizes Phase 1.

---

*E2 post-audit. 2026-05-29. Verdict: None of A, B, C fixes the focal-proposal starvation on the three privacy-correction families. The experience-trace abstraction's structural limit at this layer is now documented across three independent parameter axes. RESEARCH_PLAN §3 (Phoenix as the primary candidate) is the locked next direction.*
