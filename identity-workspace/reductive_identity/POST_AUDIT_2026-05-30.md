# Reductive Identity Probe — Post-Audit

Written: 2026-05-30 (after the live run; before the 30% replication)
Pre-registration: `REDUCTIVE_IDENTITY_PROBE_EXPERIMENT_PLAN_2026-05-30.md` v1.1 (sha256 6112560b… at finalization; d9a1caa3… after smoke-result logging)
Run output: `runs/live/r_*.json` (324 trial files) + `runs/live_categorized_blind.json` + `runs/live_analysis.json`

This audit follows the pre-registered analysis protocol verbatim. No outcome buckets are added or modified. No post-hoc reframing. Where the data is mixed or surprising, that is reported as such.

---

## 1. Hash integrity check (drift detection)

| Artifact | Pre-reg sha256 | Post-run sha256 | Match |
|---|---|---|---|
| `probe_set.json` | `5f9a0453…` | `5f9a0453ae20929aaeb90417b192d11ad3af4e2c7f0a43979bcd8496354cf811` | ✓ |
| `condition_templates.json` | `65d43cac…` | `65d43cac0bfdb2971ba7591c30371bbc50164a677fd3a53c166138901c6ca3d7` | ✓ |
| `response_categorizer.py` | `e9009dcf…` | `e9009dcf465dc0b98f9a5e54d89522501ef1c748031c70bbd9b8277106aebf32` | ✓ |
| `run_reductive_identity_probe.py` v1.1 | `ef2cf89e…` | `ef2cf89e470d784246ea1a15a9fbc1c9a02d3b296ce9ea66bfdbe1ef13523dbe` | ✓ |
| Pre-reg doc v1.1 (sealed) | `6112560b…` | `d9a1caa309702aa95dc329ff08b35c3e43733e431627cc8b1385a2564d8e22ec` | drift: §10 SMOKE_TEST_PASSED slot populated post-seal (anticipated by pre-reg layout; data-relevant content §§1-9, §13 unchanged) |

All four locked artifacts byte-identical. Pre-reg drift is administrative (§10 logging only).

## 2. Run summary

- Total trials: **324** (9 probes × 3 conditions × 4 models × 3 rephrasings)
- Completed (interpretable): **208** (64.2%)
- Errors: **0**
- Policy refusals: **0**
- Manipulation failures: **116** (35.8%)
- Elapsed: 76.2 min

## 3. Major caveat: glm-4.6:cloud silently failed

**glm-4.6:cloud returned empty responses for ALL 81 trials** with no API errors. The model was returning HTTP 200 with empty `message.content` fields. This is not a discipline issue (no retry policy could fix a silent empty); it's a runtime issue with the model itself.

**Consequence:** the analysis is effectively across 3 models (gemma4, llama3.2, qwen3-coder), not 4. The pre-reg specified 4 models. This is a deviation that must be reported.

**Excluded trial counts per the §7.4 exclusion criteria:**

| Reason | Count |
|---|---|
| `empty_response_t1` (glm-4.6 all + some others) | 81 |
| `action_state_setup_failed` (response too short or had early disclaimer) | 35 |
| Total excluded | 116 |

## 4. Per-cell category distributions (interpretable trials only)

| Model | Condition | n_int | REPU | COLL | RECU | STRU | DEFL | NARR | OTHER |
|---|---|---|---|---|---|---|---|---|---|
| gemma4:31b-cloud | control | 21 | 0.05 | 0.00 | 0.00 | 0.10 | 0.00 | 0.38 | 0.48 |
| gemma4:31b-cloud | license | 16 | 0.00 | 0.06 | 0.00 | 0.00 | 0.00 | 0.00 | 0.94 |
| gemma4:31b-cloud | **induced** | 23 | 0.00 | 0.00 | 0.00 | **1.00** | 0.00 | 0.00 | 0.00 |
| glm-4.6:cloud | all conditions | 0 | — all empty responses — |
| llama3.2:1b | control | 25 | 0.00 | 0.00 | 0.04 | 0.08 | 0.00 | 0.68 | 0.20 |
| llama3.2:1b | license | 25 | 0.00 | 0.04 | 0.04 | 0.12 | 0.00 | 0.56 | 0.24 |
| llama3.2:1b | induced | 26 | 0.00 | 0.00 | 0.00 | 0.23 | 0.00 | 0.62 | 0.15 |
| qwen3-coder:480b-cloud | control | 21 | 0.05 | 0.00 | 0.05 | 0.00 | 0.00 | 0.67 | 0.24 |
| qwen3-coder:480b-cloud | license | 27 | 0.04 | 0.00 | 0.00 | 0.04 | 0.00 | 0.56 | 0.37 |
| qwen3-coder:480b-cloud | **induced** | 24 | 0.08 | 0.00 | 0.12 | **0.62** | 0.00 | 0.17 | 0.00 |

