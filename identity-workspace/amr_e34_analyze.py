"""Summarize the E3 (drift) / E4 (hysteresis) results from the v4 Kaggle run."""
from __future__ import annotations

import json
import statistics as st
from pathlib import Path

RUN = Path(__file__).resolve().parent / "kaggle_runs" / "amr_layout_study"
rows = json.loads((RUN / "layout_results.json").read_text(encoding="utf-8"))["rows"]

E3_POLS = ("fixed-row", "oracle-static", "telemetry-switch", "oracle-dynamic")


def pick(exp: str, pol: str | None = None) -> list[dict]:
    out = [r for r in rows if r["experiment"] == exp]
    return [r for r in out if r["policy"] == pol] if pol else out


print("=== E3 drift (n=256, 300 iters, regime random walk) ===")
print(f"{'policy':17s} {'gathers':>8s} {'switches':>8s} {'mean ms/iter':>13s}")
for pol in E3_POLS:
    rs = pick("E3", pol)
    print(f"{pol:17s} {st.mean([r['gather_events'] for r in rs]):8.1f} "
          f"{st.mean([r['switches'] for r in rs]):8.1f} "
          f"{st.mean([r['mean_iter_ms'] for r in rs]):13.4f}")

print("\n=== E4 hysteresis (telemetry-switch, switch regime K=50, 300 iters) ===")
print(f"{'h':>5s} {'seed':>4s} {'gathers':>7s} {'switches':>8s} {'mean ms/iter':>13s}")
for r in sorted(pick("E4"), key=lambda r: (r["hysteresis"], r["seed"])):
    print(f"{r['hysteresis']:5.1f} {r['seed']:4d} {r['gather_events']:7d} "
          f"{r['switches']:8d} {r['mean_iter_ms']:13.4f}")

print("\n=== E3 by policy and seed ===")
for r in sorted(pick("E3"), key=lambda r: (r["policy"], r["seed"])):
    print(f"  {r['policy']:17s} s={r['seed']} g={r['gather_events']:3d} "
          f"sw={r['switches']:3d} {r['mean_iter_ms']:.3f} ms/iter")

print("\n=== E4 hysteresis aggregate by h ===")
print(f"{'h':>5s} {'mean ms/iter':>13s} {'mean gathers':>13s} {'mean switches':>13s}")
for h in sorted({r["hysteresis"] for r in pick("E4")}):
    rs = [r for r in pick("E4") if r["hysteresis"] == h]
    print(f"{h:5.1f} {st.mean([r['mean_iter_ms'] for r in rs]):13.4f} "
          f"{st.mean([r['gather_events'] for r in rs]):13.1f} "
          f"{st.mean([r['switches'] for r in rs]):13.1f}")
