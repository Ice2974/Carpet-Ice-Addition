"""游戏内自动化测试框架自身缺陷的轻量可重复回归单元测试。

全部测试仅在 tempfile.TemporaryDirectory() 与内存 Mock 上运行，
不启动 Minecraft 服务端、不修改真实存档或仓库文件。

运行方式：
  python -B -m unittest discover -s tools/ingame-test/tests -v
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.dont_write_bytecode = True

TOOL_ROOT = Path(__file__).resolve().parents[1]
if str(TOOL_ROOT) not in sys.path:
    sys.path.insert(0, str(TOOL_ROOT))

import run_tests
from harness.assertions import TestAssertionError
from harness.player_client import ChatMessage, ChatSegment, NodeProtocolClientManager
from harness.rcon import (
    MAX_COMMAND_UTF8_BYTES,
    PACKET_TYPE_AUTH,
    PACKET_TYPE_EXEC,
    PACKET_TYPE_RESPONSE,
    RconClient,
    RconError,
    RconProtocolError,
    RconTransportError,
    RconValidationError,
    assert_loopback_host,
)
from harness.report import write_reports
from harness.runner import CaseSpec, TestContext, determine_exit_code, run_cases
from harness.server import (
    RUN_OWNER_FILENAME,
    SERVER_OWNER_FILENAME,
    RepoFingerprint,
    UnsafeDeletionError,
    create_isolated_run_dir,
    safe_remove_owned_dir,
    validate_mc_version,
)
from suites import core_smoke, machine_status_logger


def _dummy_fingerprint(path: str = "/dummy/repo") -> RepoFingerprint:
    return RepoFingerprint(
        path=path,
        branch="main",
        head_sha="0" * 40,
        head_short_sha="00000000",
        head_subject="test commit",
        dirty=False,
        dirty_files=[],
        working_tree_sha256="clean",
    )


def _create_link_or_junction(link_path: Path, target_dir: Path) -> bool:
    """在当前操作系统上创建指向目录的 junction（Windows）或符号链接（POSIX）。"""
    if os.name == "nt":
        proc = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link_path), str(target_dir)],
            capture_output=True,
            text=True,
        )
        return proc.returncode == 0
    os.symlink(target_dir, link_path, target_is_directory=True)
    return True


class _FakeRcon:
    """支持按命令回调自定义反馈与 Brigadier success/result 的轻量 RCON 替身。"""

    def __init__(self, handler) -> None:
        self._handler = handler
        self._scores: dict[str, int] = {"#ok": 0, "#res": 0}
        self.connected = True
        self.commands: list[str] = []

    def command(self, cmd: str, timeout=None) -> str:
        self.commands.append(cmd)
        if cmd.startswith("scoreboard objectives add "):
            return "Created objective"
        if cmd.startswith("scoreboard players set "):
            parts = cmd.split()
            self._scores[parts[3]] = int(parts[5])
            return "Set score"
        if cmd.startswith("scoreboard players get "):
            holder = cmd.split()[3]
            return f"{holder} has {self._scores.get(holder, 0)} [__cia_test]"
        if cmd.startswith("execute store result score #res __cia_test store success score #ok __cia_test run "):
            inner = cmd.split(" run ", 1)[1]
            feedback, ok, res = self._handler(inner, True)
            self._scores["#ok"] = ok
            self._scores["#res"] = res
            return feedback
        feedback, _ok, _res = self._handler(cmd, False)
        return feedback


class _FakeServer:
    """用于验证日志覆盖、崩溃时机与退出码的可控服务端替身。"""

    def __init__(self, rcon: _FakeRcon, initial_logs: list[str] | None = None) -> None:
        self.host = "127.0.0.1"
        self.mc_port = 25565
        self.rcon_port = 25575
        self.rcon = rcon
        self._logs: list[str] = list(initial_logs or [])
        self.alive = True
        self._exit_code: int | None = None
        self.restart_logs: list[str] = []
        self._world_dir = Path(tempfile.gettempdir()) / "cia_fake_world_unused"

    def is_alive(self) -> bool:
        return self.alive

    def exit_code(self) -> int | None:
        return None if self.alive else (self._exit_code if self._exit_code is not None else 137)

    def kill_simulated(self, rc: int = 137) -> None:
        self.alive = False
        self._exit_code = rc

    def log_mark(self) -> int:
        return len(self._logs)

    def logs_since(self, mark: int = 0) -> list[str]:
        return list(self._logs[mark:])

    def tail_logs(self, count: int = 40) -> list[str]:
        return list(self._logs[-count:])

    def world_dir(self) -> Path:
        return self._world_dir

    def restart(self) -> None:
        self._logs.extend(self.restart_logs)


class _FakePlayer:
    """用于测试 MS-04 权限校验的轻量无头玩家替身。"""

    def __init__(self, username: str, on_command) -> None:
        self.username = username
        self._on_command = on_command
        self._messages: list[ChatMessage] = []
        self._seq = 0
        self.disconnected = False

    def mark(self) -> int:
        return len(self._messages)

    def clear_messages(self) -> None:
        self._messages.clear()

    def messages_since(self, mark: int = 0) -> list[ChatMessage]:
        return list(self._messages[mark:])

    def push_chat(self, text: str, color: str = "white") -> None:
        self._messages.append(
            ChatMessage(
                plain=text,
                segments=(ChatSegment(text=text, color=color),),
                overlay=False,
                raw={"text": text, "color": color},
                received_at=time.monotonic(),
            )
        )

    def send_command(self, cmd: str) -> None:
        self._on_command(self, cmd)

    def wait_chat_contains(self, substring: str, *, since_mark: int = 0, timeout: float = 5.0) -> ChatMessage:
        for msg in self._messages[since_mark:]:
            if substring in msg.plain:
                return msg
        raise TimeoutError(f"未收到 {substring!r}")

    def expect_single_chat_since(self, mark: int, note: str = "") -> ChatMessage:
        msgs = self.messages_since(mark)
        if len(msgs) != 1:
            raise TestAssertionError(f"期望 1 条消息，实际 {len(msgs)}: {[m.plain for m in msgs]}", channel="player_chat")
        return msgs[0]

    def next_barrier_token(self) -> str:
        self._seq += 1
        return f"__CIA_BARRIER_fake_{self._seq}__"

    def wait_for_barrier(self, token: str, timeout: float = 10.0) -> None:
        return None

    def disconnect(self) -> None:
        self.disconnected = True

    def snapshot_messages(self) -> list[dict]:
        return [{"plain": m.plain} for m in self._messages]


# =====================================================================
# 1. P1：版本校验、路径越界与安全删除保护
# =====================================================================


class TestP1PathSafetyAndDeletionProtection(unittest.TestCase):
    def test_validate_mc_version_rejects_traversal_and_unlisted(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "fake-repo"
            repo.mkdir()
            (repo / "settings.json").write_text(
                json.dumps({"versions": ["1.21.1", "1.21.11", "26.4.1"]}),
                encoding="utf-8",
            )
            self.assertEqual(validate_mc_version(repo, "1.21.11"), "1.21.11")

            for bad in ("../../outside", r"..\outside", "1.21.11/evil", "1.21.11:bad", "..", ".", "9.99.99", ""):
                with self.subTest(mc_version=bad):
                    with self.assertRaises(ValueError):
                        validate_mc_version(repo, bad)

    def test_cli_rejects_invalid_mc_version_before_creating_or_deleting_anything(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            fake_repo = base / "repo"
            fake_repo.mkdir()
            (fake_repo / "settings.json").write_text(json.dumps({"versions": ["1.21.11"]}), encoding="utf-8")

            # 在潜在路径穿越落点放置哨兵文件，证明非法参数绝不会创建目录或触发清理
            sentinel_dir = base / "outside" / "server"
            sentinel_dir.mkdir(parents=True)
            sentinel_file = sentinel_dir / "sentinel.txt"
            sentinel_file.write_text("DO_NOT_DELETE", encoding="utf-8")

            fake_tool_root = base / "tool-repo" / "tools" / "ingame-test"
            fake_tool_root.mkdir(parents=True)
            with mock.patch.object(run_tests, "TOOL_ROOT", fake_tool_root):
                rc = run_tests.main(
                    [
                        "--target-repo",
                        str(fake_repo),
                        "--mc-version",
                        "../../../../outside",
                        "--suite",
                        "core_smoke",
                    ]
                )

            self.assertEqual(rc, 2)
            self.assertTrue(sentinel_file.is_file())
            self.assertEqual(sentinel_file.read_text(encoding="utf-8"), "DO_NOT_DELETE")
            self.assertFalse((base / "tool-repo" / ".tmp" / "ingame-test").exists())

    def test_safe_remove_owned_dir_protects_outside_unowned_and_links(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            tmp_root = base / "isolated_tmp"
            outside_dir = base / "outside_precious"
            outside_dir.mkdir()
            outside_sentinel = outside_dir / "precious.txt"
            outside_sentinel.write_text("KEEP_ME", encoding="utf-8")

            # 1) 正常拥有所有权的目录允许安全删除
            run_dir, token = create_isolated_run_dir(tmp_root, "core_smoke", "1.21.11")
            owned_server = run_dir / "server"
            owned_server.mkdir()
            (owned_server / SERVER_OWNER_FILENAME).write_text(
                json.dumps({"owner_token": token}), encoding="utf-8"
            )
            (owned_server / "temp.dat").write_text("ok", encoding="utf-8")
            self.assertTrue(
                safe_remove_owned_dir(owned_server, allowed_root=tmp_root, expected_owner_token=token)
            )
            self.assertFalse(owned_server.exists())

            # 2) 缺少所有权标记或 token 不匹配时拒绝删除
            run_dir2, token2 = create_isolated_run_dir(tmp_root, "core_smoke", "1.21.11")
            unowned = run_dir2 / "server"
            unowned.mkdir()
            unowned_sentinel = unowned / "keep.txt"
            unowned_sentinel.write_text("UNOWNED", encoding="utf-8")
            with self.assertRaises(UnsafeDeletionError):
                safe_remove_owned_dir(unowned, allowed_root=tmp_root, expected_owner_token=token2)
            self.assertTrue(unowned_sentinel.is_file())

            (unowned / SERVER_OWNER_FILENAME).write_text(
                json.dumps({"owner_token": "wrong_token"}), encoding="utf-8"
            )
            with self.assertRaises(UnsafeDeletionError):
                safe_remove_owned_dir(unowned, allowed_root=tmp_root, expected_owner_token=token2)
            self.assertTrue(unowned_sentinel.is_file())

            # 3) 越界路径（即使包含相同 token）必须拒绝删除
            (outside_dir / SERVER_OWNER_FILENAME).write_text(
                json.dumps({"owner_token": token2}), encoding="utf-8"
            )
            (base / RUN_OWNER_FILENAME).write_text(json.dumps({"owner_token": token2}), encoding="utf-8")
            with self.assertRaises(UnsafeDeletionError):
                safe_remove_owned_dir(outside_dir, allowed_root=tmp_root, expected_owner_token=token2)
            self.assertTrue(outside_sentinel.is_file())

            # 4) 目标本身为 Windows junction / symlink 指向外部哨兵目录时，拒绝删除且哨兵完好
            run_dir3, token3 = create_isolated_run_dir(tmp_root, "core_smoke", "1.21.11")
            link_server = run_dir3 / "server"
            self.assertTrue(_create_link_or_junction(link_server, outside_dir))
            try:
                with self.assertRaises(UnsafeDeletionError):
                    safe_remove_owned_dir(link_server, allowed_root=tmp_root, expected_owner_token=token3)
                self.assertTrue(outside_sentinel.is_file())
            finally:
                # 仅解除链接本身，不触动目标目录
                if os.name == "nt":
                    os.rmdir(link_server)
                else:
                    link_server.unlink()

            # 5) 子树内潜藏 junction / symlink 时拒绝删除且外部哨兵完好
            run_dir4, token4 = create_isolated_run_dir(tmp_root, "core_smoke", "1.21.11")
            nested_server = run_dir4 / "server"
            nested_server.mkdir()
            (nested_server / SERVER_OWNER_FILENAME).write_text(
                json.dumps({"owner_token": token4}), encoding="utf-8"
            )
            sneaky_link = nested_server / "world_link"
            self.assertTrue(_create_link_or_junction(sneaky_link, outside_dir))
            try:
                with self.assertRaises(UnsafeDeletionError):
                    safe_remove_owned_dir(nested_server, allowed_root=tmp_root, expected_owner_token=token4)
                self.assertTrue(outside_sentinel.is_file())
                self.assertTrue(nested_server.is_dir())
            finally:
                if os.name == "nt":
                    os.rmdir(sneaky_link)
                else:
                    sneaky_link.unlink()

            # 6) 隔离根目录本身为 junction / symlink 时，创建与删除均必须拒绝
            linked_root = base / "linked_tmp_root"
            self.assertTrue(_create_link_or_junction(linked_root, outside_dir))
            try:
                with self.assertRaises(UnsafeDeletionError):
                    create_isolated_run_dir(linked_root, "core_smoke", "1.21.11")
                with self.assertRaises(UnsafeDeletionError):
                    safe_remove_owned_dir(
                        linked_root / "server",
                        allowed_root=linked_root,
                        expected_owner_token=token4,
                    )
                self.assertTrue(outside_sentinel.is_file())
            finally:
                if os.name == "nt":
                    os.rmdir(linked_root)
                else:
                    linked_root.unlink()


# =====================================================================
# 2. P2：同秒并发目录隔离与共享 node-deps 安装锁
# =====================================================================


class TestP2ConcurrencyIsolation(unittest.TestCase):
    def test_same_second_concurrent_run_dirs_are_unique(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_root = Path(td) / "tmp"
            with mock.patch("harness.server.time.strftime", return_value="20261226-120000"):
                with ThreadPoolExecutor(max_workers=8) as pool:
                    results = list(
                        pool.map(
                            lambda _i: create_isolated_run_dir(tmp_root, "core_smoke", "1.21.11"),
                            range(8),
                        )
                    )
            paths = [p for p, _tok in results]
            tokens = [tok for _p, tok in results]
            self.assertEqual(len(set(paths)), 8)
            self.assertEqual(len(set(tokens)), 8)
            for p in paths:
                self.assertTrue((p / RUN_OWNER_FILENAME).is_file())

    def test_shared_node_deps_install_is_serialized_and_deduplicated(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            bridge_dir = base / "bridge"
            deps_dir = base / "node-deps"
            bridge_dir.mkdir()
            (bridge_dir / "package.json").write_text('{"name":"test"}', encoding="utf-8")
            (bridge_dir / "package-lock.json").write_text('{"lockfileVersion":3}', encoding="utf-8")

            install_calls = 0
            count_lock = threading.Lock()

            def _fake_install(self_mgr, src_pkg, src_lock, pkg_marker, stamp_file, expected_hash):
                nonlocal install_calls
                with count_lock:
                    install_calls += 1
                time.sleep(0.15)
                pkg_marker.parent.mkdir(parents=True, exist_ok=True)
                pkg_marker.write_text('{"version":"1.68.0"}', encoding="utf-8")
                stamp_file.write_text(expected_hash + "\n", encoding="utf-8")

            managers = [NodeProtocolClientManager(bridge_dir, deps_dir, "1.21.11") for _ in range(4)]
            with (
                mock.patch("harness.player_client.shutil.which", return_value="node"),
                mock.patch.object(NodeProtocolClientManager, "_install_locked_deps", _fake_install),
                mock.patch.object(NodeProtocolClientManager, "_ensure_bridge_running", lambda self, _n: None),
            ):
                with ThreadPoolExecutor(max_workers=4) as pool:
                    list(pool.map(lambda m: m.ensure_ready(), managers))

            self.assertEqual(install_calls, 1)


# =====================================================================
# 3. P2：启动阶段与重启阶段异常日志检测
# =====================================================================


class TestP2StartupAndRestartLogs(unittest.TestCase):
    def test_smoke01_detects_startup_stage_error_logs(self) -> None:
        def _handler(cmd: str, _wrapped: bool):
            if cmd == "carpet commandMachineStatus":
                return ("commandMachineStatus current value: ops", 1, 1)
            if cmd == "machineStatus list":
                return ("Machine Status List (empty)", 1, 0)
            return ("ok", 1, 1)

        server = _FakeServer(
            _FakeRcon(_handler),
            initial_logs=[
                "[12:00:01] [main/INFO] Starting server",
                "[12:00:02] [Server thread/ERROR] (CarpetIceAddition) Failed to load config",
                "[12:00:03] [Server thread/INFO] Done (1.0s)! For help, type \"help\"",
            ],
        )
        ctx = TestContext(server, case_index=0)
        with self.assertRaises(TestAssertionError) as cm:
            core_smoke.smoke_startup_and_commands(ctx)
        self.assertEqual(cm.exception.channel, "server_log")
        self.assertIn("Failed to load config", str(cm.exception))

    def test_smoke04_detects_restart_stage_error_logs(self) -> None:
        tick_counter = [100]

        def _handler(cmd: str, _wrapped: bool):
            if cmd.startswith("execute in ") and " if block " in cmd:
                return ("Test passed", 1, 1)
            if cmd == "time query gametime":
                tick_counter[0] += 5
                return (f"The time is {tick_counter[0]}", 1, tick_counter[0])
            if cmd.startswith("machineStatus "):
                return ("ok", 1, 1)
            return ("ok", 1, 1)

        server = _FakeServer(_FakeRcon(_handler), initial_logs=["[12:00:01] [main/INFO] Ready"])
        server.restart_logs = [
            "[12:00:10] [Server thread/INFO] Stopping server",
            "[12:00:12] [Server thread/ERROR] (Minecraft) Crash during restart reload",
        ]
        ctx = TestContext(server, case_index=0)
        with self.assertRaises(TestAssertionError) as cm:
            core_smoke.smoke_server_restart_persistence(ctx)
        self.assertEqual(cm.exception.channel, "server_log")
        self.assertIn("Crash during restart reload", str(cm.exception))


# =====================================================================
# 4. P2：Brigadier 合法零返回值 vs 命令失败零返回值
# =====================================================================


class TestP2BrigadierZeroSemantics(unittest.TestCase):
    def test_valid_empty_list_passes_while_failed_zero_fails(self) -> None:
        # 1) 合法空列表：success=1, result=0 -> SMOKE-01 应通过
        def _ok_empty(cmd: str, _wrapped: bool):
            if cmd == "carpet commandMachineStatus":
                return ("commandMachineStatus current value: ops", 1, 1)
            if cmd == "machineStatus list":
                return ("No matching machine records were found", 1, 0)
            return ("ok", 1, 1)

        ctx_ok = TestContext(_FakeServer(_FakeRcon(_ok_empty)), case_index=0)
        core_smoke.smoke_startup_and_commands(ctx_ok)

        # 2) 命令未注册或执行失败：success=0, result=0 -> SMOKE-01 必须失败
        def _failed_cmd(cmd: str, _wrapped: bool):
            if cmd == "carpet commandMachineStatus":
                return ("commandMachineStatus current value: ops", 1, 1)
            if cmd == "machineStatus list":
                return ("Unknown or incomplete command", 0, 0)
            return ("ok", 1, 1)

        ctx_fail = TestContext(_FakeServer(_FakeRcon(_failed_cmd)), case_index=0)
        with self.assertRaises(TestAssertionError) as cm:
            core_smoke.smoke_startup_and_commands(ctx_fail)
        self.assertEqual(cm.exception.channel, "brigadier")
        self.assertIn("success=0", str(cm.exception))


# =====================================================================
# 5. P2：MS-04 权限测试加强（防空响应与规则未生效假阳性）
# =====================================================================


class TestP2Ms04PermissionStrength(unittest.TestCase):
    def _run_ms04_with_behavior(
        self,
        *,
        rule_apply_ok: bool = True,
        deny_returns_empty: bool = False,
        non_op_is_actually_op: bool = False,
        allow_returns_list: bool = True,
    ) -> None:
        rules = {"commandMachineStatus": "ops", "commandLog": "true", "language": "none"}
        subscribed: set[str] = set()
        players: list[_FakePlayer] = []

        def _rcon_handler(cmd: str, _wrapped: bool):
            if cmd == "time query gametime":
                return ("The time is 200", 1, 200)
            if cmd.startswith("carpet "):
                parts = cmd.split()
                if len(parts) == 2:
                    rule = parts[1]
                    return (f"{rule} current value: {rules.get(rule, 'unknown')}", 1, 1)
                if len(parts) == 3:
                    rule, val = parts[1], parts[2]
                    if not rule_apply_ok and rule == "commandMachineStatus":
                        return ("Unknown rule", 0, 0)
                    rules[rule] = val
                    return (f"{rule}: {val}, [Change permanently?]", 1, 1)
            if cmd.startswith("execute in ") and " if block " in cmd:
                return ("Test passed", 1, 1)
            if "setblock" in cmd and "powered=true" in cmd:
                for p in players:
                    if p.username in subscribed:
                        p.push_chat("[Machine Status] m04_farm: Stopped → Running")
                return ("Changed the block", 1, 1)
            if cmd.startswith("machineStatus add"):
                return ("Added machine m04_farm", 1, 1)
            return ("ok", 1, 1)

        def _on_player_cmd(player: _FakePlayer, cmd: str) -> None:
            if cmd == "machineStatus list":
                val = rules["commandMachineStatus"]
                allowed = (val == "true") or (val == "ops" and non_op_is_actually_op)
                if allowed:
                    if allow_returns_list:
                        player.push_chat("======== Machine Status List ========\n[Stopped] m04_farm")
                else:
                    if not deny_returns_empty:
                        player.push_chat("command.unknown.command", color="red")
                        player.push_chat("machineStatus listcommand.context.here", color="red")
            elif cmd == "log machineStatus":
                subscribed.add(player.username)
                player.push_chat(f"{player.username} subscribed to machineStatus.", color="gray")

        class _FakeManager:
            def connect(self, *, host, port, username, timeout=20.0):
                p = _FakePlayer(username, _on_player_cmd)
                players.append(p)
                return p

        server = _FakeServer(_FakeRcon(_rcon_handler))
        ctx = TestContext(server, case_index=0, player_factory=lambda: _FakeManager())
        with mock.patch("harness.runner.wait_ticks", return_value=(200, 202)):
            machine_status_logger.ms04_permission_independence(ctx)

    def test_ms04_passes_under_correct_behavior(self) -> None:
        self._run_ms04_with_behavior()

    def test_ms04_rejects_empty_response_as_permission_denial(self) -> None:
        with self.assertRaises(TestAssertionError) as cm:
            self._run_ms04_with_behavior(deny_returns_empty=True)
        self.assertIn("空响应", str(cm.exception))

    def test_ms04_rejects_failed_rule_setting(self) -> None:
        with self.assertRaises(TestAssertionError) as cm:
            self._run_ms04_with_behavior(rule_apply_ok=False)
        self.assertEqual(cm.exception.channel, "brigadier")

    def test_ms04_rejects_non_op_actually_having_op_permission(self) -> None:
        with self.assertRaises(TestAssertionError) as cm:
            self._run_ms04_with_behavior(non_op_is_actually_op=True)
        self.assertIn("Machine Status List", str(cm.exception))

    def test_ms04_rejects_missing_positive_control_output(self) -> None:
        with self.assertRaises(TestAssertionError) as cm:
            self._run_ms04_with_behavior(allow_returns_list=False)
        self.assertIn("Machine Status List", str(cm.exception))


# =====================================================================
# 6. P2：退出码语义、服务端崩溃检测与未执行用例报告
# =====================================================================


class TestP2ExitCodesAndServerCrashHandling(unittest.TestCase):
    def _make_rcon_handler(self):
        tick_counter = [100]

        def _handler(cmd: str, _wrapped: bool):
            if cmd == "time query gametime":
                tick_counter[0] += 5
                return (f"The time is {tick_counter[0]}", 1, tick_counter[0])
            return ("ok", 1, 1)

        return _handler

    def test_mid_run_server_crash_returns_exit_2_and_marks_not_run(self) -> None:
        server = _FakeServer(_FakeRcon(self._make_rcon_handler()))

        def _c1(_ctx: TestContext) -> None:
            return None

        def _c2(_ctx: TestContext) -> None:
            server.kill_simulated(rc=139)
            raise ConnectionResetError("server crashed mid-case")

        def _c3(_ctx: TestContext) -> None:
            raise AssertionError("should never execute after crash")

        cases = [
            CaseSpec("C-01", "case 1", _c1),
            CaseSpec("C-02", "case 2", _c2),
            CaseSpec("C-03", "case 3", _c3),
        ]
        suite_run = run_cases(server, cases)
        exit_code = determine_exit_code(suite_run.results, suite_run.infra_error)

        self.assertEqual(exit_code, 2)
        self.assertIsNotNone(suite_run.infra_error)
        self.assertEqual([r.status for r in suite_run.results], ["PASS", "ERROR", "NOT_RUN"])
        self.assertEqual(suite_run.results[1].outcome_kind, "infra_error")
        self.assertEqual(suite_run.results[2].outcome_kind, "not_run")

        with tempfile.TemporaryDirectory() as td:
            json_path, md_path = write_reports(
                Path(td),
                suite_name="crash_test",
                suite_description="crash test",
                mc_version="1.21.11",
                target_repo=_dummy_fingerprint(),
                tool_repo=_dummy_fingerprint(),
                results=suite_run.results,
                manual_only_notes=[],
                client_backend="disabled",
                exit_code=exit_code,
                infra_error=suite_run.infra_error,
            )
            payload = json.loads(json_path.read_text(encoding="utf-8"))
            md_text = md_path.read_text(encoding="utf-8")
            self.assertEqual(payload["status"], "INFRA_ERROR")
            self.assertEqual(payload["exit_code"], 2)
            self.assertEqual(payload["summary"]["not_run"], 1)
            self.assertEqual(payload["summary"]["executed"], 2)
            self.assertIn("未执行用例清单（NOT_RUN）", md_text)
            self.assertIn("C-03", md_text)

    def test_crash_at_end_of_final_case_is_caught_as_exit_2(self) -> None:
        server = _FakeServer(_FakeRcon(self._make_rcon_handler()))

        def _last_case(_ctx: TestContext) -> None:
            # 模拟最后一个用例快结束瞬间服务端崩溃（未抛异常）
            server.kill_simulated(rc=134)

        suite_run = run_cases(server, [CaseSpec("LAST-01", "final case", _last_case)])
        exit_code = determine_exit_code(suite_run.results, suite_run.infra_error)

        self.assertEqual(exit_code, 2)
        self.assertEqual(suite_run.results[0].status, "ERROR")
        self.assertEqual(suite_run.results[0].failure_channel, "server_exited")
        self.assertIsNotNone(suite_run.infra_error)

    def test_crash_right_before_final_summary_probe_is_caught_as_exit_2(self) -> None:
        gametime_calls = 0

        def _handler(cmd: str, _wrapped: bool):
            nonlocal gametime_calls
            if cmd == "time query gametime":
                gametime_calls += 1
                # 用例 teardown 中的 wait_ticks 先成功，最终汇总前探针时服务端崩溃
                if gametime_calls >= 3:
                    server.kill_simulated(rc=137)
                    raise ConnectionResetError("broken pipe on final probe")
                return (f"The time is {100 + gametime_calls * 5}", 1, 100 + gametime_calls * 5)
            return ("ok", 1, 1)

        server = _FakeServer(_FakeRcon(_handler))
        suite_run = run_cases(server, [CaseSpec("LAST-02", "final probe crash", lambda _ctx: None)])
        exit_code = determine_exit_code(suite_run.results, suite_run.infra_error)

        self.assertEqual(exit_code, 2)
        self.assertIsNotNone(suite_run.infra_error)
        self.assertEqual(suite_run.infra_error["stage"], "server_exited_before_summary")

    def test_negative_case_does_not_false_pass_when_server_crashes(self) -> None:
        server = _FakeServer(_FakeRcon(self._make_rcon_handler()))

        def _neg_case(_ctx: TestContext) -> None:
            server.kill_simulated(rc=137)
            raise TimeoutError("simulated timeout caused by server crash")

        cases = [
            CaseSpec(
                "NEG-CRASH",
                "negative case during crash",
                _neg_case,
                expect_failure=True,
                expected_error_types=(TimeoutError,),
            )
        ]
        suite_run = run_cases(server, cases)
        self.assertEqual(suite_run.results[0].status, "ERROR")
        self.assertEqual(suite_run.results[0].outcome_kind, "infra_error")
        self.assertEqual(determine_exit_code(suite_run.results, suite_run.infra_error), 2)

    def test_real_assertion_failure_with_healthy_server_returns_exit_1(self) -> None:
        server = _FakeServer(_FakeRcon(self._make_rcon_handler()))

        def _bad_assert(_ctx: TestContext) -> None:
            raise TestAssertionError("real failure", channel="feedback")

        suite_run = run_cases(server, [CaseSpec("FAIL-01", "real failure", _bad_assert)])
        self.assertEqual(suite_run.results[0].status, "FAIL")
        self.assertIsNone(suite_run.infra_error)
        self.assertEqual(determine_exit_code(suite_run.results, suite_run.infra_error), 1)


# =====================================================================
# 7. P2（二轮审查）：RCON 异常细分、1440/1441 字节边界与基础设施分类
# =====================================================================


class _MiniLoopbackRconServer:
    """运行在 127.0.0.1 动态端口上的最小 RCON 协议替身，用于精确测试边界与故障分类。"""

    def __init__(self, mode: str = "echo", password: str = "secret") -> None:
        self.mode = mode
        self.password = password
        self.received_commands: list[str] = []
        self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._srv.bind(("127.0.0.1", 0))
        self._srv.listen(4)
        self.port = int(self._srv.getsockname()[1])
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _recv_exact(self, conn: socket.socket, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = conn.recv(n - len(buf))
            if not chunk:
                return b""
            buf.extend(chunk)
        return bytes(buf)

    def _send_frame(self, conn: socket.socket, req_id: int, ptype: int, payload: str) -> None:
        body = payload.encode("utf-8")
        frame = struct.pack("<iii", 4 + 4 + len(body) + 2, req_id, ptype) + body + b"\x00\x00"
        conn.sendall(frame)

    def _serve(self) -> None:
        self._srv.settimeout(0.2)
        while not self._stop.is_set():
            try:
                conn, _ = self._srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with conn:
                conn.settimeout(2.0)
                self._handle_conn(conn)

    def _handle_conn(self, conn: socket.socket) -> None:
        while not self._stop.is_set():
            hdr = self._recv_exact(conn, 4)
            if not hdr:
                return
            (plen,) = struct.unpack("<i", hdr)
            body = self._recv_exact(conn, plen)
            if len(body) < plen:
                return
            req_id, ptype = struct.unpack("<ii", body[:8])
            text = body[8:-2].decode("utf-8", errors="replace")

            if ptype == PACKET_TYPE_AUTH:
                if self.mode == "bad_auth" or text != self.password:
                    self._send_frame(conn, -1, PACKET_TYPE_EXEC, "")
                else:
                    self._send_frame(conn, req_id, PACKET_TYPE_EXEC, "")
                continue

            self.received_commands.append(text)
            if self.mode == "close_on_exec":
                return
            if self.mode == "timeout_on_exec":
                time.sleep(0.6)
                return
            if self.mode == "bad_resp_id":
                self._send_frame(conn, req_id + 99, PACKET_TYPE_RESPONSE, "wrong id")
                return
            if self.mode == "bad_packet_len":
                conn.sendall(struct.pack("<i", 2))
                return
            self._send_frame(conn, req_id, PACKET_TYPE_RESPONSE, f"ECHO:{len(text.encode('utf-8'))}:{text[:16]}")

    def close(self) -> None:
        self._stop.set()
        try:
            self._srv.close()
        except OSError:
            pass
        self._thread.join(timeout=2.0)


class TestP2RconExceptionTaxonomyAndClassification(unittest.TestCase):
    def test_exception_hierarchy_and_loopback_validation(self) -> None:
        self.assertTrue(issubclass(RconValidationError, RconError))
        self.assertTrue(issubclass(RconTransportError, RconError))
        self.assertTrue(issubclass(RconProtocolError, RconError))
        self.assertFalse(issubclass(RconValidationError, RconTransportError))
        self.assertFalse(issubclass(RconValidationError, RconProtocolError))
        self.assertFalse(issubclass(RconTransportError, TimeoutError))

        with self.assertRaises(RconValidationError) as cm:
            assert_loopback_host("8.8.8.8")
        self.assertIsInstance(cm.exception, RconError)

        disconnected = RconClient("127.0.0.1", 25575, "secret")
        with self.assertRaises(RconTransportError):
            disconnected.command("list")

    def test_1440_1441_utf8_boundaries_multibyte_and_connection_remains_usable(self) -> None:
        srv = _MiniLoopbackRconServer(mode="echo")
        client = RconClient("127.0.0.1", srv.port, "secret", timeout=2.0)
        try:
            client.connect()

            # 1) 精确 1440 UTF-8 字节 ASCII 命令（含带前导 / 归一化）必须成功
            cmd_1440 = "a" * MAX_COMMAND_UTF8_BYTES
            resp_1440 = client.command(cmd_1440)
            self.assertTrue(resp_1440.startswith("ECHO:1440:"))
            resp_slash = client.command("/" + cmd_1440)
            self.assertTrue(resp_slash.startswith("ECHO:1440:"))

            # 2) 1441 UTF-8 字节 ASCII 命令必须抛出 RconValidationError 且不发包
            sent_before = len(srv.received_commands)
            with self.assertRaises(RconValidationError):
                client.command("a" * (MAX_COMMAND_UTF8_BYTES + 1))
            self.assertEqual(len(srv.received_commands), sent_before)

            # 3) 多字节 UTF-8 字符边界：480 个中文字符 = 1440 字节成功；1441 / 1443 字节拒绝
            cn_1440 = "测" * 480
            self.assertEqual(len(cn_1440.encode("utf-8")), 1440)
            self.assertTrue(client.command(cn_1440).startswith("ECHO:1440:"))

            with self.assertRaises(RconValidationError):
                client.command(cn_1440 + "a")  # 1441 字节
            with self.assertRaises(RconValidationError):
                client.command("测" * 481)  # 1443 字节
            with self.assertRaises(RconValidationError):
                client.command("say hi\x00bad")

            # 4) 多次参数校验失败后，同一 RCON 连接仍可正常执行下一条合法命令
            ok_resp = client.command("time query gametime")
            self.assertEqual(ok_resp, "ECHO:19:time query gamet")
        finally:
            client.close()
            srv.close()

    def test_real_disconnect_timeout_and_protocol_errors_are_accurately_typed(self) -> None:
        # 1) 认证失败 -> RconProtocolError
        srv_auth = _MiniLoopbackRconServer(mode="bad_auth")
        try:
            c = RconClient("127.0.0.1", srv_auth.port, "secret", timeout=1.0)
            with self.assertRaises(RconProtocolError):
                c.connect()
            c.close()
        finally:
            srv_auth.close()

        # 2) 执行期间连接被关闭 -> RconTransportError
        srv_close = _MiniLoopbackRconServer(mode="close_on_exec")
        try:
            c = RconClient("127.0.0.1", srv_close.port, "secret", timeout=1.0)
            c.connect()
            with self.assertRaises(RconTransportError):
                c.command("list")
            c.close()
        finally:
            srv_close.close()

        # 3) socket 读取超时 -> RconTransportError（非裸 TimeoutError）
        srv_to = _MiniLoopbackRconServer(mode="timeout_on_exec")
        try:
            c = RconClient("127.0.0.1", srv_to.port, "secret", timeout=0.15)
            c.connect()
            with self.assertRaises(RconTransportError):
                c.command("list", timeout=0.15)
            c.close()
        finally:
            srv_to.close()

        # 4) 响应 ID 不匹配 / 非法包长度 -> RconProtocolError
        for proto_mode in ("bad_resp_id", "bad_packet_len"):
            with self.subTest(mode=proto_mode):
                srv_p = _MiniLoopbackRconServer(mode=proto_mode)
                try:
                    c = RconClient("127.0.0.1", srv_p.port, "secret", timeout=1.0)
                    c.connect()
                    with self.assertRaises(RconProtocolError):
                        c.command("list")
                    c.close()
                finally:
                    srv_p.close()

    def _make_healthy_handler(self):
        tick_counter = [100]

        def _handler(cmd: str, _wrapped: bool):
            if cmd == "time query gametime":
                tick_counter[0] += 5
                return (f"The time is {tick_counter[0]}", 1, tick_counter[0])
            if len(cmd.lstrip("/").encode("utf-8")) > MAX_COMMAND_UTF8_BYTES:
                raise RconValidationError("RCON 命令超出入站长度限制")
            return ("ok", 1, 1)

        return _handler

    def test_rcon_validation_error_is_case_error_exit_1_and_continues_remaining_cases(self) -> None:
        server = _FakeServer(_FakeRcon(self._make_healthy_handler()))
        c2_ran = False

        def _c1(ctx: TestContext) -> None:
            ctx.rcon("say " + "x" * (MAX_COMMAND_UTF8_BYTES + 10))

        def _c2(ctx: TestContext) -> None:
            nonlocal c2_ran
            c2_ran = True
            self.assertEqual(ctx.rcon("list"), "ok")

        suite_run = run_cases(
            server,
            [
                CaseSpec("VAL-01", "overlong rcon command", _c1),
                CaseSpec("VAL-02", "subsequent healthy case", _c2),
            ],
        )
        exit_code = determine_exit_code(suite_run.results, suite_run.infra_error)

        self.assertTrue(c2_ran)
        self.assertIsNone(suite_run.infra_error)
        self.assertEqual(exit_code, 1)
        self.assertEqual([r.status for r in suite_run.results], ["ERROR", "PASS"])
        self.assertEqual(suite_run.results[0].outcome_kind, "error")
        self.assertEqual(suite_run.results[0].failure_channel, "rcon_validation_error")

        with tempfile.TemporaryDirectory() as td:
            json_path, _ = write_reports(
                Path(td),
                suite_name="validation_error_test",
                suite_description="validation error test",
                mc_version="1.21.11",
                target_repo=_dummy_fingerprint(),
                tool_repo=_dummy_fingerprint(),
                results=suite_run.results,
                manual_only_notes=[],
                client_backend="disabled",
                exit_code=exit_code,
                infra_error=suite_run.infra_error,
            )
            payload = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "FAILED")
            self.assertEqual(payload["exit_code"], 1)
            self.assertEqual(payload["summary"]["not_run"], 0)

    def test_bridge_broken_pipe_is_not_an_rcon_disconnect(self) -> None:
        server = _FakeServer(_FakeRcon(self._make_healthy_handler()))
        bridge = NodeProtocolClientManager(Path.cwd(), Path.cwd(), "1.21.11")
        proc = mock.Mock()
        proc.poll.return_value = None
        proc.stdin.write.side_effect = BrokenPipeError("桥接进程已退出")

        def _write_to_bridge(_ctx: TestContext) -> None:
            with mock.patch.object(bridge, "_proc", proc):
                bridge._rpc({"op": "list"}, timeout=0.1)

        run = run_cases(server, [
            CaseSpec("PIPE-01", "桥接管道断开", _write_to_bridge),
            CaseSpec("PIPE-02", "后续 RCON 命令", lambda ctx: ctx.rcon("list")),
        ])
        proc.stdin.write.assert_called_once()
        self.assertIsNone(run.infra_error)
        self.assertEqual(run.results[0].failure_channel, "unexpected_exception")
        self.assertEqual([r.status for r in run.results], ["ERROR", "PASS"])
        self.assertEqual(determine_exit_code(run.results, run.infra_error), 1)

    def test_first_unfreeze_failure_aborts_suite_even_if_retry_would_succeed(self) -> None:
        healthy = self._make_healthy_handler()
        for exc_cls, channel in (
            (RconProtocolError, "rcon_protocol_error"),
            (RconTransportError, "rcon_transport_error"),
        ):
            with self.subTest(channel=channel):
                frozen = False

                def _handler(cmd: str, wrapped: bool):
                    nonlocal frozen
                    if cmd == "tick freeze":
                        frozen = True
                    elif cmd == "tick unfreeze" and frozen:
                        frozen = False
                        raise exc_cls("首次解冻响应异常")
                    return healthy(cmd, wrapped)

                def _freeze(ctx: TestContext) -> None:
                    with ctx.frozen_ticks():
                        pass

                run = run_cases(_FakeServer(_FakeRcon(_handler)), [
                    CaseSpec("THAW-01", "解冻时发生通信故障", _freeze),
                    CaseSpec("THAW-02", "不应继续运行", lambda _ctx: None),
                ])
                self.assertEqual([r.status for r in run.results], ["ERROR", "NOT_RUN"])
                self.assertEqual(run.results[0].failure_channel, channel)
                self.assertEqual(determine_exit_code(run.results, run.infra_error), 2)

    def test_alive_server_rcon_transport_and_protocol_errors_not_mislabeled_server_exited(self) -> None:
        for exc_cls, expected_channel in (
            (RconTransportError, "rcon_transport_error"),
            (RconProtocolError, "rcon_protocol_error"),
        ):
            with self.subTest(channel=expected_channel):
                server = _FakeServer(_FakeRcon(self._make_healthy_handler()))

                def _fail_case(_ctx: TestContext, _cls=exc_cls) -> None:
                    raise _cls("simulated rcon infra failure while server stays alive")

                suite_run = run_cases(
                    server,
                    [
                        CaseSpec("INFRA-01", "rcon failure", _fail_case),
                        CaseSpec("INFRA-02", "should be not run", lambda _ctx: None),
                    ],
                )
                exit_code = determine_exit_code(suite_run.results, suite_run.infra_error)

                self.assertEqual(exit_code, 2)
                self.assertIsNotNone(suite_run.infra_error)
                self.assertEqual(suite_run.infra_error["channel"], expected_channel)
                self.assertTrue(suite_run.infra_error["server_alive"])
                self.assertEqual([r.status for r in suite_run.results], ["ERROR", "NOT_RUN"])
                self.assertEqual(suite_run.results[0].failure_channel, expected_channel)
                self.assertEqual(suite_run.results[1].failure_channel, expected_channel)

    def test_windows_tcp_rst_delayed_exit_race_still_classified_as_server_exited(self) -> None:
        server = _FakeServer(_FakeRcon(self._make_healthy_handler()))

        def _rst_then_exit(_ctx: TestContext) -> None:
            # 模拟 Windows 强杀瞬间：先触发 RconTransportError，80ms 后进程句柄才报告退出
            def _delayed_kill():
                time.sleep(0.08)
                server.kill_simulated(rc=4294967295)

            threading.Thread(target=_delayed_kill, daemon=True).start()
            raise RconTransportError("RCON 读取数据包失败: ConnectionResetError: WinError 10054")

        suite_run = run_cases(
            server,
            [
                CaseSpec("RACE-01", "rst before exit handle", _rst_then_exit),
                CaseSpec("RACE-02", "remaining case", lambda _ctx: None),
            ],
        )
        self.assertEqual(determine_exit_code(suite_run.results, suite_run.infra_error), 2)
        self.assertEqual(suite_run.results[0].failure_channel, "server_exited")
        self.assertEqual(suite_run.results[1].status, "NOT_RUN")
        self.assertFalse(suite_run.infra_error["server_alive"])

    def test_negative_case_never_swallows_rcon_infra_errors_even_if_in_expected_types(self) -> None:
        for exc_cls, expected_channel in (
            (RconTransportError, "rcon_transport_error"),
            (RconProtocolError, "rcon_protocol_error"),
        ):
            with self.subTest(exc_cls=exc_cls.__name__):
                server = _FakeServer(_FakeRcon(self._make_healthy_handler()))
                cases = [
                    CaseSpec(
                        "NEG-INFRA",
                        "negative case hits rcon infra error",
                        lambda _ctx, _cls=exc_cls: (_ for _ in ()).throw(_cls("infra broken")),
                        expect_failure=True,
                        expected_error_types=(RconError, TimeoutError, AssertionError),
                    )
                ]
                suite_run = run_cases(server, cases)
                self.assertEqual(suite_run.results[0].status, "ERROR")
                self.assertEqual(suite_run.results[0].outcome_kind, "infra_error")
                self.assertEqual(suite_run.results[0].failure_channel, expected_channel)
                self.assertEqual(determine_exit_code(suite_run.results, suite_run.infra_error), 2)

    def test_teardown_scoreboard_and_final_probe_classify_alive_rcon_errors_accurately(self) -> None:
        # 1) 计分板初始化期间发生 RconProtocolError（服务端存活）
        class _FailOnScoreboardRcon(_FakeRcon):
            def command(self, cmd: str, timeout=None) -> str:
                if cmd.startswith("scoreboard objectives add "):
                    raise RconProtocolError("bad response id during scoreboard init")
                return super().command(cmd, timeout=timeout)

        srv_sb = _FakeServer(_FailOnScoreboardRcon(self._make_healthy_handler()))
        res_sb = run_cases(srv_sb, [CaseSpec("SB-01", "never starts", lambda _ctx: None)])
        self.assertEqual(determine_exit_code(res_sb.results, res_sb.infra_error), 2)
        self.assertEqual(res_sb.infra_error["stage"], "scoreboard_init")
        self.assertEqual(res_sb.infra_error["channel"], "rcon_protocol_error")
        self.assertTrue(res_sb.infra_error["server_alive"])
        self.assertEqual(res_sb.results[0].status, "NOT_RUN")

        # 2) teardown 期间发生 RconTransportError（服务端存活）
        fail_unfreeze = [False]
        base_handler = self._make_healthy_handler()

        def _teardown_disconnect(cmd: str, wrapped: bool):
            if fail_unfreeze[0] and cmd == "tick unfreeze":
                raise RconTransportError("RCON 连接被服务端关闭")
            return base_handler(cmd, wrapped)

        srv_td = _FakeServer(_FakeRcon(_teardown_disconnect))

        def _arm_teardown(_ctx: TestContext) -> None:
            fail_unfreeze[0] = True

        res_td = run_cases(
            srv_td,
            [
                CaseSpec("TD-01", "teardown loses rcon", _arm_teardown),
                CaseSpec("TD-02", "should be not run", lambda _ctx: None),
            ],
        )
        self.assertEqual(determine_exit_code(res_td.results, res_td.infra_error), 2)
        self.assertEqual(res_td.results[0].status, "ERROR")
        self.assertEqual(res_td.results[0].failure_channel, "rcon_transport_error")
        self.assertEqual(res_td.results[1].status, "NOT_RUN")
        self.assertTrue(res_td.infra_error["server_alive"])

        # 3) 最终存活探针期间发生 RconTransportError（服务端仍存活）-> 不应误报 server_exited
        gt_calls = [0]

        def _final_probe_rcon_fail(cmd: str, _wrapped: bool):
            if cmd == "time query gametime":
                gt_calls[0] += 1
                if gt_calls[0] >= 3:
                    raise RconTransportError("RCON 读取数据包失败: TimeoutError: timed out")
                return (f"The time is {100 + gt_calls[0] * 5}", 1, 100 + gt_calls[0] * 5)
            return ("ok", 1, 1)

        srv_fp = _FakeServer(_FakeRcon(_final_probe_rcon_fail))
        res_fp = run_cases(srv_fp, [CaseSpec("FP-01", "final probe rcon timeout", lambda _ctx: None)])
        self.assertEqual(determine_exit_code(res_fp.results, res_fp.infra_error), 2)
        self.assertEqual(res_fp.infra_error["channel"], "rcon_transport_error")
        self.assertEqual(res_fp.infra_error["stage"], "rcon_transport_error_before_summary")
        self.assertTrue(res_fp.infra_error["server_alive"])


class TestLaunchSpecReuse(unittest.TestCase):
    """校验 --launch-spec 规格复用的版本匹配与错误退出行为。"""

    def test_launch_spec_rejects_missing_or_mismatched_version(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            repo = root / "repo"
            repo.mkdir()
            (repo / "settings.json").write_text(json.dumps({"versions": ["1.21.11", "1.21.1"]}), encoding="utf-8")
            bad_spec = root / "wrong.json"
            bad_spec.write_text(
                json.dumps({"mcVersion": "1.21.1", "javaExecutable": "java", "mainClass": "Main", "classpath": ["a.jar"]}),
                encoding="utf-8",
            )
            report_dir = root / "report"
            with mock.patch.object(run_tests, "export_launch_spec") as export_mock:
                rc_mismatch = run_tests.main(
                    [
                        "--target-repo", str(repo),
                        "--mc-version", "1.21.11",
                        "--suite", "core_smoke",
                        "--launch-spec", str(bad_spec),
                        "--report-dir", str(report_dir),
                    ]
                )
                self.assertEqual(rc_mismatch, 2)
                export_mock.assert_not_called()

                rc_missing = run_tests.main(
                    [
                        "--target-repo", str(repo),
                        "--mc-version", "1.21.11",
                        "--suite", "core_smoke",
                        "--launch-spec", str(root / "missing.json"),
                        "--report-dir", str(report_dir),
                    ]
                )
                self.assertEqual(rc_missing, 2)
                export_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