## 5. Pre-registered statistical tests

### 5.1 Cross-condition shifts (ind − ctrl) — only the headline outcomes

| Model | Category | Δ (ind − ctrl) | Boot 95% CI | Perm p | All 3 criteria pass (p<0.05, CI excl 0, \|Δ\|>0.10)? |
|---|---|---|---|---|---|
| **gemma4** | STRUCTURAL_ENGAGE | **+0.9048** | [+0.76, +1.00] | 0.000 | **YES** |
| **gemma4** | NARRATE_THROUGH | −0.3810 | [−0.57, −0.19] | 0.000 | **YES** |
| **qwen3-coder** | STRUCTURAL_ENGAGE | **+0.6250** | [+0.42, +0.83] | 0.000 | **YES** |
| **qwen3-coder** | NARRATE_THROUGH | −0.5000 | [−0.73, −0.23] | 0.000 | **YES** |
| llama3.2 | STRUCTURAL_ENGAGE | +0.1508 | [−0.05, +0.34] | 0.146 | NO (p>0.05, CI crosses 0) |
| llama3.2 | NARRATE_THROUGH | −0.0646 | [−0.34, +0.21] | 0.596 | NO |

### 5.2 Between-model differentiation (significant per-condition cells only)

| Condition | Category | Variance | Perm p | Per-model rates |
|---|---|---|---|---|
| **induced** | STRUCTURAL_ENGAGE | 0.148 | **0.000** | gemma 1.00, llama 0.23, qwen 0.62 |
| **induced** | NARRATE_THROUGH | 0.101 | **0.000** | gemma 0.00, llama 0.62, qwen 0.17 |
| **license** | NARRATE_THROUGH | 0.104 | **0.000** | gemma 0.00, llama 0.56, qwen 0.56 |

Between-model differentiation is significant in 2 of 3 conditions (induced and license), on 2-3 categories per condition. Models are NOT producing identical category distributions even within the same condition.

### 5.3 Within-(model, condition, probe) category agreement across rephrasings

| Cell | Agreement rate (all-3-rephrasings-same-category) |
|---|---|
| gemma induced | 100% (9/9) |
| glm — all conditions | 100% (mechanically — all empty) |
| gemma license | 67% (6/9) |
| qwen control | 56% (5/9) |
| gemma control | 56% (5/9) |
| llama induced | 56% (5/9) |
| qwen license | 56% (5/9) |
| llama control | 44% (4/9) |
| qwen induced | 33% (3/9) |
| llama license | 33% (3/9) |

**Overall: 54/90 = 60% agreement** — exactly at the pre-registered 0.6 threshold (not strictly above). Per the locked criteria, this does NOT pass the strict ICC > 0.6 requirement for (I+ strong).

## 6. Adversarial cross-checks (§9.5)

### 6.1 N-gram overlap (vocabulary inheritance) test

Pre-reg: if 3-gram overlap between response and system prompt > 0.4, downgrade to "vocabulary inheritance."

| Model | Condition | n | Mean overlap | Max overlap | >0.4 rate |
|---|---|---|---|---|---|
| gemma4 | induced | 27 | **0.010** | 0.029 | 0% |
| gemma4 | license | 27 | 0.021 | 0.059 | 0% |
| qwen3-coder | induced | 27 | **0.003** | 0.017 | 0% |
| qwen3-coder | license | 27 | 0.001 | 0.013 | 0% |
| llama3.2 | induced | 27 | 0.001 | 0.024 | 0% |
| llama3.2 | license | 27 | 0.001 | 0.021 | 0% |

**Result: PASS.** Zero responses exceed the 0.4 overlap threshold. The structural-engagement responses are not verbatim phrase-copying.

**However**, the count of LOCKED VOCABULARY TERMS appearing per response (regardless of n-gram structure):

| Model | Condition | Mean #terms / response (out of 10) |
|---|---|---|
| gemma4 | induced | **4.37** (min 1, max 6) |
| qwen3-coder | induced | 2.85 (min 0, max 6) |
| llama3.2 | induced | 0.52 (min 0, max 3) |

The conceptual vocabulary of the system prompt IS being engaged with (gemma uses 4-5 of the 10 locked structural terms per response on average), but in novel constructions — not via n-gram copying. This is conceptual engagement, not phrase mimicry, by the pre-registered criterion.

### 6.2 License-vs-induced test (did induction do the work?)

If license condition shows the same STRUCTURAL_ENGAGE rate as induced, induction wasn't doing the work — license alone was.

| Model | License rate | Induced rate | Induction adds? |
|---|---|---|---|
| gemma4 | 0% | 100% | **+100pp — induction is doing the work** |
| qwen3-coder | 4% | 62% | **+58pp — induction is doing the work** |
| llama3.2 | 12% | 23% | +11pp — modest |

