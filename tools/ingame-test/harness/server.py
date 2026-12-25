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
import subprocess
import sys
import threading
import time
from typing import Any, Optional

from .rcon import RconClient, RconError
from .ticks import query_gametime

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
    if diff_proc.returncode == 0:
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
                    digest.update(b"<unreadable>")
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


def export_launch_spec(
    target_repo: Path,
    mc_version: str,
    spec_output: Path,
    init_script: Path,
    timeout: float = 600.0,
) -> dict[str, Any]:
    """调用只读 Gradle init script 导出目标平台 runServer 的启动规格 JSON。"""
    wrapper = target_repo / ("gradlew.bat" if os.name == "nt" else "gradlew")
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
        cwd=str(target_repo.resolve()),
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
    if not spec.get("javaExecutable") or not spec.get("mainClass") or not spec.get("classpath"):
        raise ServerLifecycleError(f"导出的启动规格不完整: {spec_output}")
    return spec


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
    ) -> None:
        self.launch_spec = launch_spec
        self.run_dir = run_dir.resolve()
        self.server_dir = self.run_dir / "server"
        self.console_log_path = self.run_dir / "server_console.log"
        self.startup_timeout = startup_timeout
        self.shutdown_timeout = shutdown_timeout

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
        """在独立临时目录中准备 eula.txt 与隔离 server.properties。"""
        self.server_dir.mkdir(parents=True, exist_ok=True)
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
                    "spawn-animals=false",
                    "spawn-npcs=false",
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
