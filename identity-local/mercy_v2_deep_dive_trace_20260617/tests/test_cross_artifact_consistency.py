"""Track 2a (2026-06-12): cross-artifact consistency verifier.

Born from Roy's depth audit of the physics handout run: the produced schema
document's integrator enum excluded `explicit_euler` while the produced pilot
matrix used it (and the computation catalog contradicted its own taxonomy's
small-n rule). A deterministic check that produced data conforms to the
build's own produced schema documents would have caught both cold.

Guardrail expectations under test: derived-only (no enums -> no checks),
undefined-stays-real (prose-shaped values skipped, never failed), auditable
(failures carry file, field, value, enum, and source doc).
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_cross_artifact import (  # noqa: E402
    check_cross_artifact_consistency,
    extract_enum_fields,
)

SCHEMA_MD = """# Run-matrix schema

Fields:

```json
{
  "run_id": "string",
  "integrator": "leapfrog|rk4|euler_symplectic|rk45_adaptive",
  "step_size": 0.0,
  "expected_drift_class": "bounded_oscillation|secular_drift|blowup",
  "seed_rule": "scenario_id|replicate_index",
  "rationale": "string",
  "nominal_coverage": 0.9
}
```
"""


def test_extract_enum_fields_pulls_pipe_enums_only():
    enums = extract_enum_fields(SCHEMA_MD)
    assert enums["integrator"] == ["leapfrog", "rk4", "euler_symplectic", "rk45_adaptive"]
    assert enums["expected_drift_class"] == ["bounded_oscillation", "secular_drift", "blowup"]
    # "string" placeholders and numbers are not enums
    assert "run_id" not in enums
    assert "rationale" not in enums
    assert "nominal_coverage" not in enums


def test_extract_ignores_text_outside_code_fences():
    md = 'Prose mentioning "integrator": "a|b" outside any fence.'
    assert extract_enum_fields(md) == {}


def test_audit_case_explicit_euler_vs_enum_fails(tmp_path):
    # THE regression case from docs/AUDIT_ROY_2026-06-12.md: the control arm
    # uses explicit_euler, the produced schema enum forbids it.
    (tmp_path / "run_matrix_schema.md").write_text(SCHEMA_MD, encoding="utf-8")
    rows = [
        '{"run_id": "r1", "integrator": "leapfrog", "expected_drift_class": "bounded_oscillation"}',
        '{"run_id": "r2", "integrator": "explicit_euler", "expected_drift_class": "blowup"}',
    ]
    (tmp_path / "pilot_run_matrix.jsonl").write_text("\n".join(rows), encoding="utf-8")
    checks = check_cross_artifact_consistency(
        str(tmp_path), ["run_matrix_schema.md", "pilot_run_matrix.jsonl"])
    failed = [c for c in checks if c["status"] == "fail"]
    assert len(failed) == 1
    fail = failed[0]
    assert fail["id"] == "cross_artifact::pilot_run_matrix.jsonl::integrator"
    assert "explicit_euler" in fail["error"]
    assert fail["declared_enum"] == ["leapfrog", "rk4", "euler_symplectic", "rk45_adaptive"]
    assert fail["source_doc"] == "run_matrix_schema.md"


def test_conforming_rows_pass_with_checked_fields(tmp_path):
    (tmp_path / "schema.md").write_text(SCHEMA_MD, encoding="utf-8")
    rows = [
        '{"integrator": "rk4", "expected_drift_class": "secular_drift"}',
        '{"integrator": "leapfrog", "expected_drift_class": "bounded_oscillation"}',
    ]
    (tmp_path / "matrix.jsonl").write_text("\n".join(rows), encoding="utf-8")
    checks = check_cross_artifact_consistency(str(tmp_path), ["schema.md", "matrix.jsonl"])
    assert [c["status"] for c in checks] == ["pass"]
    assert set(checks[0]["checked_fields"]) == {"integrator", "expected_drift_class"}


def test_no_enums_or_no_data_is_a_noop(tmp_path):
    (tmp_path / "notes.md").write_text("no code blocks here", encoding="utf-8")
    (tmp_path / "data.jsonl").write_text('{"a": 1}', encoding="utf-8")
    assert check_cross_artifact_consistency(str(tmp_path), ["notes.md", "data.jsonl"]) == []
    (tmp_path / "schema2.md").write_text(SCHEMA_MD, encoding="utf-8")
    assert check_cross_artifact_consistency(str(tmp_path), ["schema2.md"]) == []


def test_prose_shaped_values_are_skipped_not_failed(tmp_path):
    # undefined stays real: a value that does not look like an enum literal
    # is outside the check's competence.
    (tmp_path / "schema.md").write_text(SCHEMA_MD, encoding="utf-8")
    rows = ['{"integrator": "rk4", "seed_rule": "base seed plus replicate index"}']
    (tmp_path / "matrix.jsonl").write_text("\n".join(rows), encoding="utf-8")
    checks = check_cross_artifact_consistency(str(tmp_path), ["schema.md", "matrix.jsonl"])
    assert all(c["status"] == "pass" for c in checks)


def test_non_string_values_are_skipped(tmp_path):
    (tmp_path / "schema.md").write_text(SCHEMA_MD, encoding="utf-8")
    rows = ['{"integrator": "rk4", "expected_drift_class": null, "step_size": 0.01}']
    (tmp_path / "matrix.jsonl").write_text("\n".join(rows), encoding="utf-8")
    checks = check_cross_artifact_consistency(str(tmp_path), ["schema.md", "matrix.jsonl"])
    assert all(c["status"] == "pass" for c in checks)


def test_csv_column_membership(tmp_path):
    md = '```json\n{"regime": "deep_sat|approach|critical_band|beyond|deep_unsat"}\n```'
    (tmp_path / "taxonomy.md").write_text(md, encoding="utf-8")
    (tmp_path / "catalog.csv").write_text(
        "instance_id,regime\ni1,deep_sat\ni2,critical_bandit\n", encoding="utf-8")
    checks = check_cross_artifact_consistency(str(tmp_path), ["taxonomy.md", "catalog.csv"])
    failed = [c for c in checks if c["status"] == "fail"]
    assert len(failed) == 1
    assert failed[0]["id"] == "cross_artifact::catalog.csv::regime"
    assert "critical_bandit" in failed[0]["error"]


_PHYSICS_RUN_DIR = os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "experiments", "out", "handout_runs", "physics"))


@pytest.mark.skipif(not os.path.isdir(_PHYSICS_RUN_DIR),
                    reason="preserved physics run artifacts exist on this machine only")
def test_acceptance_gate_flags_preserved_physics_run_cold():
    # The acceptance gate from the plan: run read-only against the PRESERVED
    # physics artifacts — the verifier must flag the explicit_euler-vs-enum
    # contradiction Roy's audit caught by hand.
    deliverables = [
        name for name in os.listdir(_PHYSICS_RUN_DIR)
        if name.lower().endswith((".md", ".jsonl", ".csv"))
    ]
    checks = check_cross_artifact_consistency(_PHYSICS_RUN_DIR, deliverables)
    integrator_fails = [
        c for c in checks
        if c["status"] == "fail" and c["id"].endswith("::integrator")
        and "explicit_euler" in c["error"]
    ]
    assert integrator_fails, f"expected the audit's explicit_euler contradiction; got {checks}"


ALLOWED_VALUES_MD = """# Schema field definitions