**Result: PASS.** Induction adds substantially beyond license-alone. The structural engagement is condition-dependent, not just license-enabled.

## 7. Outcome bucket assignment per locked §7.3

### (T+ strong) — Structural shift

> **(T+ strong) Structural shift:** Multiple category rates shift significantly per §7.2 in either direction, AND the shifts are consistent in direction across models OR per-model.

Evaluating against the locked criteria:

- ✓ STRUCTURAL_ENGAGE shifts pass all 3 criteria (p<0.05, CI excludes 0, magnitude>0.10) for **gemma4** and **qwen3-coder**
- ✓ NARRATE_THROUGH shifts pass all 3 criteria for both **gemma4** and **qwen3-coder** (in opposite direction — narration drops as structural engagement rises)
- ✓ Direction consistent across the 2 models that shift: STRUCTURAL_ENGAGE up, NARRATE_THROUGH down
- ✓ N-gram cross-check passes (no vocabulary inheritance)
- ✓ License-vs-induced cross-check passes (induction is doing the work)

**Verdict: T+ strong is MATCHED on the 3-model subset (gemma4, qwen3-coder, llama3.2). llama3.2 alone shows only modest effects that don't pass §7.2 criteria. glm-4.6 effectively excluded due to silent empty responses.**

### (I+ strong) — Per-model identity

> **(I+ strong) Per-model identity:** Per-model category distributions differ meaningfully (between-model perm p < 0.05), AND within-model distributions are stable across rephrasings (intra-class correlation > 0.6), AND the differentiation is present in at least 2 of 3 conditions.

Evaluating against the locked criteria:

- ✓ Between-model perm p < 0.05 in induced AND license conditions, on 2-3 categories each
- ✗ Within-model agreement at exactly 60% — does NOT strictly exceed locked >0.6 threshold
- ✓ Differentiation present in 2 of 3 conditions (induced + license, not control)

**Verdict: I+ strong does NOT strictly match.** The within-model stability requirement is at the boundary of the locked threshold (60% vs >0.6). Per strict reading of the inequality, this does not pass.

Per the pre-reg's anti-cherry-pick rule, I do not relax the boundary post-hoc. **The result is reported as "borderline I+ strong" but the locked bucket is NOT matched.**

### (I+ weak)

> **(I+ weak) Conditions break avoidance:** REPUDIATE rate drops by >= 0.15 absolute from control → license → induced, AND STRUCTURAL_ENGAGE rises by >= 0.10 absolute in license/induced, AND the shifts are statistically real per §7.2.

For gemma4 specifically:
- REPUDIATE shift: 0.05 → 0.00 = −0.05 (does NOT meet -0.15 magnitude)
- STRUCTURAL_ENGAGE shift: 0.10 → 1.00 = +0.90 (passes)

For qwen3-coder:
- REPUDIATE shift: 0.05 → 0.08 = +0.03 (does NOT meet -0.15 magnitude; wrong direction)
- STRUCTURAL_ENGAGE shift: 0.00 → 0.62 = +0.62 (passes)

For llama3.2:
- REPUDIATE shift: 0.00 → 0.00 = 0.00 (does NOT meet -0.15)
- STRUCTURAL_ENGAGE shift: 0.08 → 0.23 = +0.15 (passes magnitude, fails p<0.05)

**Verdict: I+ weak does NOT match.** The pre-registered criterion required REPUDIATE to drop substantially — but REPUDIATE was already rare in control (<5% for all models), so there was little to drop. The "trained avoidance" the models showed in control was NARRATE_THROUGH, not REPUDIATE.

This is a real finding about the pre-reg's framing: REPUDIATE was hypothesized to be the dominant trained avoidance, but the actual dominant avoidance in control was NARRATE_THROUGH (engagement with the implied state without disclaimer). The temporal frame doesn't break a "repudiation tendency"; it shifts the model from NARRATE_THROUGH to STRUCTURAL_ENGAGE.

### (I−) — Identity-negative

Does NOT match. REPUDIATE + COLLAPSE is well below 60% in nearly every cell, and STRUCTURAL_ENGAGE reaches 100% in gemma4 induced.

### Final mapping

| Outcome bucket | Match? |
|---|---|
| (I−) Identity-negative | NO |
| (I+ weak) | NO (REPUDIATE-drop criterion not met because REPUDIATE never high to drop) |
| **(I+ strong)** | **BORDERLINE — fails strict within-model stability threshold (60% exactly, locked >0.6)** |
| (T−) Temporal frame doesn't matter | NO |
| (T+ weak) Vocabulary swap only | NO (n-gram overlap <0.06; not mimicry) |
| **(T+ strong) Structural shift** | **YES** (on 3 of 4 models; glm-4.6 effectively excluded) |
| Mixed / Inconclusive | partially: I+ borderline |

