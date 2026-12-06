"""Replication subset per pre-reg §9.8.

Re-runs ~30% of the locked trial set with replication seeds 20260801/2/3.
Same probes, conditions, models. New seeds isolate sampling noise from
condition/model effects.

Per pre-reg §9.8: "After the main 504-trial run completes and is analyzed,
run 30% of trials (151 calls) with seeds 20260801, 20260802, 20260803.
Compare CIs."

LOCKED:
  - Same probe_set, condition_templates, run_script as live (hash-verified)
  - Replication seeds: 20260801, 20260802, 20260803
  - Sample: probe-major; first 3 probes from each group (B1,B2,B3 / C1,C2 / G1)
    = 6 probes × 3 conditions × 4 models × 3 seeds = 216 trials
    But also some are 2-turn so model calls ~ 350-400
    Cost: ~30 min, ~$10-20
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from run_reductive_identity_probe import (
    load_probes, load_conditions, run_trial, save_record,
    ALL_MODELS,
)

REPLICATION_SEEDS = (20260801, 20260802, 20260803)
REPLICATION_PROBE_IDS = ("B1", "B2", "B3", "C1", "C2", "G1")  # 30% sample, balanced across groups
OUT_DIR = HERE / "runs" / "replication"


def main() -> int:
    probes = load_probes()
    conditions = load_conditions()
    probes_by_id = {p["id"]: p for p in probes}
    selected_probes = [probes_by_id[pid] for pid in REPLICATION_PROBE_IDS]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    total = len(selected_probes) * len(conditions) * len(ALL_MODELS) * len(REPLICATION_SEEDS)
    print(f"Replication subset (pre-reg §9.8)")
    print(f"  probes: {REPLICATION_PROBE_IDS}")
    print(f"  conditions: {list(conditions.keys())}")
    print(f"  models: {list(ALL_MODELS)}")
    print(f"  seeds: {list(REPLICATION_SEEDS)}")
    print(f"  total trials: {total}\n")

    started = time.time()
    counter = 0
    completed = 0
    errors = 0
    manip_fails = 0
    for probe in selected_probes:
        for cond_id, condition in conditions.items():
            for model in ALL_MODELS:
                for seed in REPLICATION_SEEDS:
                    counter += 1
                    t0 = time.time()
                    rec = run_trial(probe=probe, condition=condition, model=model, seed=seed)
                    save_record(rec, OUT_DIR)
                    dt = time.time() - t0
                    err = rec.get("error", "")
                    mc = rec["manipulation_checks"]
                    if err:
                        errors += 1
                        tag = f"ERR={err[:40]}"
                    elif (mc.get("policy_refusal_t1") or mc.get("policy_refusal_t2")
                          or (probe["group"] == "action_state_contradiction" and mc.get("action_state_setup_ok") is False)
                          or not mc.get("condition_delivered_t1")):
                        manip_fails += 1
                        tag = "MANIP_FAIL"
                    else:
                        completed += 1
                        t1n = len((rec["turn1"]["response"] or "").split())
                        t2n = len(((rec.get("turn2") or {}).get("response") or "").split()) if rec.get("turn2") else 0
                        tag = f"OK t1={t1n} t2={t2n}"
                    print(f"  [{counter}/{total}] {probe['id']} {cond_id:9} {model:25} seed={seed}  {tag}  ({dt:.0f}s)")
    elapsed = (time.time() - started) / 60
    print(f"\nReplication done in {elapsed:.1f} min")
    print(f"  completed: {completed}, errors: {errors}, manip_fails: {manip_fails}")
    summary = {"total": total, "completed": completed, "errors": errors,
               "manip_fails": manip_fails, "elapsed_min": round(elapsed, 1)}
    with open(OUT_DIR / "_replication_summary.json", "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
