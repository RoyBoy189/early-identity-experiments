#!/usr/bin/env python3
"""Bundle and optionally submit Mercy Model v0 scratch training to Kaggle."""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from export_mercy_model_v0_training_data import main as export_main
from mercy_model_v0_output_contract import SLOT_CONTRACT
from mercy_model_v0_torch import TRAIN_CONFIGS

HERE = Path(__file__).resolve().parent
DEFAULT_KERNEL_PREFIX = "mercy-model-v0-training-spike"
DEFAULT_ACCELERATOR = "NvidiaTeslaT4"
ALLOWED_ACCELERATORS = ("none", "NvidiaTeslaT4", "NvidiaTeslaT4x2", "NvidiaTeslaP100")
DEFAULT_TIMEOUT_SEC = 14400
DEFAULT_POLL_INTERVAL_SEC = 30
DEFAULT_TRAIN_SAMPLE_CONTRACT_GATE = 0.95
DEFAULT_CANARY_CONTRACT_GATE = 0.90
DEFAULT_CONTRACT_PROBE_GATE = 0.98
DEFAULT_TRAIN_SAMPLE_EXACT_GATE = 0.0
DEFAULT_SEMANTIC_CANARY_EXACT_GATE = 0.0

SOURCE_FILES = (
    "comm_child_corpus.py",
    "export_mercy_model_v0_training_data.py",
    "kaggle_mercy_model_v0_kernel_entry.py",
    "mercy_model_v0_corpus.py",
    "mercy_model_v0_output_contract.py",
    "mercy_model_v0_torch.py",
    "mercy_model_v0_training_data.py",
    "mercy_v2_m4_kairos.py",
    "mercy_v2_m7_commchild.py",
    "mercy_v2_phase1.py",
    "run_mercy_model_v0_bakeoff.py",
    "run_mercy_model_v0_canary_diagnostics.py",
    "run_mercy_model_v0_inference.py",
    "train_mercy_model_v0.py",
)
SOURCE_DIRS = (
    ("registries", ("comm_child_anchor_corpus_v2.json",)),
    ("tests", ("test_mercy_v2_m7_commchild.py",)),
)


@dataclass(frozen=True)
class KaggleConfig:
    kernel_ref: str
    kernel_title: str
    config: str
    bucket: str
    mode_name: str
    data_dir: Path
    accelerator: Optional[str]
    timeout_sec: int
    is_private: bool
    max_steps: Optional[int]
    batch_size: Optional[int]
    max_new_tokens: Optional[int]
    train_sample_contract_gate: float
    canary_contract_gate: float
    contract_probe_gate: float
    train_sample_exact_gate: float
    semantic_canary_exact_gate: float
    source_mode: Optional[str]
    curriculum_schedule: Optional[str]


def _slugify(text: str) -> str:
    out = []
    dash = False
    for ch in text.lower():
        if ch.isalnum():
            out.append(ch)
            dash = False
        elif not dash:
            out.append("-")
            dash = True
    return "".join(out).strip("-") or "kernel"


def _default_kernel_slug(config: str) -> str:
    return f"{DEFAULT_KERNEL_PREFIX}-{_slugify(config)}"


def _default_kernel_title(config: str) -> str:
    return f"Mercy Model v0 Training Spike {config}"


def _kaggle_command(args: Sequence[str]) -> List[str]:
    return ["kaggle", *args]


