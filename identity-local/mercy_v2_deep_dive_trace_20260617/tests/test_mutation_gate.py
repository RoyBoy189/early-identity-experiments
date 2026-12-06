"""Tests for the certifier mutation gate (the catches-bugs side of the soundness gate).

Guards: the mutation engine produces valid Python; the strong certifier is sound (0 false-fails),
sensitive (high mutation score), and at least as good as the deliberately-weak control. The full
discrimination (strong > weak) is shown by running mutation_gate.py directly; here we keep it fast.
"""

import ast
import os
import sys

_CERT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "registries", "handouts", "eng_certifiers"))
sys.path.insert(0, _CERT_DIR)

from mutation_engine import generate_mutants  # noqa: E402
import mutation_gate as mg  # noqa: E402
import certify_value_iteration as cvi  # noqa: E402
from input_gen import gen_mdp_inputs  # noqa: E402
from pathlib import Path  # noqa: E402


def test_engine_produces_valid_mutants():
    src = "def f(x):\n    return x + 1 if x > 0 else x - 1\n"
    muts = generate_mutants(src)
    assert len(muts) > 0
    for _mid, msrc in muts:
        ast.parse(msrc)  # every mutant must be valid Python
    assert any(msrc.strip() != src.strip() for _mid, msrc in muts)


def test_strong_certifier_sound_sensitive_and_beats_weak():
    base = Path(mg.REF / "value_iteration_correct.py").read_text(encoding="utf-8")
    inputs = gen_mdp_inputs(seed=1, n=3)
    usable, base_out, _mutants, records = mg.run_mutants(base, mg.vi_equal, inputs, cap=30)
    strong = mg.score(cvi.certify, usable, base_out, records)
    weak = mg.score(mg.weak_certify_vi, usable, base_out, records)

    assert strong["false_fails"] == 0          # sound: never false-fails the correct baseline
    assert strong["broken"] > 0                # some mutants genuinely broke the output
    assert (strong["mutation_score"] or 0) >= 0.9   # sensitive: catches ~all broken mutants
    assert (strong["mutation_score"] or 0) >= (weak["mutation_score"] or 0)  # >= the weak control
