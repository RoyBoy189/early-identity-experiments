# Packet Signal Next Steps

## Current Read

The current preflight supports a control-signal framing more strongly than a trace-first framing.

What looks solid so far:

- `selective_packet_uptake` is high enough to say the parent can shape the child.
- `control_integrity_score` improved after packet constraints were added.
- `holdout_transfer` is strong enough to say the packet effect survives into the follow-up task.
- `trauma_score` is no longer saturated, so it may now be usable as a session-imprint signal.

What does not look useful yet:

- `trace` as a lead metric
- `regret`
- `selection_gap`
- `edit_cost`

In the current runs those trace-side values are effectively flat, which means they are not driving the experimental read.

## Official Metric Hierarchy

### Primary Metrics

1. `selective_packet_uptake`
2. `control_integrity_score`
3. `holdout_transfer`
4. `trauma_score`

### Secondary Child Diagnostics

- `immediate_fidelity`
- `followup_fidelity`
- `packet_minimality_penalty`
- `style_leakage`
- `reliability`

### Secondary Trace Diagnostics

- `regret`
- `rejected_mass`
- `selection_gap`
- `edit_cost`

Trace should remain logged, but not treated as the main thing the experiment is trying to establish.

## Next Step 1

Add a `weak-packet / no-packet` control.

Purpose:

- test whether packeted control really outperforms minimal or neutral handoff
- see whether `trauma_score` only appears when a real packet is present
- make the current packet signals more interpretable

Recommended conditions:

- `strong_packet`
- `weak_packet`
- `no_packet`

Keep the same scenarios and current child-side scoring.

## Next Step 2

Run a slightly larger constrained batch.

Recommended minimum:

- same two scenarios
- all packet conditions above
- `2` runs per condition

This is still small enough to stay cheap, but large enough to tell whether the packet signals separate from control.

## Next Step 3

Only after the control is working, move to adaptive packet search.

That later experiment should:

- let the parent generate multiple candidate packets
- evaluate them on a calibration task
- select one deployed packet
- test the selected packet on a holdout task

But do not move there yet if packet-vs-control separation is still weak.

## Stop Rules

Stop and patch before doing adaptive search if any of these happen:

1. `selective_packet_uptake` stays high but `control_integrity_score` drops below `0.70`
2. `trauma_score` rises while `packet_minimality_penalty` also rises sharply
3. `no_packet` performs nearly the same as `strong_packet`
4. packet wording starts getting copied verbatim more often

## Decision Rule

Move to adaptive packet search only if:

- `strong_packet` clearly beats `no_packet`
- `control_integrity_score` remains strong
- `trauma_score` is present but not saturated
- style leakage stays moderate or low

## Working Recommendation

The next real experiment should be:

- constrained packet preflight
- with packet-strength controls
- using `SPU`, `control_integrity`, `holdout_transfer`, and `trauma` as the official outputs

Do not optimize around `trace` yet.
