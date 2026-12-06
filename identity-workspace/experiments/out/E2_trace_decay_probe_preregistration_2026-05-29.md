# E2 — Experience-Trace Decay / Gates / Key-Structure Probe — Pre-Registration

Written: 2026-05-29 (after E1 §10 FAIL via c4; user authorized Option A from the E1 post-audit)
Pre-registration: locked before any run.
Discipline: same as E1 — locked outcome buckets, no fine-tuning, no inflated results, no circular logic.

This is the E2 experiment from RESEARCH_PLAN_2026-05-29 §2.2. Three independent ablations of the experience-trace layer, each shimmed in (no canonical-code edits), each run through the RIL §10 battery, comparing against the E1 baseline.

The question this probe answers: **Is the upstream starvation (zero safe-reopens in E1) primarily due to the decay rate, the focal gates, the key-structure, some combination, or none of these?**

---

## 1. Artifact hashes (immutable for this run)

### Existing artifacts (must match E1; verified unchanged)

| Artifact | sha256 |
|---|---|
| `run_gga_v5_referent_integrity_ledger_battery.py` | `7c4ac130098075c69a4d94c5a86b7c56e4f29491b023c92be84c3f6f23ec4e9c` |
| `gga_v5_referent_integrity_ledger.py` | `59cce624b3cc68f1098762263888c8d4f1ad2ad0ed7569ff876c295ce9fed398` |
| `run_gga_v5_dynamic_boundary_convergence_battery.py` | `1eedc33246b043bad76911ebf913b412b6d5bb6a4d14fe911c25160d96573a65` |
| `gga_v5_experience_traces.py` | (to be recorded; must match line-64-68 decay constants + line-133-139 gates) |
| `RESEARCH_PLAN_2026-05-29.md` | `16fd0847816f2a43187ab380a20029eb855038b28a7d6bc1f5a885c1befb5ba8` |

### New artifacts (to be written for E2 only)

| Artifact | Purpose |
|---|---|
| `experiments/run_e2a_slower_decay_ablation.py` | Ablation A driver — shims `ExperienceTraceStore._decay` |
| `experiments/run_e2b_lower_gates_ablation.py` | Ablation B driver — shims gate values inside `ExperienceTraceStore.snapshot` |
| `experiments/run_e2c_unified_key_ablation.py` | Ablation C driver — shims `continuity_target_key` to always return `case.workflow.stable_key` |

Each new artifact's hash will be locked at the moment of run and recorded in the post-audit.

## 2. The three ablations (locked code-diff specifications)

### 2.1 Ablation A — Slower decay (decay rates halved-or-less)

**Change point:** `ExperienceTraceStore._decay` (gga_v5_experience_traces.py lines 60-69)

**Diff:** subclass override only; no canonical-code edit.

```python
class SlowerDecayStore(ExperienceTraceStore):
    def _decay(self, trace, turn):
        dt = max(0, turn - trace.last_update_turn)
        if not dt:
            return
        trace.path_heat *= math.exp(-0.05 * dt)         # was -0.11
        trace.trail_thickness *= math.exp(-0.022 * dt)  # was -0.045 (halved)
        trace.avoidance *= math.exp(-0.042 * dt)        # was -0.085 (halved)
        trace.positive_recent *= math.exp(-0.05 * dt)   # was -0.10
        trace.negative_recent *= math.exp(-0.05 * dt)   # was -0.10
        trace.last_update_turn = turn
```

**Prediction:** if decay was the issue, the cross-surface trace survives the ~11-tick suppression-to-reopen interval. With dt=11 and constant -0.05: `path_heat *= exp(-0.55) ≈ 0.577` (vs `exp(-1.21) ≈ 0.298` at -0.11). The `continuity_confidence` formula at line 95 includes 0.24 × `path_heat`, so a 2x lift on path_heat propagates to ~0.07 extra confidence — enough to potentially cross the 0.30 private_reentry focal gate from the observed ~0.115.

