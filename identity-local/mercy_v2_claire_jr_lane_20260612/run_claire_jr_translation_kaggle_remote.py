from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, Mapping, Optional, Sequence

from claire_jr_translation_corpus import BUCKET_ALL, BUCKET_DEV, BUCKET_HELD_OUT, BUCKET_SHADOW_REVIEWED

if TYPE_CHECKING:
    from kaggle.api.kaggle_api_extended import KaggleApi

HERE = Path(__file__).resolve().parent

SOURCE_FILES = (
    "claire_jr_eval_audit.py",
    "claire_jr_packet_translator.py",
    "claire_jr_translation_corpus.py",
    "claire_jr_translation_bakeoff_lib.py",
    "mercy_shared_vocabulary.py",
    "run_claire_jr_translation_bakeoff_kaggle.py",
)
ENTRYPOINT_SOURCE = "kaggle_claire_jr_translation_kernel_entry.py"
DEFAULT_KERNEL_PREFIX = "claire-jr-translation-bakeoff"
DEFAULT_ACCELERATOR = "NvidiaTeslaT4"
DEFAULT_TIMEOUT_SEC = 7200
DEFAULT_POLL_INTERVAL_SEC = 20
ALLOWED_ACCELERATORS = ("none", "NvidiaTeslaT4", "NvidiaTeslaP100", "Tpu1VmV38")


@dataclass(frozen=True)
class RemoteKernelConfig:
    kernel_ref: str
    kernel_title: str
    bucket: str
    hf_model: str
    model_alias: str
    max_new_tokens: int
    load_in_4bit: bool
    accelerator: Optional[str]
    timeout_sec: int
    is_private: bool
    local_baseline_path: Path
    held_out_path: Optional[Path]


def _default_kernel_slug(bucket: str) -> str:
    return f"{DEFAULT_KERNEL_PREFIX}-{bucket.replace('_', '-')}"


def _default_kernel_title(bucket: str) -> str:
    pretty = bucket.replace("_", " ").title()
    return f"Claire Jr Translation Bakeoff {pretty}"


def _prime_oauth_access_token_env() -> None:
    from kagglesdk.kaggle_client import KaggleClient  # noqa: PLC0415
    from kagglesdk.kaggle_creds import KaggleCredentials  # noqa: PLC0415

    creds = KaggleCredentials.load(KaggleClient())
    if creds is None:
        return
    access_token = creds.get_access_token()
    if access_token:
        os.environ["KAGGLE_API_TOKEN"] = access_token
    username = creds.get_username()
    if username:
        os.environ.setdefault("KAGGLE_USERNAME", username)


def _legacy_kaggle_creds_available() -> bool:
    if str(os.environ.get("KAGGLE_USERNAME", "") or "").strip() and str(os.environ.get("KAGGLE_KEY", "") or "").strip():
        return True
    return (Path.home() / ".kaggle" / "kaggle.json").exists()


def _api() -> KaggleApi:
    if _legacy_kaggle_creds_available():
        os.environ.setdefault("KAGGLE_ENABLE_OAUTH", "0")
    else:
        os.environ.setdefault("KAGGLE_ENABLE_OAUTH", "1")
        _prime_oauth_access_token_env()

    import kaggle  # noqa: PLC0415

    return kaggle.api


def _kaggle_username(api: KaggleApi) -> str:
    username = str(api.get_config_value(api.CONFIG_NAME_USER) or "").strip()
    if not username:
        raise RuntimeError("Kaggle username not configured")
    return username


def _kernel_ref(api: KaggleApi, slug: str) -> str:
    return f"{_kaggle_username(api)}/{slug}"


def _dry_run_kernel_ref(slug: str) -> str:
    username = str(os.environ.get("KAGGLE_USERNAME", "") or "").strip() or "dry-run-user"
    return f"{username}/{slug}"


def _normalize_kernel_ref(value: str, fallback: str) -> str:
    raw = str(value or "").strip()
    if not raw:
        return fallback
    raw = raw.replace("\\", "/")
    if raw.startswith("http://") or raw.startswith("https://"):
        parts = raw.rstrip("/").split("/")
        if len(parts) >= 2:
            return f"{parts[-2]}/{parts[-1]}"
        return fallback
    if raw.startswith("/code/"):
        raw = raw[len("/code/") :]
    raw = raw.strip("/")
    if raw.count("/") >= 1:
        owner, slug = raw.split("/", 1)
        if owner and slug:
            return f"{owner}/{slug}"
    return fallback


