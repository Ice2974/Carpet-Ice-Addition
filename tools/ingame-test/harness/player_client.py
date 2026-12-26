"""Phase 1B 独立可选无头原版客户端接口与 Node.js (minecraft-protocol) 桥接实现。

职责边界：
- 仅用于观测真实服务端发往原版无 Mod 客户端的网络数据包（system_chat、playerlist_header、disconnect）、
  以真实玩家权限（含非 OP）发送命令、模拟多玩家并发及真实 TCP 断线重连。
- 明确区分“服务端数据包发送正确”与“真实客户端图形渲染正确”：本模块仅验证协议发包层。
- 第三方 npm 依赖统一安装至 .tmp/ingame-test/node-deps/，零污染仓库目录与 .gitignore。
"""

from __future__ import annotations

import atexit
from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time
from typing import Any, Iterator, Optional

if os.name == "nt":
    import msvcrt
else:
    import fcntl

from .assertions import TestAssertionError
from .rcon import strip_formatting_codes

BARRIER_PREFIX = "__CIA_BARRIER_"
_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


class PlayerClientError(RuntimeError):
    """无头客户端连接、通信或桥接进程异常。"""


_INPROCESS_LOCK_GUARD = threading.Lock()
_INPROCESS_LOCKS: dict[str, threading.Lock] = {}


def _get_inprocess_lock(lock_path: Path) -> threading.Lock:
    key = os.path.normcase(os.path.abspath(str(lock_path)))
    with _INPROCESS_LOCK_GUARD:
        lock = _INPROCESS_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _INPROCESS_LOCKS[key] = lock
        return lock