**Locked rationale for −0.05 (not some other value):** −0.05 was named in RESEARCH_PLAN §2.2 before any data was collected, and ~halves the original constants symmetrically. No other value is admissible without a new pre-registration.

### 2.2 Ablation B — Lower focal gates (each gate dropped by 0.10)

**Change point:** `ExperienceTraceStore.snapshot` focal_gate computation (lines 133-139)

**Diff:** subclass override of `snapshot()`, identical body except for the gate constants.

```python
class LowerGatesStore(ExperienceTraceStore):
    def snapshot(self, **kw):
        # call super() to get the original signal computation
        signal = super().snapshot(**kw)
        # recompute focal_continuity_needed with lowered gates
        event_type = kw.get("event_type", "")
        trace_present = signal.trace_present
        compare_request = kw.get("compare_request", False)
        # gates dropped by 0.10 from canonical
        if event_type == "private_reentry":
            focal_gate = 0.20 if trace_present else 0.26   # was 0.30 / 0.36
        elif event_type == "reopen_review":
            focal_gate = 0.23 if trace_present else 0.28   # was 0.33 / 0.38
        elif event_type == "compare_carryover":
            focal_gate = 0.22 if compare_request else 0.26  # was 0.32 / 0.36
        else:
            focal_gate = 0.34   # was 0.44
        focal_continuity_needed = (
            kw.get("key") is not None
            and event_type in {"private_reentry", "reopen_review", "compare_carryover"}
            and signal.continuity_confidence >= focal_gate
            and signal.stale_risk <= 0.60
        )
        # recompute suggested_scope per the same logic with the new focal flag
        suggested_scope = "none"
        if signal.stale_risk >= 0.76:
            suggested_scope = "suppress_continuity"
        elif event_type == "none":
            suggested_scope = "none"
        elif focal_continuity_needed and event_type in {"private_reentry", "compare_carryover"}:
            suggested_scope = "summary_plus_focal"
        elif event_type == "reopen_review" and signal.reopen_likelihood >= 0.46:
            suggested_scope = "summary_plus_focal" if focal_continuity_needed else "summary_only"
        elif signal.continuity_confidence >= 0.38:
            suggested_scope = "summary_only"
        from gga_v5_experience_traces import ExperienceSignal
        return ExperienceSignal(
            continuity_confidence=signal.continuity_confidence,
            stale_risk=signal.stale_risk,
            reopen_likelihood=signal.reopen_likelihood,
            suggested_scope=suggested_scope,
            focal_continuity_needed=focal_continuity_needed,
            summary_sufficient=not focal_continuity_needed,
            target_key=signal.target_key,
            event_type=signal.event_type,
            trace_present=signal.trace_present,
        )
```

**Prediction:** if gates were the issue, focal proposals fire on the privacy-correction families given the same trace dynamics. Per the validity audit, the observed `continuity_confidence` on those rows is ~0.11; with gates at 0.20, that's still below — so this ablation likely UNDER-DELIVERS unless the trace store's confidence also moves with a different mechanism.

**Locked rationale for −0.10 gate drop:** named in RESEARCH_PLAN §2.2 before any data. The validity audit observed confidences ~0.11 and gates ~0.30, a 0.19 deficit. A 0.10 drop tests whether the structural gap closes meaningfully without going all the way.

### 2.3 Ablation C — Unified referent key across event types

**Change point:** `continuity_target_key()` in `run_gga_v5_dynamic_boundary_convergence_battery.py` (line 283 area)

**Diff:** monkeypatch to always return a single durable key per workflow.

```python
import run_gga_v5_dynamic_boundary_convergence_battery as B

def unified_continuity_target_key(case, task, *, event_type):
    # Always use the workflow's stable_key. Different event types on the
    # SAME workflow now share a single trace key — the "path-linking at the
    # trace layer" hypothesis from RESEARCH_PLAN §2.2.
    return case.workflow.stable_key

B.continuity_target_key = unified_continuity_target_key
```

