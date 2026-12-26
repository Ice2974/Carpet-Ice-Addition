"""测试用例调度引擎、上下文隔离管理与受控反向验证框架。"""

from __future__ import annotations

from dataclasses import dataclass, field
import time
import traceback
from typing import Any, Callable, Optional

from .assertions import (
    BlockPos,
    CommandOutcome,
    TestAssertionError,
    assert_block,
    assert_contains,
    assert_no_server_errors,
    check_block,
    ensure_scoreboard,
    exec_with_brigadier,
    read_world_json,
)
from .rcon import (
    RconProtocolError,
    RconTransportError,
    RconValidationError,
    strip_formatting_codes,
)
from .server import ManagedServer
from .ticks import frozen_ticks, query_gametime, step_ticks, wait_ticks


@dataclass(frozen=True)
class CaseSpec:
    """单个游戏内测试用例元数据。"""

    case_id: str
    title: str
    fn: Callable[["TestContext"], None]
    tags: tuple[str, ...] = ()
    expect_failure: bool = False
    expected_error_types: tuple[type[BaseException], ...] = (AssertionError, TimeoutError)
    expected_error_substring: str = ""
    requires_client: bool = False


@dataclass
class CaseResult:
    """单个用例的执行结果与失败定位快照。"""

    case_id: str
    title: str
    status: str  # PASS | FAIL | ERROR | NOT_RUN
    outcome_kind: str  # passed | expected_failure_caught | failed | negative_false_pass | error | infra_error | not_run
    duration_sec: float
    expect_failure: bool
    tags: list[str] = field(default_factory=list)
    message: str = ""
    failure_channel: str = ""
    failure_details: dict[str, Any] = field(default_factory=dict)
    command_history: list[dict[str, Any]] = field(default_factory=list)
    recent_server_logs: list[str] = field(default_factory=list)
    player_chat_snapshots: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    traceback_text: str = ""


@dataclass
class SuiteRunResult:
    """整套测试的汇总执行结果（区分用例级失败与服务端意外退出等基础设施错误）。"""

    results: list[CaseResult]
    infra_error: Optional[dict[str, Any]] = None


_INFRA_CHANNELS = frozenset({"server_exited", "rcon_transport_error", "rcon_protocol_error"})


def determine_exit_code(
    results: list[CaseResult],
    infra_error: Optional[dict[str, Any]] = None,
) -> int:
    """统一计算运行器退出码：基础设施故障返回 2，测试失败/用例异常返回 1，全通过返回 0。"""
    if infra_error is not None:
        return 2
    for r in results:
        if r.outcome_kind == "infra_error" or r.failure_channel in _INFRA_CHANNELS or r.status == "NOT_RUN":
            return 2
    for r in results:
        if r.status in ("FAIL", "ERROR"):
            return 1
    return 0


class SuiteRegistry:
    """测试套件注册表。"""

    def __init__(self, name: str, description: str, manual_only_notes: Optional[list[str]] = None) -> None:
        self.name = name
        self.description = description
        self.manual_only_notes = manual_only_notes or []
        self.cases: list[CaseSpec] = []

    def case(
        self,
        case_id: str,
        *,
        title: str,
        tags: tuple[str, ...] = (),
        expect_failure: bool = False,
        expected_error_types: tuple[type[BaseException], ...] = (AssertionError, TimeoutError),
        expected_error_substring: str = "",
        requires_client: bool = False,
    ) -> Callable[[Callable[["TestContext"], None]], Callable[["TestContext"], None]]:
        def decorator(fn: Callable[["TestContext"], None]) -> Callable[["TestContext"], None]:
            self.cases.append(
                CaseSpec(
                    case_id=case_id,
                    title=title,
                    fn=fn,
                    tags=tags,
                    expect_failure=expect_failure,
                    expected_error_types=expected_error_types,
                    expected_error_substring=expected_error_substring,
                    requires_client=requires_client,
                )
            )
            return fn

        return decorator


