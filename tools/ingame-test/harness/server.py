"""隔离无头 Minecraft 服务端生命周期管理。

核心职责：
1. 通过只读 Gradle init script 复用被测仓库已有 Loom :<mcVersion>:runServer 配置，
   不修改目标仓库任何构建脚本或源码文件。
2. 在独立临时目录（.tmp/ingame-test/<run-id>/server）准备隔离存档、动态端口、
   一次性 RCON 密码与测试专用 server.properties（强制 pause-when-empty-seconds=0）。
3. 后台线程实时流式采集 stdout/stderr，按「Done! -> RCON running -> RCON 探针成功」
   三阶段可靠判定就绪。
4. 支持同存档快速重启（server.restart()，不重复调用 Gradle）。
5. 通过上下文管理器 + atexit + 信号钩子确保正常结束或异常中断时彻底清理进程树。
"""

from __future__ import annotations

import atexit
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Optional

from .rcon import RconClient, RconError
from .ticks import query_gametime

RUN_OWNER_FILENAME = ".cia-run-owner.json"
SERVER_OWNER_FILENAME = ".cia-server-owner.json"
LAUNCH_SPEC_SCHEMA_VERSION = 3
_BUILD_INPUT_COMMON_FILES = (
    "settings.json",
    "gradle.properties",
    "build.gradle",
    "common.gradle",
    "gradle/mixins/registry.json",
)
_RUNTIME_DEP_PATTERNS = (
    ("fabric_loader", re.compile(r"^fabric-loader-[0-9].*\.jar$")),
    ("fabric_api", re.compile(r"^fabric-api-(?:[0-9a-fA-F]{8}-)?[0-9].*\.jar$")),
    ("carpet", re.compile(r"^carpet-(?:[0-9a-fA-F]{8}-)?[0-9].*\.jar$")),
    ("minecraft", re.compile(r"^minecraft-merged-.*\.jar$")),
)
_SAFE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_UNSAFE_PREFIX_CHARS_RE = re.compile(r"[^A-Za-z0-9._-]+")
_FILE_ATTRIBUTE_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x0400)

_DONE_RE = re.compile(r"Done \([^)]+\)! For help, type \"help\"")
_RCON_RUNNING_RE = re.compile(r"RCON running on ")
_FATAL_LOG_MARKERS = (
    "Failed to start the minecraft server",
    "MixinApplyError",
    "MixinTransformerError",
    "Uncaught exception in thread \"main\"",
    "Incompatible mods found!",
)


class ServerLifecycleError(RuntimeError):
    """无头服务端导出、启动、就绪或重启异常。"""


class UnsafeDeletionError(RuntimeError):
    """递归删除前的路径边界、链接或所有权校验未通过，已拒绝删除。"""


def load_supported_mc_versions(target_repo: Path) -> list[str]:
    """从被测仓库 settings.json 读取受支持的 Minecraft 平台版本白名单。"""
    settings_path = target_repo / "settings.json"
    if not settings_path.is_file():
        raise ValueError(f"被测仓库缺少版本注册表 settings.json: {settings_path}")
    try:
        data = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"无法解析被测仓库 settings.json ({settings_path}): {exc}") from exc

    versions = data.get("versions") if isinstance(data, dict) else None
    if not isinstance(versions, list) or not versions or not all(isinstance(v, str) and v.strip() for v in versions):
        raise ValueError(f"被测仓库 settings.json 缺少有效的 versions 列表: {settings_path}")
    return list(versions)


def _is_safe_path_segment(value: str) -> bool:
    """校验字符串是否为单个安全路径片段，杜绝路径穿越、分隔符或盘符注入。"""
    if not value or value in (".", ".."):
        return False
    if "/" in value or "\\" in value or ":" in value or "\x00" in value:
        return False
    return bool(_SAFE_SEGMENT_RE.fullmatch(value))


def validate_mc_version(target_repo: Path, mc_version: str) -> str:
    """按被测仓库 settings.json 白名单与路径安全规则校验 --mc-version。"""
    if not _is_safe_path_segment(mc_version):
        raise ValueError(f"非法 --mc-version 参数（包含不安全路径字符）: {mc_version!r}")
    supported = load_supported_mc_versions(target_repo)
    if mc_version not in supported:
        raise ValueError(
            f"不支持的 --mc-version={mc_version!r}；被测仓库 settings.json 允许的版本为: {', '.join(supported)}"
        )
    return mc_version


def _is_reparse_or_symlink(path: Path) -> bool:
    """判断路径是否为符号链接、Windows junction 或其他重解析点。"""
    try:
        if path.is_symlink():
            return True
    except OSError:
        return True

    is_junction_fn = getattr(path, "is_junction", None)
    if callable(is_junction_fn):
        try:
            if is_junction_fn():
                return True
        except OSError:
            return True

    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return False
    except OSError:
        # 无法安全读取元数据（例如权限受限或异常链接）时按保守策略视为不安全
        return True

    if stat.S_ISLNK(st.st_mode):
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    if os.name == "nt" and (attrs & _FILE_ATTRIBUTE_REPARSE_POINT):
        return True
    return False


def _is_strictly_within(child: Path, parent: Path) -> bool:
    """在规范化真实路径后判断 child 是否严格位于 parent 内部（兼容 Windows 大小写与驱动器）。"""
    child_norm = os.path.normcase(os.path.normpath(str(child)))
    parent_norm = os.path.normcase(os.path.normpath(str(parent)))
    if child_norm == parent_norm:
        return False
    try:
        return os.path.commonpath([child_norm, parent_norm]) == parent_norm
    except ValueError:
        # 不同盘符等情况
        return False


