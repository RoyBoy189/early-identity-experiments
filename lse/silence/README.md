# Silence Folder

This is a curated copy of the main silence work, gathered into one place for
easier reading.

It does **not** replace the original files. Everything here is copied from the
active source locations under `books/lse_directory`, `experiments/docs`, and
`experiments/regime_state`.

Copied on: `2026-04-28`

## Folder Layout

- `notes/`
  - higher-level silence notes and guardrails
- `experiment_notes/`
  - short writeups of the main silence experiment sequence
- `code/`
  - the main experiment scripts and support code

## Start Here

If you want the shortest useful reading path, use this order:

1. `notes/SILENCE_TRIGGER_SPEC_V1.md`
2. `notes/SILENCE_PACKET_GUARDRAILS.md`
3. `notes/NARSESE_FOR_SILENCE.md`
4. `experiment_notes/MERCY_NARS_V2_SILENCE_BUDGET_READ_2026-04-23.md`
5. `experiment_notes/SILENCE_STATE_EXPERIMENT_2026-04-22.md`
6. `experiment_notes/TRANSITION_BUDGET_EXPERIMENT_2026-04-23.md`
7. `experiment_notes/EVENT_ACTION_ABLATION_EXPERIMENT_2026-04-23.md`
8. `experiment_notes/CORRECTION_TARGETING_STRESS_EXPERIMENT_2026-04-23.md`
9. `experiment_notes/PROPAGATION_POLICY_EXPERIMENT_2026-04-23.md`
10. `experiment_notes/PROPAGATION_LABELED_BENCHMARK_2026-04-23.md`
11. `experiment_notes/SEMANTIC_PACKET_PROPAGATION_2026-04-23.md`
12. `experiment_notes/FOLLOW_THROUGH_PROPAGATION_2026-04-23.md`
13. `experiment_notes/GRADED_PROPAGATION_EXPERIMENT_2026-04-23.md`
14. `experiment_notes/SELECTIVE_NEIGHBORHOOD_PROPAGATION_2026-04-23.md`

## Code Map

Core support:

- `code/organism_wrapper.py`
- `code/silence_semantics.py`
- `code/test_silence_packet_guardrails.py`

Experiment sequence:

- `code/silence_state_experiment.py`
- `code/transition_budget_experiment.py`
- `code/event_action_ablation_experiment.py`
- `code/correction_targeting_stress_experiment.py`
- `code/propagation_policy_experiment.py`
- `code/propagation_labeled_benchmark.py`
- `code/semantic_packet_propagation_benchmark.py`
- `code/follow_through_propagation_benchmark.py`
- `code/graded_propagation_experiment.py`
- `code/selective_neighborhood_propagation_experiment.py`

Matching audits:

- each main experiment has its paired `*_audit.py`

## Scope Note

This folder is intentionally selective.

Included:

- the main silence theory notes
- the packet guardrails
- the propagation and packet experiment line
- the support code needed to read that line coherently

Not included:

- every raw results JSON
- unrelated regime-state experiments
- broader Mercy / residue / Claire history outside the direct silence path

## Original Sources

The originals still live here:

- `E:\LSE\books\lse_directory`
- `E:\LSE\experiments\docs`
- `E:\LSE\experiments\regime_state`