class TestContext:
    """传递给每个测试用例的隔离执行上下文。"""

    def __init__(
        self,
        server: ManagedServer,
        case_index: int,
        player_factory: Optional[Callable[[], Any]] = None,
    ) -> None:
        self.server = server
        self._case_index = case_index
        self._player_factory = player_factory
        self._player_manager: Any = None
        self._base_x = 128 + case_index * 32
        self._sub_offset = 0
        self._command_history: list[dict[str, Any]] = []
        self._registered_machines: list[str] = []
        self._changed_carpet_rules: dict[str, str] = {}
        self._spawned_bots: list[str] = []
        self._forceload_dims: set[str] = set()
        self._forceloaded_chunks: set[tuple[str, int, int]] = set()
        self._touched_regions: list[tuple[str, BlockPos, BlockPos]] = []
        self._connected_players: list[Any] = []
        self._op_players: set[str] = set()
        self.log_mark = server.log_mark()

    # ---- 空间分配与清理追踪 ----

    def alloc_pos(self, dx: int = 0, dy: int = 0, dz: int = 0, *, ensure_loaded: bool = True) -> BlockPos:
        """分配本用例独占区域的方块坐标（地表在 y=63，空地从 y=64 起），默认自动强加载所在区块。"""
        pos = BlockPos(self._base_x + self._sub_offset * 6 + dx, 64 + dy, dz)
        self._sub_offset += 1
        if ensure_loaded:
            self.ensure_chunk_loaded(pos)
        return pos

    def ensure_chunk_loaded(self, pos: BlockPos, dimension: str = "minecraft:overworld") -> None:
        """确保目标坐标所在区块处于完整加载状态（适配 MC 1.21.9+ 无常驻出生点区块特性）。"""
        self.forceload_add(pos, dimension=dimension)
        self.wait_ticks(1)

    def track_machine(self, name: str) -> None:
        if name not in self._registered_machines:
            self._registered_machines.append(name)

    def untrack_machine(self, name: str) -> None:
        if name in self._registered_machines:
            self._registered_machines.remove(name)

    def track_region(self, p1: BlockPos, p2: BlockPos, dimension: str = "minecraft:overworld") -> None:
        self._touched_regions.append((dimension, p1, p2))

    # ---- RCON 与四通道辅助方法 ----

    def rcon(self, cmd: str, timeout: Optional[float] = None) -> str:
        """执行 RCON 命令并记录审计历史。"""
        resp = strip_formatting_codes(self.server.rcon.command(cmd, timeout=timeout))
        self._command_history.append({"via": "rcon", "command": cmd, "feedback": resp})
        return resp

    def exec_result(self, cmd: str) -> CommandOutcome:
        """单次执行命令并同步采集反馈、Brigadier success 与 result。"""
        outcome = exec_with_brigadier(self.server.rcon, cmd)
        self._command_history.append(
            {
                "via": "rcon+brigadier",
                "command": outcome.command,
                "feedback": outcome.feedback,
                "success": outcome.success,
                "result": outcome.result,
            }
        )
        return outcome

    def rcon_expect_success(self, cmd: str, *, expected_result: Optional[int] = None) -> CommandOutcome:
        """执行命令并断言 Brigadier success == 1（可选断言精确整型 result）。"""
        outcome = self.exec_result(cmd)
        if outcome.success != 1:
            raise TestAssertionError(
                f"命令执行失败（Brigadier success={outcome.success}, result={outcome.result}）: "
                f"cmd={outcome.command!r}, feedback={outcome.feedback!r}",
                channel="brigadier",
                details={"command": outcome.command, "feedback": outcome.feedback, "success": outcome.success, "result": outcome.result},
            )
        if expected_result is not None and outcome.result != expected_result:
            raise TestAssertionError(
                f"命令 Brigadier result 不匹配: cmd={outcome.command!r}, expected={expected_result}, actual={outcome.result}",
                channel="brigadier",
                details={"command": outcome.command, "expected": expected_result, "actual": outcome.result},
            )
        return outcome

    def set_block(
        self,
        pos: BlockPos,
        block_state: str,
        dimension: str = "minecraft:overworld",
        mode: str = "replace",
    ) -> str:
        """在指定维度和坐标放置方块并登记清理区域。"""
        self.track_region(pos, pos, dimension)
        return self.rcon(f"execute in {dimension} run setblock {pos.xyz} {block_state} {mode}")

    def fill(
        self,
        p1: BlockPos,
        p2: BlockPos,
        block_state: str,
        dimension: str = "minecraft:overworld",
        mode: str = "replace",
    ) -> str:
        """在指定维度填充方块区域并登记清理区域。"""
        self.track_region(p1, p2, dimension)
        return self.rcon(f"execute in {dimension} run fill {p1.xyz} {p2.xyz} {block_state} {mode}")

    def check_block(self, pos: BlockPos, predicate: str, dimension: str = "minecraft:overworld") -> bool:
        return check_block(self.server.rcon, pos, predicate, dimension=dimension)

    def assert_block(
        self,
        pos: BlockPos,
        predicate: str,
        dimension: str = "minecraft:overworld",
        note: str = "",
    ) -> None:
        assert_block(self.server.rcon, pos, predicate, dimension=dimension, note=note)

    def set_carpet_rule(self, rule: str, value: str, restore_value: str) -> str:
        """修改 Carpet 规则、断言规则设置成功并记录用例结束时的还原值。"""
        if rule not in self._changed_carpet_rules:
            self._changed_carpet_rules[rule] = restore_value
        outcome = self.rcon_expect_success(f"carpet {rule} {value}")
        assert_contains(
            outcome.feedback,
            f"{rule}: {value}",
            channel="feedback",
            note=f"Carpet 规则 {rule} 设置为 {value} 未确认生效",
        )
        return outcome.feedback

    def forceload_add(self, pos: BlockPos, dimension: str = "minecraft:overworld") -> CommandOutcome:
        chunk_key = (dimension, pos.x >> 4, pos.z >> 4)
        self._forceload_dims.add(dimension)
        outcome = self.exec_result(f"execute in {dimension} run forceload add {pos.x} {pos.z}")
        if outcome.success == 1 or "No chunks were marked" in outcome.feedback:
            self._forceloaded_chunks.add(chunk_key)
            return outcome
        raise TestAssertionError(
            f"forceload add 失败: dim={dimension}, pos={pos.xyz}, feedback={outcome.feedback!r}",
            channel="brigadier",
            details={"dimension": dimension, "pos": pos.xyz, "feedback": outcome.feedback},
        )

    def forceload_remove(self, pos: BlockPos, dimension: str = "minecraft:overworld") -> CommandOutcome:
        self._forceload_dims.add(dimension)
        self._forceloaded_chunks.discard((dimension, pos.x >> 4, pos.z >> 4))
        return self.exec_result(f"execute in {dimension} run forceload remove {pos.x} {pos.z}")

    def spawn_fake_player(
        self,
        name: str,
        pos: BlockPos,
        *,
        yaw: float = 0.0,
        pitch: float = 0.0,
        dimension: str = "minecraft:overworld",
        gamemode: str = "survival",
        timeout: float = 20.0,
    ) -> str:
        """通过 Carpet /player 召唤假人，等待其异步 profile 解析完成并真正进入世界。"""
        if name not in self._spawned_bots:
            self._spawned_bots.append(name)
        resp = self.rcon(
            f"player {name} spawn at {pos.x + 0.5} {pos.y} {pos.z + 0.5} "
            f"facing {yaw} {pitch} in {dimension} in {gamemode}"
        )
        # Carpet 假人默认异步查询 Mojang profile，需轮询确认实体已实际入服
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.exec_result(f"execute if entity {name}").success == 1:
                self.wait_ticks(2)
                return resp
            self.wait_ticks(2)
        raise TimeoutError(f"等待 Carpet 假人 {name} 进入世界超时（{timeout:.1f}s）: spawn_resp={resp!r}")

    def kill_fake_player(self, name: str) -> None:
        self.rcon(f"player {name} kill")
        if name in self._spawned_bots:
            self._spawned_bots.remove(name)

    # ---- 游戏刻同步 ----

    def gametime(self) -> int:
        return query_gametime(self.server.rcon)

    def wait_ticks(self, ticks: int, timeout: Optional[float] = None) -> tuple[int, int]:
        return wait_ticks(self.server.rcon, ticks, timeout=timeout)

    def frozen_ticks(self):
        return frozen_ticks(self.server.rcon)

    def step_ticks(self, ticks: int, timeout: Optional[float] = None) -> tuple[int, int]:
        return step_ticks(self.server.rcon, ticks, timeout=timeout)

    # ---- 持久化与日志 ----

    def read_world_json(self, relative_path: str) -> Any:
        return read_world_json(self.server.world_dir(), relative_path)

    def assert_no_server_errors(self, since_mark: Optional[int] = None, ignore_substrings: tuple[str, ...] = ()) -> None:
        mark = self.log_mark if since_mark is None else since_mark
        assert_no_server_errors(self.server.logs_since(mark), ignore_substrings=ignore_substrings)

    def restart_server(self) -> None:
        """断开全部无头客户端、重启隔离服务端并重新初始化测试计分板。"""
        self._disconnect_all_players()
        self.server.restart()
        ensure_scoreboard(self.server.rcon)

    # ---- Phase 1B：可选无头原版客户端接口 ----

    def connect_player(self, username: str, *, op: bool = False, timeout: float = 20.0) -> Any:
        """按需连接一个独立无头原版客户端（仅当启用 Phase 1B 时可用）。"""
        if self._player_factory is None:
            raise RuntimeError("当前运行未启用无头客户端能力（Phase 1B PlayerClient 未初始化）")
        if self._player_manager is None:
            self._player_manager = self._player_factory()

        client = self._player_manager.connect(
            host=self.server.host,
            port=self.server.mc_port,
            username=username,
            timeout=timeout,
        )
        self._connected_players.append(client)
        # 等待玩家实体完全进入服务端在线列表
        self.wait_ticks(2)
        if op:
            self.rcon(f"op {username}")
            self._op_players.add(username)
        else:
            self.rcon(f"deop {username}")
            self._op_players.discard(username)
        self.wait_ticks(1)
        # 清空进服欢迎消息，保持干净观察基线
        self.sync_player(client)
        client.clear_messages()
        return client

    def sync_player(self, client: Any, *, extra_ticks: int = 1, timeout: float = 10.0) -> None:
        """推进 extra_ticks 游戏刻后发送 TCP FIFO 排空屏障。

        有效范围说明：
        - 保证在 tellraw 执行前已由服务端主线程入队该玩家 TCP 连接的系统聊天包全部到达客户端，
          消除网络与 I/O 缓冲竞态；
        - 不保证尚未到达触发刻的延迟事件（如红石灯 4 gt 熄灭、活塞 2 gt 移动、区块延迟卸载、
          异步 Mojang profile 查询）已完成；此类场景须先通过 wait_ticks/step_ticks 或状态轮询确认。
        """
        if extra_ticks > 0:
            self.wait_ticks(extra_ticks)
        token = client.next_barrier_token()
        self.rcon(f'tellraw {client.username} {{"text":"{token}"}}')
        client.wait_for_barrier(token, timeout=timeout)

    def _disconnect_all_players(self) -> None:
        for client in list(self._connected_players):
            try:
                client.disconnect()
            except Exception:
                pass
        self._connected_players.clear()

    def collect_player_snapshots(self) -> dict[str, list[dict[str, Any]]]:
        snapshots: dict[str, list[dict[str, Any]]] = {}
        for client in self._connected_players:
            try:
                snapshots[client.username] = client.snapshot_messages()
            except Exception:
                pass
        return snapshots

    # ---- 用例后隔离清理 ----

    def teardown(self) -> None:
        """尽力清理本用例产生的全部状态，避免用例间污染。

        若清理期间遇到 RCON 传输或协议类基础设施异常，确保先断开客户端后再向上抛出，
        避免基础设施故障在清理阶段被静默吞掉。
        """
        infra_exc: Optional[BaseException] = None

        def _best_effort_rcon(cmd: str) -> None:
            nonlocal infra_exc
            if infra_exc is not None:
                return
            try:
                self.server.rcon.command(cmd)
            except _RCON_INFRA_EXCEPTIONS as exc:
                infra_exc = exc
            except Exception:
                pass

        _best_effort_rcon("tick unfreeze")

        # 清理全部在线玩家及假人的 logger 订阅
        for client in list(self._connected_players):
            _best_effort_rcon(f"log clear {client.username}")
            if client.username in self._op_players:
                _best_effort_rcon(f"deop {client.username}")
        self._disconnect_all_players()
        self._op_players.clear()

        for bot in list(self._spawned_bots):
            _best_effort_rcon(f"log clear {bot}")
            _best_effort_rcon(f"player {bot} kill")
        self._spawned_bots.clear()

        # 还原 Carpet 规则（确保 commandMachineStatus 可用于后续删除记录）
        for rule, restore_val in self._changed_carpet_rules.items():
            _best_effort_rcon(f"carpet {rule} {restore_val}")
        self._changed_carpet_rules.clear()

        # 删除本用例登记的机器（并兜底读取磁盘 JSON 清除重命名后的残留记录）
        for name in list(self._registered_machines):
            _best_effort_rcon(f'machineStatus remove "{name}"')
        self._registered_machines.clear()

        if infra_exc is None:
            try:
                data = self.read_world_json("carpet-ice-addition/machine_status.json")
                for item in data.get("machines", []):
                    mname = item.get("name")
                    if mname:
                        _best_effort_rcon(f'machineStatus remove "{mname}"')
            except Exception:
                pass

        # 清理触及的方块区域（避免残留红石/活塞干扰）
        for dim, p1, p2 in reversed(self._touched_regions):
            min_x, max_x = min(p1.x, p2.x), max(p1.x, p2.x)
            min_y, max_y = min(p1.y, p2.y), max(p1.y, p2.y)
            min_z, max_z = min(p1.z, p2.z), max(p1.z, p2.z)
            _best_effort_rcon(
                f"execute in {dim} run fill {min_x} {min_y} {min_z} {max_x} {max_y} {max_z} minecraft:air"
            )
        self._touched_regions.clear()

        for dim in list(self._forceload_dims):
            _best_effort_rcon(f"execute in {dim} run forceload remove all")
        self._forceload_dims.clear()
        self._forceloaded_chunks.clear()

        if infra_exc is None:
            try:
                wait_ticks(self.server.rcon, 2, timeout=5.0)
            except _RCON_INFRA_EXCEPTIONS as exc:
                infra_exc = exc
            except Exception:
                pass

        if infra_exc is not None:
            raise infra_exc


