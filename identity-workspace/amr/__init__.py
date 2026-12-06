"""Adaptive Matrix Runtime (AMR) — measurement harness core package.

Modules:
    distutil    process-group launch/init plumbing (nccl on Kaggle, gloo locally)
    trace       JSONL event tracing (one file per rank)
    hockney     alpha/beta communication cost model fitting
    gemmchain   distributed GEMM-chain workload engine (Phase 1 core)
    controllers layout policies: fixed / oracle-static / telemetry-switch / oracle-dynamic
    sim         discrete-event simulator parameterized by measured constants
    results     trace parsing, run summaries, budget ledger
"""

__version__ = "0.1.0"