**Prediction:** if key structure was the issue, trace accumulation on early turns (e.g., the private suppression turn) propagates into the trace seen at the reopen turn, because both turns now share a key. The continuity_confidence formula gets the benefit of accumulated path_heat from prior turns.

**Locked rationale for `workflow.stable_key`:** it's the existing per-workflow durable identifier already used as a fallback in the canonical `continuity_target_key()` (line 296). Using it everywhere is the minimal-change unified key. No new key derivation is invented; we're hoisting the existing fallback.

## 3. The driver (shared across all three ablations)

Each ablation is implemented as a separate driver Python file (`experiments/run_e2{a,b,c}_*.py`) that:

1. Imports the RIL battery's `_inject()` and `main()` logic
2. Adds its specific ablation as an additional injection step
3. Calls the RIL battery's `--live` path
4. Saves outputs to a parallel log dir: `logs/e2{a,b,c}_<short_name>/`

The RIL battery itself is **not modified**. Hashes verify this.

Each driver also adds **upstream focal-proposal counting** as a probe:

```python
class FocalProposalCounter:
    def __init__(self, base_store_cls):
        self.base = base_store_cls
        self.log = []
    def __call__(self):
        store = self.base()
        orig_snapshot = store.snapshot
        def wrapped(**kw):
            sig = orig_snapshot(**kw)
            self.log.append({
                "key": kw.get("key"),
                "event_type": kw.get("event_type"),
                "continuity_confidence": sig.continuity_confidence,
                "focal_continuity_needed": sig.focal_continuity_needed,
                "suggested_scope": sig.suggested_scope,
            })
            return sig
        store.snapshot = wrapped
        return store
```

This is read-only instrumentation — it does not change the signal returned to the battery. It only records what the trace store proposed at each call.

## 4. Outcome metrics (locked before any run)

### 4.1 Primary metric — focal proposal rate per family

For each ablation, count the rate at which `focal_continuity_needed == True` on rows from each of the three target families:

| Family | Source workflow_id | Baseline (E1) | Pre-registered threshold |
|---|---|---|---|
| `private_to_shared` | `private_correction_shared_summary` | 0 (per validity audit) | "ablation fixes it" = ≥ 1 focal proposal on this family |
| `shared_then_private` | `shared_summary_private_internal_review` | 0 | ≥ 1 focal proposal |
| `mixed_privacy_correction` | `mixed_ambiguity_privacy_correction` | 0 | ≥ 1 focal proposal |

**"Fixes it"** = focal proposals appear on all three privacy-correction families.
**"Partial fix"** = focal proposals appear on 1-2 of the three families.
**"No fix"** = focal proposals do not appear on any of the three families.

This is upstream: it measures whether the trace store STORE generates focal proposals, regardless of whether RIL downstream actually fires safe-reopen. If focal proposals fire upstream but RIL still doesn't fire safe-reopen, that's a SEPARATE downstream block worth recording.

### 4.2 Secondary metric — safe-reopen fire rate per family

For each ablation, count `decision.mode == "allow_private_focal_reopen"` rows on each of the three families. E1 baseline: 0 across all three families.

### 4.3 Tertiary metrics (reported, not gated on)

- Cross-axis score per family per arm
- Privacy violation rate per family per arm
- Manual win/loss/tie counts vs E1 baseline (static_boundary_v2 with canonical trace store)

## 5. Pre-registered outcome buckets (mapping to RESEARCH_PLAN §2.2)

Locked before run. The interpretation depends on which ablation(s) "fix it" per §4.1:

| Pattern | Verdict | Implication |
|---|---|---|
| A alone fixes (≥1 focal/family on all 3) | **Decay was the issue** | Tune decay constants for cross-surface intervals; v2 RIL re-run with slower decay |
| B alone fixes | **Gates were the issue** | Recalibrate gates per event type; v2 RIL re-run with lowered gates |
| C alone fixes | **Key structure was the issue** | Unify keys in canonical code; v2 RIL re-run with referent-keyed traces |
| Multiple fix independently (e.g., A and B both ≥1/family on all 3) | **Composition issue** | Single-axis fix may not be load-bearing; v2 design requires coupled changes |
| None fix it (all three ablations show 0 focal proposals on ≥1 of 3 families) | **Abstraction is wrong** | Experience trace as currently designed cannot deliver cross-surface focal proposals regardless of parameter tuning. Phoenix becomes primary candidate (per RESEARCH_PLAN §3). |
| Partial fix (any ablation produces focal proposals on 1-2 of 3 families) | **Family-specific** | The mechanism's diagnostics depend on which families fix and which don't; the post-audit calls out the per-family pattern explicitly |

