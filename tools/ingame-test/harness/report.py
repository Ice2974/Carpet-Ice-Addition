"""面向 Agent 与维护者的结构化测试报告生成器（JSON + Markdown）。

职责：
1. 完整记录被测仓库基准提交（完整 SHA、提交标题）与未提交源码指纹（完整脏文件清单 + SHA-256），
   确保每次测试报告都可追溯到实际被测实现；
2. 明确区分普通正向通过（PASS）、受控反向如期检出失败（PASS:NEG）与真正失败/异常（FAIL / ERROR）；
3. 强制分栏输出「已自动化验证结果（服务端逻辑与协议发包层）」与
   「未自动化 / 需人工实机验收清单（真实客户端渲染、交互与体感层）」；
4. 在服务端启动失败、客户端初始化失败或收到中断信号时仍输出结构化错误报告。
"""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
import time
from typing import Any, Optional

from .runner import CaseResult
from .server import RepoFingerprint


def _format_repo_md_lines(label: str, fp: RepoFingerprint) -> list[str]:
    dirty_desc = (
        f"是（{len(fp.dirty_files)} 项，working_tree_sha256=`{fp.working_tree_sha256[:16]}...`）"
        if fp.dirty
        else "否（clean）"
    )
    lines = [
        f"- **{label}**：`{fp.path}`",
        f"  - 分支与基准提交：`{fp.branch}` @ `{fp.head_sha}`（{fp.head_subject}）",
        f"  - 未提交源码状态：{dirty_desc}",
    ]
    if fp.dirty_files:
        lines.append("  - 未提交文件清单（`git status --porcelain`）：")
        for item in fp.dirty_files:
            lines.append(f"    - `{item}`")
    return lines


def _format_launch_spec_md_lines(launch_spec: Optional[dict[str, Any]]) -> list[str]:
    if not launch_spec:
        return []
    source = launch_spec.get("source") or "unknown"
    spec_path = launch_spec.get("spec_path") or ""
    lines = [f"- **启动规格来源**：`{source}`（`{spec_path}`）"]
    project_dir = launch_spec.get("project_dir")
    if project_dir:
        lines.append(f"  - 平台构建目录：`{project_dir}`")
    build_fp = launch_spec.get("build_inputs_sha256")
    if build_fp:
        lines.append(f"  - 构建输入指纹：`{build_fp[:16]}...`")
    output_fp = launch_spec.get("build_outputs_sha256")
    if output_fp:
        lines.append(f"  - 类与资源输出指纹：`{output_fp[:16]}...`")
    runtime_deps = launch_spec.get("runtime_deps")
    if isinstance(runtime_deps, dict) and runtime_deps:
        deps_text = ", ".join(f"{k}=`{v}`" for k, v in runtime_deps.items())
        lines.append(f"  - 关键运行期依赖：{deps_text}")
    return lines


