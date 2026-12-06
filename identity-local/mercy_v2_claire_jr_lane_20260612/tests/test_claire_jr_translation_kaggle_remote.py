import json
import os
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import kaggle_claire_jr_translation_kernel_entry as kernel_entry  # noqa: E402
from claire_jr_translation_bakeoff_lib import (  # noqa: E402
    DETERMINISTIC_MODE,
    FLOOR_MODEL,
    build_bakeoff_payload,
    deterministic_runner,
    evaluate_mode,
)
from claire_jr_translation_corpus import BUCKET_ALL, BUCKET_DEV, BUCKET_SHADOW_REVIEWED, fixtures_by_bucket  # noqa: E402
from kaggle_claire_jr_translation_kernel_entry import _copy_latest_results  # noqa: E402
from run_claire_jr_translation_kaggle_remote import (  # noqa: E402
    RemoteKernelConfig,
    build_kaggle_bundle,
    download_kernel_output,
    main as kaggle_remote_main,
)


def _baseline_json(tmp_path: Path) -> Path:
    bucket_map = fixtures_by_bucket(BUCKET_ALL)
    mode_results = {}
    for bucket_name, fixtures in bucket_map.items():
        mode_results[bucket_name] = {
            DETERMINISTIC_MODE: evaluate_mode(DETERMINISTIC_MODE, fixtures, runner_fn=deterministic_runner),
            FLOOR_MODEL: evaluate_mode(FLOOR_MODEL, fixtures, runner_fn=deterministic_runner),
        }
    payload = build_bakeoff_payload(
        bucket=BUCKET_ALL,
        fixtures_by_bucket_map=bucket_map,
        mode_results_by_bucket=mode_results,
        runtime={"source": "local"},
        source="local",
    )
    baseline = tmp_path / "local_baseline.json"
    baseline.write_text(json.dumps(payload), encoding="utf-8")
    return baseline


def _held_out_jsonl(tmp_path: Path) -> Path:
    path = tmp_path / "held_out.jsonl"
    path.write_text("{}\n", encoding="utf-8")
    return path


def _remote_config(tmp_path: Path, *, include_held_out: bool = False) -> RemoteKernelConfig:
    return RemoteKernelConfig(
        kernel_ref="roypowell/claire-jr-translation-bakeoff-all",
        kernel_title="Claire Jr Translation Bakeoff All",
        bucket=BUCKET_ALL,
        hf_model="Qwen/Qwen2.5-Coder-7B-Instruct",
        model_alias="qwen2.5-coder:7b",
        max_new_tokens=200,
        load_in_4bit=True,
        accelerator="NvidiaTeslaT4",
        timeout_sec=7200,
        is_private=True,
        local_baseline_path=_baseline_json(tmp_path),
        held_out_path=_held_out_jsonl(tmp_path) if include_held_out else None,
    )


def test_build_kaggle_bundle_writes_metadata_and_config(tmp_path):
    bundle_root = tmp_path / "bundle"
    info = build_kaggle_bundle(_remote_config(tmp_path), bundle_root=bundle_root)

    metadata = json.loads((bundle_root / "kernel-metadata.json").read_text(encoding="utf-8"))
    run_config = json.loads((bundle_root / "mercy_v2" / "kaggle_run_config.json").read_text(encoding="utf-8"))
    run_kernel = (bundle_root / "run_kernel.py").read_text(encoding="utf-8")

    assert info["kernel_ref"] == "roypowell/claire-jr-translation-bakeoff-all"
    assert metadata["id"] == "roypowell/claire-jr-translation-bakeoff-all"
    assert metadata["code_file"] == "run_kernel.py"
    assert metadata["enable_gpu"] == "true"
    assert (bundle_root / "mercy_v2" / "run_claire_jr_translation_bakeoff_kaggle.py").exists()
    assert (bundle_root / "mercy_v2" / "claire_jr_eval_audit.py").exists()
    assert "--local-baseline-json" in run_config["argv"]
    assert (bundle_root / "mercy_v2" / "inputs" / "local_baseline.json").exists()
    assert "kaggle_claire_jr_translation_kernel_entry" in run_kernel
    assert "os.chdir(mercy_root)" in run_kernel