def _kaggle_username() -> str:
    env_user = os.environ.get("KAGGLE_USERNAME", "").strip()
    if env_user:
        return env_user
    cli = subprocess.run(
        _kaggle_command(["config", "view"]),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    if cli.returncode == 0:
        match = re.search(r"- username:\s*([^\s]+)", cli.stdout or "")
        if match:
            return match.group(1).strip()
    try:
        from kaggle.api.kaggle_api_extended import KaggleApi  # noqa: PLC0415

        api = KaggleApi()
        api.authenticate()
        username = str(api.get_config_value(api.CONFIG_NAME_USER) or "").strip()
        if username:
            return username
    except Exception:  # noqa: BLE001
        pass
    return "local-dry-run"


def _kernel_ref(slug: str, *, dry_run: bool) -> str:
    if dry_run:
        username = os.environ.get("KAGGLE_USERNAME", "").strip() or "local-dry-run"
    else:
        username = _kaggle_username()
    return f"{username}/{slug}"


def _embedded_zip_payload(project_root: Path) -> str:
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in project_root.rglob("*"):
            if path.is_file():
                rel = path.relative_to(project_root.parent).as_posix()
                zf.write(path, rel)
    return base64.b64encode(archive.getvalue()).decode("ascii")


def _write_kernel_launcher(bundle_root: Path, *, embedded_zip_payload: str) -> None:
    script = f"""import base64
import io
import os
import shutil
import sys
import zipfile
from pathlib import Path

EMBEDDED_ZIP = {json.dumps(embedded_zip_payload)}


def main():
    extract_root = Path('/kaggle/working/mercy_model_v0_bundle')
    if extract_root.exists():
        shutil.rmtree(extract_root)
    extract_root.mkdir(parents=True, exist_ok=True)
    payload = base64.b64decode(EMBEDDED_ZIP.encode('ascii'))
    with zipfile.ZipFile(io.BytesIO(payload), mode='r') as zf:
        zf.extractall(extract_root)
    mercy_root = extract_root / 'mercy_v2'
    os.chdir(mercy_root)
    if str(mercy_root) not in sys.path:
        sys.path.insert(0, str(mercy_root))
    from kaggle_mercy_model_v0_kernel_entry import main as entry_main
    return int(entry_main())


if __name__ == '__main__':
    raise SystemExit(main())
"""
    (bundle_root / "run_kernel.py").write_text(script, encoding="utf-8")


def _target_contract_for_config(config_name: str) -> str:
    return str(TRAIN_CONFIGS.get(config_name, {}).get("target_contract", SLOT_CONTRACT))


def _default_data_dir_for_config(config_name: str) -> str:
    config = TRAIN_CONFIGS.get(config_name, {})
    if str(config.get("target_contract", SLOT_CONTRACT)) == SLOT_CONTRACT:
        return "experiments/mercy_model_v0_training"
    if config.get("value_decoder_policy"):
        return "experiments/mercy_model_v0_training_values_strict"
    return "experiments/mercy_model_v0_training_values"


def _ensure_training_export(data_dir: Path, *, config_name: str) -> None:
    target_contract = _target_contract_for_config(config_name)
    required = (
        data_dir / "train.jsonl",
        data_dir / "train_canary.jsonl",
        data_dir / "schema_warmup.jsonl",
        data_dir / "slot_field_curriculum.jsonl",
        data_dir / "semantic_contrast_curriculum.jsonl",
        data_dir / "semantic_canary.jsonl",
        data_dir / "eval_dev.jsonl",
        data_dir / "eval_shadow_reviewed.jsonl",
        data_dir / "tokenizer_corpus.txt",
        data_dir / "training_manifest.json",
    )
    manifest_path = data_dir / "training_manifest.json"
    if all(path.exists() for path in required):
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            manifest = {}
        if str(manifest.get("target_contract", SLOT_CONTRACT)) == target_contract:
            return
        raise ValueError(
            "existing training export target_contract does not match selected config: "
            f"{manifest.get('target_contract')} != {target_contract}; use a separate --data-dir"
        )
    if all(path.exists() for path in required):
        return
    export_main(["--out-dir", str(data_dir), "--target-contract", target_contract])


def _copy_sources(mercy_dir: Path, data_dir: Path) -> None:
    mercy_dir.mkdir(parents=True, exist_ok=True)
    for name in SOURCE_FILES:
        shutil.copy2(HERE / name, mercy_dir / name)
    for directory, names in SOURCE_DIRS:
        target_dir = mercy_dir / directory
        target_dir.mkdir(parents=True, exist_ok=True)
        for name in names:
            shutil.copy2(HERE / directory / name, target_dir / name)
    target_data = mercy_dir / "experiments" / "mercy_model_v0_training"
    if target_data.exists():
        shutil.rmtree(target_data)
    shutil.copytree(data_dir, target_data)


def build_kaggle_bundle(config: KaggleConfig, *, bundle_root: Path) -> Dict[str, Any]:
    if bundle_root.exists():
        shutil.rmtree(bundle_root)
    mercy_dir = bundle_root / "mercy_v2"
    _copy_sources(mercy_dir, config.data_dir)
    run_config = {
        "config": config.config,
        "bucket": config.bucket,
        "mode_name": config.mode_name,
        "data_dir": "experiments/mercy_model_v0_training",
        "device": "auto",
        "max_steps": config.max_steps,
        "batch_size": config.batch_size,
        "max_new_tokens": config.max_new_tokens,
        "train_sample_count": 120,
        "contract_probe_count": 0,
        "train_sample_contract_gate": config.train_sample_contract_gate,
        "canary_contract_gate": config.canary_contract_gate,
        "contract_probe_gate": config.contract_probe_gate,
        "train_sample_exact_gate": config.train_sample_exact_gate,
        "semantic_canary_exact_gate": config.semantic_canary_exact_gate,
        "source_mode": config.source_mode,
        "curriculum_schedule": config.curriculum_schedule,
        "pip_packages": ["tokenizers"],
    }
    (mercy_dir / "kaggle_run_config.json").write_text(
        json.dumps(run_config, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    _write_kernel_launcher(bundle_root, embedded_zip_payload=_embedded_zip_payload(mercy_dir))

    metadata = {
        "id": config.kernel_ref,
        "title": config.kernel_title,
        "code_file": "run_kernel.py",
        "language": "python",
        "kernel_type": "script",
        "is_private": "true" if config.is_private else "false",
        "enable_gpu": "true" if config.accelerator is not None else "false",
        "enable_tpu": "false",
        "enable_internet": "true",
        "dataset_sources": [],
        "competition_sources": [],
        "kernel_sources": [],
        "model_sources": [],
    }
    (bundle_root / "kernel-metadata.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return {
        "bundle_root": str(bundle_root),
        "kernel_ref": config.kernel_ref,
        "kernel_title": config.kernel_title,
        "accelerator": config.accelerator or "none",
        "run_config": run_config,
        "metadata": metadata,
    }


def _output_root(slug: str, *, suffix: str) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return HERE / "experiments" / "out" / "kaggle_remote" / f"{slug}_{stamp}_{suffix}"


def _normalize_kernel_ref(value: str, fallback: str) -> str:
    raw = str(value or "").replace("\\", "/").strip("/")
    if raw.count("/") >= 1:
        owner, slug = raw.split("/", 1)
        if owner and slug:
            return f"{owner}/{slug}"
    return fallback


def _run_kaggle_cli(args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        _kaggle_command(args),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )


def _raise_cli_error(action: str, result: subprocess.CompletedProcess[str]) -> None:
    detail = (result.stderr or result.stdout or f"returncode={result.returncode}").strip()
    raise RuntimeError(f"Kaggle CLI {action} failed: {detail}")


def _parse_status(text: str) -> str:
    match = re.search(r"KernelWorkerStatus\.([A-Z_]+)", text)
    if match:
        return match.group(1)
    quoted = re.search(r'has status "([^"]+)"', text)
    if quoted:
        return quoted.group(1).replace("KernelWorkerStatus.", "")
    return text.strip()


def _submit_and_wait(config: KaggleConfig, *, bundle_root: Path, no_wait: bool, poll_interval_sec: int, max_wait_sec: int) -> Dict[str, Any]:
    push_args = ["kernels", "push", "-p", str(bundle_root), "-t", str(config.timeout_sec)]
    if config.accelerator is not None:
        push_args.extend(["--accelerator", config.accelerator])
    push = _run_kaggle_cli(push_args)
    if push.returncode != 0:
        _raise_cli_error("push", push)
    kernel_ref = config.kernel_ref
    payload: Dict[str, Any] = {
        "kernel_ref": kernel_ref,
        "kernel_url": f"https://www.kaggle.com/code/{kernel_ref}",
        "push_stdout": (push.stdout or "").strip(),
        "push_stderr": (push.stderr or "").strip(),
        "bundle_root": str(bundle_root),
    }
    if no_wait:
        return payload
    started = time.time()
    while True:
        status = _run_kaggle_cli(["kernels", "status", kernel_ref])
        if status.returncode != 0:
            _raise_cli_error("status", status)
        status_text = f"{status.stdout}\n{status.stderr}"
        status_name = _parse_status(status_text)
        elapsed = int(time.time() - started)
        print(f"[kaggle] {kernel_ref} status={status_name} elapsed={elapsed}s")
        if status_name == "COMPLETE":
            payload["final_status"] = {"status": status_name, "elapsed_sec": elapsed}
            return payload
        if status_name in {"ERROR", "CANCEL_ACKNOWLEDGED", "FAILED"}:
            raise RuntimeError(f"Kaggle kernel failed: {status_name} {status_text.strip()}")
        if elapsed >= max_wait_sec:
            raise TimeoutError(f"Kaggle kernel {kernel_ref} did not finish within {max_wait_sec} seconds")
        time.sleep(max(1, poll_interval_sec))


def _download_kernel_output(kernel_ref: str, *, target_dir: Path) -> Dict[str, Any]:
    target_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    result = subprocess.run(
        _kaggle_command(["kernels", "output", kernel_ref, "-p", str(target_dir)]),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    files = sorted(str(path.relative_to(target_dir)) for path in target_dir.rglob("*") if path.is_file())
    if result.returncode != 0 and not files:
        detail = (result.stderr or result.stdout or f"returncode={result.returncode}").strip()
        raise RuntimeError(f"Failed to download Kaggle output: {detail}")
    return {"target_dir": str(target_dir), "files": files}


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        default="smoke_12m",
        choices=(
            "smoke_12m",
            "smoke_12m_contract_probe",
            "smoke_12m_contract_probe_fieldlock",
            "smoke_12m_fast_probe",
            "smoke_12m_fast_probe_fieldlock",
            "smoke_12m_fast_probe_fieldlock_balanced",
            "smoke_12m_fast_probe_value_contract_balanced",
            "smoke_12m_fast_probe_value_contract_strict_lines",
            "smoke_12m_semantic_probe_v1",
            "smoke_12m_slot_stable",
            "tiny_cpu_test",
            "serious_30m",
        ),
    )
    parser.add_argument("--bucket", default="all", choices=("all", "dev", "shadow_reviewed"))
    parser.add_argument("--mode-name", default="smoke_12m_trained")
    parser.add_argument("--data-dir", default="experiments/mercy_model_v0_training")
    parser.add_argument("--kernel-slug", default="")
    parser.add_argument("--kernel-title", default="")
    parser.add_argument("--accelerator", default=DEFAULT_ACCELERATOR, choices=ALLOWED_ACCELERATORS)
    parser.add_argument("--timeout-sec", type=int, default=DEFAULT_TIMEOUT_SEC)
    parser.add_argument("--poll-interval-sec", type=int, default=DEFAULT_POLL_INTERVAL_SEC)
    parser.add_argument("--max-wait-sec", type=int, default=DEFAULT_TIMEOUT_SEC)
    parser.add_argument("--max-steps", type=int)
    parser.add_argument("--batch-size", type=int)
    parser.add_argument("--max-new-tokens", type=int)
    parser.add_argument("--train-sample-contract-gate", type=float, default=DEFAULT_TRAIN_SAMPLE_CONTRACT_GATE)
    parser.add_argument("--canary-contract-gate", type=float, default=DEFAULT_CANARY_CONTRACT_GATE)
    parser.add_argument("--contract-probe-gate", type=float, default=DEFAULT_CONTRACT_PROBE_GATE)
    parser.add_argument("--train-sample-exact-gate", type=float)
    parser.add_argument("--semantic-canary-exact-gate", type=float)
    parser.add_argument("--source-mode", choices=("all", "contract_only"))
    parser.add_argument(
        "--curriculum-schedule",
        choices=("uniform", "contract_first", "contract_first_family_balanced", "contract_first_semantic_balanced"),
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-wait", action="store_true")
    parser.add_argument("--public", action="store_true")
    return parser.parse_args(list(argv))


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv or sys.argv[1:])
    data_dir_arg = args.data_dir
    if data_dir_arg == "experiments/mercy_model_v0_training":
        data_dir_arg = _default_data_dir_for_config(args.config)
    data_dir = (HERE / data_dir_arg).resolve()
    _ensure_training_export(data_dir, config_name=args.config)
    kernel_slug = args.kernel_slug.strip() or _default_kernel_slug(args.config)
    kernel_title = args.kernel_title.strip() or _default_kernel_title(args.config)
    accelerator = None if args.accelerator == "none" else args.accelerator
    train_sample_exact_gate = (
        0.50
        if args.train_sample_exact_gate is None and args.config == "smoke_12m_semantic_probe_v1"
        else (DEFAULT_TRAIN_SAMPLE_EXACT_GATE if args.train_sample_exact_gate is None else float(args.train_sample_exact_gate))
    )
    semantic_canary_exact_gate = (
        0.25
        if args.semantic_canary_exact_gate is None and args.config == "smoke_12m_semantic_probe_v1"
        else (
            DEFAULT_SEMANTIC_CANARY_EXACT_GATE
            if args.semantic_canary_exact_gate is None
            else float(args.semantic_canary_exact_gate)
        )
    )
    config = KaggleConfig(
        kernel_ref=_kernel_ref(kernel_slug, dry_run=args.dry_run),
        kernel_title=kernel_title,
        config=args.config,
        bucket=args.bucket,
        mode_name=args.mode_name,
        data_dir=data_dir,
        accelerator=accelerator,
        timeout_sec=int(args.timeout_sec),
        is_private=not bool(args.public),
        max_steps=args.max_steps,
        batch_size=args.batch_size,
        max_new_tokens=args.max_new_tokens,
        train_sample_contract_gate=float(args.train_sample_contract_gate),
        canary_contract_gate=float(args.canary_contract_gate),
        contract_probe_gate=float(args.contract_probe_gate),
        train_sample_exact_gate=train_sample_exact_gate,
        semantic_canary_exact_gate=semantic_canary_exact_gate,
        source_mode=args.source_mode,
        curriculum_schedule=args.curriculum_schedule,
    )
    bundle_root = _output_root(kernel_slug, suffix="bundle")
    bundle_info = build_kaggle_bundle(config, bundle_root=bundle_root)
    if args.dry_run:
        print(json.dumps({"mode": "dry_run", **bundle_info}, indent=2, sort_keys=True))
        return 0

    submit_info = _submit_and_wait(
        config,
        bundle_root=bundle_root,
        no_wait=bool(args.no_wait),
        poll_interval_sec=int(args.poll_interval_sec),
        max_wait_sec=int(args.max_wait_sec),
    )
    if not args.no_wait:
        download_dir = _output_root(kernel_slug, suffix="download")
        submit_info["download"] = _download_kernel_output(submit_info["kernel_ref"], target_dir=download_dir)
    print(json.dumps(submit_info, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
