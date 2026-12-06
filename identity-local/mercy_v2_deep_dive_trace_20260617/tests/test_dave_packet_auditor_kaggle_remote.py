import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from kaggle_dave_packet_auditor_kernel_entry import _copy_latest_results  # noqa: E402
from run_dave_packet_auditor_kaggle_remote import (  # noqa: E402
    RemoteKernelConfig,
    build_kaggle_bundle,
    download_kernel_output,
)


def _remote_config(tmp_path: Path) -> RemoteKernelConfig:
    strong = tmp_path / "strong_baseline.json"
    strong.write_text(json.dumps({"results": {"gemma4:31b-cloud": {"overall_recall": 1.0}}}), encoding="utf-8")
    return RemoteKernelConfig(
        kernel_ref="roypowell/dave-packet-auditor-bakeoff-held-out",
        kernel_title="Dave Packet Auditor Bakeoff Held Out",
        bucket="held_out",
        hf_model="Qwen/Qwen2.5-Coder-7B-Instruct",
        model_alias="qwen2.5-coder:7b",
        strong_baseline_model="gemma4:31b-cloud",
        builder_model="qwen3-coder:480b-cloud",
        backend_label="huggingface",
        max_new_tokens=900,
        load_in_4bit=True,
        accelerator="NvidiaTeslaT4",
        timeout_sec=7200,
        is_private=True,
        strong_baseline_path=strong,
    )


def test_build_kaggle_bundle_writes_metadata_and_config(tmp_path):
    bundle_root = tmp_path / "bundle"
    info = build_kaggle_bundle(_remote_config(tmp_path), bundle_root=bundle_root)

    metadata = json.loads((bundle_root / "kernel-metadata.json").read_text(encoding="utf-8"))
    run_config = json.loads((bundle_root / "mercy_v2" / "kaggle_run_config.json").read_text(encoding="utf-8"))
    run_kernel = (bundle_root / "run_kernel.py").read_text(encoding="utf-8")

    assert info["kernel_ref"] == "roypowell/dave-packet-auditor-bakeoff-held-out"
    assert metadata["id"] == "roypowell/dave-packet-auditor-bakeoff-held-out"
    assert metadata["code_file"] == "run_kernel.py"
    assert metadata["enable_gpu"] == "true"
    assert (bundle_root / "run_kernel.py").exists()
    assert (bundle_root / "mercy_v2" / "run_dave_packet_auditor_bakeoff_kaggle.py").exists()
    assert "--strong-baseline-json" in run_config["argv"]
    assert (bundle_root / "mercy_v2" / "inputs" / "strong_baseline.json").exists()
    assert "kaggle_dave_packet_auditor_kernel_entry" in run_kernel
    assert "strong_baseline.json" in run_kernel


def test_copy_latest_results_exports_top_level_artifacts(tmp_path):
    out_dir = tmp_path / "mercy_v2" / "experiments" / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "dave_packet_auditor_kaggle_held_out_20260603_010101.json"
    md_path = out_dir / "dave_packet_auditor_kaggle_held_out_20260603_010101.md"
    json_path.write_text('{"admission": {"admitted": false}}', encoding="utf-8")
    md_path.write_text("# report\n", encoding="utf-8")

    manifest = _copy_latest_results(tmp_path)

    assert manifest["json_artifact"] == "dave_packet_auditor_result.json"
    assert manifest["markdown_artifact"] == "dave_packet_auditor_result.md"
    assert (tmp_path / "dave_packet_auditor_result.json").exists()
    assert (tmp_path / "dave_packet_auditor_result.md").exists()
    assert (tmp_path / "dave_packet_auditor_result_manifest.json").exists()


def test_download_kernel_output_uses_cli_and_collects_files(tmp_path, monkeypatch):
    out_file = tmp_path / "downloaded" / "dave_packet_auditor_result.json"

    def _fake_run(*_args, **_kwargs):
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text('{"admission":{"admitted":false}}', encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr("run_dave_packet_auditor_kaggle_remote.subprocess.run", _fake_run)
    payload = download_kernel_output(api=None, kernel_ref="roypowell/dave-packet-auditor-bakeoff-held-out", target_dir=tmp_path / "downloaded")
    assert payload["files"] == ["dave_packet_auditor_result.json"]


def test_download_kernel_output_tolerates_nonzero_cli_when_files_exist(tmp_path, monkeypatch):
    out_file = tmp_path / "downloaded" / "dave_packet_auditor_result.json"

    def _fake_run(*_args, **_kwargs):
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text('{"admission":{"admitted":false}}', encoding="utf-8")
        return SimpleNamespace(returncode=1, stdout="downloaded", stderr="charmap exploded")

    monkeypatch.setattr("run_dave_packet_auditor_kaggle_remote.subprocess.run", _fake_run)
    payload = download_kernel_output(api=None, kernel_ref="roypowell/dave-packet-auditor-bakeoff-held-out", target_dir=tmp_path / "downloaded")
    assert payload["files"] == ["dave_packet_auditor_result.json"]
