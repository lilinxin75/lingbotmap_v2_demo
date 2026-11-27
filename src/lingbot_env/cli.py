"""Command line interface for the environment bootstrap."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import load_environment_config
from .errors import ConfigError, LingbotError
from .integrity import load_lock
from .inventory import load_inventory
from .manifest import RunManifest
from .pipeline import Options, prepare, refresh_lock, verify
from .report import to_json
from .status import status as latest_status


def _common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--config", default="config/environment.yaml")
    parser.add_argument("--inventory", default="assets/inventory.yaml")
    parser.add_argument("--requirements", default="requirements.lock")
    parser.add_argument("--lock", default="assets/inventory.lock.json")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--json", action="store_true", dest="as_json")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--asset", action="append", default=[])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lingbot-env", description="LingBot Map V2 environment bootstrap")
    sub = parser.add_subparsers(dest="command")

    for name, help_text in (
        ("prepare", "完整准备流程"),
        ("verify", "只做本地校验与就绪检查"),
        ("status", "查看最近一次运行清单"),
        ("refresh-lock", "重新计算并写入资产锁"),
    ):
        child = sub.add_parser(name, help=help_text)
        _common(child)
    return parser


def _print_json(document: object) -> None:
    print(to_json(document))


def _print_human(manifest: RunManifest, manifest_path: Path, verbose: bool) -> None:
    container = manifest.container
    print(f"[1/6] 身份核验      容器 {container.get('name')} / 镜像 {container.get('image_ref')}")
    gpu = manifest.gpu
    print(f"[2/6] 资源预检      GPU {gpu.get('name')} ({gpu.get('memory_total_mb')} MiB) · CUDA {gpu.get('cuda_available')}")
    verified = sum(1 for a in manifest.assets if a.get("status") == "verified")
    print(f"[3/6] 资产获取      {verified} 项已验证")
    packages = sum(1 for p in manifest.packages if p.get("status") == "pass")
    print(f"[4/6] 依赖校验      {packages}/{len(manifest.packages)} 项通过")
    checks = manifest.checks
    passed = sum(1 for c in checks if c.get("status") == "pass")
    print(f"[5/6] 完整性/预检   {passed}/{len(checks)} 项通过")
    print(f"[6/6] 就绪检查      结果: {manifest.result.upper()}")
    if verbose:
        for check in checks:
            print(f"        - {check['id']}: {check['status']} ({check.get('actual')})")
    if manifest.failure:
        print("结果: FAILED")
        print(f"步骤: {manifest.failure['step']}")
        print(f"期望: {manifest.failure['expected']}")
        print(f"实际: {manifest.failure['actual']}")
        print(f"下一步: {manifest.failure['remediation']}")
    else:
        print(f"结果: SUCCESS  清单: {manifest_path}")


def _report_error(exc: LingbotError, as_json: bool) -> int:
    if as_json:
        manifest_path = getattr(exc, "manifest_path", None)
        if manifest_path and Path(manifest_path).is_file():
            _print_json(json.loads(Path(manifest_path).read_text(encoding="utf-8")))
        else:
            _print_json({"schema_version": "1", "result": "failed", "failure": exc.as_dict()})
    else:
        failure = exc.failure
        print("结果: FAILED", file=sys.stderr)
        print(f"步骤: {failure.step}", file=sys.stderr)
        print(f"期望: {failure.expected}", file=sys.stderr)
        print(f"实际: {failure.actual}", file=sys.stderr)
        print(f"下一步: {failure.remediation}", file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 2

    try:
        config = load_environment_config(args.config)
        results_dir = config.paths["results"]

        if args.command == "status":
            document, path = latest_status(results_dir)
            if args.as_json:
                _print_json(document)
            else:
                print(f"清单: {path}")
                print(f"run_id: {document.get('run_id')}  结果: {document.get('result')}  模式: {document.get('mode')}")
            return 0

        if args.command == "refresh-lock":
            inventory = load_inventory(args.inventory)
            lock = refresh_lock(config, inventory, Path(args.lock), args.asset)
            if args.as_json:
                _print_json(lock.as_dict())
            else:
                print(f"锁定资产 {len(lock.entries)} 项: {', '.join(sorted(lock.entries))}")
            return 0

        inventory = load_inventory(args.inventory)
        options = Options(
            offline=args.offline,
            run_id=args.run_id,
            asset_ids=list(args.asset or []),
        )
        if args.command == "prepare":
            manifest, run_dir = prepare(
                config, inventory, Path(args.requirements), Path(args.lock), options
            )
        else:
            manifest, run_dir = verify(
                config, inventory, Path(args.requirements), Path(args.lock), options
            )
        manifest_path = run_dir / "manifest.json"
        if args.as_json:
            _print_json(json.loads(manifest_path.read_text(encoding="utf-8")))
        else:
            _print_human(manifest, manifest_path, args.verbose)
        return 0
    except ConfigError as exc:
        print(f"配置错误: {exc}", file=sys.stderr)
        return 2
    except LingbotError as exc:
        return _report_error(exc, getattr(args, "as_json", False))


if __name__ == "__main__":
    raise SystemExit(main())