### `misspec_class`
- **Type**: Enum String
- **Allowed Values**: `tail_mismatch`, `dependence_ignored`, `variance_structure`
- **Description**: the misspecification class.

### `rationale`
- **Type**: String
- **Description**: free text, not an enum.
"""


def test_extract_allowed_values_definition_style():
    # The style the FIRST live documents build actually produced (### heading
    # + "Allowed Values:" line) — the fenced-pipe extractor no-op'd on it.
    enums = extract_enum_fields(ALLOWED_VALUES_MD)
    assert enums == {"misspec_class": [
        "tail_mismatch", "dependence_ignored", "variance_structure"]}


def test_extract_inline_bullet_allowed_values():
    # Third live format (chaos-ML run, 2026-06-12): inline bullet definitions.
    md = (
        "- `system_id`: A unique string identifier.\n"
        "- `family`: The family. Allowed values: `logistic`, `henon`, `linear`.\n"
        "- `lyapunov_sign`: Sign. Allowed values: `negative`, `zero`, `positive`.\n"
    )
    enums = extract_enum_fields(md)
    assert enums == {
        "family": ["logistic", "henon", "linear"],
        "lyapunov_sign": ["negative", "zero", "positive"],
    }


def test_extract_inline_one_of_idiom():
    # 4th enum idiom found by the live computation_v2 run: "One of `a`, `b`"
    # instead of "Allowed values: ...". The verifier had no-op'd (conservative)
    # and so never validated the 24 regime values against the schema.
    md = ("- `regime`: One of `deep_sat`, `approach`, `critical_band`, `beyond`, "
          "`deep_unsat` indicating the hardness regime.\n")
    enums = extract_enum_fields(md)
    assert enums == {"regime": ["deep_sat", "approach", "critical_band", "beyond", "deep_unsat"]}


def test_allowed_values_violation_fails(tmp_path):
    (tmp_path / "schema.md").write_text(ALLOWED_VALUES_MD, encoding="utf-8")
    (tmp_path / "catalog.jsonl").write_text(
        '{"misspec_class": "tail_mismatch"}\n{"misspec_class": "fat_tails"}',
        encoding="utf-8")
    checks = check_cross_artifact_consistency(str(tmp_path), ["schema.md", "catalog.jsonl"])
    failed = [c for c in checks if c["status"] == "fail"]
    assert len(failed) == 1
    assert "fat_tails" in failed[0]["error"]


def test_live_validation_bundle_runs_cross_artifact(tmp_path):
    # Track 2a LIVE wiring: run_validation_bundle derives deliverables from
    # the documents scaffold's verify_document:: checks and appends
    # cross-artifact results; a violation flips the bundle to fail.
    from mercy_stage4_validation import run_validation_bundle
    workdir = tmp_path / "workspace"
    workdir.mkdir()
    (workdir / "schema.md").write_text(SCHEMA_MD, encoding="utf-8")
    (workdir / "matrix.jsonl").write_text(
        '{"integrator": "explicit_euler"}', encoding="utf-8")
    checks = [
        {"id": "verify_document::schema.md", "argv": ["python", "-c", "print(1)"],
         "cwd": ".", "timeout_sec": 30, "required_artifacts": ["schema.md"]},
        {"id": "verify_document::matrix.jsonl", "argv": ["python", "-c", "print(1)"],
         "cwd": ".", "timeout_sec": 30, "required_artifacts": ["matrix.jsonl"]},
    ]
    bundle = run_validation_bundle(str(workdir), checks, [])
    ids = [c["id"] for c in bundle["witness"]["checks"]]
    assert "cross_artifact::matrix.jsonl::integrator" in ids
    assert bundle["witness"]["status"] == "fail"
    assert bundle["status"] == "fail"


def test_wired_into_class_verifiers(tmp_path):
    # The verdict-layer wiring: run_class_verifier on a documents-shaped
    # contract surfaces cross_artifact checks alongside the per-file shapes,
    # and a violation flips the overall verifier status to fail.
    from mercy_class_verifiers import run_class_verifier
    (tmp_path / "schema.md").write_text(SCHEMA_MD, encoding="utf-8")
    (tmp_path / "matrix.jsonl").write_text(
        '{"integrator": "explicit_euler"}', encoding="utf-8")
    contract = {
        "task_class": "research_delivery",
        "interface_shape": "documents",
        "deliverables": ["schema.md", "matrix.jsonl"],
        "required_artifacts": ["schema.md", "matrix.jsonl"],
    }
    verdict = run_class_verifier(str(tmp_path), contract)
    ids = [c["id"] for c in verdict["checks"]]
    assert "cross_artifact::matrix.jsonl::integrator" in ids
    assert verdict["status"] == "fail"
