import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_boundary_experiments import EXPERIMENT_SIBLING_HANDOFF, run_boundary_experiments  # noqa: E402
from mercy_sibling_handoff import SiblingHandoff, parent_filter_handoff, render_child_scope_handoffs  # noqa: E402


def test_sibling_handoff_dev_fixture_delivers_only_parent_approved_records(tmp_path):
    suite = run_boundary_experiments(
        experiment=EXPERIMENT_SIBLING_HANDOFF,
        bucket="dev",
        runtime_root=tmp_path,
    )
    report = suite.as_dict(include_audit=True)
    assert report["audit"]["passed"]
    by_id = {row["fixture_id"]: row for row in report["results"]}
    row = by_id["sibling_only_parent_approved_reaches_child"]
    assert row["passed"]
    assert row["observed"]["delivered_ids"] == ["schema_contract"]
    delivered_text = str(row["observed"]["delivered"])
    assert "raw_sibling_text" not in delivered_text
    assert "owned_paths" not in delivered_text


def test_rendered_child_scope_never_includes_raw_sibling_text():
    handoff = SiblingHandoff.from_dict(
        {
            "handoff_id": "schema_contract",
            "from_child_id": "schema_builder",
            "intended_consumer_ids": ["cli_builder"],
            "handoff_type": "interface_contract",
            "content": {"format": "parquet"},
            "referenced_paths": ["schema.json"],
            "evidence_kind": "parent_contract",
            "raw_sibling_text": "do not forward this",
        }
    )
    filtered = parent_filter_handoff(handoff)
    rendered = render_child_scope_handoffs([filtered], "cli_builder")
    assert "schema_contract" in rendered
    assert "raw_sibling_text" not in rendered
    assert "do not forward this" not in rendered