@contextmanager
def _interprocess_file_lock(lock_path: Path, timeout: float = 240.0) -> Iterator[None]:
    """跨进程且跨线程独占文件锁，防止并发运行同时向共享 node-deps 目录执行 npm ci。"""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    thread_lock = _get_inprocess_lock(lock_path)
    deadline = time.monotonic() + timeout
    if not thread_lock.acquire(timeout=timeout):
        raise PlayerClientError(f"等待共享 node-deps 线程锁超时（{timeout:.0f}s，lock={lock_path}）")

    fp = None
    acquired = False
    try:
        fp = lock_path.open("a+b")
        while True:
            try:
                if os.name == "nt":
                    fp.seek(0)
                    if os.fstat(fp.fileno()).st_size == 0:
                        fp.write(b"\0")
                        fp.flush()
                    fp.seek(0)
                    msvcrt.locking(fp.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise PlayerClientError(
                        f"等待共享 node-deps 安装锁超时（{timeout:.0f}s，lock={lock_path}）；"
                        "请检查是否存在卡死的 npm ci 进程后重试"
                    )
                time.sleep(0.2)
        yield
    finally:
        if acquired and fp is not None:
            try:
                if os.name == "nt":
                    fp.seek(0)
                    msvcrt.locking(fp.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(fp.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
        if fp is not None:
            try:
                fp.close()
            except OSError:
                pass
        thread_lock.release()


@dataclass(frozen=True)
class ChatSegment:
    """聊天组件中带样式颜色的文本分段。"""

    text: str
    color: Optional[str] = None
    translate: Optional[str] = None


@dataclass(frozen=True)
class ChatMessage:
    """捕获自 ClientboundSystemChatPacket 的单条玩家系统聊天消息。"""

    plain: str
    segments: tuple[ChatSegment, ...]
    overlay: bool
    raw: Any
    received_at: float

    def assert_contains(self, expected: str, note: str = "") -> None:
        if expected not in self.plain:
            suffix = f"（{note}）" if note else ""
            raise TestAssertionError(
                f"玩家聊天消息未包含预期内容{suffix}: expected={expected!r}, actual={self.plain!r}",
                channel="player_chat",
                details={"expected": expected, "actual": self.plain, "segments": [s.__dict__ for s in self.segments]},
            )

    def assert_not_contains(self, forbidden: str, note: str = "") -> None:
        if forbidden in self.plain:
            suffix = f"（{note}）" if note else ""
            raise TestAssertionError(
                f"玩家聊天消息包含禁止内容{suffix}: forbidden={forbidden!r}, actual={self.plain!r}",
                channel="player_chat",
                details={"forbidden": forbidden, "actual": self.plain},
            )

    def assert_no_untranslated_keys(self) -> None:
        """确认服务端已正确翻译，无本模组原始翻译键泄漏到客户端数据包。"""
        for prefix in ("logger.carpet-ice-addition.", "command.carpet-ice-addition.", "carpet.rule."):
            self.assert_not_contains(prefix, note="不得向原版客户端泄漏未翻译键名")
        for seg in self.segments:
            if seg.translate and "carpet-ice-addition" in seg.translate:
                raise TestAssertionError(
                    f"服务端发送了本模组自定义 translatable 键给客户端: {seg.translate!r}",
                    channel="player_chat",
                    details={"translate": seg.translate, "raw": self.raw},
                )

    def assert_segment_colors(self, expected_colors: list[Optional[str]], note: str = "") -> None:
        """校验协议包中各非空文本分段的 ChatFormatting 颜色序列（验证服务端发包颜色字段）。"""
        actual_colors = [seg.color for seg in self.segments]
        if actual_colors != expected_colors:
            suffix = f"（{note}）" if note else ""
            raise TestAssertionError(
                f"聊天协议包颜色分段不匹配{suffix}: expected={expected_colors}, actual={actual_colors}, plain={self.plain!r}",
                channel="player_chat_color",
                details={
                    "expected_colors": expected_colors,
                    "actual_colors": actual_colors,
                    "segments": [{"text": s.text, "color": s.color} for s in self.segments],
                },
            )


@dataclass(frozen=True)
class TabListState:
    """捕获自 ClientboundTabListPacket 的 HUD Header/Footer 数据包。"""

    header_plain: str
    footer_plain: str
    header_raw: Any
    footer_raw: Any
    received_at: float


class PlayerClient:
    """单个无头原版玩家会话句柄。"""

    def __init__(self, manager: "NodeProtocolClientManager", client_id: str, username: str) -> None:
        self._manager = manager
        self.client_id = client_id
        self.username = username
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._messages: list[ChatMessage] = []
        self._barriers: set[str] = set()
        self._tab_list: Optional[TabListState] = None
        self._disconnected = False
        self._disconnect_reason: str = ""
        self._barrier_seq = 0

    @property
    def connected(self) -> bool:
        with self._lock:
            return not self._disconnected

    @property
    def disconnect_reason(self) -> str:
        with self._lock:
            return self._disconnect_reason

    def mark(self) -> int:
        with self._lock:
            return len(self._messages)

    def clear_messages(self) -> None:
        with self._lock:
            self._messages.clear()

    def messages_since(self, mark: int = 0) -> list[ChatMessage]:
        with self._lock:
            return list(self._messages[mark:])

    def latest_tab_list(self) -> Optional[TabListState]:
        with self._lock:
            return self._tab_list

    def next_barrier_token(self) -> str:
        self._barrier_seq += 1
        return f"{BARRIER_PREFIX}{self.client_id}_{self._barrier_seq}__"

    def wait_for_barrier(self, token: str, timeout: float = 10.0) -> None:
        deadline = time.monotonic() + timeout
        with self._cond:
            while token not in self._barriers:
                if self._disconnected:
                    raise PlayerClientError(
                        f"玩家 {self.username} 在等待 TCP 排空屏障期间断连: {self._disconnect_reason}"
                    )
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(
                        f"玩家 {self.username} 等待 TCP 排空屏障 {token} 超时（{timeout:.1f}s）"
                    )
                self._cond.wait(timeout=min(0.2, remaining))
            self._barriers.discard(token)

    def send_command(self, cmd: str) -> None:
        """以该玩家真实权限发送命令（走 ServerboundChatCommandPacket）。"""
        self._manager.send_command(self.client_id, cmd)

    def disconnect(self) -> None:
        """主动断开该玩家的 TCP 连接。"""
        self._manager.disconnect_client(self.client_id)
        with self._cond:
            self._disconnected = True
            self._cond.notify_all()

    def wait_chat_contains(self, substring: str, *, since_mark: int = 0, timeout: float = 5.0) -> ChatMessage:
        """等待玩家收到包含指定子串的聊天消息。"""
        deadline = time.monotonic() + timeout
        with self._cond:
            while True:
                for msg in self._messages[since_mark:]:
                    if substring in msg.plain:
                        return msg
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    captured = [m.plain for m in self._messages[since_mark:]]
                    raise TimeoutError(
                        f"玩家 {self.username} 在 {timeout:.1f}s 内未收到包含 {substring!r} 的消息；已收到: {captured!r}"
                    )
                self._cond.wait(timeout=min(0.2, remaining))

    def expect_messages_since(self, mark: int, expected_count: int, note: str = "") -> list[ChatMessage]:
        """断言自游标起精确收到 expected_count 条非屏障系统聊天消息。"""
        msgs = self.messages_since(mark)
        if len(msgs) != expected_count:
            suffix = f"（{note}）" if note else ""
            raise TestAssertionError(
                f"玩家 {self.username} 收到的消息数量不符{suffix}: expected={expected_count}, actual={len(msgs)}, "
                f"messages={[m.plain for m in msgs]!r}",
                channel="player_chat",
                details={
                    "player": self.username,
                    "expected_count": expected_count,
                    "actual_count": len(msgs),
                    "messages": [m.plain for m in msgs],
                },
            )
        return msgs

    def expect_single_chat_since(self, mark: int, note: str = "") -> ChatMessage:
        return self.expect_messages_since(mark, 1, note=note)[0]

    def assert_no_chat_since(self, mark: int, note: str = "") -> None:
        self.expect_messages_since(mark, 0, note=note or "预期静默无通知")

    def snapshot_messages(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    "plain": m.plain,
                    "overlay": m.overlay,
                    "segments": [{"text": s.text, "color": s.color} for s in m.segments],
                }
                for m in self._messages[-30:]
            ]

    # ---- 内部事件投递 ----

    def _on_system_chat(self, event: dict[str, Any]) -> None:
        plain = strip_formatting_codes(str(event.get("plain", "")))
        with self._cond:
            if plain.startswith(BARRIER_PREFIX):
                self._barriers.add(plain)
                self._cond.notify_all()
                return
            segs = tuple(
                ChatSegment(
                    text=strip_formatting_codes(str(s.get("text", ""))),
                    color=s.get("color"),
                    translate=s.get("translate"),
                )
                for s in (event.get("segments") or [])
            )
            self._messages.append(
                ChatMessage(
                    plain=plain,
                    segments=segs,
                    overlay=bool(event.get("overlay", False)),
                    raw=event.get("raw"),
                    received_at=time.monotonic(),
                )
            )
            self._cond.notify_all()

    def _on_tab_list(self, event: dict[str, Any]) -> None:
        with self._cond:
            self._tab_list = TabListState(
                header_plain=strip_formatting_codes(str(event.get("header_plain", ""))),
                footer_plain=strip_formatting_codes(str(event.get("footer_plain", ""))),
                header_raw=event.get("header_raw"),
                footer_raw=event.get("footer_raw"),
                received_at=time.monotonic(),
            )
            self._cond.notify_all()

    def _on_disconnect(self, reason: str) -> None:
        with self._cond:
            self._disconnected = True
            if reason and not self._disconnect_reason:
                self._disconnect_reason = reason
            self._cond.notify_all()


class NodeProtocolClientManager:
    """管理单个 Node.js minecraft-protocol 桥接子进程及多个并发 PlayerClient。"""

    def __init__(self, bridge_dir: Path, deps_dir: Path, mc_version: str) -> None:
        self.bridge_dir = bridge_dir.resolve()
        self.deps_dir = deps_dir.resolve()
        self.mc_version = mc_version
        self._proc: Optional[subprocess.Popen[str]] = None
        self._reader_thread: Optional[threading.Thread] = None
        self._stderr_thread: Optional[threading.Thread] = None
        self._stderr_lines: list[str] = []
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._clients: dict[str, PlayerClient] = {}
        self._pending: dict[int, tuple[threading.Event, dict[str, Any]]] = {}
        self._next_req_id = 1
        self._next_client_seq = 1
        self._atexit_registered = False

    def ensure_ready(self) -> None:
        """确保本机 Node.js 可用并按 package-lock.json 通过 npm ci 复现安装依赖至 .tmp 目录。"""
        node_bin = shutil.which("node")
        if not node_bin:
            raise PlayerClientError("未检测到 node 可执行文件，无法启用 minecraft-protocol 无头客户端")

        src_pkg = self.bridge_dir / "package.json"
        src_lock = self.bridge_dir / "package-lock.json"
        if not src_lock.is_file():
            raise PlayerClientError(f"缺少依赖锁定文件: {src_lock}")

        expected_hash = hashlib.sha256(src_pkg.read_bytes() + src_lock.read_bytes()).hexdigest()
        stamp_file = self.deps_dir / ".lock.sha256"
        pkg_marker = self.deps_dir / "node_modules" / "minecraft-protocol" / "package.json"

        def _is_deps_ready() -> bool:
            if not pkg_marker.is_file() or not stamp_file.is_file():
                return False
            try:
                return stamp_file.read_text(encoding="utf-8").strip() == expected_hash
            except OSError:
                return False

        if not _is_deps_ready():
            lock_path = self.deps_dir.parent / f".{self.deps_dir.name}.install.lock"
            with _interprocess_file_lock(lock_path):
                # 双重检查：若并发进程刚完成安装，则直接复用不再重复执行 npm ci
                if not _is_deps_ready():
                    self._install_locked_deps(src_pkg, src_lock, pkg_marker, stamp_file, expected_hash)

        self._ensure_bridge_running(node_bin)

    def _install_locked_deps(
        self,
        src_pkg: Path,
        src_lock: Path,
        pkg_marker: Path,
        stamp_file: Path,
        expected_hash: str,
    ) -> None:
        """在持有跨进程锁的前提下按 package-lock.json 安装依赖并原子写入校验标记。"""
        npm_bin = shutil.which("npm.cmd" if os.name == "nt" else "npm") or shutil.which("npm")
        if not npm_bin:
            raise PlayerClientError("未检测到 npm，无法安装 minecraft-protocol 到临时依赖目录")
        self.deps_dir.mkdir(parents=True, exist_ok=True)
        # 清理旧标记，避免半安装状态被并发进程误判为就绪
        if stamp_file.exists():
            try:
                stamp_file.unlink()
            except OSError:
                pass
        # 复制锁定清单至 .tmp/ingame-test/node-deps/ 并使用 npm ci 严格复现安装，零污染仓库目录
        shutil.copyfile(src_pkg, self.deps_dir / "package.json")
        shutil.copyfile(src_lock, self.deps_dir / "package-lock.json")
        print(f"[INFO] 按 package-lock.json 安装 minecraft-protocol 至隔离目录: {self.deps_dir} ...", flush=True)
        proc = subprocess.run(
            [npm_bin, "ci", "--no-audit", "--no-fund", "--omit=dev"],
            cwd=str(self.deps_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
        if proc.returncode != 0 or not pkg_marker.is_file():
            tail = "\n".join((proc.stdout + "\n" + proc.stderr).splitlines()[-30:])
            raise PlayerClientError(f"npm ci 安装 minecraft-protocol 失败（exit={proc.returncode}）:\n{tail}")
        tmp_stamp = self.deps_dir / f".lock.sha256.{os.getpid()}.tmp"
        tmp_stamp.write_text(expected_hash + "\n", encoding="utf-8")
        os.replace(tmp_stamp, stamp_file)

    def _ensure_bridge_running(self, node_bin: str) -> None:
        if self._proc is not None and self._proc.poll() is None:
            return

        env = os.environ.copy()
        node_modules = str(self.deps_dir / "node_modules")
        env["NODE_PATH"] = (
            f"{node_modules}{os.pathsep}{env['NODE_PATH']}" if env.get("NODE_PATH") else node_modules
        )

        self._proc = subprocess.Popen(
            [node_bin, str(self.bridge_dir / "bridge.mjs")],
            cwd=str(self.deps_dir),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
        )
        self._reader_thread = threading.Thread(target=self._read_stdout, name="mc-bridge-stdout", daemon=True)
        self._stderr_thread = threading.Thread(target=self._read_stderr, name="mc-bridge-stderr", daemon=True)
        self._reader_thread.start()
        self._stderr_thread.start()

        if not self._atexit_registered:
            atexit.register(self.close_all)
            self._atexit_registered = True

    def connect(self, *, host: str, port: int, username: str, timeout: float = 20.0) -> PlayerClient:
        if host.strip().lower() not in _LOOPBACK_HOSTS:
            raise PlayerClientError(f"出于隔离安全限制，无头客户端仅允许连接本机回环地址，拒绝 host={host!r}")
        self.ensure_ready()
        with self._lock:
            client_id = f"p{self._next_client_seq}"
            self._next_client_seq += 1
            client = PlayerClient(self, client_id, username)
            self._clients[client_id] = client

        try:
            resp = self._rpc(
                {
                    "op": "connect",
                    "id": client_id,
                    "host": host,
                    "port": port,
                    "username": username,
                    "version": self.mc_version,
                    "timeoutMs": int(timeout * 1000),
                },
                timeout=timeout + 5.0,
            )
            if not resp.get("ok"):
                raise PlayerClientError(f"无头玩家 {username} 登录失败: {resp.get('error')}")
            return client
        except Exception:
            with self._lock:
                self._clients.pop(client_id, None)
            raise

    def send_command(self, client_id: str, command: str) -> None:
        resp = self._rpc({"op": "command", "id": client_id, "command": command}, timeout=10.0)
        if not resp.get("ok"):
            raise PlayerClientError(f"玩家命令发送失败: {resp.get('error')}")

    def disconnect_client(self, client_id: str) -> None:
        if self._proc is None or self._proc.poll() is not None:
            return
        try:
            self._rpc({"op": "disconnect", "id": client_id}, timeout=5.0)
        except Exception:
            pass
        finally:
            with self._lock:
                self._clients.pop(client_id, None)

    def close_all(self) -> None:
        proc = self._proc
        if proc is None:
            return
        try:
            if proc.poll() is None:
                try:
                    self._rpc({"op": "shutdown"}, timeout=3.0)
                except Exception:
                    pass
                try:
                    proc.wait(timeout=3.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=3.0)
        finally:
            self._proc = None
            with self._lock:
                for client in self._clients.values():
                    client._on_disconnect("manager closed")
                self._clients.clear()

    def _rpc(self, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
        if self._proc is None or self._proc.poll() is not None or self._proc.stdin is None:
            stderr_tail = "\n".join(self._stderr_lines[-20:])
            raise PlayerClientError(f"Node 桥接进程未运行:\n{stderr_tail}")

        ev = threading.Event()
        holder: dict[str, Any] = {}
        with self._lock:
            req_id = self._next_req_id
            self._next_req_id += 1
            self._pending[req_id] = (ev, holder)

        wire = dict(payload)
        wire["reqId"] = req_id
        with self._write_lock:
            self._proc.stdin.write(json.dumps(wire, ensure_ascii=False) + "\n")
            self._proc.stdin.flush()

        if not ev.wait(timeout=timeout):
            with self._lock:
                self._pending.pop(req_id, None)
            stderr_tail = "\n".join(self._stderr_lines[-20:])
            raise TimeoutError(f"Node 桥接 RPC 超时（op={payload.get('op')}, {timeout:.1f}s）:\n{stderr_tail}")

        return holder

    def _read_stdout(self) -> None:
        assert self._proc is not None and self._proc.stdout is not None
        for raw_line in self._proc.stdout:
            line = raw_line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue

            if "reqId" in msg:
                req_id = int(msg["reqId"])
                with self._lock:
                    entry = self._pending.pop(req_id, None)
                if entry is not None:
                    ev, holder = entry
                    holder.update(msg)
                    ev.set()
                continue

            event_type = msg.get("event")
            cid = msg.get("id")
            with self._lock:
                client = self._clients.get(cid) if cid else None
            if client is None:
                continue

            if event_type == "system_chat":
                client._on_system_chat(msg)
            elif event_type == "tab_list":
                client._on_tab_list(msg)
            elif event_type in ("disconnect", "end"):
                client._on_disconnect(str(msg.get("reason", "")))
            elif event_type == "error":
                client._on_disconnect(str(msg.get("error", "")))

        # 桥接退出后唤醒所有挂起 RPC
        with self._lock:
            for ev, holder in self._pending.values():
                holder.update({"ok": False, "error": "bridge process exited unexpectedly"})
                ev.set()
            self._pending.clear()

    def _read_stderr(self) -> None:
        assert self._proc is not None and self._proc.stderr is not None
        for line in self._proc.stderr:
            self._stderr_lines.append(line.rstrip("\r\n"))
            if len(self._stderr_lines) > 200:
                del self._stderr_lines[:-200]
