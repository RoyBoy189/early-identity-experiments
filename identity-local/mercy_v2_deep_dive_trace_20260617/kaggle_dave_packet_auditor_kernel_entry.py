"""Remote Kaggle kernel entrypoint for the Dave PacketAuditor bakeoff."""

from __future__ import annotations

import importlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Sequence

REQUIRED_PYTHON_PACKAGES = ("transformers", "accelerate", "bitsandbytes", "sentencepiece")


def _project_root() -> Path:
    return Path(__file__).resolve().parent


def _config_path() -> Path:
    return _project_root() / "kaggle_run_config.json"


def _load_config() -> Dict[str, Any]:
    return json.loads(_config_path().read_text(encoding="utf-8"))


def _ensure_runtime(packages: Sequence[str]) -> None:
    missing = []
    for package in packages:
        try:
            importlib.import_module(package)
        except ImportError:
            missing.append(package)
    if not missing:
        return
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", *missing])


def _resolve_project_root(path: Path) -> Path:
    if (path / "experiments" / "out").exists():
        return path
    if (path / "mercy_v2" / "experiments" / "out").exists():
        return path / "mercy_v2"
    raise RuntimeError(f"Could not resolve Mercy project root from {path}")


def _copy_latest_results(root: Path) -> Dict[str, str]:
    project_root = _resolve_project_root(root)
    artifact_root = project_root.parent if project_root.name == "mercy_v2" else root
    out_dir = project_root / "experiments" / "out"
    json_files = sorted(out_dir.glob("dave_packet_auditor_kaggle_*.json"), key=lambda path: path.stat().st_mtime)
    md_files = sorted(out_dir.glob("dave_packet_auditor_kaggle_*.md"), key=lambda path: path.stat().st_mtime)
    if not json_files or not md_files:
        raise RuntimeError(f"No Kaggle bakeoff artifacts found under {out_dir}")
    result_json = artifact_root / "dave_packet_auditor_result.json"
    result_md = artifact_root / "dave_packet_auditor_result.md"
    shutil.copy2(json_files[-1], result_json)
    shutil.copy2(md_files[-1], result_md)
    manifest = {
        "json_source": str(json_files[-1].relative_to(project_root)),
        "markdown_source": str(md_files[-1].relative_to(project_root)),
        "json_artifact": result_json.name,
        "markdown_artifact": result_md.name,
    }
    (artifact_root / "dave_packet_auditor_result_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> int:
    project_root = _project_root()
    config = _load_config()
    packages = tuple(config.get("pip_packages") or REQUIRED_PYTHON_PACKAGES)
    _ensure_runtime(packages)

    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

    from run_dave_packet_auditor_bakeoff_kaggle import main as kaggle_main  # noqa: PLC0415

    argv = [str(item) for item in (config.get("argv") or [])]
    exit_code = int(kaggle_main(argv))
    manifest = _copy_latest_results(project_root)
    print(json.dumps({"exit_code": exit_code, "result_manifest": manifest}, indent=2))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