_RCON_TRANSPORT_EXCEPTIONS = (RconTransportError, ConnectionError, BrokenPipeError)
_RCON_PROTOCOL_EXCEPTIONS = (RconProtocolError,)
_RCON_INFRA_EXCEPTIONS = (*_RCON_TRANSPORT_EXCEPTIONS, *_RCON_PROTOCOL_EXCEPTIONS)


def _confirm_server_alive(server: ManagedServer, *, grace_sec: float = 0.0) -> bool:
    """确认服务端进程存活；遇到传输断连异常时可短等 Windows 进程退出码句柄回收，避免 TCP RST 竞态。"""
    if not server.is_alive():
        return False
    if grace_sec <= 0.0:
        return True
    deadline = time.monotonic() + grace_sec
    while time.monotonic() < deadline:
        time.sleep(0.05)
        if not server.is_alive():
            return False
    return server.is_alive()


def _is_rcon_transport_error(exc: BaseException) -> bool:
    return isinstance(exc, _RCON_TRANSPORT_EXCEPTIONS)


def _is_rcon_protocol_error(exc: BaseException) -> bool:
    return isinstance(exc, _RCON_PROTOCOL_EXCEPTIONS)


def _is_rcon_infra_error(exc: BaseException) -> bool:
    return isinstance(exc, _RCON_INFRA_EXCEPTIONS)


