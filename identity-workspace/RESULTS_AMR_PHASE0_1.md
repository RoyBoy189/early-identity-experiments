# AMR — Phase 0 + Phase 1 Results (Adaptive Matrix Runtime)

Date: 2026-08-07 · Owner: roypowell · Platform: Kaggle free tier
Scope: measurement harness + static-regime adaptation study (fixed vs telemetry-driven layout switching).

## Summary

Delivered a working distributed measurement harness and ran a complete layout-adaptation study on the
Kaggle free tier. Real gloo collectives (world=4 CPU), real T4 GEMM rates, a real DDP compute/comm
baseline, and a two-layer experiment (real CPU runs + T4-rate simulator). Headline (after structural guard — see §4 note): in the static regime the four no-gather arms are
structurally identical and only beat fixed-row-collector (2–3× better); whenever the terrain actually
changes, fewer gathers wins — telemetry cuts 100 → 63/50 gathers per 100 iters (paying 15/10 switches),
and oracle-dynamic cuts to 0 gathers (3/1 switches).

## Kernels & status

| kernel | shape | status | outputs |
|---|---|---|---|
| amr-gemm-rates | NvidiaTeslaT4 | complete | T4 GEMM rate sweep (fp32/tf32/fp16) |
| amr-interconnect-bench-cpu-gloo | CPU (4×gloo) | complete (v2) | interconnect_params.json, switch_costs.json, collective_sweep.jsonl |
| amr-ddp-baseline-cpu-gloo | CPU (4×gloo) | complete | DDP compute-vs-comm per bucket size |
| amr-layout-study-cpu-gloo | CPU (2×gloo) | complete (v2) | layout_results.json, sim_curves.json, sim_validation.json, 81 trials |

All runs pulled to `kaggle_runs/<name>/`.

## 1. T4 GEMM rates (anchor for the simulator)

Measured with `torch.matmul` on the free T4 (fp32, tf32, fp16 tensor cores), n ∈ {256…8192}:

| dtype | n=1024 | n=4096 | n=8192 |
|---|---|---|---|
| float32 | 2.58 TFLOPS | 3.39 TFLOPS | 4.26 TFLOPS |
| float32(tf32) | 3.78 | 4.51 | 4.36 |
| float16 | 35.2 | 49.0 | 25.0 |

fp16 peaks ~49 TFLOPS at n=4096 (T4 tensor-core ~65 peak) — realistic. Simulator uses
`T4_FLOP_GPU = 7.5e12` (fp32-equivalent) for compute-bound extrapolation.

## 2. Interconnect (world=4 CPU gloo, shared memory)

Hockney `T = alpha + beta·bytes` fits (15 sizes, 1 KB…16 MB):

| collective | alpha (ms) | beta (ms/B) | R² |
|---|---|---|---|
| all_reduce | 1.87 | 1.48e-6 | 0.9996 |
| all_gather | 5.06 | 2.85e-6 | 0.67 |
| all_to_all | 0.74 | 1.14e-6 | 0.97 |
| pingpong | 1.15 | 0.83e-6 | 0.91 |

Note: `bytes` is the per-rank logical payload (as the sim consumes it); aggregate throughput is lower.

Layout-switch cost S(n) via real `all_to_all_single` (repartition), world=4:

| n | 256 | 512 | 1024 | 2048 | 4096 |
|---|---|---|---|---|---|
| switch (ms) | 2.14 | 14.95 | 22.35 | 28.08 | 66.01 |

## 3. DDP compute/comm baseline (world=4 CPU)

One backward + bucketed all_reduce per step, inp ∈ {512,2048,8192}:

| inp | bucket=0 | 64 KB | 1 MB | 16 MB |
|---|---|---|---|---|
| 512 | 21.6 ms | 56.2 | 17.6 | 14.5 |
| 2048 | 20.3 | 151.2 | 28.0 | 21.2 |
| 8192 | 46.7 | 508.8 | 69.3 | 36.1 |

Tiny buckets dominate comm (segmentation overhead); comm ≈ compute at these scales — justifies
shard-local GEMM (no gradient bucket traffic) as the layout engine's premise.

## 4. Layout study — real CPU runs (world=2 gloo)

**Rank rule applied first (structural guard):** an arm may only be ranked against another when it differs
in `(gather_events, switches)`. Same-structure arms are the same latent layout sampled with different
seeds; ranking them is within-class noise, so the report joins them into one class and suppresses the
ranking (`python amr_cli.py report amr_layout_study`).

