import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from audit_tools import (  # noqa: E402
    canonical_path_inventory,
    placeholder_scan,
    traceability_report,
    wiring_audit,
)


def test_placeholder_scan_clean_for_canonical_files():
    findings = placeholder_scan()
    assert not findings, f"placeholder findings in canonical files: {findings}"


def test_wiring_audit_passes_on_canonical_bridge():
    report = wiring_audit()
    assert report["passed"], report


def test_traceability_report_has_no_missing_behaviors():
    inventory = canonical_path_inventory()
    assert all(item["exists"] for item in inventory if item["canonical"])
    report = traceability_report()
    assert not report["missing_behaviors"], report