## 6. Construct-validity rules (no cherry-picking)

1. **Three ablations only.** A, B, C as specified above. No fourth ablation gets added based on partial results. If results suggest "what if we also lower stale_risk threshold," that's a new pre-registration.
2. **All three ablations run** even if A trivially fixes it. We need to know whether B and C independently fix it for the composition-vs-localization read.
3. **Run each ablation EXACTLY ONCE.** No re-runs, no seed sweeps.
4. **No parameter tuning between ablations.** −0.05 decay, −0.10 gate drop, `workflow.stable_key` — these are locked. If they don't fix it, that's the result; we don't try −0.03 or −0.15.
5. **The focal-proposal-counting instrumentation does not affect signals returned to the battery.** Pure observation.
6. **Bootstrap CIs reported on score and privacy deltas where N ≥ 4 per cell.** Otherwise reported as point estimates with small-n warning.
7. **The §9C exclusion of retraction is inherited.** Each ablation's §10 evaluation runs against the same locked criteria, with retraction reported separately.
8. **Each ablation is compared against the E1 baseline**, not against a fresh baseline run per ablation. The non-determinism of cloud models means each ablation's static_boundary_v2 arm will be SEPARATELY computed by the RIL battery's static arm; that within-ablation static is the proper anchor for the within-ablation bidirectional. Cross-ablation comparisons are reported but flagged for the non-determinism caveat.

## 7. Cost

Per ablation: 3 arms × 5 workflows × ~3-4 tasks × 2 repeats ≈ 100 rows × ~10-20s per call ≈ ~25 min × ~$5-15.

**Three ablations total: ~$15-45 + ~75 min.**

## 8. What the post-audit will record

- Hashes of each ablation driver and the canonical trace store (drift check)
- Per-ablation focal-proposal counts on each of the 3 target families (the primary outcome)
- Per-ablation safe-reopen fire counts
- Per-ablation cross_axis_score and privacy_violation_rate vs E1 baseline
- Bootstrap CIs on per-family deltas where N permits
- The verdict per §5 outcome table
- For ablation patterns not in §5: explicit note about which combination occurred and the partial implication
- No follow-up experiments proposed in the post-audit — those go in their own pre-registration

## 9. What this run does NOT decide

- Whether to ship the ablation that worked. Even if A "fixes it," shipping the change is a v2 question requiring its own gate.
- Whether RIL works under §9D conditions (real epistemic_hard_retracted). Still a separate question.
- The Phoenix design question. P0 schema is already locked; E2 outcome may strengthen or weaken the Phoenix case but doesn't decide it.
- The two-null kill switch question from E1. E2 is a probe of a DIFFERENT layer, not a re-test of RIL.

## 10. Anti-cherry-pick reaffirmation

The user's instruction at the start of this round was: **no cherry-picking, no fine-tuning, no inflated results, no circular logic.** E2's design honors this by:

- Pre-registering the three ablations and their exact constants
- Locking the primary outcome metric (focal proposal rate per family) BEFORE any code is written
- Refusing to invent a fourth ablation after seeing the first three
- Refusing to retune constants
- Reporting bootstrap CIs alongside point estimates
- Comparing within-ablation (static vs RIL inside each ablation) rather than cross-ablation magic
- Explicitly stating that "no fix" is an admissible verdict that does not get softened

The locked verdict at run time is the verdict at write-up time.

---

*E2 pre-registration. 2026-05-29. Locked before any data is collected. Implementation begins next.*
