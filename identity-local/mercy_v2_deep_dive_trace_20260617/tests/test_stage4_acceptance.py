import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_stage4_acceptance import run_acceptance_suite  # noqa: E402


def test_acceptance_suite_catches_required_and_forbidden_artifact_states(tmp_path):
    workdir = tmp_path / "workspace"
    workdir.mkdir()
    (workdir / "good.py").write_text("print('ok')\n", encoding="utf-8")
    (workdir / "stale.py").write_text("legacy\n", encoding="utf-8")

    result = run_acceptance_suite(
        str(workdir),
        [
            {"id": "required", "type": "required_files_exist", "paths": ["good.py"]},
            {"id": "forbidden", "type": "forbidden_paths_absent", "paths": ["stale.py"]},
            {"id": "contains", "type": "file_contains", "path": "good.py", "substrings": ["print('ok')"]},
        ],
    )
    assert result["status"] == "fail"
    by_id = {item["id"]: item for item in result["checks"]}
    assert by_id["required"]["status"] == "pass"
    assert by_id["forbidden"]["status"] == "fail"
    assert by_id["contains"]["status"] == "pass"
