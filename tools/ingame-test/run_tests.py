#!/usr/bin/env python3
"""Carpet Ice Addition 游戏内自动化测试工具统一 CLI 入口。

示例：
  python tools/ingame-test/run_tests.py --mc-version 1.21.11 --suite core_smoke
  python tools/ingame-test/run_tests.py --target-repo <path> --mc-version 1.21.11 --suite machine_status_logger --include-negative
"""

from __future__ import annotations

import argparse
import importlib
import json
from pathlib import Path
import signal
import sys
import time
from typing import Any, Callable, Optional

# 避免在工具目录内产生 __pycache__/*.pyc 污染 git status（仓库 .gitignore 默认不忽略 Python 缓存）
sys.dont_write_bytecode = True

# 确保可直接以脚本运行并导入同目录 harness / suites
TOOL_ROOT = Path(__file__).resolve().parent
if str(TOOL_ROOT) not in sys.path:
    sys.path.insert(0, str(TOOL_ROOT))

from harness.report import write_infra_error_report, write_reports
from harness.runner import SuiteRegistry, determine_exit_code, run_cases
from harness.server import (
    ManagedServer,
    ServerLifecycleError,
    UnsafeDeletionError,
    build_launch_spec_metadata,
    create_isolated_run_dir,
    export_launch_spec,
    inspect_repo_fingerprint,
    load_and_validate_launch_spec,
    safe_remove_owned_dir,
    validate_mc_version,
)

DEFAULT_SUITES = {
    "core_smoke": "suites.core_smoke",
    "machine_status_logger": "suites.machine_status_logger",
}


