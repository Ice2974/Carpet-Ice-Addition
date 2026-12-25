"""四通道查询与断言工具。

严格区分四个独立验证通道，杜绝“仅凭命令未报错就判定测试通过”：
1. 命令执行反馈（Command Feedback）
2. Brigadier 执行结果（经计分板 __cia_test 同步采集 success 与 result 整型值）
3. 真实世界与磁盘持久化状态（execute if block / data get / 存档 JSON）
4. 异步输出（服务端日志流 + 可选的无头玩家协议包）
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any, Iterable, Optional

from .rcon import RconClient, strip_formatting_codes

SCOREBOARD_OBJECTIVE = "__cia_test"
_SCORE_VALUE_RE = re.compile(r"has\s+(-?\d+)")

# 服务端日志致命/异常特征
DEFAULT_ERROR_PATTERNS = (
    re.compile(r"\[[^\]]+/ERROR\]"),
    re.compile(r"MixinApplyError|MixinTransformerError"),
    re.compile(r"Compatibility issue in feature "),
    re.compile(r"Uncaught exception"),
)


class TestAssertionError(AssertionError):
    """带有验证通道与期望/实际上下文的结构化断言失败。"""

    def __init__(self, message: str, *, channel: str = "assertion", details: Optional[dict[str, Any]] = None) -> None:
        super().__init__(message)
        self.channel = channel
        self.details = details or {}


@dataclass(frozen=True)
class BlockPos:
    """三维方块坐标。"""

    x: int
    y: int
    z: int

    @property
    def xyz(self) -> str:
        return f"{self.x} {self.y} {self.z}"

    def offset(self, dx: int = 0, dy: int = 0, dz: int = 0) -> "BlockPos":
        return BlockPos(self.x + dx, self.y + dy, self.z + dz)


@dataclass(frozen=True)
class CommandOutcome:
    """单条命令的综合执行结果（同时记录反馈文本与 Brigadier success/result）。"""

    command: str
    feedback: str
    success: int
    result: int


def ensure_scoreboard(rcon: RconClient) -> None:
    """初始化用于采集 Brigadier 返回值的测试专用计分板。"""
    rcon.command(f"scoreboard objectives add {SCOREBOARD_OBJECTIVE} dummy")


def _read_score(rcon: RconClient, holder: str) -> int:
    resp = strip_formatting_codes(rcon.command(f"scoreboard players get {holder} {SCOREBOARD_OBJECTIVE}"))
    match = _SCORE_VALUE_RE.search(resp)
    if not match:
        raise TestAssertionError(
            f"无法读取计分板 {holder} 分值: {resp!r}",
            channel="brigadier",
            details={"holder": holder, "response": resp},
        )
    return int(match.group(1))


def exec_with_brigadier(rcon: RconClient, cmd: str) -> CommandOutcome:
    """单次执行命令并同步捕获命令反馈文本、Brigadier success(0/1) 与整型 result。"""
    normalized = cmd.lstrip("/")
    rcon.command(f"scoreboard players set #ok {SCOREBOARD_OBJECTIVE} 0")
    rcon.command(f"scoreboard players set #res {SCOREBOARD_OBJECTIVE} 0")
    wrapped = (
        f"execute store result score #res {SCOREBOARD_OBJECTIVE} "
        f"store success score #ok {SCOREBOARD_OBJECTIVE} run {normalized}"
    )
    feedback = strip_formatting_codes(rcon.command(wrapped))
    success = _read_score(rcon, "#ok")
    result = _read_score(rcon, "#res")
    return CommandOutcome(command=normalized, feedback=feedback, success=success, result=result)


def check_block(
    rcon: RconClient,
    pos: BlockPos,
    block_predicate: str,
    dimension: str = "minecraft:overworld",
) -> bool:
    """查询指定维度与坐标处的方块是否匹配原版方块状态谓词。"""
    outcome = exec_with_brigadier(
        rcon, f"execute in {dimension} if block {pos.xyz} {block_predicate}"
    )
    return outcome.success == 1


def assert_block(
    rcon: RconClient,
    pos: BlockPos,
    block_predicate: str,
    dimension: str = "minecraft:overworld",
    note: str = "",
) -> None:
    """断言真实世界指定位置的方块状态符合预期。"""
    if not check_block(rcon, pos, block_predicate, dimension=dimension):
        suffix = f"（{note}）" if note else ""
        raise TestAssertionError(
            f"世界方块状态不匹配{suffix}: dim={dimension}, pos={pos.xyz}, expected={block_predicate}",
            channel="world_state",
            details={"dimension": dimension, "pos": pos.xyz, "expected": block_predicate},
        )


def assert_contains(text: str, expected: str, *, channel: str = "feedback", note: str = "") -> None:
    """断言文本包含目标子串。"""
    if expected not in text:
        suffix = f"（{note}）" if note else ""
        raise TestAssertionError(
            f"文本未包含预期内容{suffix}: expected={expected!r}, actual={text!r}",
            channel=channel,
            details={"expected": expected, "actual": text},
        )


def assert_not_contains(text: str, forbidden: str, *, channel: str = "feedback", note: str = "") -> None:
    """断言文本不包含禁止子串（例如原始翻译键泄漏）。"""
    if forbidden in text:
        suffix = f"（{note}）" if note else ""
        raise TestAssertionError(
            f"文本包含禁止内容{suffix}: forbidden={forbidden!r}, actual={text!r}",
            channel=channel,
            details={"forbidden": forbidden, "actual": text},
        )


def assert_equal(actual: Any, expected: Any, *, channel: str = "assertion", note: str = "") -> None:
    """精确相等断言。"""
    if actual != expected:
        suffix = f"（{note}）" if note else ""
        raise TestAssertionError(
            f"值不相等{suffix}: expected={expected!r}, actual={actual!r}",
            channel=channel,
            details={"expected": expected, "actual": actual},
        )


def read_world_json(world_dir: Path, relative_path: str) -> Any:
    """读取隔离世界目录下的 JSON 持久化文件（如 carpet-ice-addition/machine_status.json）。"""
    target = world_dir / relative_path
    if not target.is_file():
        raise TestAssertionError(
            f"持久化文件不存在: {target}",
            channel="disk_state",
            details={"path": str(target)},
        )
    return json.loads(target.read_text(encoding="utf-8"))


def assert_no_server_errors(
    log_lines: Iterable[str],
    ignore_substrings: Iterable[str] = (),
) -> None:
    """断言增量服务端日志中不存在新增 ERROR、Mixin 异常或兼容性上报。"""
    ignores = tuple(ignore_substrings)
    hits: list[str] = []
    for line in log_lines:
        if any(ign in line for ign in ignores):
            continue
        if any(pat.search(line) for pat in DEFAULT_ERROR_PATTERNS):
            hits.append(line)
    if hits:
        raise TestAssertionError(
            f"服务端日志检测到 {len(hits)} 条异常记录，首条: {hits[0]}",
            channel="server_log",
            details={"matched_lines": hits[:10]},
        )
