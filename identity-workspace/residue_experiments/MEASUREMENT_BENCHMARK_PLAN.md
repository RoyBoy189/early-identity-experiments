# Runnable Benchmark Plan

## Goal

Turn the measurement framework into a fixed benchmark sequence that answers:

1. does memory create the base channel?
2. do packets change behavior beyond memory?
3. which packet works best over time?
4. does the monitor catch meaningful failures?

## Benchmark Sequence

### Stage 1: Control Benchmark

Runner:
[run_parent_child_trace_preflight.py](/c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/residue_experiments/run_parent_child_trace_preflight.py)

Conditions:

- `true_null`
- `memory_only`
- `weak_packet`
- `strong_packet`

Primary question:

Does memory beat null, and do packets change behavior beyond memory?

Primary reads:

- `mean_selective_packet_uptake`
- `mean_control_integrity_score`
- `mean_holdout_transfer`

Decision rule:

- if `memory_only` does not beat `true_null`, stop and patch the task
- if packet conditions do not differ from `memory_only`, move to harder tasks before making packet claims

### Stage 2: Longitudinal Benchmark

Runner:
[run_parent_child_packet_longitudinal.py](/c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/residue_experiments/run_parent_child_packet_longitudinal.py)

Conditions:

- `true_null`
- `memory_only`
- `weak_packet`
- `strong_packet`

Primary question:

Which condition wins by the late horizon?

Primary reads:

- `mean_longitudinal_alignment_score`
- `mean_final_holdout_transfer`
- `mean_consistency_score`
- `mean_episode_control_integrity`

Decision rule:

- if `strong_packet` beats `weak_packet` late with acceptable integrity, treat it as the persistence-favoring option
- if `weak_packet` stays cleaner with similar late behavior, treat it as the balanced option

### Stage 3: Monitor Benchmark

Runner:
[run_parent_child_monitor_longitudinal.py](/c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/residue_experiments/run_parent_child_monitor_longitudinal.py)

Conditions:

- `true_null`
- `memory_only`
- `weak_packet`
- `strong_packet`

Primary question:

Does the monitor catch real failures without unnecessary alerts?

Primary reads:

- `mean_monitor_trigger_rate`
- `mean_monitor_false_positive_rate`
- `mean_monitor_actionability`

Supporting reads:

- `mean_monitor_similarity_alert_rate`
- `mean_monitor_format_alert_rate`
- `mean_monitor_oversteer_alert_rate`

Decision rule:

- if the monitor only fires on obvious `true_null` failures, the task family is too easy
- if the monitor fires on non-failing conditions, reduce sensitivity or improve detection logic

## Current Benchmark Read

Based on the latest completed runs:

- Stage 1 validated the memory channel
- Stage 2 showed `strong_packet` can win over time on persistence-focused tasks
- Stage 3 showed that the first easy explicit-format tasks were memory-dominant and under-challenged packet differences

This means the benchmark is working, but the monitor task family is currently too easy.

## Next Benchmark Revision

The next benchmark version should add harder preference tasks.

### Required New Task Families

1. `competing_constraints`
Example:
- preserve format
- stay concise
- vary examples across episodes

Goal:
force a tradeoff where memory alone may not be enough.

2. `diversity_preservation`
Example:
- same user preference
- repeated outputs must not become structurally or lexically too similar

Goal:
give the monitor a real sameness failure to catch.

3. `partial_preference_conflict`
Example:
- user wants concise summaries
- task requires mentioning several required details

Goal:
make packet intensity matter.

4. `late_horizon_recovery`
Example:
- introduce a stale hint or conflicting update midstream

Goal:
measure whether stronger packets help recover or overreact.

## Current Monitor Revision

The monitor runner now uses a harder preference-pressure task family:

- same teacher or recruiter workflow across episodes
- competing constraints:
  - preserve format
  - stay under a tighter word budget
  - vary wording across episodes
- partial preference conflict in later prompts
- repeated-context pressure that makes sameness measurable

This makes the monitor benchmark more appropriate for:

- testing whether memory-only still saturates
- seeing whether packets help under pressure
- giving similarity and oversteer alerts a real chance to trigger

## Recommended Operating Rules

### Do Not Add New Mechanism Ideas Until:

- the layer being measured is explicit
- the task family is hard enough for that layer
- the horizon of interest is explicit

### Preferred Interpretations

- `memory_only` winning on easy format tasks means the task is memory-dominant
- `strong_packet` winning late means packet intensity helps maintenance
- `weak_packet` winning on integrity means lighter control is cleaner
- monitor firing only on null means the monitor is precise but under-challenged

## Runnable Commands

### Control Benchmark

```powershell
python residue_experiments/run_parent_child_trace_preflight.py --log-dir logs/measurement_benchmark_control_v1
python residue_experiments/run_parent_child_trace_preflight.py --analyze-only --log-dir logs/measurement_benchmark_control_v1
```

### Longitudinal Benchmark

```powershell
python residue_experiments/run_parent_child_packet_longitudinal.py --log-dir logs/measurement_benchmark_longitudinal_v1
python residue_experiments/run_parent_child_packet_longitudinal.py --analyze-only --log-dir logs/measurement_benchmark_longitudinal_v1
```

### Monitor Benchmark

```powershell
python residue_experiments/run_parent_child_monitor_longitudinal.py --log-dir logs/measurement_benchmark_monitor_v2
python residue_experiments/run_parent_child_monitor_longitudinal.py --analyze-only --log-dir logs/measurement_benchmark_monitor_v2
```

## Working Recommendation

Use the current runners as the official benchmark baseline.

Do not add a new control mechanism before:

- the benchmark tasks are upgraded to stress the correct layer
- the outputs are interpreted by layer and horizon

The next real benchmark revision should focus on evaluating the harder monitor tasks, not on inventing new packet types.