def load_suite(suite_name: str) -> SuiteRegistry:
    module_name = DEFAULT_SUITES.get(suite_name, f"suites.{suite_name}")
    mod = importlib.import_module(module_name)
    suite = getattr(mod, "SUITE", None)
    if not isinstance(suite, SuiteRegistry):
        raise ValueError(f"套件模块 {module_name} 未导出 SUITE: SuiteRegistry")
    return suite


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Carpet Ice Addition 无头游戏内自动化测试运行器")
    parser.add_argument(
        "--mc-version",
        default="1.21.11",
        help="目标 Minecraft 平台版本号（对应 settings.json 条目，默认 1.21.11）",
    )
    parser.add_argument(
        "--suite",
        default="core_smoke",
        help="要运行的测试套件名（如 core_smoke、machine_status_logger）",
    )
    parser.add_argument(
        "--case",
        default="",
        help="逗号分隔的用例 ID 过滤列表（如 MS-01,MS-05）；为空时运行套件全部用例",
    )
    parser.add_argument(
        "--include-negative",
        action="store_true",
        help="包含受控反向验证用例（expect_failure=True）；若 --case 显式指定了反向用例则自动包含",
    )
    parser.add_argument(
        "--target-repo",
        default="",
        help="被测仓库路径（只读引用其构建配置与源码，默认为当前工具所在仓库根目录）",
    )
    parser.add_argument(
        "--report-dir",
        default="",
        help="测试报告输出目录（默认位于 .tmp/ingame-test/<run-id>/report）",
    )
    parser.add_argument(
        "--keep-workdir",
        action="store_true",
        help="测试结束后保留隔离服务端临时目录（用于人工排查存档或日志）",
    )
    parser.add_argument(
        "--startup-timeout",
        type=float,
        default=120.0,
        help="无头服务端就绪超时时间（秒，默认 120）",
    )
    parser.add_argument(
        "--launch-spec",
        default="",
        help="复用预先导出的 launch-spec.json 路径（严格校验版本、同工作树归属、本地类/资源目录及源码/构建指纹一致后跳过重复 Gradle 导出）",
    )
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    tool_repo_root = TOOL_ROOT.parents[1]
    target_repo_root = Path(args.target_repo).resolve() if args.target_repo else tool_repo_root

    if not target_repo_root.is_dir():
        print(f"[ERROR] 被测仓库目录不存在: {target_repo_root}", file=sys.stderr)
        return 2

    # P1 安全边界：在创建任何运行目录之前，先按被测仓库 settings.json 严格校验 --mc-version
    try:
        validated_mc_version = validate_mc_version(target_repo_root, args.mc_version)
    except ValueError as exc:
        print(f"[ERROR] 参数校验失败: {exc}", file=sys.stderr)
        return 2

    try:
        suite = load_suite(args.suite)
    except Exception as exc:
        print(f"[ERROR] 加载测试套件失败: {exc}", file=sys.stderr)
        return 2

    selected_ids = {cid.strip() for cid in args.case.split(",") if cid.strip()}
    selected_cases = []
    for spec in suite.cases:
        if selected_ids:
            if spec.case_id in selected_ids:
                selected_cases.append(spec)
        else:
            if spec.expect_failure and not args.include_negative:
                continue
            selected_cases.append(spec)

    if not selected_cases:
        print("[ERROR] 没有匹配到任何可执行测试用例。", file=sys.stderr)
        return 2

    tmp_root = tool_repo_root / ".tmp" / "ingame-test"
    try:
        run_dir, run_owner_token = create_isolated_run_dir(tmp_root, suite.name, validated_mc_version)
    except Exception as exc:
        print(f"[ERROR] 创建隔离运行目录失败: {exc}", file=sys.stderr)
        return 2
    report_dir = Path(args.report_dir).resolve() if args.report_dir else (run_dir / "report")

    tool_fp = inspect_repo_fingerprint(tool_repo_root)
    target_fp = inspect_repo_fingerprint(target_repo_root)

    needs_client = any(c.requires_client for c in selected_cases)
    client_manager: Any = None
    client_backend_label = "disabled (RCON + logs only)"
    player_factory: Optional[Callable[[], Any]] = None

    if needs_client:
        try:
            from harness.player_client import NodeProtocolClientManager

            deps_dir = tmp_root / "node-deps"
            bridge_dir = TOOL_ROOT / "client-bridge"
            client_manager = NodeProtocolClientManager(
                bridge_dir=bridge_dir,
                deps_dir=deps_dir,
                mc_version=validated_mc_version,
            )
            client_manager.ensure_ready()
            client_backend_label = f"minecraft-protocol (Node.js NDJSON bridge, mc={validated_mc_version})"
            player_factory = lambda: client_manager
        except Exception as exc:
            json_path, md_path = write_infra_error_report(
                report_dir,
                suite_name=suite.name,
                mc_version=validated_mc_version,
                target_repo=target_fp,
                tool_repo=tool_fp,
                client_backend="minecraft-protocol (init failed)",
                stage="client_bridge_init",
                error_message=str(exc),
                exit_code=2,
            )
            print(f"[ERROR] 初始化可选无头客户端后端失败: {exc}\nError Report: {md_path}", file=sys.stderr)
            return 2

    print(
        f"=== Carpet Ice Addition In-Game Test ===\n"
        f"Suite       : {suite.name} ({len(selected_cases)} cases)\n"
        f"MC Version  : {validated_mc_version}\n"
        f"Target Repo : {target_fp.path} ({target_fp.branch}@{target_fp.head_short_sha}, dirty={target_fp.dirty})\n"
        f"Client Mode : {client_backend_label}\n"
        f"Run Dir     : {run_dir}\n",
        flush=True,
    )

    init_script = TOOL_ROOT / "gradle" / "export_run_server.gradle"
    spec_path = run_dir / "launch-spec.json"
    launch_spec_meta: Optional[dict[str, Any]] = None
    server: Optional[ManagedServer] = None
    interrupted_signal: list[int] = []

    def _handle_signal(signum: int, _frame: Any) -> None:
        interrupted_signal.append(signum)
        raise KeyboardInterrupt(f"收到中断信号 {signum}")

    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, _handle_signal)

    try:
        if args.launch_spec:
            external_spec_path = Path(args.launch_spec).resolve()
            launch_spec_meta = {
                "source": "reused_launch_spec",
                "spec_path": str(external_spec_path),
            }
            launch_spec = load_and_validate_launch_spec(
                external_spec_path,
                target_repo=target_repo_root,
                mc_version=validated_mc_version,
                target_fp=target_fp,
            )
            launch_spec_meta = build_launch_spec_metadata(
                launch_spec,
                source="reused_launch_spec",
                spec_path=external_spec_path,
            )
            print(f"[INFO] 复用已校验启动规格: {external_spec_path}", flush=True)
        else:
            launch_spec_meta = {
                "source": "gradle_export",
                "spec_path": str(spec_path.resolve()),
            }
            print(f"[INFO] 正在通过 Gradle 导出 :{validated_mc_version}:runServer 启动规格...", flush=True)
            launch_spec = export_launch_spec(
                target_repo=target_repo_root,
                mc_version=validated_mc_version,
                spec_output=spec_path,
                init_script=init_script,
                target_fp=target_fp,
            )
            launch_spec_meta = build_launch_spec_metadata(
                launch_spec,
                source="gradle_export",
                spec_path=spec_path,
            )
        server = ManagedServer(
            launch_spec=launch_spec,
            run_dir=run_dir,
            startup_timeout=args.startup_timeout,
            owner_token=run_owner_token,
        )
        print(
            f"[INFO] 启动隔离无头服务端 (mc_port={server.mc_port}, rcon_port={server.rcon_port})...",
            flush=True,
        )
        server.start()
        print("[INFO] 服务端就绪，开始顺序执行测试用例...", flush=True)

        suite_run = run_cases(server, selected_cases, player_factory=player_factory)
        results = suite_run.results
        passed = sum(1 for r in results if r.status == "PASS")
        failed = sum(1 for r in results if r.status == "FAIL")
        errored = sum(1 for r in results if r.status == "ERROR")
        not_run = sum(1 for r in results if r.status == "NOT_RUN")
        exit_code = determine_exit_code(results, suite_run.infra_error)

        json_path, md_path = write_reports(
            report_dir,
            suite_name=suite.name,
            suite_description=suite.description,
            mc_version=validated_mc_version,
            target_repo=target_fp,
            tool_repo=tool_fp,
            results=results,
            manual_only_notes=suite.manual_only_notes,
            client_backend=client_backend_label,
            exit_code=exit_code,
            infra_error=suite_run.infra_error,
            launch_spec=launch_spec_meta,
        )

        print(
            f"\n=== Test Summary ===\n"
            f"Total: {len(results)} | PASS: {passed} | FAIL: {failed} | ERROR: {errored} | NOT_RUN: {not_run} | EXIT: {exit_code}\n"
            f"JSON Report: {json_path}\n"
            f"MD   Report: {md_path}",
            flush=True,
        )
        return exit_code
    except KeyboardInterrupt as exc:
        sig_note = f"信号 {interrupted_signal[-1]}" if interrupted_signal else "KeyboardInterrupt"
        json_path, md_path = write_infra_error_report(
            report_dir,
            suite_name=suite.name,
            mc_version=validated_mc_version,
            target_repo=target_fp,
            tool_repo=tool_fp,
            client_backend=client_backend_label,
            stage="interrupted",
            error_message=f"测试运行被外部中断（{sig_note}）: {exc}",
            exit_code=130,
            recent_server_logs=server.tail_logs(40) if server is not None else [],
            launch_spec=launch_spec_meta,
        )
        print(f"\n[WARN] 测试运行被中断（{sig_note}），已写入错误报告并清理进程: {md_path}", file=sys.stderr, flush=True)
        return 130
    except ServerLifecycleError as exc:
        json_path, md_path = write_infra_error_report(
            report_dir,
            suite_name=suite.name,
            mc_version=validated_mc_version,
            target_repo=target_fp,
            tool_repo=tool_fp,
            client_backend=client_backend_label,
            stage="server_lifecycle",
            error_message=str(exc),
            exit_code=2,
            recent_server_logs=server.tail_logs(40) if server is not None else [],
            launch_spec=launch_spec_meta,
        )
        print(f"[ERROR] 服务端生命周期异常: {exc}\nError Report: {md_path}", file=sys.stderr)
        return 2
    except Exception as exc:
        json_path, md_path = write_infra_error_report(
            report_dir,
            suite_name=suite.name,
            mc_version=validated_mc_version,
            target_repo=target_fp,
            tool_repo=tool_fp,
            client_backend=client_backend_label,
            stage="unexpected_runner_error",
            error_message=f"{type(exc).__name__}: {exc}",
            exit_code=2,
            recent_server_logs=server.tail_logs(40) if server is not None else [],
            launch_spec=launch_spec_meta,
        )
        print(f"[ERROR] 运行器未预期异常: {exc}\nError Report: {md_path}", file=sys.stderr)
        return 2
    finally:
        if client_manager is not None:
            try:
                client_manager.close_all()
            except Exception:
                pass
        if server is not None:
            try:
                server.stop()
            except Exception:
                pass
        if not args.keep_workdir:
            # 清理大体积隔离服务端目录（强制校验真实路径归属、链接链与本次运行所有权）
            server_dir = run_dir / "server"
            try:
                safe_remove_owned_dir(
                    server_dir,
                    allowed_root=tmp_root,
                    expected_owner_token=run_owner_token,
                )
            except UnsafeDeletionError as exc:
                print(f"[WARN] 安全删除保护已拒绝清理 {server_dir}: {exc}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
