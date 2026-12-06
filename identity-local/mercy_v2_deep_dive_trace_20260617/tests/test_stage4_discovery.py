import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_stage4_discovery as msd  # noqa: E402


def test_stage4_discovery_ocr_enriches_spreadsheet_spec(monkeypatch, tmp_path):
    workdir = tmp_path / "workspace"
    ref_dir = workdir / "reference"
    ref_dir.mkdir(parents=True)
    image = ref_dir / "sheet.png"
    image.write_bytes(b"fake")

    monkeypatch.setattr(
        msd.mdc,
        "ocr_document",
        lambda path, mime: {
            "status": "ok",
            "text": (
                "MCN Eyecare, P.A.\n"
                "Revenues\n"
                "Patient Fees\n"
                "Refunds to Patients\n"
                "Total Revenues\n"
                "Expenses\n"
                "Bank Service Charge\n"
                "Total Expenses\n"
                "Net Income\n"
            ),
            "warnings": [],
            "engine_used": "ollama_vision",
            "fallback_used": True,
            "page_count": 1,
        },
    )

    out = msd.discover_project_context(
        "Build software that creates a spreadsheet from reference/sheet.png.",
        str(workdir),
        intake_spec={
            "intent": "build",
            "artifact_formats": ["xlsx"],
            "interface_shape": "script",
            "exact_filenames": [],
            "allowed_libs": [],
        },
    )
    assert out["status"] == "ok"
    assert out["spec_updates"]["required_row_labels"] == [
        "Patient Fees",
        "Refunds to Patients",
        "Total Revenues",
        "Bank Service Charge",
        "Total Expenses",
        "Net Income",
    ]
    assert out["spec_updates"]["worksheet_name"] == "Generated Spreadsheet"
    assert out["spec_updates"]["exact_filenames"] == [
        "generated_spreadsheet.xlsx",
        "build_generated_spreadsheet.py",
    ]
    assert "openpyxl" in out["spec_updates"]["allowed_libs"]
    assert "PARENT DISCOVERY PACKET" in out["planner_packet"]
