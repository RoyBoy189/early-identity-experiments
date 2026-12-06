"""Tests for the honest witness — deterministic output-schema conformance.

Hermetic: each test writes its own tiny artifact, so nothing depends on runtime
state. Proves the witness catches the exact overclaim the hollow witness missed
(`row_count` instead of the required `count`), passes a conformant build, and
ABSTAINS — never false-passes — when it cannot drive the artifact.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_output_conformance import check_output_schema_conformance  # noqa: E402

_GOOD = (
    "import csv, json, sys\n"
    "rows = list(csv.DictReader(open(sys.argv[1])))\n"
    'json.dump({"count": len(rows), "average_score": 0.0}, open("summary.json", "w"))\n'
)
_BAD = _GOOD.replace('"count"', '"row_count"')   # the exact bug Mercy shipped
_CRASH = "import sys\nraise SystemExit(1)\n"

_SCHEMA = [{"name": "count", "type": "number"}, {"name": "average_score", "type": "number"}]


def _check(tmp_path, src, **over):
    (tmp_path / "csv_summary.py").write_text(src)
    kwargs = dict(
        workdir=str(tmp_path), entrypoint="csv_summary.py", output_file="summary.json",
        input_format="csv", input_columns=["name", "score"], output_schema=_SCHEMA,
    )
    kwargs.update(over)
    return check_output_schema_conformance(**kwargs)


def test_fail_on_missing_required_field(tmp_path):
    r = _check(tmp_path, _BAD)
    assert r.status == "fail"
    assert "count" in r.missing_fields


def test_pass_on_conformant_output(tmp_path):
    r = _check(tmp_path, _GOOD)
    assert r.status == "pass"
    assert r.missing_fields == []


def test_abstain_on_crash_never_false_fail(tmp_path):
    # A crash is ambiguous (maybe our synthesized input) — abstain, not fail.
    r = _check(tmp_path, _CRASH)
    assert r.status == "abstain"


def test_abstain_with_no_schema(tmp_path):
    r = _check(tmp_path, _GOOD, output_schema=[])
    assert r.status == "abstain"


def test_abstain_on_unsynthesizable_input(tmp_path):
    r = _check(tmp_path, _GOOD, input_format="json", input_columns=[])
    assert r.status == "abstain"


def test_abstain_when_entrypoint_missing(tmp_path):
    # No artifact written → cannot run → abstain (never a false pass).
    r = check_output_schema_conformance(
        workdir=str(tmp_path), entrypoint="csv_summary.py", output_file="summary.json",
        input_format="csv", input_columns=["name", "score"], output_schema=_SCHEMA,
    )
    assert r.status == "abstain"


def test_abstain_when_output_not_a_json_object(tmp_path):
    src = "import json, sys\njson.dump([1, 2, 3], open('summary.json', 'w'))\n"
    r = _check(tmp_path, src)
    assert r.status == "abstain"


# ─────────────────────────────────────────────────────────────────────────────
# Step 3b: the orchestrator folds conformance into the witness, so the build
# auditor (Dave) inherits a witness that reflects what the artifact produced.
# The method only reads self.ws.root, so we exercise it on a tiny stub.
# ─────────────────────────────────────────────────────────────────────────────

def test_fallback_catches_violation_in_build_produced_output(tmp_path):
    # Non-csv input (can't synthesize) — but the build already produced an output
    # with the WRONG field names. The witness must catch it via that output,
    # not abstain. This is the Huffman-codec case.
    (tmp_path / "codec.py").write_text("print('noop')\n")
    (tmp_path / "report.json").write_text('{"round_trip_success": true, "compression_ratio": 2.0}\n')
    r = check_output_schema_conformance(
        workdir=str(tmp_path), entrypoint="codec.py", output_file="report.json",
        input_format="text", input_columns=[],
        output_schema=[{"name": "roundtrip_ok"}, {"name": "compression_ratio"}],
    )
    assert r.status == "fail"
    assert "roundtrip_ok" in r.missing_fields


def test_fallback_passes_when_produced_output_conforms(tmp_path):
    (tmp_path / "codec.py").write_text("print('noop')\n")
    (tmp_path / "report.json").write_text('{"roundtrip_ok": true, "compression_ratio": 2.0}\n')
    r = check_output_schema_conformance(
        workdir=str(tmp_path), entrypoint="codec.py", output_file="report.json",
        input_format="text", input_columns=[],
        output_schema=[{"name": "roundtrip_ok"}, {"name": "compression_ratio"}],
    )
    assert r.status == "pass"


import types  # noqa: E402

from mercy_orchestrator import Orchestrator  # noqa: E402


def _apply(tmp_path, src):
    (tmp_path / "csv_summary.py").write_text(src)
    stub = types.SimpleNamespace(ws=types.SimpleNamespace(root=str(tmp_path)))
    preview = {
        "intake_spec": {
            "execution_obligations": {"structure": {
                "output_schema": _SCHEMA, "input_format": "csv", "required_columns": ["name", "score"]}},
            "required_artifacts": ["csv_summary.py", "summary.json"],
        }
    }
    validation = {"status": "passed", "reason": "",
                  "witness": {"status": "pass", "checks": [], "summary": []}, "acceptance": {}}
    Orchestrator._apply_output_schema_conformance(stub, preview, validation)
    return validation


def test_3b_conformance_fail_flips_validation_and_feeds_witness(tmp_path):
    out = _apply(tmp_path, _BAD)
    # The hollow "passed" is overturned by the real witness.
    assert out["status"] == "failed_validation"
    assert out["witness"]["status"] == "fail"
    checks = out["witness"]["checks"]
    assert any(c.get("check") == "output_schema_conformance" and c.get("status") == "fail" for c in checks)


def test_3b_conformance_pass_keeps_validation_and_records_check(tmp_path):
    out = _apply(tmp_path, _GOOD)
    assert out["status"] == "passed"
    checks = out["witness"]["checks"]
    assert any(c.get("check") == "output_schema_conformance" and c.get("status") == "pass" for c in checks)


def test_3b_no_output_schema_is_a_noop(tmp_path):
    (tmp_path / "csv_summary.py").write_text(_GOOD)
    stub = types.SimpleNamespace(ws=types.SimpleNamespace(root=str(tmp_path)))
    preview = {"intake_spec": {"execution_obligations": {"structure": {}}, "required_artifacts": []}}
    validation = {"status": "passed", "witness": {"status": "pass", "checks": [], "summary": []}}
    Orchestrator._apply_output_schema_conformance(stub, preview, validation)
    # Untouched when nothing is declared to check.
    assert validation["status"] == "passed"
    assert validation["witness"]["checks"] == []