def _classify_infra_failure(
    server: ManagedServer,
    exc: Optional[BaseException],
    *,
    context_label: str,
    transport_grace_sec: float = 0.6,
    default_grace_sec: float = 0.0,
) -> Optional[tuple[str, str, dict[str, Any]]]:
    """统一识别基础设施故障并返回 (channel, message, details)；非基础设施故障返回 None。

    语义约定：
    - 仅当确认服务端进程已退出时，channel 才标记为 server_exited；
    - 服务端仍存活但发生 RCON 传输异常时，channel 标记为 rcon_transport_error；
    - 服务端仍存活但发生 RCON 协议/认证异常时，channel 标记为 rcon_protocol_error；
    - RconValidationError 等本地参数校验异常绝不视为基础设施故障。
    """
    is_transport = exc is not None and _is_rcon_transport_error(exc)
    is_protocol = exc is not None and _is_rcon_protocol_error(exc)
    grace = transport_grace_sec if is_transport else default_grace_sec

    if not _confirm_server_alive(server, grace_sec=grace):
        rc = server.exit_code()
        suffix = f": {type(exc).__name__}: {exc}" if exc is not None else ""
        return (
            "server_exited",
            f"无头服务端在{context_label}异常退出（exit={rc}）{suffix}",
            {"server_alive": False, "server_exit_code": rc},
        )

    if is_protocol:
        return (
            "rcon_protocol_error",
            f"RCON 协议故障（服务端仍存活，{context_label}）: {type(exc).__name__}: {exc}",
            {"server_alive": True, "server_exit_code": None, "error_type": type(exc).__name__},
        )

    if is_transport:
        return (
            "rcon_transport_error",
            f"RCON 通信故障（服务端仍存活，{context_label}）: {type(exc).__name__}: {exc}",
            {"server_alive": True, "server_exit_code": None, "error_type": type(exc).__name__},
        )

    return None