def write_reports(
    report_dir: Path,
    *,
    suite_name: str,
    suite_description: str,
    mc_version: str,
    target_repo: RepoFingerprint,
    tool_repo: RepoFingerprint,
    results: list[CaseResult],
    manual_only_notes: list[str],
    client_backend: str,
    exit_code: int,
    infra_error: Optional[dict[str, Any]] = None,
    launch_spec: Optional[dict[str, Any]] = None,
) -> tuple[Path, Path]:
    """写入测试执行的 report.json 与 report.md 并返回两者路径。"""
    report_dir.mkdir(parents=True, exist_ok=True)
    positive_results = [r for r in results if not r.expect_failure]
    negative_results = [r for r in results if r.expect_failure]

    total = len(results)
    passed = sum(1 for r in results if r.status == "PASS")
    failed = sum(1 for r in results if r.status == "FAIL")
    errored = sum(1 for r in results if r.status == "ERROR")
    not_run = sum(1 for r in results if r.status == "NOT_RUN")
    executed = total - not_run

    if exit_code == 0 and failed == 0 and errored == 0 and not_run == 0 and infra_error is None:
        overall_status = "PASSED"
    elif exit_code in (2, 130) or infra_error is not None:
        overall_status = "INFRA_ERROR"
    else:
        overall_status = "FAILED"

    payload: dict[str, Any] = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "status": overall_status,
        "exit_code": exit_code,
        "suite": suite_name,
        "description": suite_description,
        "mc_version": mc_version,
        "client_backend": client_backend,
        "launch_spec": launch_spec,
        "target_repo": asdict(target_repo),
        "tool_repo": asdict(tool_repo),
        "summary": {
            "total": total,
            "executed": executed,
            "not_run": not_run,
            "passed": passed,
            "failed": failed,
            "errored": errored,
            "positive_total": len(positive_results),
            "positive_passed": sum(1 for r in positive_results if r.status == "PASS"),
            "negative_total": len(negative_results),
            "negative_caught": sum(1 for r in negative_results if r.outcome_kind == "expected_failure_caught"),
            "negative_failed": sum(1 for r in negative_results if r.status not in ("PASS", "NOT_RUN")),
        },
        "infra_error": infra_error,
        "verification_scope_boundary": {
            "automated_scope": (
                "服务端游戏逻辑、Brigadier 返回值、世界方块与磁盘持久化状态、服务端日志，"
                "以及（启用无头客户端时）服务端发出的网络协议包内容与颜色字段。"
            ),
            "not_covered_by_automation": manual_only_notes,
        },
        "results": [asdict(r) for r in results],
    }

    json_path = report_dir / "report.json"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    md_lines: list[str] = [
        f"# 游戏内自动化测试报告：{suite_name}",
        "",
        f"- **最终结论**：**{payload['status']}**（退出码 `{exit_code}`）",
        f"- **生成时间**：{payload['generated_at']}",
        f"- **目标平台**：MC `{mc_version}`",
        f"- **无头客户端后端**：`{client_backend}`",
        *_format_launch_spec_md_lines(launch_spec),
        *_format_repo_md_lines("被测仓库（Target Repo）", target_repo),
        f"- **工具仓库（Tool Repo）**：`{tool_repo.path}`（分支 `{tool_repo.branch}` @ `{tool_repo.head_short_sha}`）",
        f"- **执行汇总**：总计 **{total}**｜已执行 **{executed}**｜未执行 **{not_run}**｜通过 **{passed}**｜失败 **{failed}**｜异常 **{errored}**"
        f"（正向 {payload['summary']['positive_passed']}/{payload['summary']['positive_total']}，"
        f"受控反向如期检出 {payload['summary']['negative_caught']}/{payload['summary']['negative_total']}）",
        "",
        "## 1. 已自动化验证结果（服务端逻辑与协议发包层）",
        "",
        "| 编号 | 场景 | 结果 | 耗时(s) | 说明 |",
        "| - | - | :-: | -: | - |",
    ]

    for r in positive_results:
        note = r.message.replace("|", "\\|").replace("\n", " ") if r.message else "—"
        md_lines.append(f"| `{r.case_id}` | {r.title} | **{r.status}** | {r.duration_sec:.2f} | {note} |")

    if negative_results:
        md_lines.extend(
            [
                "",
                "## 2. 受控反向验证结果（防虚假通过自检）",
                "",
                "> 说明：`PASS:NEG` 表示工具按预期精准检出了受控注入的错误；若未检出错误则记为 `FAIL` 并导致整体返回非零退出码。",
                "",
                "| 编号 | 反向验证场景 | 结果 | 耗时(s) | 检出详情 |",
                "| - | - | :-: | -: | - |",
            ]
        )
        for r in negative_results:
            label = "PASS:NEG" if r.outcome_kind == "expected_failure_caught" else r.status
            note = r.message.replace("|", "\\|").replace("\n", " ") if r.message else "—"
            md_lines.append(f"| `{r.case_id}` | {r.title} | **{label}** | {r.duration_sec:.2f} | {note} |")

    if infra_error is not None:
        md_lines.extend(
            [
                "",
                "## 基础设施异常详情",
                "",
                f"- **阶段**：`{infra_error.get('stage', '')}`",
                f"- **通道**：`{infra_error.get('channel', '')}`",
                f"- **原因**：{infra_error.get('message', '')}",
            ]
        )
        if infra_error.get("server_alive") is not None:
            md_lines.append(f"- **服务端存活状态**：`{infra_error.get('server_alive')}`")
        if infra_error.get("server_exit_code") is not None:
            md_lines.append(f"- **服务端退出码**：`{infra_error.get('server_exit_code')}`")
        infra_logs = infra_error.get("recent_server_logs") or []
        if infra_logs:
            md_lines.extend(["- **服务端日志尾部**：", "  ```text", *(f"  {line}" for line in infra_logs[-20:]), "  ```"])

    failed_items = [r for r in results if r.status in ("FAIL", "ERROR")]
    if failed_items:
        md_lines.extend(["", "## 3. 失败与异常用例定位详情", ""])
        for r in failed_items:
            md_lines.append(f"### `{r.case_id}` {r.title}（{r.status} / `{r.outcome_kind}`）")
            md_lines.append(f"- **通道**：`{r.failure_channel}`")
            md_lines.append(f"- **原因**：{r.message}")
            if r.failure_details:
                md_lines.append(f"- **详情**：`{json.dumps(r.failure_details, ensure_ascii=False)}`")
            if r.command_history:
                md_lines.append("- **最近命令记录**：")
                for entry in r.command_history[-10:]:
                    md_lines.append(f"  - `{entry.get('command')}` -> `{entry.get('feedback')}`")
            if r.recent_server_logs:
                md_lines.append("- **服务端日志切片**：")
                md_lines.append("  ```text")
                md_lines.extend(f"  {line}" for line in r.recent_server_logs[-15:])
                md_lines.append("  ```")
            md_lines.append("")

    not_run_items = [r for r in results if r.status == "NOT_RUN"]
    if not_run_items:
        md_lines.extend(["", "## 4. 未执行用例清单（NOT_RUN）", ""])
        for r in not_run_items:
            md_lines.append(f"- `{r.case_id}` {r.title}：{r.message}")

    md_lines.extend(
        [
            "",
            "## 未自动化 / 需人工实机验收清单（结论适用边界）",
            "",
            "> 本报告仅代表**服务端逻辑、世界/持久化状态、日志及网络协议发包层**的自动化验证结果，**不等价于真实 Minecraft 图形客户端渲染、交互与主观体感已验收**。",
            "",
        ]
    )
    if manual_only_notes:
        for item in manual_only_notes:
            md_lines.append(f"- {item}")
    else:
        md_lines.append("- 真实图形化客户端视觉渲染与交互手感需人工实机确认。")

    md_path = report_dir / "report.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return json_path, md_path