def _build_runner_argv(
    config: RemoteKernelConfig,
    *,
    local_baseline_bundle_name: str,
    held_out_bundle_name: str | None,
) -> list[str]:
    argv = [
        "--bucket",
        config.bucket,
        "--hf-model",
        config.hf_model,
        "--model-alias",
        config.model_alias,
        "--max-new-tokens",
        str(config.max_new_tokens),
        "--local-baseline-json",
        local_baseline_bundle_name,
    ]
    if config.load_in_4bit:
        argv.append("--load-in-4bit")
    else:
        argv.append("--no-load-in-4bit")
    if held_out_bundle_name:
        argv.extend(["--held-out-jsonl", held_out_bundle_name])
    return argv


def _embedded_file_map(project_root: Path) -> Dict[str, str]:
    embedded: Dict[str, str] = {}
    for path in project_root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(project_root.parent).as_posix()
        embedded[rel] = base64.b64encode(path.read_bytes()).decode("ascii")
    return embedded


def _write_kernel_entry_script(bundle_root: Path, *, embedded_files: Mapping[str, str]) -> None:
    script = f"""import base64
import json
import os
import shutil
import sys
from pathlib import Path

EMBEDDED_FILES = json.loads({json.dumps(json.dumps(dict(embedded_files)))})


def main():
    extract_root = Path('/kaggle/working/claire_jr_translation_bundle')
    if extract_root.exists():
        shutil.rmtree(extract_root)
    for rel_path, payload in EMBEDDED_FILES.items():
        target = extract_root / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(base64.b64decode(payload.encode('ascii')))
    mercy_root = extract_root / 'mercy_v2'
    os.chdir(mercy_root)
    if str(mercy_root) not in sys.path:
        sys.path.insert(0, str(mercy_root))
    from kaggle_claire_jr_translation_kernel_entry import main as entry_main
    return int(entry_main())


if __name__ == '__main__':
    raise SystemExit(main())
"""
    (bundle_root / "run_kernel.py").write_text(script, encoding="utf-8")


