"""AMR sim validation with the CPU rate that actually produced the real runs.

The Kaggle kernel validated a T4-rate simulation against CPU-gloo real runs
(sim_validation.json, rel_err 0.85-0.99) -- that compares hardware, not the
model. This script re-parameterizes amr.sim with quantities measured from the
real run artifacts on disk and re-validates. No new runs required.

Inputs (all under kaggle_runs/amr_layout_study_v2/):
  - layout_results.json : per-trial rows (mean_iter_ms, mean_compute_ms, ...)
  - runs/*.rank0.jsonl  : per-event traces (gather / repartition durations)

Model terms:
  compute  : GemmRateModel log-log fit of measured mean_compute_ms (0/0 static
             arms) vs n. simulate_chain divides by world_size, so the fit
             targets WORLD * per-rank compute.
  gather   : mean on-chain gather duration from fixed-row static traces, per n
             (the runtime-calibrated gather underestimates the on-chain one
             ~2.5x because calibration probes a tiny contiguous zeros shard).
  switch   : mean repartition duration across all switch-regime traces (n=256).
  overhead : the sim models compute + exposed comm + switch only. The real
             harness additionally pays per-iteration gloo barriers. Measured:
             o0(n) per iteration (non-paying arms) and o1(n) per comm event
             (from fixed-row static). Reported as an overhead-adjusted real
             total so the sim is compared against the terms it claims to model.

Output: kaggle_runs/amr_layout_study_v2/sim_validation_cpu.json
"""
from __future__ import annotations

import json
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from amr import sim  # noqa: E402
from amr.controllers import CostModel, make_controller  # noqa: E402
from amr.gemmchain import ChainConfig  # noqa: E402

ROOT = Path(__file__).resolve().parent
RUN = ROOT / "kaggle_runs" / "amr_layout_study_v2"
WORLD = 2
# must match kernels_src/amr_layout_study.py make_controller calls
CTRL_KW = dict(horizon=50, cooldown=10, ewma_beta=0.9, hysteresis=0.5, patience=30)


def load_rows() -> list[dict]:
    return json.loads((RUN / "layout_results.json").read_text(encoding="utf-8"))["rows"]


def trace_events(tag_substr: str) -> list[dict]:
    """rank0 events for the (unique) trial whose tag contains tag_substr."""
    hits = sorted((RUN / "runs").glob(f"*{tag_substr}*.rank0.jsonl"))
    if not hits:
        raise FileNotFoundError(tag_substr)
    return [json.loads(line) for line in hits[0].open(encoding="utf-8")]


def mean_dur(events: list[dict], kind: str) -> float:
    ds = [e["dur_ms"] for e in events if e.get("event") == kind]
    if not ds:
        raise ValueError(f"no {kind} events")
    return st.mean(ds)


def build_compute_model(rows: list[dict]) -> tuple[sim.GemmRateModel, dict[int, float]]:
    """Log-log fit t = a n^b of measured per-iter compute (0/0 static arms)."""
    per_n: dict[int, list[float]] = {}
    for r in rows:
        if r["regime"] == "static" and r["gather_events"] == 0:
            per_n.setdefault(r["n"], []).append(r["mean_compute_ms"])
    sizes = sorted(per_n)
    measured = {n: st.mean(per_n[n]) for n in sizes}
    # simulate_chain computes compute_ms = gemm.ms(n) / world_size
    model = sim.GemmRateModel.fit(sizes, [WORLD * measured[n] for n in sizes])
    return model, measured


def build_costs(rows: list[dict]) -> tuple[dict[int, CostModel], dict[int, float], float]:
    """Per-n CostModel from on-chain traces. Returns (costs, gather_ms, switch_ms_n256)."""
    gather: dict[int, float] = {}
    for n in sorted({r["n"] for r in rows}):
        evs = trace_events(f"fixed-row_static_n{n}_s0")
        gather[n] = mean_dur(evs, "gather")
    sw: list[float] = []
    for f in sorted((RUN / "runs").glob("*switch*.rank0.jsonl")):
        for line in f.open(encoding="utf-8"):
            e = json.loads(line)
            if e.get("event") == "repartition":
                sw.append(e["dur_ms"])
    switch_n256 = st.mean(sw)
    costs = {n: CostModel(gather_ms=gather[n], switch_ms=switch_n256) for n in gather}
    return costs, gather, switch_n256


def overhead_terms(rows: list[dict], gather: dict[int, float]) -> tuple[dict, dict]:
    """o0(n): per-iter overhead of non-paying arms; o1(n): extra per comm event."""
    o0: dict[int, float] = {}
    o1: dict[int, float] = {}
    for n in sorted({r["n"] for r in rows}):
        base = [r["mean_iter_ms"] - r["mean_compute_ms"] for r in rows
                if r["regime"] == "static" and r["n"] == n and r["gather_events"] == 0]
        o0[n] = st.mean(base)
        fr = [r["mean_iter_ms"] - r["mean_compute_ms"] - gather[n] - o0[n] for r in rows
              if r["regime"] == "static" and r["n"] == n and r["policy"] == "fixed-row"]
        o1[n] = st.mean(fr)
    return o0, o1


def simulate_one(cfg: ChainConfig, policy: str, cost: CostModel,
                 gemm: sim.GemmRateModel) -> dict:
    ctrl = make_controller(policy, **CTRL_KW)
    recs = sim.simulate_chain(cfg, ctrl, cost, gemm, WORLD)
    return {
        "total_ms": sum(r["iter_ms"] for r in recs),
        "gathers": sum(1 for r in recs if r["comm_ms"] > 0),
        "switches": sum(1 for r in recs if r["switch_ms"] > 0),
    }


