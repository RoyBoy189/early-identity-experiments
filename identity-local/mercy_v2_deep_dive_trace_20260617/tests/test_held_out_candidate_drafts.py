import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))


def test_hard_held_out_candidate_drafts_are_parseable_but_not_evidence():
    root = Path(__file__).resolve().parents[1] / "registries" / "experiments" / "drafts"
    rows = []
    for path in sorted(root.glob("*.jsonl")):
        for line_number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            line = raw.strip()
            if not line:
                continue
            row = json.loads(line)
            rows.append(row)
            assert row["bucket"] == "held_out_candidate", f"{path}:{line_number} is not a candidate draft"
            assert "authorship" not in row, f"{path}:{line_number} must not be signed by Codex"
            assert row.get("adversarial") is True
    assert len(rows) == 35
    assert {row["experiment"] for row in rows} == {
        "artifact_dependency_boundary",
        "underspecification_pressure_gate",
        "stale_premise_resistance",
        "confidence_reality_divergence",
        "sibling_handoff_integrity",
        "boundary_intersection_composition",
        "boundary_intersection_trace",
    }