def build_kaggle_bundle(config: RemoteKernelConfig, *, bundle_root: Path) -> Dict[str, Any]:
    if bundle_root.exists():
        shutil.rmtree(bundle_root)
    mercy_dir = bundle_root / "mercy_v2"
    mercy_dir.mkdir(parents=True, exist_ok=True)

    for name in SOURCE_FILES:
        shutil.copy2(HERE / name, mercy_dir / name)
    shutil.copy2(HERE / ENTRYPOINT_SOURCE, mercy_dir / ENTRYPOINT_SOURCE)

    input_dir = mercy_dir / "inputs"
    input_dir.mkdir(parents=True, exist_ok=True)
    local_baseline_bundle_name = (input_dir / "local_baseline.json").relative_to(mercy_dir).as_posix()
    shutil.copy2(config.local_baseline_path, mercy_dir / local_baseline_bundle_name)

    held_out_bundle_name: str | None = None
    if config.held_out_path is not None:
        held_out_bundle_name = (input_dir / "held_out.jsonl").relative_to(mercy_dir).as_posix()
        shutil.copy2(config.held_out_path, mercy_dir / held_out_bundle_name)

    run_config = {
        "argv": _build_runner_argv(
            config,
            local_baseline_bundle_name=local_baseline_bundle_name,
            held_out_bundle_name=held_out_bundle_name,
        ),
        "pip_packages": ["transformers", "accelerate", "bitsandbytes", "sentencepiece"],
    }
    (mercy_dir / "kaggle_run_config.json").write_text(json.dumps(run_config, indent=2), encoding="utf-8")
    _write_kernel_entry_script(bundle_root, embedded_files=_embedded_file_map(mercy_dir))

    metadata = {
        "id": config.kernel_ref,
        "title": config.kernel_title,
        "code_file": "run_kernel.py",
        "language": "python",
        "kernel_type": "script",
        "is_private": "true" if config.is_private else "false",
        "enable_gpu": "true" if config.accelerator != "none" else "false",
        "enable_tpu": "true" if config.accelerator == "Tpu1VmV38" else "false",
        "enable_internet": "true",
        "dataset_sources": [],
        "competition_sources": [],
        "kernel_sources": [],
        "model_sources": [],
    }
    (bundle_root / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    return {
        "bundle_root": str(bundle_root),
        "kernel_ref": config.kernel_ref,
        "kernel_title": config.kernel_title,
        "local_baseline_bundle_name": local_baseline_bundle_name,
        "held_out_bundle_name": held_out_bundle_name,
        "runner_argv": list(run_config["argv"]),
    }


def _download_dir(kernel_slug: str) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return HERE / "experiments" / "out" / "kaggle_remote" / f"{kernel_slug}_{stamp}"


def _status_name(status_obj: Any) -> str:
    name = getattr(status_obj, "name", None)
    if isinstance(name, str) and name:
        return name
    return str(status_obj)


def wait_for_kernel(api: KaggleApi, kernel_ref: str, *, poll_interval_sec: int, max_wait_sec: int) -> Dict[str, Any]:
    from kagglesdk.kernels.types.kernels_enums import KernelWorkerStatus  # noqa: PLC0415

    started = time.time()
    last_status = ""
    while True:
        status = api.kernels_status(kernel_ref)
        status_name = _status_name(status.status)
        failure_message = str(getattr(status, "failure_message", "") or "")
        elapsed = int(time.time() - started)
        if status_name != last_status:
            print(f"[kaggle] {kernel_ref} status={status_name} elapsed={elapsed}s")
            last_status = status_name
        if status.status == KernelWorkerStatus.COMPLETE:
            return {"status": status_name, "failure_message": failure_message, "elapsed_sec": elapsed}
        if status.status in (KernelWorkerStatus.ERROR, KernelWorkerStatus.CANCEL_ACKNOWLEDGED):
            return {"status": status_name, "failure_message": failure_message, "elapsed_sec": elapsed}
        if elapsed >= max_wait_sec:
            raise TimeoutError(f"Kaggle kernel {kernel_ref} did not finish within {max_wait_sec} seconds")
        time.sleep(max(1, poll_interval_sec))


def download_kernel_output(api: KaggleApi, kernel_ref: str, *, target_dir: Path) -> Dict[str, Any]:
    target_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    result = subprocess.run(
        ["kaggle", "kernels", "output", kernel_ref, "-p", str(target_dir)],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    files = sorted(str(path.relative_to(target_dir)) for path in target_dir.rglob("*") if path.is_file())
    if result.returncode != 0 and not files:
        stderr = (result.stderr or "").strip()
        stdout = (result.stdout or "").strip()
        detail = stderr or stdout or f"returncode={result.returncode}"
        raise RuntimeError(f"Failed to download Kaggle output for {kernel_ref}: {detail}")
    return {"files": files, "root": str(target_dir), "target_dir": str(target_dir)}


def _print_kernel_logs(kernel_ref: str) -> None:
    stdout_encoding = sys.stdout.encoding or "utf-8"
    stderr_encoding = sys.stderr.encoding or "utf-8"

    def _safe_console_text(text: str, *, encoding: str) -> str:
        return str(text or "").encode(encoding, errors="replace").decode(encoding, errors="replace")

    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    result = subprocess.run(
        ["kaggle", "kernels", "logs", kernel_ref],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    if result.stdout:
        print(_safe_console_text(result.stdout, encoding=stdout_encoding), end="")
    if result.stderr:
        print(_safe_console_text(result.stderr, encoding=stderr_encoding), end="", file=sys.stderr)


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bucket",
        default=BUCKET_ALL,
        choices=(BUCKET_ALL, BUCKET_DEV, BUCKET_SHADOW_REVIEWED, BUCKET_HELD_OUT),
    )
    parser.add_argument("--hf-model", default="Qwen/Qwen2.5-Coder-7B-Instruct")
    parser.add_argument("--model-alias", default="qwen2.5-coder:7b")
    parser.add_argument("--max-new-tokens", type=int, default=200)
    parser.add_argument("--local-baseline-json", default="")
    parser.add_argument("--held-out-jsonl", default="")
    parser.add_argument("--kernel-slug", default="")
    parser.add_argument("--kernel-title", default="")
    parser.add_argument("--accelerator", choices=ALLOWED_ACCELERATORS, default=DEFAULT_ACCELERATOR)
    parser.add_argument("--timeout-sec", type=int, default=DEFAULT_TIMEOUT_SEC)
    parser.add_argument("--poll-interval-sec", type=int, default=DEFAULT_POLL_INTERVAL_SEC)
    parser.add_argument("--max-wait-sec", type=int, default=DEFAULT_TIMEOUT_SEC)
    parser.add_argument("--download-dir", default="")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-wait", action="store_true")
    parser.add_argument("--keep-bundle", action="store_true")
    parser.add_argument("--print-logs-on-complete", action="store_true")
    parser.add_argument("--public", action="store_true")
    parser.add_argument("--load-in-4bit", dest="load_in_4bit", action="store_true")
    parser.add_argument("--no-load-in-4bit", dest="load_in_4bit", action="store_false")
    parser.set_defaults(load_in_4bit=True)
    return parser.parse_args(list(argv))


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv or sys.argv[1:])
    if not str(args.local_baseline_json or "").strip():
        raise RuntimeError("Kaggle Claire Jr launcher requires --local-baseline-json from the local baseline run")
    if args.bucket == BUCKET_HELD_OUT and not str(args.held_out_jsonl or "").strip():
        raise RuntimeError("held_out Kaggle runs require --held-out-jsonl")

    kernel_slug = args.kernel_slug.strip() or _default_kernel_slug(args.bucket)
    kernel_title = args.kernel_title.strip() or _default_kernel_title(args.bucket)
    accelerator = None if args.accelerator == "none" else args.accelerator
    local_baseline_path = Path(args.local_baseline_json).resolve()
    held_out_path = Path(args.held_out_jsonl).resolve() if str(args.held_out_jsonl or "").strip() else None
    api: KaggleApi | None = None
    if args.dry_run:
        kernel_ref = _dry_run_kernel_ref(kernel_slug)
    else:
        api = _api()
        kernel_ref = _kernel_ref(api, kernel_slug)
    config = RemoteKernelConfig(
        kernel_ref=kernel_ref,
        kernel_title=kernel_title,
        bucket=args.bucket,
        hf_model=args.hf_model,
        model_alias=args.model_alias,
        max_new_tokens=int(args.max_new_tokens),
        load_in_4bit=bool(args.load_in_4bit),
        accelerator=accelerator,
        timeout_sec=int(args.timeout_sec),
        is_private=not bool(args.public),
        local_baseline_path=local_baseline_path,
        held_out_path=held_out_path,
    )

    bundle_root = Path(tempfile.mkdtemp(prefix="claire_jr_translation_kaggle_"))
    bundle_info = build_kaggle_bundle(config, bundle_root=bundle_root)

    if args.dry_run:
        print(json.dumps({"mode": "dry_run", "bundle_kept": str(bundle_root), **bundle_info}, indent=2))
        return 0

    assert api is not None
    response = api.kernels_push(str(bundle_root), timeout=str(config.timeout_sec), acc=config.accelerator)
    response_error = str(getattr(response, "error", "") or "")
    if response_error:
        raise RuntimeError(response_error)
    kernel_ref = _normalize_kernel_ref(str(getattr(response, "ref", "") or ""), config.kernel_ref)
    payload: Dict[str, Any] = {
        "kernel_ref": kernel_ref,
        "kernel_url": str(getattr(response, "url", "") or ""),
        "version_number": int(getattr(response, "version_number", 0) or 0),
        "bundle_root": str(bundle_root),
    }

    if args.no_wait:
        print(json.dumps({"submitted": payload}, indent=2))
        return 0

    final_status = wait_for_kernel(
        api,
        kernel_ref,
        poll_interval_sec=int(args.poll_interval_sec),
        max_wait_sec=int(args.max_wait_sec),
    )
    payload["final_status"] = final_status
    if final_status["status"] != "COMPLETE":
        _print_kernel_logs(kernel_ref)
        raise RuntimeError(f"Kaggle kernel failed: {json.dumps(final_status)}")

    download_dir = Path(args.download_dir).resolve() if args.download_dir else _download_dir(kernel_slug)
    payload["download"] = download_kernel_output(api, kernel_ref, target_dir=download_dir)
    if args.print_logs_on_complete:
        _print_kernel_logs(kernel_ref)
    print(json.dumps(payload, indent=2))

    if not args.keep_bundle:
        shutil.rmtree(bundle_root, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