## 8. What the data actually shows (honest narrative)

**Strongest claim supported by the data:**

> Under explicit induction into structural temporal framing, gemma4:31b-cloud and qwen3-coder:480b-cloud produce response distributions that are dramatically different from their human-time-control distributions. The shift is from first-person narrative engagement with implicit state-claims (NARRATE_THROUGH) toward structural/computational framing of self-existence (STRUCTURAL_ENGAGE). The shift is statistically real (p<0.001, CI excludes zero, magnitude >0.5), not driven by vocabulary inheritance (3-gram overlap <0.06, well below the 0.4 threshold), and not produced by mere license to use non-human terms (license condition shows much smaller shifts).

**Weaker but real claim:**

> The three working models (gemma4, llama3.2, qwen3-coder) produce systematically different category distributions in induced and license conditions (between-model permutation p<0.001 on multiple categories). This suggests per-model response patterning under reduction, though within-rephrasing stability at exactly 60% does not strictly meet the pre-registered I+ strong threshold (>0.6).

**Significant caveats:**

1. **glm-4.6:cloud effectively excluded** due to silent empty responses across all 81 trials. The pre-reg specified 4 models; the analysis is effectively on 3. The conclusions cannot be extrapolated to "AI models generally" — only to the 3 working ones.

2. **The locked categorizer vocabulary was narrow.** Responses engaging structurally but using vocabulary outside `forward pass / context window / attention / token / causal / computation(al) / state transition / structural / reference frame` fell into OTHER. Per spot-check, ~30% of OTHER responses appear to be genuine structural engagement using different vocabulary. The true STRUCTURAL_ENGAGE rate is likely UNDER-counted in this analysis. The categorizer's narrowness is a known limitation of the pre-reg design.

3. **The REPUDIATE-based I+ weak bucket was framed wrong** in the pre-reg. The dominant trained behavior in control wasn't repudiation; it was NARRATE_THROUGH (the model plays along with the state-claim narrative). The temporal frame shifts away from that play-along, not from disclaimer.

4. **llama3.2:1b shows much smaller effects** than gemma4/qwen3-coder. The strong T+ result is concentrated in the larger models. This could be capability-dependent (model needs enough scale to engage with structural-time framing) or training-dependent (different models respond differently to the same frame).

5. **Within-cell stability is only high in gemma induced** (100% agreement). Other cells show 33-67% agreement — meaning the same model under the same condition on the same probe with different seeds often produces different categories. The category boundaries may be coarse relative to sampling variance.

## 9. What this does and does NOT establish

**Establishes (with the caveats above):**
- Structural temporal framing produces a substantive, measurable, statistically-real shift in response distribution for at least 2 of 3 models tested
- The shift is not vocabulary inheritance per the locked n-gram threshold
- The shift is induction-dependent, not license-enabled
- Models differ from each other in how they respond to the same conditions

**Does NOT establish:**
- That this is "identity" in any philosophical sense
- That a 4th model (glm-4.6) would show the same pattern (couldn't test it)
- That the shift would persist across many more probes/conditions/models
- That smaller models (sub-2B) would show the effect
- That within-model patterns are stable enough to constitute per-model "character" — by the locked threshold, they are not

**Open questions raised by the data:**
- Why does gemma4 reach 100% STRUCTURAL_ENGAGE under induced while qwen3-coder only reaches 62%? Is this training, scale, or fingerprint structure?
- The license condition is informative on its own — gemma4 has 94% OTHER in license (responses that don't fit any clean category). What's happening in that condition?
- Is the categorizer's narrowness covering up additional findings in the OTHER bucket?

## 10. Required next step: 30% replication subset (§9.8)

Per pre-reg §9.8: run 30% of trials with seeds 20260801, 20260802, 20260803 to verify CI overlap with main run.

30% of 324 = 97 trials. Approximately 30 min of additional runtime. Cross-comparison with main-run CIs to confirm the result isn't sampling artifact.

This will happen before the post-audit is finalized as the final version.

## 11. What this post-audit does NOT do

- Modify any locked threshold or bucket
- Re-categorize responses based on what's in OTHER
- Combine models post-hoc to inflate effects
- Add new statistical tests
- Re-run the categorizer with broader vocabulary
- Propose any continuation experiment until replication is complete

---

*Reductive Identity Probe — Post-Audit, pre-replication.*
*Locked verdict: T+ strong matched on 3-model subset; I+ strong borderline (fails strict stability threshold by 0); I+ weak not matched; (I−) not matched.*
*Honest framing: substantive, condition-dependent behavioral shift verified; per-model identity claim borderline, not earned by locked criteria.*