def test_build_kaggle_bundle_copies_held_out_input_when_requested(tmp_path):
    bundle_root = tmp_path / "bundle"
    info = build_kaggle_bundle(_remote_config(tmp_path, include_held_out=True), bundle_root=bundle_root)
    assert info["held_out_bundle_name"] == "inputs/held_out.jsonl"
    assert (bundle_root / "mercy_v2" / "inputs" / "held_out.jsonl").exists()


def test_copy_latest_results_exports_top_level_artifacts(tmp_path):
    out_dir = tmp_path / "mercy_v2" / "experiments" / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "claire_jr_translation_kaggle_all_20260612_010101.json"
    md_path = out_dir / "claire_jr_translation_kaggle_all_20260612_010101.md"
    json_path.write_text('{"comparison_complete": true}', encoding="utf-8")
    md_path.write_text("# report\n", encoding="utf-8")

    manifest = _copy_latest_results(tmp_path)

    assert manifest["json_artifact"] == "claire_jr_translation_result.json"
    assert manifest["markdown_artifact"] == "claire_jr_translation_result.md"
    assert (tmp_path / "claire_jr_translation_result.json").exists()
    assert (tmp_path / "claire_jr_translation_result.md").exists()
    assert (tmp_path / "claire_jr_translation_result_manifest.json").exists()


def test_download_kernel_output_uses_cli_and_collects_files(tmp_path, monkeypatch):
    out_file = tmp_path / "downloaded" / "claire_jr_translation_result.json"

    def _fake_run(*_args, **_kwargs):
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text('{"comparison_complete": true}', encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr("run_claire_jr_translation_kaggle_remote.subprocess.run", _fake_run)
    payload = download_kernel_output(api=None, kernel_ref="roypowell/claire-jr-translation-bakeoff-all", target_dir=tmp_path / "downloaded")
    assert payload["files"] == ["claire_jr_translation_result.json"]


def test_download_kernel_output_tolerates_nonzero_cli_when_files_exist(tmp_path, monkeypatch):
    out_file = tmp_path / "downloaded" / "claire_jr_translation_result.json"

    def _fake_run(*_args, **_kwargs):
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text('{"comparison_complete": true}', encoding="utf-8")
        return SimpleNamespace(returncode=1, stdout="downloaded", stderr="charmap exploded")

    monkeypatch.setattr("run_claire_jr_translation_kaggle_remote.subprocess.run", _fake_run)
    payload = download_kernel_output(api=None, kernel_ref="roypowell/claire-jr-translation-bakeoff-all", target_dir=tmp_path / "downloaded")
    assert payload["files"] == ["claire_jr_translation_result.json"]


def test_dry_run_builds_bundle_without_kaggle_auth(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(
        "run_claire_jr_translation_kaggle_remote._api",
        lambda: (_ for _ in ()).throw(AssertionError("dry-run should not authenticate")),
    )
    rc = kaggle_remote_main(
        [
            "--bucket",
            BUCKET_ALL,
            "--local-baseline-json",
            str(_baseline_json(tmp_path)),
            "--dry-run",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["mode"] == "dry_run"
    assert payload["kernel_ref"].endswith("/claire-jr-translation-bakeoff-all")
    assert Path(payload["bundle_kept"]).exists()
    shutil.rmtree(payload["bundle_kept"], ignore_errors=True)


def test_kernel_entry_runs_from_project_root(tmp_path, monkeypatch):
    project_root = tmp_path / "mercy_v2"
    project_root.mkdir(parents=True, exist_ok=True)
    captured = {}

    def _fake_main(_argv):
        captured["cwd"] = os.getcwd()
        return 0

    fake_module = SimpleNamespace(main=_fake_main)
    monkeypatch.setattr(kernel_entry, "_project_root", lambda: project_root)
    monkeypatch.setattr(kernel_entry, "_load_config", lambda: {"argv": [], "pip_packages": []})
    monkeypatch.setattr(kernel_entry, "_ensure_runtime", lambda _packages: None)
    monkeypatch.setattr(kernel_entry, "_copy_latest_results", lambda _root: {"json_artifact": "x.json"})
    monkeypatch.setitem(sys.modules, "run_claire_jr_translation_bakeoff_kaggle", fake_module)

    rc = kernel_entry.main()

    assert rc == 0
    assert Path(captured["cwd"]).resolve() == project_root.resolve()