def _make_not_run_result(
    spec: CaseSpec,
    reason: str,
    *,
    failure_channel: str,
    server_exit_code: Optional[int],
    server_alive: bool,
) -> CaseResult:
    return CaseResult(
        case_id=spec.case_id,
        title=spec.title,
        status="NOT_RUN",
        outcome_kind="not_run",
        duration_sec=0.0,
        expect_failure=spec.expect_failure,
        tags=list(spec.tags),
        message=reason,
        failure_channel=failure_channel,
        failure_details={"server_alive": server_alive, "server_exit_code": server_exit_code},
    )


def _record_remaining_not_run(
    results: list[CaseResult],
    remaining_cases: list[CaseSpec],
    reason: str,
    *,
    failure_channel: str,
    server_exit_code: Optional[int],
    server_alive: bool,
) -> None:
    for spec in remaining_cases:
        res = _make_not_run_result(
            spec,
            reason,
            failure_channel=failure_channel,
            server_exit_code=server_exit_code,
            server_alive=server_alive,
        )
        results.append(res)
        print(f"[NOT_RUN] {spec.case_id} (0.00s) {spec.title} — {reason}", flush=True)


def run_cases(
    server: ManagedServer,
    cases: list[CaseSpec],
    *,
    player_factory: Optional[Callable[[], Any]] = None,
) -> SuiteRunResult:
    """顺序执行选中用例并返回完整结果与基础设施状态。"""
    results: list[CaseResult] = []
    infra_error: Optional[dict[str, Any]] = None

    if not server.is_alive():
        rc = server.exit_code()
        err_msg = f"无头服务端在开始执行套件前已异常退出（exit={rc}），全部用例未执行"
        infra_error = {
            "stage": "server_exited_before_suite",
            "channel": "server_exited",
            "message": err_msg,
            "server_alive": False,
            "server_exit_code": rc,
            "recent_server_logs": server.tail_logs(40),
        }
        _record_remaining_not_run(
            results,
            cases,
            err_msg,
            failure_channel="server_exited",
            server_exit_code=rc,
            server_alive=False,
        )
        return SuiteRunResult(results=results, infra_error=infra_error)

    try:
        ensure_scoreboard(server.rcon)
    except Exception as exc:
        classified = _classify_infra_failure(
            server,
            exc,
            context_label="初始化测试计分板期间",
            default_grace_sec=0.1,
        )
        if classified is not None:
            ch, err_msg, details = classified
            alive = bool(details.get("server_alive", False))
            rc = details.get("server_exit_code")
        else:
            alive = server.is_alive()
            rc = server.exit_code()
            ch = "server_exited" if not alive else "rcon_protocol_error"
            err_msg = f"初始化测试计分板失败（server_alive={alive}, exit={rc}）: {type(exc).__name__}: {exc}"
        infra_error = {
            "stage": "scoreboard_init",
            "channel": ch,
            "message": err_msg,
            "server_alive": alive,
            "server_exit_code": rc,
            "recent_server_logs": server.tail_logs(40),
        }
        _record_remaining_not_run(
            results,
            cases,
            err_msg,
            failure_channel=ch,
            server_exit_code=rc,
            server_alive=alive,
        )
        return SuiteRunResult(results=results, infra_error=infra_error)

    for idx, spec in enumerate(cases):
        if not server.is_alive():
            rc = server.exit_code()
            err_msg = f"无头服务端在执行 {spec.case_id} 前已异常退出（exit={rc}），终止后续用例"
            infra_error = {
                "stage": "server_exited_before_case",
                "channel": "server_exited",
                "message": err_msg,
                "server_alive": False,
                "server_exit_code": rc,
                "recent_server_logs": server.tail_logs(40),
            }
            _record_remaining_not_run(
                results,
                cases[idx:],
                err_msg,
                failure_channel="server_exited",
                server_exit_code=rc,
                server_alive=False,
            )
            break

        ctx = TestContext(server, case_index=idx, player_factory=player_factory)
        t0 = time.monotonic()
        status = "PASS"
        outcome_kind = "passed"
        message = ""
        failure_channel = ""
        failure_details: dict[str, Any] = {}
        tb_text = ""

        try:
            spec.fn(ctx)
            if not server.is_alive():
                rc = server.exit_code()
                status = "ERROR"
                outcome_kind = "infra_error"
                failure_channel = "server_exited"
                failure_details = {"server_alive": False, "server_exit_code": rc}
                message = f"无头服务端在用例 {spec.case_id} 执行结束前异常退出（exit={rc}）"
            elif spec.expect_failure:
                status = "FAIL"
                outcome_kind = "negative_false_pass"
                failure_channel = "negative_check"
                message = "受控反向验证未按预期失败（存在虚假通过风险）"
            else:
                # 正常用例默认额外检查增量服务端日志无新增异常
                ctx.assert_no_server_errors()
        except spec.expected_error_types as exc:
            # 基础设施故障（服务端退出或 RCON 传输/协议异常）绝不允许被反向用例吞掉为 PASS:NEG
            classified = _classify_infra_failure(
                server,
                exc,
                context_label=f"用例 {spec.case_id} 执行期间",
            )
            if classified is not None:
                ch, msg, details = classified
                status = "ERROR"
                outcome_kind = "infra_error"
                failure_channel = ch
                failure_details = details
                message = msg
                tb_text = traceback.format_exc()
            elif spec.expect_failure:
                if spec.expected_error_substring and spec.expected_error_substring not in str(exc):
                    status = "FAIL"
                    outcome_kind = "failed"
                    failure_channel = "negative_check_mismatch"
                    message = (
                        f"受控反向验证抛出了异常，但不符合预期失败原因: "
                        f"expected_substring={spec.expected_error_substring!r}, actual={str(exc)!r}"
                    )
                    tb_text = traceback.format_exc()
                else:
                    status = "PASS"
                    outcome_kind = "expected_failure_caught"
                    message = f"受控反向验证如期检出失败（{type(exc).__name__}）: {exc}"
            else:
                status = "FAIL"
                outcome_kind = "failed"
                message = str(exc)
                failure_channel = getattr(exc, "channel", type(exc).__name__)
                failure_details = getattr(exc, "details", {})
                tb_text = traceback.format_exc()
        except Exception as exc:
            status = "ERROR"
            if isinstance(exc, RconValidationError):
                # 本地参数校验错误（如命令超长）：仅在服务端确实已退出时才按崩溃归类，否则归为用例级错误
                if not server.is_alive():
                    rc = server.exit_code()
                    outcome_kind = "infra_error"
                    failure_channel = "server_exited"
                    failure_details = {"server_alive": False, "server_exit_code": rc}
                    message = f"无头服务端在用例 {spec.case_id} 执行期间异常退出（exit={rc}）: {type(exc).__name__}: {exc}"
                else:
                    outcome_kind = "error"
                    failure_channel = "rcon_validation_error"
                    failure_details = {"error_type": type(exc).__name__}
                    message = f"{type(exc).__name__}: {exc}"
            else:
                classified = _classify_infra_failure(
                    server,
                    exc,
                    context_label=f"用例 {spec.case_id} 执行期间",
                    default_grace_sec=0.1,
                )
                if classified is not None:
                    ch, msg, details = classified
                    outcome_kind = "infra_error"
                    failure_channel = ch
                    failure_details = details
                    message = msg
                else:
                    outcome_kind = "error"
                    failure_channel = "unexpected_exception"
                    message = f"{type(exc).__name__}: {exc}"
            tb_text = traceback.format_exc()
        finally:
            player_snapshots = ctx.collect_player_snapshots()
            if outcome_kind == "infra_error" or not server.is_alive():
                # 基础设施已故障时不向已损坏通道继续发送清理命令，但仍须释放本地无头客户端连接
                ctx._disconnect_all_players()
            else:
                try:
                    ctx.teardown()
                except Exception as cleanup_exc:
                    classified = _classify_infra_failure(
                        server,
                        cleanup_exc,
                        context_label=f"用例 {spec.case_id} 清理期间",
                        default_grace_sec=0.1,
                    )
                    if classified is not None:
                        ch, msg, details = classified
                        status = "ERROR"
                        outcome_kind = "infra_error"
                        failure_channel = ch
                        failure_details = details
                        message = msg
                        tb_text = traceback.format_exc()
                    elif status == "PASS":
                        status = "ERROR"
                        outcome_kind = "error"
                        failure_channel = "teardown_error"
                        message = f"用例清理失败: {cleanup_exc}"
                        tb_text = traceback.format_exc()

            # 用例及清理结束后再次校验服务端存活，防止最后一个操作或清理期间静默崩溃
            if not server.is_alive() and failure_channel != "server_exited":
                rc = server.exit_code()
                status = "ERROR"
                outcome_kind = "infra_error"
                failure_channel = "server_exited"
                failure_details = {"server_alive": False, "server_exit_code": rc}
                message = f"无头服务端在用例 {spec.case_id} 结束/清理阶段异常退出（exit={rc}）"

            recent_logs = server.logs_since(ctx.log_mark)[-40:]
            if status != "PASS" and failure_channel == "server_log" and not recent_logs:
                # 若启动阶段日志（since_mark=0）检出错误，确保报告保留相关日志切片
                recent_logs = server.logs_since(0)[-40:]

        duration = round(time.monotonic() - t0, 3)
        results.append(
            CaseResult(
                case_id=spec.case_id,
                title=spec.title,
                status=status,
                outcome_kind=outcome_kind,
                duration_sec=duration,
                expect_failure=spec.expect_failure,
                tags=list(spec.tags),
                message=message,
                failure_channel=failure_channel,
                failure_details=failure_details,
                command_history=ctx._command_history[-30:],
                recent_server_logs=recent_logs,
                player_chat_snapshots=player_snapshots,
                traceback_text=tb_text,
            )
        )
        if outcome_kind == "expected_failure_caught":
            badge = "PASS:NEG"
        elif status == "PASS":
            badge = "PASS"
        else:
            badge = status
        extra = f" — {message}" if message else ""
        print(f"[{badge}] {spec.case_id} ({duration:.2f}s) {spec.title}{extra}", flush=True)

        if outcome_kind == "infra_error" or not server.is_alive():
            alive = server.is_alive()
            rc = server.exit_code()
            ch = "server_exited" if not alive else (failure_channel or "rcon_transport_error")
            stage_map = {
                "server_exited": "server_exited_during_case",
                "rcon_transport_error": "rcon_transport_during_case",
                "rcon_protocol_error": "rcon_protocol_during_case",
            }
            infra_error = {
                "stage": stage_map.get(ch, "infra_error_during_case"),
                "channel": ch,
                "case_id": spec.case_id,
                "message": message or f"用例 {spec.case_id} 期间发生基础设施故障（channel={ch}）",
                "server_alive": alive,
                "server_exit_code": rc,
                "recent_server_logs": server.tail_logs(40),
            }
            if idx + 1 < len(cases):
                if ch == "server_exited":
                    not_run_msg = f"因无头服务端在用例 {spec.case_id} 期间异常退出（exit={rc}），本用例未执行"
                else:
                    not_run_msg = f"因用例 {spec.case_id} 期间发生 RCON 基础设施故障（{ch}），本用例未执行"
                _record_remaining_not_run(
                    results,
                    cases[idx + 1 :],
                    not_run_msg,
                    failure_channel=ch,
                    server_exit_code=rc,
                    server_alive=alive,
                )
            break

    # 最终汇总前执行一次服务端存活与 RCON 探针检查，避免最后一个用例附近发生崩溃或断连被漏检
    if infra_error is None:
        final_channel: Optional[str] = None
        final_stage: Optional[str] = None
        final_reason: Optional[str] = None
        if not server.is_alive():
            final_channel = "server_exited"
            final_stage = "server_exited_before_summary"
            final_reason = f"无头服务端在最终汇总前异常退出（exit={server.exit_code()}）"
        else:
            try:
                query_gametime(server.rcon)
            except Exception as exc:
                classified = _classify_infra_failure(
                    server,
                    exc,
                    context_label="最终汇总前存活探针期间",
                    default_grace_sec=0.1,
                )
                if classified is not None:
                    final_channel, final_reason, _ = classified
                else:
                    final_channel = "rcon_protocol_error"
                    final_reason = (
                        f"最终汇总前 RCON 存活探针响应异常（服务端仍存活）: {type(exc).__name__}: {exc}"
                    )
                final_stage = (
                    "server_exited_before_summary"
                    if final_channel == "server_exited"
                    else f"{final_channel}_before_summary"
                )
        if final_reason is not None and final_channel is not None and final_stage is not None:
            alive = server.is_alive()
            rc = server.exit_code()
            infra_error = {
                "stage": final_stage,
                "channel": final_channel,
                "message": final_reason,
                "server_alive": alive,
                "server_exit_code": rc,
                "recent_server_logs": server.tail_logs(40),
            }
            print(f"[ERROR] 最终存活检查失败 — {final_reason}", flush=True)

    return SuiteRunResult(results=results, infra_error=infra_error)
