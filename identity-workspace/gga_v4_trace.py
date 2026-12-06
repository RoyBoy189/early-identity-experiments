#!/usr/bin/env python3
"""
Trace commitment and alignment values step-by-step for a single run.
Goal: understand WHY lean doesn't crystallize on most axes.
"""
import random
from gga_v4 import (
    GGAv4, CPGMetaController, KNOWN_FINGERPRINTS,
    IDENTITY_AXES, _make_target, _norm, _sub, _normalize, _cosine,
)


def trace_run(fingerprint_name="claude_sonnet", dim=16, steps=100, seed=0):
    fingerprint = KNOWN_FINGERPRINTS[fingerprint_name]

    random.seed(seed * 1000)
    target = _make_target(dim, seed=seed)

    gga = GGAv4(dim=dim)
    gga.calibrate(fingerprint)
    meta = CPGMetaController()
    meta.calibrate(fingerprint)

    print(f"Tracing {fingerprint_name}, {steps} steps, seed={seed}")
    print(f"{'step':>4}  ", end="")
    for axis in IDENTITY_AXES:
        print(f"{'commit':>7} {'align':>6} {'type':>5} | ", end="")
    print()
    print("-" * 120)

    for s in range(steps):
        # Snapshot pre-step lean state
        pre_commit = {a: gga.channels[a].lean.commitment for a in IDENTITY_AXES}
        pre_dirs = {a: list(gga.channels[a].lean.direction) for a in IDENTITY_AXES}

        # Decompose target to get per-axis targets
        target_components = gga._decompose_target(target)

        # Pre-step errors for meta
        pre_errors = {}
        for axis in IDENTITY_AXES:
            pre_errors[axis] = _norm(
                _sub(target_components[axis], gga.channels[axis].regime_component)
            )

        # Meta decides and applies
        axis_states = gga.get_per_axis_states()
        actions = meta.select_actions(axis_states)
        meta.apply_actions(gga, actions)

        # Step
        gga.step_toward(target)

        # Post-step: compute what alignment was
        print(f"{s:4d}  ", end="")
        for axis in IDENTITY_AXES:
            ch = gga.channels[axis]
            commit = ch.lean.commitment
            lean_type = ch.lean.lean_type

            # Compute alignment between current step direction and lean direction
            if _norm(ch.lean.direction) > 1e-12 and len(ch.error_history) >= 1:
                # The delta this step was regime_component change
                # We can approximate from error change
                alignment = _cosine(
                    _normalize(ch.lean.direction) if _norm(ch.lean.direction) > 1e-12 else [0]*dim,
                    _normalize(_sub(target_components[axis], ch.regime_component)) if _norm(_sub(target_components[axis], ch.regime_component)) > 1e-12 else [0]*dim
                )
            else:
                alignment = 0.0

            t = lean_type[0].upper() if lean_type != "none" else "."
            print(f"{commit:7.3f} {alignment:6.3f} {t:>5} | ", end="")
        print()

        # Update meta
        post_errors = {}
        for axis in IDENTITY_AXES:
            post_errors[axis] = _norm(
                _sub(target_components[axis], gga.channels[axis].regime_component)
            )
        axis_rewards = meta.compute_axis_rewards(pre_errors, post_errors)
        next_axis_states = gga.get_per_axis_states()
        meta.update_all(axis_states, actions, axis_rewards, next_axis_states)

    # Summary
    print()
    print("Final state:")
    for axis in IDENTITY_AXES:
        ch = gga.channels[axis]
        print(f"  {axis:12s}: commitment={ch.lean.commitment:.3f}  "
              f"type={ch.lean.lean_type:4s}  "
              f"warmup={ch.warmup_steps}  "
              f"accum_rate={ch.lean.accumulation_rate:.3f}  "
              f"threshold={ch.lean.hard_threshold:.3f}  "
              f"error={ch.error_history[-1]:.4f}")


if __name__ == "__main__":
    for fp in ["claude_sonnet", "deepseek_671b", "gemma_27b"]:
        trace_run(fp)
        print("\n" + "=" * 120 + "\n")