def _assert_no_link_in_chain(target: Path, stop_at: Path) -> None:
    """从 target 逐级检查至 stop_at，确保路径链上不存在任何符号链接或 Windows junction。

    使用 os.path.samefile 匹配隔离根目录，兼容 Windows 8.3 短路径（如 PANDA_~1）与盘符大小写。
    """
    if _is_reparse_or_symlink(stop_at):
        raise UnsafeDeletionError(f"隔离根目录本身为链接或重解析点，拒绝操作: {stop_at}")
    if not stop_at.exists():
        raise UnsafeDeletionError(f"隔离根目录不存在，无法确认删除归属: {stop_at}")

    cur = Path(os.path.abspath(str(target)))
    visited: set[str] = set()

    while True:
        cur_norm = os.path.normcase(str(cur))
        if cur_norm in visited:
            raise UnsafeDeletionError(f"路径回溯出现循环，无法确认归属: {target}")
        visited.add(cur_norm)

        if _is_reparse_or_symlink(cur):
            raise UnsafeDeletionError(f"路径包含符号链接或 junction，拒绝删除: {cur}")

        try:
            if cur.exists() and os.path.samefile(cur, stop_at):
                return
        except OSError:
            pass

        parent = cur.parent
        if parent == cur:
            raise UnsafeDeletionError(f"目标路径不在允许隔离根目录内: target={target}, allowed_root={stop_at}")
        cur = parent


def _write_owner_marker(directory: Path, filename: str, owner_token: str, meta: dict[str, Any]) -> Path:
    """在本次运行创建的目录内写入所有权标记，防止误删非本次运行所属目录。"""
    marker_path = directory / filename
    payload = {"owner_token": owner_token, "pid": os.getpid(), **meta}
    marker_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return marker_path


def _verify_owner_marker(directory: Path, filename: str, expected_token: str) -> None:
    """校验目录内的所有权标记文件，无法读取或不匹配时拒绝删除。"""
    if not expected_token:
        raise UnsafeDeletionError("缺少本次运行所有权令牌，拒绝删除")
    marker_path = directory / filename
    if _is_reparse_or_symlink(marker_path):
        raise UnsafeDeletionError(f"所有权标记文件为链接，拒绝删除: {marker_path}")
    if not marker_path.is_file():
        raise UnsafeDeletionError(f"目录缺少本次运行所有权标记（{filename}），拒绝删除: {directory}")
    try:
        data = json.loads(marker_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise UnsafeDeletionError(f"无法读取目录所有权标记 {marker_path}: {exc}") from exc
    if not isinstance(data, dict) or data.get("owner_token") != expected_token:
        raise UnsafeDeletionError(f"目录所有权令牌不匹配，拒绝删除: {directory}")


def _assert_subtree_has_no_links(root_dir: Path) -> None:
    """递归删除前扫描子树，若发现任何符号链接或 Windows junction 立即拒绝删除。"""
    stack = [root_dir]
    while stack:
        current = stack.pop()
        if _is_reparse_or_symlink(current):
            raise UnsafeDeletionError(f"待删除子树包含符号链接或 junction，拒绝删除: {current}")
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    entry_path = Path(entry.path)
                    if _is_reparse_or_symlink(entry_path):
                        raise UnsafeDeletionError(f"待删除子树包含符号链接或 junction，拒绝删除: {entry_path}")
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry_path)
                    except OSError as exc:
                        raise UnsafeDeletionError(f"无法安全检查子项类型，拒绝删除: {entry_path} ({exc})") from exc
        except OSError as exc:
            raise UnsafeDeletionError(f"无法安全遍历目录内容，拒绝删除: {current} ({exc})") from exc


def create_isolated_run_dir(tmp_root: Path, suite_name: str, mc_version: str) -> tuple[Path, str]:
    """使用 tempfile.mkdtemp() 在隔离根目录下原子创建本次运行独占目录并写入所有权标记。"""
    if _is_reparse_or_symlink(tmp_root):
        raise UnsafeDeletionError(f"隔离根目录为符号链接或 junction，拒绝创建运行目录: {tmp_root}")
    tmp_root.mkdir(parents=True, exist_ok=True)
    if _is_reparse_or_symlink(tmp_root):
        raise UnsafeDeletionError(f"隔离根目录为符号链接或 junction，拒绝创建运行目录: {tmp_root}")

    safe_suite = _UNSAFE_PREFIX_CHARS_RE.sub("_", suite_name).strip("._") or "suite"
    safe_ver = _UNSAFE_PREFIX_CHARS_RE.sub("_", mc_version).strip("._") or "mc"
    prefix = f"{time.strftime('%Y%m%d-%H%M%S')}-{safe_suite}-{safe_ver}-"

    real_root = tmp_root.resolve(strict=True)
    run_dir = Path(tempfile.mkdtemp(prefix=prefix, dir=str(real_root)))
    owner_token = secrets.token_hex(16)
    _write_owner_marker(
        run_dir,
        RUN_OWNER_FILENAME,
        owner_token,
        {
            "kind": "run_dir",
            "suite": suite_name,
            "mc_version": mc_version,
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        },
    )
    return run_dir, owner_token


def safe_remove_owned_dir(
    target: Path,
    *,
    allowed_root: Path,
    expected_owner_token: str,
    owner_filename: str = SERVER_OWNER_FILENAME,
    parent_owner_filename: Optional[str] = RUN_OWNER_FILENAME,
    retries: int = 8,
    delay: float = 0.25,
) -> bool:
    """在执行递归删除前强制校验真实路径归属、链接链、子树链接与本次运行所有权。"""
    if _is_reparse_or_symlink(allowed_root):
        raise UnsafeDeletionError(f"隔离根目录本身为符号链接或 junction，拒绝删除: {allowed_root}")
    # 若目标本身是符号链接/junction（即使指向不存在的目标），仍须显式拒绝而非静默跳过
    if _is_reparse_or_symlink(target):
        raise UnsafeDeletionError(f"目标路径为符号链接或 junction，拒绝删除: {target}")
    if not target.exists():
        return True

    _assert_no_link_in_chain(target, allowed_root)

    try:
        real_root = allowed_root.resolve(strict=True)
        real_target = target.resolve(strict=True)
    except OSError as exc:
        raise UnsafeDeletionError(f"无法解析真实路径，拒绝删除: {target} ({exc})") from exc

    if not _is_strictly_within(real_target, real_root):
        raise UnsafeDeletionError(
            f"目标真实路径越出隔离根目录，拒绝删除: real_target={real_target}, real_root={real_root}"
        )
    if not real_target.is_dir():
        raise UnsafeDeletionError(f"目标不是真实目录，拒绝删除: {real_target}")

    _verify_owner_marker(real_target, owner_filename, expected_owner_token)
    if parent_owner_filename is not None:
        _verify_owner_marker(real_target.parent, parent_owner_filename, expected_owner_token)

    _assert_subtree_has_no_links(real_target)
    return remove_tree_with_retry(real_target, retries=retries, delay=delay)