def write_infra_error_report(
    report_dir: Path,
    *,
    suite_name: str,
    mc_version: str,
    target_repo: RepoFingerprint,
    tool_repo: RepoFingerprint,
    client_backend: str,
    stage: str,
    error_message: str,
    exit_code: int,
    recent_server_logs: Optional[list[str]] = None,
    launch_spec: Optional[dict[str, Any]] = None,
) -> tuple[Path, Path]:
    """在启动失败、客户端初始化失败或运行中断时输出结构化基础设施错误报告。"""
    report_dir.mkdir(parents=True, exist_ok=True)
    logs = recent_server_logs or []
    payload: dict[str, Any] = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "status": "INFRA_ERROR",
        "exit_code": exit_code,
        "suite": suite_name,
        "mc_version": mc_version,
        "client_backend": client_backend,
        "launch_spec": launch_spec,
        "target_repo": asdict(target_repo),
        "tool_repo": asdict(tool_repo),
        "error": {
            "stage": stage,
            "message": error_message,
            "recent_server_logs": logs[-50:],
        },
        "results": [],
    }
    json_path = report_dir / "report.json"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    md_lines = [
        f"# 游戏内自动化测试错误报告：{suite_name}",
        "",
        f"- **最终结论**：**INFRA_ERROR**（退出码 `{exit_code}`）",
        f"- **生成时间**：{payload['generated_at']}",
        f"- **失败阶段**：`{stage}`",
        f"- **目标平台**：MC `{mc_version}`",
        f"- **无头客户端后端**：`{client_backend}`",
        *_format_launch_spec_md_lines(launch_spec),
        *_format_repo_md_lines("被测仓库（Target Repo）", target_repo),
        "",
        "## 错误详情",
        "",
        "```text",
        error_message,
        "```",
    ]
    if logs:
        md_lines.extend(["", "## 服务端日志尾部", "", "```text", *logs[-30:], "```"])

    md_path = report_dir / "report.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return json_path, md_path
