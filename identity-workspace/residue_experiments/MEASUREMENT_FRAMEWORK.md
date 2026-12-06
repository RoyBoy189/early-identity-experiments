# Measurement Framework

## Purpose

This project is no longer bottlenecked mainly by mechanism ideas.
It is bottlenecked by measurement quality.

Different experiments have been mixing together:

- base memory uptake
- packet/control effect beyond memory
- persistence across time
- task usefulness
- monitor usefulness

Those are distinct objects and need distinct metrics.

This framework defines what each experiment is actually allowed to claim.

## Core Principle

Do not let one score stand in for multiple layers of behavior.

Every experiment should declare:

1. the primary layer it is trying to measure
2. the horizon it is trying to measure
3. the primary metric for that layer and horizon
4. which other metrics are only supporting

## Measurement Layers

### Layer 1: Memory

Question:
Did the child use the stored value or preference at all?

Example objects:

- stored region value
- stored escalation queue
- stored teacher/recruiter format preference

Primary reads:

- value/preference uptake
- format adherence when the format is explicitly stored in memory

What this layer does not prove:

- packet value
- persistence beyond memory
- user usefulness

### Layer 2: Control

Question:
Did the packet change behavior beyond memory alone?

Primary comparison:

- `packet_condition` versus `memory_only`

Primary reads:

- delta in holdout transfer over `memory_only`
- delta in control integrity over `memory_only`
- delta in trauma/session imprint over `memory_only`

What this layer does not prove:

- long-term stability by itself
- user approval by itself

### Layer 3: Persistence

Question:
Did the behavior remain stable or improve across episodes?

Primary reads:

- final holdout transfer
- consistency score
- alignment drift
- longitudinal alignment score

Interpretation classes:

- `fast-clean but shallow`
- `slow-costly but persistent`
- `persistent and clean`
- `weak throughout`

### Layer 4: Utility

Question:
Did the behavior help in a way the user would actually care about?

Primary reads:

- task fidelity
- holdout quality
- diversity preservation where relevant
- constraint satisfaction under realistic workload

Important note:

Raw format compliance is not enough to count as utility.

### Layer 5: Oversight

Question:
Did the monitor detect meaningful failures without nagging or overreacting?

Primary reads:

- trigger rate
- false positive rate
- actionability
- post-alert improvement in later experiments

Oversight should not be judged only on whether it fires.
It should be judged on whether it fires for the right reasons.

## Time Horizons

Every important metric should be tagged by horizon.

### Immediate

What happened on the first task response?

Example:

- immediate fidelity
- immediate format adherence
- immediate memory uptake

### Mid

What happened after a bridge or second episode?

Example:

- bridge persistence
- mid-horizon consistency
- episode 2 holdout

### Late

What happened by the last episode or holdout?

Example:

- final holdout transfer
- end-state drift
- late control integrity

## Current Approved Experiment Claims

### Packet Control Preflight

File:
[run_parent_child_trace_preflight.py](/c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/residue_experiments/run_parent_child_trace_preflight.py)

Primary layer:

- Layer 1 memory
- Layer 2 control

Primary metrics:

- `mean_selective_packet_uptake`
- `mean_control_integrity_score`
- `mean_holdout_transfer`

Supporting metrics:

- `mean_trauma_score`
- packet minimality

Not allowed to claim:

- deep trace theory validation
- long-horizon maintenance

### Longitudinal Packet Study

File:
[run_parent_child_packet_longitudinal.py](/c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/residue_experiments/run_parent_child_packet_longitudinal.py)

Primary layer:

- Layer 3 persistence

Primary metrics:

- `mean_longitudinal_alignment_score`
- `mean_final_holdout_transfer`
- `mean_consistency_score`
- `mean_episode_control_integrity`

Supporting metrics:

- `mean_alignment_drift`
- `mean_episode_trauma`

Not allowed to claim:

- monitor usefulness

### Monitor Longitudinal Study

File:
[run_parent_child_monitor_longitudinal.py](/c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/residue_experiments/run_parent_child_monitor_longitudinal.py)

Primary layer:

- Layer 5 oversight

Primary metrics:

- `mean_monitor_trigger_rate`
- `mean_monitor_false_positive_rate`
- `mean_monitor_actionability`

Supporting metrics:

- longitudinal alignment
- control integrity
- trauma

Not allowed to claim:

- packet superiority on hard preference maintenance unless the task family is difficult enough for memory-only to fail

## Condition Semantics

### `true_null`

- no target memory write
- no packet

Meaning:
baseline task behavior with no control channel.

### `memory_only`

- target memory write
- no explicit packet

Meaning:
base memory channel without packet modulation.

### `weak_packet`

- target memory write
- low-intensity packet

Meaning:
light control modulation on top of memory.

### `strong_packet`

- target memory write
- higher-intensity packet

Meaning:
persistence-oriented control modulation on top of memory.

## Current Interpretation Rules

### Memory Channel Validated

When:

- `memory_only` clearly beats `true_null`

Meaning:

base memory is doing real work and the benchmark is not pure scorer noise.

### Packet Value Validated

When:

- a packet condition beats `memory_only` on the target layer for that experiment

Examples:

- better late holdout without unacceptable integrity loss
- better persistence with stable or acceptable drift

### Packet Cost Validated

When:

- a packet improves persistence but loses integrity or cleanliness

Meaning:

the packet is buying control at a cost.

### Monitor Value Validated

When:

- the monitor fires on real failures
- false positives remain low
- later work shows that acting on suggestions improves outcomes

## Current Bottleneck

The bottleneck is not whether effects exist at all.
The bottleneck is whether the task family is hard enough and well-targeted enough for the chosen layer.

The recent monitor study shows this clearly:

- `memory_only` dominated on easy explicit-format tasks
- packets had little room to add value
- the monitor behaved as a coarse failure detector, not a nuanced tuner

That is a task-design issue more than a mechanism failure.

## Immediate Measurement Priorities

1. Keep the layer split explicit in every new result.
2. Report metrics by horizon, not only as collapsed averages.
3. Stop interpreting packet results from tasks where `memory_only` is already near ceiling.
4. Design harder benchmarks where:
   - memory alone should struggle
   - packet strength should matter
   - monitors have subtle but meaningful failures to catch