@dataclass(frozen=True)
class RepoFingerprint:
    """记录被测仓库基准提交及未提交源码状态指纹，保障测试报告可精确追溯。"""

    path: str
    branch: str
    head_sha: str
    head_short_sha: str
    head_subject: str
    dirty: bool
    dirty_files: list[str]
    working_tree_sha256: str


def _compute_working_tree_sha256(repo_dir: Path, dirty_lines: list[str]) -> str:
    """对工作区相对 HEAD 的 diff 与全部未跟踪源码文件内容计算确定性 SHA-256 指纹。"""
    digest = hashlib.sha256()
    diff_proc = subprocess.run(
        ["git", "-C", str(repo_dir), "diff", "--binary", "HEAD"],
        capture_output=True,
        timeout=20,
    )
    if diff_proc.returncode != 0:
        return "<unknown>"
    digest.update(b"DIFF\n")
    digest.update(diff_proc.stdout)

    for line in sorted(dirty_lines):
        if line.startswith("?? "):
            rel = line[3:].strip().strip('"')
            target = repo_dir / rel
            if target.is_file():
                digest.update(f"UNTRACKED:{rel}\n".encode("utf-8"))
                try:
                    digest.update(target.read_bytes())
                except OSError:
                    return "<unknown>"
    return digest.hexdigest()