def main() -> int:
    rows = load_rows()
    gemm, compute_ms = build_compute_model(rows)
    costs, gather_ms, switch_ms = build_costs(rows)
    o0, o1 = overhead_terms(rows, gather_ms)

    print("fitted CPU-rate model: t_compute = %.3e * n^%.3f ms (per rank, world=%d)"
          % (gemm.a / WORLD, gemm.b, WORLD))
    for n in sorted(compute_ms):
        gflops = (n ** 3) / (compute_ms[n] * 1e6)
        print(f"  n={n}: compute={compute_ms[n]:.4f} ms ({gflops:.1f} GFLOP/s/rank), "
              f"gather={gather_ms[n]:.4f} ms, o0={o0[n]:.3f} ms/iter, o1={o1[n]:.3f} ms/event")
    print(f"  switch (n=256): {switch_ms:.4f} ms mean")

    validations: list[dict] = []
    seen: set[tuple] = set()
    for r in rows:
        key = (r["policy"], r["regime"], r["n"], r["switch_period"])
        if key in seen:
            continue  # one sim per unique config; compared against all seeds below
        seen.add(key)
        cfg = ChainConfig(n=r["n"], iterations=r["iterations"], regime=r["regime"],
                          switch_period=r["switch_period"], seed=0)
        s = simulate_one(cfg, r["policy"], costs[r["n"]], gemm)
        sim_ms = s["total_ms"]
        reals = [x for x in rows if (x["policy"], x["regime"], x["n"],
                                     x["switch_period"]) == key]
        real_totals = [x["mean_iter_ms"] * x["iterations"] for x in reals]
        real_mean = st.mean(real_totals)
        n = r["n"]
        # add the measured sync overhead on top of the modeled terms, using the
        # sim's own event counts; compare the completed model against raw real.
        sim_full = (sim_ms + o0[n] * r["iterations"]
                    + o1[n] * (s["gathers"] + s["switches"]))
        validations.append({
            "policy": r["policy"], "regime": r["regime"], "n": n,
            "K": r["switch_period"], "seeds": len(reals),
            "sim_total_ms": round(sim_ms, 2),
            "sim_gathers": s["gathers"], "sim_switches": s["switches"],
            "real_gathers": [x["gather_events"] for x in reals],
            "real_switches": [x["switches"] for x in reals],
            "real_total_ms": round(real_mean, 2),
            "rel_err_modeled_terms_only": round(abs(sim_ms - real_mean) / real_mean, 4),
            "sim_total_ms_with_overhead": round(sim_full, 2),
            "rel_err_with_overhead": round(abs(sim_full - real_mean) / real_mean, 4),
        })

    raw = [v["rel_err_modeled_terms_only"] for v in validations]
    adj = [v["rel_err_with_overhead"] for v in validations]
    out = {
        "note": "CPU-rate reparameterization of amr.sim from real run artifacts; "
                "replaces the T4-rate sim_validation.json comparison. "
                "'modeled_terms_only' = compute+gather+switch vs raw real (real "
                "includes unmodeled per-iter gloo barrier sync); 'with_overhead' "
                "adds the measured o0/o1 sync terms to the sim before comparing.",
        "world": WORLD,
        "compute_fit": {"a_per_rank": gemm.a / WORLD, "b": gemm.b,
                        "measured_ms": {str(n): round(compute_ms[n], 4) for n in compute_ms}},
        "costs": {"gather_ms": {str(n): round(gather_ms[n], 4) for n in gather_ms},
                  "switch_ms_n256": round(switch_ms, 4)},
        "overhead": {"o0_ms_per_iter": {str(n): round(o0[n], 4) for n in o0},
                     "o1_ms_per_event": {str(n): round(o1[n], 4) for n in o1}},
        "summary": {
            "n_configs": len(validations),
            "mean_rel_err_modeled_terms_only": round(st.mean(raw), 4),
            "mean_rel_err_with_overhead": round(st.mean(adj), 4),
            "p95_rel_err_with_overhead": round(sorted(adj)[min(len(adj) - 1, int(len(adj) * 0.95))], 4),
        },
        "rows": validations,
    }
    dest = RUN / "sim_validation_cpu.json"
    dest.write_text(json.dumps(out, indent=2), encoding="utf-8")

    print(f"\n{'policy':17s} {'regime':7s} {'n':>4s} {'K':>3s} {'sim':>8s} {'real':>8s} "
          f"{'terms':>6s} {'full':>6s}  sim(g,sw)  real(g,sw)")
    for v in validations:
        rg = st.mean(v["real_gathers"])
        rs = st.mean(v["real_switches"])
        print(f"{v['policy']:17s} {v['regime']:7s} {v['n']:4d} {v['K']:3d} "
              f"{v['sim_total_ms']:8.1f} {v['real_total_ms']:8.1f} "
              f"{v['rel_err_modeled_terms_only']:6.3f} {v['rel_err_with_overhead']:6.3f}  "
              f"({v['sim_gathers']:3d},{v['sim_switches']:2d})  ({rg:5.1f},{rs:4.1f})")
    print(f"\nmean rel_err modeled-terms-only={out['summary']['mean_rel_err_modeled_terms_only']:.4f} "
          f"with-overhead={out['summary']['mean_rel_err_with_overhead']:.4f} -> {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