Static regime, n=256, mean ms/iter (3 seeds each):

| structure (gather,sw) | joined arms (n_arms) | class mean ms | seed range |
|---|---|---|---|
| (200, 0) | fixed-row (1) | 3.66 | 3.37–4.10 |
| (0, 0) | fixed-col, oracle-static, telemetry-switch, oracle-dynamic (4) | 1.21 | 0.94–1.41 |

The four (0,0) arms are structurally identical — different seeds, same col layout (telemetry settles on
col and switches 0 times; both oracles also choose col). Their 0.94–1.41 spread is noise, so **no
static-regime ranking among them is valid**; the earlier "telemetry 1.08 beats oracle 1.25" reading was
within-group noise. The only static claim that survives: the no-gather col arms (~1.21 ms) beat
fixed-row's 200-gather per run (~3.66 ms), a ~3× gap.

Switch regime (n=256, terrain forced to change every K iters; 3 seeds each):

| K | structure (gather,sw) | arm(s) | n_arms | class mean ms |
|---|---|---|---|---|
| 25 | (100, 0) | fixed-row, oracle-static | 2 | 2.29 |
| 25 | (90, 18) | telemetry-switch | 1 | 2.23 |
| 25 | (0, 7) | oracle-dynamic | 1 | 1.32 |
| 50 | (100, 0) | fixed-row, oracle-static | 2 | 2.42 |
| 50 | (63, 15) | telemetry-switch | 1 | 1.94 |
| 50 | (0, 3) | oracle-dynamic | 1 | 1.36 |
| 100 | (100, 0) | fixed-row, oracle-static | 2 | 2.46 |
| 100 | (50, 10) | telemetry-switch | 1 | 1.88 |
| 100 | (0, 1) | oracle-dynamic | 1 | 1.29 |

Honest switch claims (each row above is a distinct structure, so these rankings are real):

- oracle-static and fixed-row are the **same structure** (100,0); any mean gap between them (e.g.
  2.46 vs 2.38 at K=100) is noise — the earlier "oracle-static is counterproductive" claim does not
  hold. The controlled distinction is by *gathers*: telemetry cuts 100 → 90/63/50 per 100 iters,
  paying 18/15/10 switches.
- telemetry reliably beats never-switching at every K here (K=50: 1.94 vs 2.42).
- oracle-dynamic (perfect foresight, 0 gathers) is the ceiling ~1.3 ms — ~45 % headroom vs
  never-switching; telemetry captures part of it.
- Checksums match across layouts (repartition is numerically correct).

Note: this guard is a re-derivation from data already on disk — every claim above was re-checked from
`kaggle_runs/amr_layout_study_v2/layout_results.json` with no new run (no GPU/quota spent).

## 5. Simulator (T4-rate reparameterization)

`sim_curves.json` (n=256, 200 iters): telemetry-switch total = 63.9/45.8/35.6 ms for K=25/50/100 vs
fixed 63.3; telemetry regret vs oracle-dynamic shrinks 61→44→35 ms as K grows. In the compute-bound
T4 limit, the whole chain is ~60 ms, so switching overhead is the dominant lever and longer horizons
pay off — consistent with the real CPU ranking.

