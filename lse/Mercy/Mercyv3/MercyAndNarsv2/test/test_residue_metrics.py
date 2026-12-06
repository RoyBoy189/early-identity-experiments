"""
Tests for residue metrics.
"""

from residue_metrics import compute_residue, ResidueAccumulator


def test_residue_low_when_selected_is_best():
    utilities = [0.2, 0.8, 0.5]
    selected_idx = 1
    residue = compute_residue(utilities, selected_idx)
    assert residue.regret == 0.0
    assert residue.suppressed_best == 0
    assert residue.rejected_mass < 0.7


def test_residue_high_when_selected_is_not_best():
    utilities = [0.9, 0.3, 0.4]
    selected_idx = 1
    residue = compute_residue(utilities, selected_idx)
    assert residue.regret > 0.0
    assert residue.suppressed_best == 1


def test_residue_rejected_mass_with_gates():
    utilities = [0.5, 0.4, 0.3]
    selected_idx = 0
    gates = [0.1, 0.45, 0.45]
    residue = compute_residue(utilities, selected_idx, gates=gates)
    assert residue.rejected_mass > 0.5


def test_residue_accumulator_updates():
    acc = ResidueAccumulator(decay=0.5)
    t1 = compute_residue([0.1, 0.2], 1)
    acc.update(t1)
    assert acc.regret_ema >= 0.0
    t2 = compute_residue([0.9, 0.1], 1)
    acc.update(t2)
    assert acc.regret_ema >= 0.0
