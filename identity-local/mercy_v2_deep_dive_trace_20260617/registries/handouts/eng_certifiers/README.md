# Certifiers + mutation gate (the "catches-bugs" side of the certifier soundness gate)

A **certifier** is a deterministic, model-free check that an output satisfies the spec's defining
conditions — NOT an LLM judge and NOT stored gold (certifying-algorithms style). See
`../../../docs/DELIVERABLE_CORRECTNESS_CHECK_UNDERSTANDING.md`.

## Files
- `certify_value_iteration.py` — Bellman fixed-point + terminal-0 + greedy policy + lexicographic
  tie-break. `certify(request, response) -> (ok, reason)`. No answer is stored.
- `certify_topo_scheduler.py` — permutation + every edge respected + greedy-lex step (order branch);
  unschedulable-set match (cycle branch, a small re-solve).
- `mutation_engine.py` — stdlib-`ast` first-order source mutators (operator/comparison/boolean
  swaps, `not` removal, integer ±1).
- `input_gen.py` — seeded, deterministic MDP / graph generators.
- `mutation_gate.py` — runs each task: mutate the known-correct reference, run mutants on a seeded
  input set, mark a mutant broken iff its output diverges from the baseline (unique-correct-output
  assumption), and measure whether the certifier catches the broken ones. A deliberately-weak
  certifier is scored alongside as a discrimination control.

## Run
    python registries/handouts/eng_certifiers/mutation_gate.py
Writes `experiments/out/certifier_mutation_gate/mutation_gate_results.json` (gitignored).
Tests: `pytest tests/test_mutation_gate.py`.

## Result (2026-06-14)
| task | strong certifier | weak control | false-fails |
|---|---|---|---|
| value_iteration | **1.0 (8/8)** | 0.875 (7/8) | 0 |
| topo_scheduler | **1.0 (15/15)** | 0.333 (5/15) | 0 |

Both certifiers are **sound** (0 false-fails on the correct baseline) and **fully sensitive** (kill
every broken mutant), and both **beat their weak control** — so the gate measures certifier strength,
not noise. The gate also did its job mid-build: it surfaced a real **blind spot** in the VI certifier
(it verified the policy was optimal but not the spec's lexicographic tie-break — a mutant produced a
non-lex-but-optimal policy and survived). Closing that (adding the lex-min check) kept soundness
(0 false-fails) and killed the survivor. This is the catches-bugs side of the certifier gate; the
known-correct/human side is the next piece.