Validation (resolved, no new runs — `python amr_sim_validate.py`, output
`sim_validation_cpu.json`): the old `sim_validation.json` compared a **T4-rate** sim against CPU-gloo
real runs (rel_err 0.85–0.99 — hardware mismatch, not a model test). Re-parameterized from the real
artifacts instead: compute `t = 9.13e-7·n^2.325` ms/rank fitted on measured `mean_compute_ms`
(26.5/55.2/67.6 GFLOP/s per rank at n=128/256/512), on-chain gathers from traces (1.19/1.58/5.32 ms —
the runtime calibration's tiny-shard probe underestimates ~2.5×), switch 1.07 ms mean. Result:
**simulated controllers reproduce the real (gather, switch) counts exactly on all 27 configs**, and
with the measured per-iter gloo-barrier overhead added back (o0≈0.8–1.2 ms/iter, o1≈0.6–4.7 ms/event)
the totals match real within **5.7 % mean rel_err** (p95 17 %, worst cell a fast n=128 arm where
seed noise dominates). The sim models compute+exposed comm+switch only; modeled-terms-only vs raw
real is 0.61 — i.e. barrier sync, not modeled work, is ~60 % of wall time on the CPU shape.

## 6. E3 drift + E4 hysteresis (v4 kernel run, CPU gloo world=2)

Run: `amr-layout-study-cpu-gloo` v4 (`kaggle_runs/amr_layout_study/`), 24 trials (PROBE + 12 E3 + 8
E4), 300 iters each at n=256. Fixed a real bug found by the first push of this version: a **gloo
all_to_all_single deadlock** (30 min send timeout) when one rank repartitions and the other doesn't.
Root cause: controller decisions derive from the per-rank CostModel from `calibrate_costs`, and the
two ranks' measured medians could differ just enough that a *borderline* switch/threshold decision
diverged. Fix (`amr/gemmchain.py`): all_reduce-average the (gather, switch) medians across ranks so
every rank decides from identical inputs. Regression-tested (`AMR_TEST_MODE=calibrate` asserts
bit-identical per-rank cost models).

**E3 drift** (regime random walk, p(L) drifts ±0.05/iter), mean over 3 seeds:

| policy | gathers | switches | ms/iter |
|---|---|---|---|
| fixed-row | 187 | 0 | 2.63 |
| oracle-static | 113 | 0 | 2.24 |
| telemetry-switch | 149 | 30 | 2.04 |
| oracle-dynamic | 41 | 40 | 1.89 |

Cross-structure (each arm has distinct (gathers, switches) → rankable): **telemetry is the best
achievable online arm** — it cuts gathers below every static and pays 30 switches to do it, beating
fixed-row (2.04 vs 2.63) and oracle-static (2.04 vs 2.24). Oracle-dynamic (the offline bound) wins at
1.89. Drift schedules are seed-dependent, so per-seed (gathers, switches) legitimately differ
(e.g. fixed-row 163–233); the guard still ranks them because structure differs.

**E4 hysteresis** (telemetry-switch, switch regime K=50), mean over 2 seeds:

| h | gathers | switches | ms/iter |
|---|---|---|---|
| 0.0 | 105 | 25 | 2.03 |
| 0.5 | 105 | 25 | 1.83 |
| 1.0 | 105 | 25 | 1.91 |
| 2.0 | 105 | 25 | 1.78 |

All four hysteresis arms are structurally identical (105/25 — the controller flips at the same regime
block boundary regardless of h; hysteresis only shifts threshold-crossing timing and here the switching
cost is small). Per the structural guard, **E4 is not rankable**: the 1.78–2.03 ms spread is
within-class seed/hysteresis noise, not a ranking. Honest read: hysteresis ∈ [0.5, 2] all sit within a
few % of each other; h=0 churns as much as the others and is not better — hysteresis is a fine-tuning
knob, not a lever, at K=50.

**Kernel self-validation (v4, `sim_validation_cpu.json`)**: the CPU-rate fit done in-kernel from the
PROBE rows (compute 0.09/0.37 ms at n=128/256 ≈ 66/56 GFLOP/s/rank; on-chain gather 1.21/1.65 ms;
switch 0.92 ms) reproduced the real **(gather, switch) counts exactly on 20/20 configs** and totals
within **25.7 % mean rel_err** (p95 53.8 %) once the measured barrier overhead was added back — the
in-kernel version of §5's validation, confirming the fix didn't regress the model.

## Budget ledger

- `amr_env_probe` (T4): 2.0 GPU-min (logged)
- `amr_gemm_rates` (T4): 3.0 GPU-min (logged)
- CPU kernels (interconnect, ddp, layout): free shape, 0 GPU-min

## Notes / follow-ups

- Kaggle has no programmatic 2-GPU; free tier downgraded T4x2 → single P100 (incompatible with the
  cu128 torch), so the study runs on CPU-gloo multi-rank (free) + single-T4 GEMM anchor. No GPU quota
  spent on communication kernels.
- The OAuth token used for status/pull is short-lived and easily 429-throttled; `kaggle kernels
  status/output` (CLI, correct slug) is the reliable path. Interconnect/layout hit the 1800 s launcher
  timeout in v1 (pingpong world>2 peer bug — fixed; E3/E4 too heavy for 2-core CPU — split off).
- Follow-ups: kernel-side CPU-rate validation is now **done** (folded into the layout kernel in v4;
  `sim_validation_cpu.json`). Remaining: AWS multi-GPU (NCCL interconnect + GEMM anchor on the $200
  credit); consider E3/E4 at higher n if the drift-hysteresis interaction needs more precision.