def inspect_repo_fingerprint(repo_dir: Path) -> RepoFingerprint:
    """只读采集目标 Git 仓库的基准 commit、分支、全部未提交文件清单与源码指纹。"""
    resolved = repo_dir.resolve()
    repo_str = str(resolved)

    def _git(*args: str) -> str:
        proc = subprocess.run(
            ["git", "-C", repo_str, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        return proc.stdout.strip() if proc.returncode == 0 else "<unknown>"

    branch = _git("rev-parse", "--abbrev-ref", "HEAD")
    head_sha = _git("rev-parse", "HEAD")
    head_short_sha = _git("rev-parse", "--short", "HEAD")
    head_subject = _git("log", "-1", "--pretty=%s")
    status_out = _git("status", "--porcelain=v1", "-uall")
    dirty_lines = [line for line in status_out.splitlines() if line.strip()] if status_out != "<unknown>" else []
    wt_hash = _compute_working_tree_sha256(resolved, dirty_lines) if dirty_lines else "clean"
    if status_out == "<unknown>":
        wt_hash = "<unknown>"
    return RepoFingerprint(
        path=repo_str,
        branch=branch,
        head_sha=head_sha,
        head_short_sha=head_short_sha,
        head_subject=head_subject,
        dirty=bool(dirty_lines),
        dirty_files=dirty_lines,
        working_tree_sha256=wt_hash,
    )


def allocate_free_ports(count: int, host: str = "127.0.0.1") -> list[int]:
    """动态申请多个互不冲突的本机空闲 TCP 端口。"""
    ports: list[int] = []
    sockets: list[socket.socket] = []
    try:
        for _ in range(count):
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.bind((host, 0))
            ports.append(int(sock.getsockname()[1]))
            sockets.append(sock)
    finally:
        for sock in sockets:
            try:
                sock.close()
            except OSError:
                pass
    return ports


def _same_path(a: Path, b: Path) -> bool:
    """跨平台判断两个路径是否指向同一真实目录/文件（兼容 Windows 大小写与 8.3 短路径）。"""
    try:
        return os.path.samefile(a, b)
    except OSError:
        a_norm = os.path.normcase(os.path.normpath(str(a)))
        b_norm = os.path.normcase(os.path.normpath(str(b)))
        return a_norm == b_norm


def compute_build_inputs_sha256(target_repo: Path, mc_version: str) -> str:
    """计算目标平台关键构建配置与元数据文件的确定性 SHA-256 指纹。"""
    resolved_repo = target_repo.resolve()
    rel_paths = [
        *_BUILD_INPUT_COMMON_FILES,
        f"versions/{mc_version}/gradle.properties",
        f"versions/{mc_version}/src/main/resources/fabric.mod.json",
    ]
    digest = hashlib.sha256()
    digest.update(f"mc_version={mc_version}\n".encode("utf-8"))
    for rel in rel_paths:
        target = resolved_repo / rel
        digest.update(f"FILE:{rel}\n".encode("utf-8"))
        if target.is_file():
            try:
                digest.update(target.read_bytes())
            except OSError:
                digest.update(b"<unreadable>")
        else:
            digest.update(b"<missing>")
        digest.update(b"\n")
    return digest.hexdigest()


def compute_build_outputs_sha256(project_dir: Path) -> str:
    """按相对路径和文件内容校验实际加载的类与资源，避免切回旧提交后复用其他构建结果。"""
    digest = hashlib.sha256()

    def fail_walk(exc: OSError) -> None:
        raise exc

    try:
        for output in ("build/classes/java/main", "build/resources/main"):
            root = project_dir / output
            for directory, dirs, files in os.walk(root, onerror=fail_walk):
                dirs.sort()
                for name in [*dirs, *files]:
                    path = Path(directory) / name
                    if _is_reparse_or_symlink(path):
                        raise ServerLifecycleError(f"构建输出包含链接，无法可靠校验: {path}")
                for name in sorted(files):
                    path = Path(directory) / name
                    digest.update(path.relative_to(project_dir).as_posix().encode("utf-8"))
                    digest.update(b"\0")
                    digest.update(hashlib.sha256(path.read_bytes()).digest())
    except OSError as exc:
        raise ServerLifecycleError(f"读取平台构建输出失败: {exc}") from exc
    return digest.hexdigest()


def extract_launch_spec_runtime_deps(launch_spec: dict[str, Any]) -> dict[str, str]:
    """从启动规格 classpath 提取关键运行期依赖 JAR 名称，供测试报告溯源。"""
    deps: dict[str, str] = {}
    for entry in launch_spec.get("classpath") or []:
        if not isinstance(entry, str) or not entry.strip():
            continue
        name = Path(entry).name
        for key, pattern in _RUNTIME_DEP_PATTERNS:
            if key not in deps and pattern.fullmatch(name):
                deps[key] = name
    return deps


def build_launch_spec_metadata(
    launch_spec: dict[str, Any],
    *,
    source: str,
    spec_path: Path,
) -> dict[str, Any]:
    """生成写入测试报告的启动规格溯源摘要。"""
    repo_fp = (
        launch_spec.get("targetRepoFingerprint")
        if isinstance(launch_spec.get("targetRepoFingerprint"), dict)
        else {}
    )
    return {
        "source": source,
        "spec_path": str(spec_path.resolve()),
        "mc_version": str(launch_spec.get("mcVersion") or ""),
        "project_dir": str(launch_spec.get("projectDir") or ""),
        "target_repo_dir": str(launch_spec.get("targetRepoDir") or launch_spec.get("rootDir") or ""),
        "exported_at": str(launch_spec.get("exportedAt") or ""),
        "schema_version": launch_spec.get("schemaVersion"),
        "build_inputs_sha256": str(launch_spec.get("buildInputsSha256") or ""),
        "build_outputs_sha256": str(launch_spec.get("buildOutputsSha256") or ""),
        "repo_head_sha": str(repo_fp.get("head_sha") or ""),
        "repo_working_tree_sha256": str(repo_fp.get("working_tree_sha256") or ""),
        "runtime_deps": extract_launch_spec_runtime_deps(launch_spec),
    }


def _assert_spec_path_within(
    candidate: Path,
    *,
    allowed_dir: Path,
    label: str,
    allow_equal: bool = False,
) -> Path:
    """校验规格内引用的本地路径真实存在且归属于允许目录内。"""
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise ServerLifecycleError(f"{label} 不存在或无法解析: {candidate} ({exc})") from exc
    if allow_equal and _same_path(resolved, allowed_dir):
        return resolved
    if not _is_strictly_within(resolved, allowed_dir):
        raise ServerLifecycleError(
            f"{label} 不属于当前目标目录（疑似指向其他工作树）: actual={resolved}, expected_within={allowed_dir}"
        )
    return resolved


def _assert_classpath_entry_belongs(
    entry_path: Path,
    *,
    resolved_target_repo: Path,
    expected_project_dir: Path,
    label: str,
) -> Path:
    """校验 classpath 条目存在，且任何仓库本地构建产物/Loom 缓存都严格归属目标工作树。"""
    try:
        resolved = entry_path.resolve(strict=True)
    except OSError as exc:
        raise ServerLifecycleError(f"{label} 引用的路径不存在: {entry_path} ({exc})") from exc

    parts = tuple(p.lower() for p in resolved.parts)
    # 含 versions/<ver>/build 或 versions/<ver>/.gradle 的本地平台输出必须归属目标平台目录
    if "versions" in parts:
        v_idx = parts.index("versions")
        tail = parts[v_idx + 1 :]
        if "build" in tail or ".gradle" in tail:
            if not (_same_path(resolved, expected_project_dir) or _is_strictly_within(resolved, expected_project_dir)):
                raise ServerLifecycleError(
                    f"{label} 指向其他工作树或非目标平台构建产物: actual={resolved}, expected_within={expected_project_dir}"
                )
    # 仓库级 .gradle/loom-cache（如 minecraft-merged-*.jar）必须归属目标仓库
    for i in range(len(parts) - 1):
        if parts[i] == ".gradle" and parts[i + 1] == "loom-cache":
            if not _is_strictly_within(resolved, resolved_target_repo):
                raise ServerLifecycleError(
                    f"{label} 指向其他工作树的 Loom 缓存: actual={resolved}, expected_within={resolved_target_repo}"
                )
            break
    # 任意 build/classes 或 build/resources 目录必须归属目标仓库
    for i in range(len(parts) - 1):
        if parts[i] == "build" and parts[i + 1] in ("classes", "resources"):
            if not _is_strictly_within(resolved, resolved_target_repo):
                raise ServerLifecycleError(
                    f"{label} 指向其他工作树的本地编译/资源输出: actual={resolved}, expected_within={resolved_target_repo}"
                )
            break
    return resolved


def load_and_validate_launch_spec(
    spec_path: Path,
    *,
    target_repo: Path,
    mc_version: str,
    target_fp: RepoFingerprint,
    fresh_export: bool = False,
) -> dict[str, Any]:
    """加载并严格校验启动规格，防止跨工作树串用、缺失本地构建产物或复用过期依赖。"""
    resolved_spec = spec_path.resolve()
    if not resolved_spec.is_file():
        raise ServerLifecycleError(f"指定的启动规格文件不存在: {resolved_spec}")
    try:
        spec = json.loads(resolved_spec.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ServerLifecycleError(f"无法解析启动规格文件 {resolved_spec}: {exc}") from exc
    if not isinstance(spec, dict):
        raise ServerLifecycleError(f"启动规格顶层结构必须为 JSON 对象: {resolved_spec}")
    schema = spec.get("schemaVersion")
    if type(schema) is not int or schema != LAUNCH_SPEC_SCHEMA_VERSION:
        raise ServerLifecycleError(
            f"不支持的启动规格 schemaVersion={schema!r}，需要版本 {LAUNCH_SPEC_SCHEMA_VERSION}，"
            "请移除 --launch-spec 重新导出"
        )

    if spec.get("mcVersion") != mc_version:
        raise ServerLifecycleError(
            f"启动规格版本不匹配: expected={mc_version!r}, actual={spec.get('mcVersion')!r}"
        )
    project_path = spec.get("projectPath")
    if project_path is not None and project_path != f":{mc_version}":
        raise ServerLifecycleError(
            f"启动规格 Gradle 子项目路径不匹配: expected=':{mc_version}', actual={project_path!r}"
        )

    java_exec = spec.get("javaExecutable")
    main_class = spec.get("mainClass")
    classpath = spec.get("classpath")
    raw_project_dir = spec.get("projectDir")
    if (
        not isinstance(java_exec, str)
        or not java_exec.strip()
        or not isinstance(main_class, str)
        or not main_class.strip()
        or not isinstance(classpath, list)
        or not classpath
        or not all(isinstance(item, str) and item.strip() for item in classpath)
        or not isinstance(raw_project_dir, str)
        or not raw_project_dir.strip()
    ):
        raise ServerLifecycleError(f"指定的启动规格不完整（缺少必要启动字段或 projectDir）: {resolved_spec}")

    if not Path(java_exec).is_file():
        raise ServerLifecycleError(f"启动规格指定的 Java 可执行文件不存在: {java_exec}")

    try:
        resolved_target_repo = target_repo.resolve(strict=True)
    except OSError as exc:
        raise ServerLifecycleError(f"目标仓库目录不可访问: {target_repo} ({exc})") from exc

    expected_project_dir_raw = resolved_target_repo / "versions" / mc_version
    if not expected_project_dir_raw.is_dir():
        raise ServerLifecycleError(
            f"目标仓库缺少平台目录，拒绝复用启动规格: {expected_project_dir_raw}"
        )
    expected_project_dir = expected_project_dir_raw.resolve(strict=True)

    try:
        actual_project_dir = Path(raw_project_dir).resolve(strict=True)
    except OSError as exc:
        raise ServerLifecycleError(
            f"启动规格中的 projectDir 不存在: {raw_project_dir} ({exc})"
        ) from exc
    if not _same_path(actual_project_dir, expected_project_dir):
        raise ServerLifecycleError(
            f"启动规格 projectDir 与目标仓库平台目录不匹配（疑似指向另一个工作树）: "
            f"spec_project_dir={actual_project_dir}, expected_project_dir={expected_project_dir}"
        )

    for repo_key in ("targetRepoDir", "rootDir"):
        raw_repo_dir = spec.get(repo_key)
        if raw_repo_dir is not None:
            if not isinstance(raw_repo_dir, str) or not raw_repo_dir.strip():
                raise ServerLifecycleError(f"启动规格字段 {repo_key} 非法: {raw_repo_dir!r}")
            try:
                actual_repo_dir = Path(raw_repo_dir).resolve(strict=True)
            except OSError as exc:
                raise ServerLifecycleError(f"启动规格字段 {repo_key} 指向的路径不存在: {raw_repo_dir} ({exc})") from exc
            if not _same_path(actual_repo_dir, resolved_target_repo):
                raise ServerLifecycleError(
                    f"启动规格 {repo_key} 与目标仓库路径不匹配: "
                    f"spec={actual_repo_dir}, expected={resolved_target_repo}"
                )

    expected_classes_dir = expected_project_dir / "build" / "classes" / "java" / "main"
    expected_resources_dir = expected_project_dir / "build" / "resources" / "main"
    if not expected_classes_dir.is_dir() or not expected_resources_dir.is_dir():
        raise ServerLifecycleError(
            f"目标平台尚未就绪本地类或资源输出目录，请移除 --launch-spec 重新导出: "
            f"classes={expected_classes_dir.is_dir()}, resources={expected_resources_dir.is_dir()}"
        )
    resolved_classes_dir = expected_classes_dir.resolve(strict=True)
    resolved_resources_dir = expected_resources_dir.resolve(strict=True)

    has_classes = False
    has_resources = False
    for idx, entry in enumerate(classpath):
        resolved_entry = _assert_classpath_entry_belongs(
            Path(entry),
            resolved_target_repo=resolved_target_repo,
            expected_project_dir=expected_project_dir,
            label=f"classpath[{idx}]",
        )
        if _same_path(resolved_entry, resolved_classes_dir):
            has_classes = True
        if _same_path(resolved_entry, resolved_resources_dir):
            has_resources = True

    if not has_classes or not has_resources:
        raise ServerLifecycleError(
            f"启动规格 classpath 未包含目标平台本地类或资源目录（has_classes={has_classes}, has_resources={has_resources}），"
            f"请移除 --launch-spec 重新导出"
        )

    launch_cfg = spec.get("launchCfgPath")
    if launch_cfg is not None:
        if not isinstance(launch_cfg, str) or not launch_cfg.strip():
            raise ServerLifecycleError(f"启动规格 launchCfgPath 非法: {launch_cfg!r}")
        _assert_spec_path_within(
            Path(launch_cfg),
            allowed_dir=expected_project_dir,
            label="launchCfgPath",
        )

    loom_cfg = spec.get("loomRunConfig") if isinstance(spec.get("loomRunConfig"), dict) else {}
    all_jvm_args = [*(spec.get("jvmArgs") or []), *(loom_cfg.get("vmArgs") or [])]
    for arg in all_jvm_args:
        if not isinstance(arg, str):
            continue
        if arg.startswith("-Dfabric.dli.config="):
            dli_cfg = arg.split("=", 1)[1]
            _assert_spec_path_within(
                Path(dli_cfg),
                allowed_dir=expected_project_dir,
                label="-Dfabric.dli.config",
            )
        elif arg.startswith("@") and len(arg) > 1:
            arg_file = Path(arg[1:])
            if arg_file.exists():
                _assert_classpath_entry_belongs(
                    arg_file,
                    resolved_target_repo=resolved_target_repo,
                    expected_project_dir=expected_project_dir,
                    label="jvmArgs @argfile",
                )

    spec_repo_fp = spec.get("targetRepoFingerprint")
    spec_build_fp = spec.get("buildInputsSha256")
    if (
        not isinstance(spec_repo_fp, dict)
        or not isinstance(spec_build_fp, str)
        or not spec_build_fp.strip()
    ):
        raise ServerLifecycleError(
            f"启动规格缺少仓库/构建指纹元数据（可能为旧版导出规格），请移除 --launch-spec 重新导出: {resolved_spec}"
        )

    current_build_fp = compute_build_inputs_sha256(resolved_target_repo, mc_version)
    if spec_build_fp != current_build_fp:
        raise ServerLifecycleError(
            f"目标平台构建配置或依赖已变化，拒绝复用过期启动规格（请移除 --launch-spec 重新导出）: "
            f"spec_build_fp={spec_build_fp[:16]}, current_build_fp={current_build_fp[:16]}"
        )

    spec_head = str(spec_repo_fp.get("head_sha") or "<unknown>")
    spec_wt = str(spec_repo_fp.get("working_tree_sha256") or "")
    if not fresh_export and any(
        value in ("", "<unknown>") for value in (target_fp.head_sha, target_fp.working_tree_sha256)
    ):
        raise ServerLifecycleError("无法确认目标仓库 Git 指纹，请移除 --launch-spec 重新导出")
    if spec_head != target_fp.head_sha or spec_wt != target_fp.working_tree_sha256:
        raise ServerLifecycleError(
            f"目标仓库提交或工作区源码相对启动规格导出时已变化，拒绝复用过期启动规格（请移除 --launch-spec 重新导出）: "
            f"spec=({spec_head[:8]}, wt={spec_wt[:16]}), current=({target_fp.head_sha[:8]}, wt={target_fp.working_tree_sha256[:16]})"
        )
    if spec.get("buildOutputsSha256") != compute_build_outputs_sha256(expected_project_dir):
        raise ServerLifecycleError("平台类或资源输出指纹缺失或已变化，请移除 --launch-spec 重新导出")

    return spec


def export_launch_spec(
    target_repo: Path,
    mc_version: str,
    spec_output: Path,
    init_script: Path,
    timeout: float = 600.0,
    target_fp: Optional[RepoFingerprint] = None,
) -> dict[str, Any]:
    """调用只读 Gradle init script 导出目标平台 runServer 的启动规格 JSON 并写入溯源指纹。"""
    resolved_target_repo = target_repo.resolve()
    wrapper = resolved_target_repo / ("gradlew.bat" if os.name == "nt" else "gradlew")
    if not wrapper.is_file():
        raise ServerLifecycleError(f"目标仓库缺少 Gradle Wrapper: {wrapper}")

    spec_output.parent.mkdir(parents=True, exist_ok=True)
    if spec_output.exists():
        spec_output.unlink()

    project_path = f":{mc_version}"
    cmd = [
        str(wrapper),
        f"{project_path}:exportRunServerSpec",
        "--init-script",
        str(init_script.resolve()),
        f"-PciaExportTargetProject={project_path}",
        f"-PciaExportSpecOutput={spec_output.resolve()}",
        "--console=plain",
    ]
    proc = subprocess.run(
        cmd,
        cwd=str(resolved_target_repo),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    if proc.returncode != 0 or not spec_output.is_file():
        tail = "\n".join((proc.stdout + "\n" + proc.stderr).splitlines()[-40:])
        raise ServerLifecycleError(
            f"导出 {project_path} 启动规格失败（exit={proc.returncode}）:\n{tail}"
        )

    spec = json.loads(spec_output.read_text(encoding="utf-8"))
    if not isinstance(spec, dict) or not spec.get("javaExecutable") or not spec.get("mainClass") or not spec.get("classpath"):
        raise ServerLifecycleError(f"导出的启动规格不完整: {spec_output}")

    fp = target_fp if target_fp is not None else inspect_repo_fingerprint(resolved_target_repo)
    spec["schemaVersion"] = LAUNCH_SPEC_SCHEMA_VERSION
    spec["exportedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
    spec["targetRepoDir"] = str(resolved_target_repo)
    spec["targetRepoFingerprint"] = {
        "head_sha": fp.head_sha,
        "dirty": fp.dirty,
        "working_tree_sha256": fp.working_tree_sha256,
    }
    spec["buildInputsSha256"] = compute_build_inputs_sha256(resolved_target_repo, mc_version)
    spec["buildOutputsSha256"] = compute_build_outputs_sha256(resolved_target_repo / "versions" / mc_version)
    spec_output.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return load_and_validate_launch_spec(
        spec_output,
        target_repo=resolved_target_repo,
        mc_version=mc_version,
        target_fp=fp,
        fresh_export=True,
    )


def _escape_argfile_token(token: str) -> str:
    """将参数转义为 Java @argfile 语法（Windows 路径与含空格参数安全）。"""
    escaped = token.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _kill_process_tree(pid: int) -> None:
    """强杀指定 PID 及其全部子进程（跨平台兼容，Windows 优先 taskkill /T /F）。"""
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            timeout=15,
        )
    else:
        try:
            os.killpg(pid, signal.SIGKILL)
        except OSError:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass


class ManagedServer:
    """管理单个隔离无头 Minecraft 服务端进程的完整生命周期。"""

    def __init__(
        self,
        launch_spec: dict[str, Any],
        run_dir: Path,
        startup_timeout: float = 90.0,
        shutdown_timeout: float = 15.0,
        owner_token: str = "",
    ) -> None:
        self.launch_spec = launch_spec
        self.run_dir = run_dir.resolve()
        self.server_dir = self.run_dir / "server"
        self.console_log_path = self.run_dir / "server_console.log"
        self.startup_timeout = startup_timeout
        self.shutdown_timeout = shutdown_timeout
        self.owner_token = owner_token
        self.last_start_log_mark = 0

        self.host = "127.0.0.1"
        self.mc_port, self.rcon_port = allocate_free_ports(2, self.host)
        self.rcon_password = secrets.token_hex(12)

        self._proc: Optional[subprocess.Popen[str]] = None
        self._reader_thread: Optional[threading.Thread] = None
        self._log_lock = threading.Lock()
        self._logs: list[str] = []
        self._console_fp: Optional[Any] = None
        self._rcon: Optional[RconClient] = None
        self._registered_cleanup = False

    @property
    def rcon(self) -> RconClient:
        if self._rcon is None or not self._rcon.connected:
            raise ServerLifecycleError("服务端 RCON 未连接")
        return self._rcon

    def is_alive(self) -> bool:
        """检查无头服务端 JVM 进程是否仍在运行。"""
        return self._proc is not None and self._proc.poll() is None

    def exit_code(self) -> Optional[int]:
        """返回服务端退出码（运行中返回 None）。"""
        return None if self._proc is None else self._proc.poll()

    def log_mark(self) -> int:
        """返回当前日志行数游标，供后续切片增量日志。"""
        with self._log_lock:
            return len(self._logs)

    def logs_since(self, mark: int = 0) -> list[str]:
        """获取指定游标之后的全部控制台日志行副本。"""
        with self._log_lock:
            return list(self._logs[mark:])

    def tail_logs(self, count: int = 40) -> list[str]:
        """获取最近 count 行日志。"""
        with self._log_lock:
            return list(self._logs[-count:])

    def world_dir(self) -> Path:
        """返回隔离测试服主世界目录路径。"""
        return self.server_dir / "world"

    def prepare_server_dir(self, overwrite_properties: bool = True) -> None:
        """在独立临时目录中准备 eula.txt、所有权标记与隔离 server.properties。"""
        if _is_reparse_or_symlink(self.server_dir):
            raise ServerLifecycleError(f"隔离服务端目录为符号链接或 junction，拒绝写入: {self.server_dir}")
        self.server_dir.mkdir(parents=True, exist_ok=True)
        if self.owner_token:
            _write_owner_marker(
                self.server_dir,
                SERVER_OWNER_FILENAME,
                self.owner_token,
                {"kind": "server_dir", "created_at": time.strftime("%Y-%m-%d %H:%M:%S")},
            )
        (self.server_dir / "eula.txt").write_text("eula=true\n", encoding="utf-8")

        props_path = self.server_dir / "server.properties"
        if overwrite_properties or not props_path.exists():
            # 构造平坦世界：MC 1.18+ 主世界底部为 y=-64；
            # 基岩(1, y=-64) + 石头(126, y=-63..62) + 草方块(1, y=63) => 地表位于 y=63，空地起点 y=64
            flat_settings = (
                '{"layers"\\:[{"block"\\:"minecraft\\:bedrock","height"\\:1},'
                '{"block"\\:"minecraft\\:stone","height"\\:126},'
                '{"block"\\:"minecraft\\:grass_block","height"\\:1}],'
                '"biome"\\:"minecraft\\:plains"}'
            )
            props = "\n".join(
                [
                    f"server-ip={self.host}",
                    f"server-port={self.mc_port}",
                    "enable-rcon=true",
                    f"rcon.port={self.rcon_port}",
                    f"rcon.password={self.rcon_password}",
                    "broadcast-rcon-to-ops=false",
                    "broadcast-console-to-ops=false",
                    # 网络隔离：显式关闭 Query、状态响应、JMX、JSON-RPC 管理端口与跨服转移
                    "enable-query=false",
                    "enable-status=false",
                    "enable-jmx-monitoring=false",
                    "management-server-enabled=false",
                    "hide-online-players=true",
                    "accepts-transfers=false",
                    "online-mode=false",
                    "enforce-secure-profile=false",
                    "network-compression-threshold=-1",
                    # 关键：MC 1.21.2+ 默认空服 60 秒后自动暂停 tick，自动化测试必须禁用
                    "pause-when-empty-seconds=0",
                    "level-name=world",
                    "level-type=minecraft\\:flat",
                    f"generator-settings={flat_settings}",
                    "generate-structures=false",
                    "spawn-monsters=false",
                    # 1.21.1–1.21.8 中 spawn-animals/spawn-npcs=false 会在实体刻主动销毁 /summon 出的动物与村民
                    "spawn-animals=true",
                    "spawn-npcs=true",
                    "pvp=false",
                    "difficulty=peaceful",
                    "gamemode=creative",
                    "spawn-protection=0",
                    "view-distance=6",
                    "simulation-distance=6",
                    "max-tick-time=60000",
                    "allow-flight=true",
                    "motd=Carpet Ice Addition Headless Test Server",
                    "",
                ]
            )
            props_path.write_text(props, encoding="utf-8")

    def start(self) -> None:
        """启动无头服务端并完成三阶段就绪检测。"""
        if self._proc is not None and self._proc.poll() is None:
            raise ServerLifecycleError("无头服务端已在运行")

        self.prepare_server_dir(overwrite_properties=True)
        argfile_path = self.run_dir / "server_jvm.args"
        self._write_jvm_argfile(argfile_path)

        java_bin = str(self.launch_spec["javaExecutable"])
        cmd = [java_bin, f"@{argfile_path}"]

        if not self._registered_cleanup:
            atexit.register(self.stop)
            self._registered_cleanup = True

        self._console_fp = self.console_log_path.open("a", encoding="utf-8", buffering=1)
        self._console_fp.write(f"\n=== SERVER START ({time.strftime('%Y-%m-%d %H:%M:%S')}) ===\n")

        start_log_mark = self.log_mark()
        self.last_start_log_mark = start_log_mark
        popen_kwargs: dict[str, Any] = {
            "cwd": str(self.server_dir),
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "bufsize": 1,
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            popen_kwargs["start_new_session"] = True

        self._proc = subprocess.Popen(cmd, **popen_kwargs)
        self._reader_thread = threading.Thread(
            target=self._pump_stdout, name="mc-server-stdout", daemon=True
        )
        self._reader_thread.start()

        try:
            self._wait_until_ready(start_log_mark)
        except Exception:
            self.stop()
            raise

    def restart(self) -> None:
        """在同一隔离存档目录上优雅关闭并重启服务端（复用已有启动规格，不重跑 Gradle）。"""
        self.stop()
        # 复用已有端口与密码即可，确认端口已释放；若仍占则重分配
        self.mc_port, self.rcon_port = allocate_free_ports(2, self.host)
        self.start()

    def stop(self) -> None:
        """优雅关闭服务端；超时后强制清理整棵进程树。"""
        if self._rcon is not None:
            try:
                if self._rcon.connected and self._proc is not None and self._proc.poll() is None:
                    try:
                        self._rcon.command("stop", timeout=5.0)
                    except Exception:
                        pass
            finally:
                self._rcon.close()
                self._rcon = None

        proc = self._proc
        if proc is not None:
            if proc.poll() is None:
                # 若 RCON 未发送成功，尝试经 stdin 发送 stop
                if proc.stdin is not None:
                    try:
                        proc.stdin.write("stop\n")
                        proc.stdin.flush()
                    except Exception:
                        pass
                try:
                    proc.wait(timeout=self.shutdown_timeout)
                except subprocess.TimeoutExpired:
                    _kill_process_tree(proc.pid)
                    try:
                        proc.wait(timeout=5.0)
                    except subprocess.TimeoutExpired:
                        pass
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None:
                    try:
                        stream.close()
                    except OSError:
                        pass
            self._proc = None

        if self._reader_thread is not None:
            self._reader_thread.join(timeout=3.0)
            self._reader_thread = None

        if self._console_fp is not None:
            try:
                self._console_fp.close()
            except OSError:
                pass
            self._console_fp = None

    def _write_jvm_argfile(self, argfile_path: Path) -> None:
        """生成 Java @argfile，彻底规避 Windows 命令行 32KB 长度限制。"""
        # 过滤 Loom 自带的 @argFiles/runServer（仅承载 -classpath；Java 不支持 @argfile 嵌套，
        # 下方会统一写入完整 -cp）
        jvm_args = [
            a for a in (self.launch_spec.get("jvmArgs") or [])
            if not str(a).startswith("@")
        ]
        # 若导出任务未从 RunGameTask 收集到 vmArgs，则回退合并 loomRunConfig.vmArgs
        loom_cfg = self.launch_spec.get("loomRunConfig") or {}
        if not any("fabric.dli." in a for a in jvm_args):
            for extra in loom_cfg.get("vmArgs") or []:
                if extra not in jvm_args:
                    jvm_args.append(extra)

        # 强制使用 UTF-8 编码，避免 Windows 默认 GBK 导致日志与中文命令乱码
        if not any(a.startswith("-Dfile.encoding=") for a in jvm_args):
            jvm_args.append("-Dfile.encoding=UTF-8")
        if not any(a.startswith("-Xmx") for a in jvm_args):
            jvm_args.append("-Xmx2G")

        classpath_sep = ";" if os.name == "nt" else ":"
        classpath_str = classpath_sep.join(self.launch_spec["classpath"])
        main_class = str(self.launch_spec["mainClass"])

        program_args = list(self.launch_spec.get("args") or [])
        for extra in loom_cfg.get("programArgs") or []:
            if extra not in program_args:
                program_args.append(extra)
        if "nogui" not in program_args and "--nogui" not in program_args:
            program_args.append("nogui")

        tokens = [*jvm_args, "-cp", classpath_str, main_class, *program_args]
        argfile_path.write_text(
            "\n".join(_escape_argfile_token(tok) for tok in tokens) + "\n",
            encoding="utf-8",
        )

    def _pump_stdout(self) -> None:
        assert self._proc is not None and self._proc.stdout is not None
        for raw_line in self._proc.stdout:
            line = raw_line.rstrip("\r\n")
            with self._log_lock:
                self._logs.append(line)
            if self._console_fp is not None:
                try:
                    self._console_fp.write(line + "\n")
                except OSError:
                    pass

    def _wait_until_ready(self, start_mark: int) -> None:
        deadline = time.monotonic() + self.startup_timeout
        saw_done = False
        saw_rcon = False

        while time.monotonic() < deadline:
            assert self._proc is not None
            rc = self._proc.poll()
            if rc is not None:
                tail = "\n".join(self.tail_logs(50))
                raise ServerLifecycleError(f"无头服务端在就绪前异常退出（exit={rc}）:\n{tail}")

            lines = self.logs_since(start_mark)
            for line in lines:
                if any(marker in line for marker in _FATAL_LOG_MARKERS):
                    tail = "\n".join(self.tail_logs(50))
                    raise ServerLifecycleError(f"服务端启动检测到致命错误:\n{tail}")
                if not saw_done and _DONE_RE.search(line):
                    saw_done = True
                if not saw_rcon and _RCON_RUNNING_RE.search(line):
                    saw_rcon = True

            if saw_done and saw_rcon:
                # 阶段 3：建立 RCON 连接并执行探针命令
                client = RconClient(self.host, self.rcon_port, self.rcon_password, timeout=10.0)
                try:
                    client.connect()
                    gt = query_gametime(client)
                    if gt >= 0:
                        self._rcon = client
                        return
                except (OSError, RconError, Exception):
                    client.close()

            time.sleep(0.15)

        tail = "\n".join(self.tail_logs(50))
        raise ServerLifecycleError(
            f"等待服务端就绪超时（{self.startup_timeout:.0f}s，saw_done={saw_done}, saw_rcon={saw_rcon}）:\n{tail}"
        )


def remove_tree_with_retry(path: Path, retries: int = 8, delay: float = 0.25) -> bool:
    """带短暂重试的目录删除（兼容 Windows 退出瞬间文件句柄释放延迟）。"""
    if not path.exists():
        return True
    for _ in range(retries):
        try:
            shutil.rmtree(path)
            return True
        except OSError:
            time.sleep(delay)
    return not path.exists()
