"""基于 Minecraft 游戏刻的确定性同步器。

绝不依赖 time.sleep(ticks * 0.05) 换算现实时间；统一通过 /time query gametime
与 /tick freeze|step 推进并确认服务端真实经过了指定数量的游戏刻。
"""

from __future__ import annotations

from contextlib import contextmanager
import re
import time
from typing import Iterator, Optional

from .rcon import RconClient

_GAMETIME_RE = re.compile(r"(\d+)")


class TickSyncError(RuntimeError):
    """游戏刻查询或等待超时异常。"""


def query_gametime(rcon: RconClient) -> int:
    """查询服务端当前累计游戏刻（Overworld gameTime）。"""
    response = rcon.command("time query gametime")
    match = _GAMETIME_RE.search(response)
    if not match:
        raise TickSyncError(f"无法从 'time query gametime' 响应解析游戏刻: {response!r}")
    return int(match.group(1))


def wait_ticks(
    rcon: RconClient,
    ticks: int,
    timeout: Optional[float] = None,
    poll_interval: float = 0.025,
) -> tuple[int, int]:
    """在实时运行模式下等待服务端真实推进至少 ticks 个游戏刻。

    返回 (start_tick, end_tick)。即使宿主机低 TPS，也能严格等满指定游戏刻。
    """
    if ticks < 0:
        raise ValueError(f"ticks 不能为负数: {ticks}")
    start_tick = query_gametime(rcon)
    if ticks == 0:
        return start_tick, start_tick

    target_tick = start_tick + ticks
    effective_timeout = timeout if timeout is not None else max(8.0, ticks * 0.35 + 5.0)
    deadline = time.monotonic() + effective_timeout

    last_tick = start_tick
    while True:
        last_tick = query_gametime(rcon)
        if last_tick >= target_tick:
            return start_tick, last_tick
        if time.monotonic() >= deadline:
            raise TickSyncError(
                f"等待 {ticks} gt 超时（{effective_timeout:.1f}s）：start={start_tick}, current={last_tick}, target={target_tick}"
            )
        time.sleep(poll_interval)


@contextmanager
def frozen_ticks(rcon: RconClient) -> Iterator[None]:
    """在上下文期间冻结游戏刻，退出时无论是否异常都保证恢复解冻。"""
    rcon.command("tick freeze")
    try:
        yield
    finally:
        try:
            rcon.command("tick unfreeze")
        except Exception:
            pass


def step_ticks(
    rcon: RconClient,
    ticks: int,
    timeout: Optional[float] = None,
    poll_interval: float = 0.02,
) -> tuple[int, int]:
    """在已冻结（/tick freeze）状态下精确步进 ticks 个游戏刻并等待步进完成。"""
    if ticks <= 0:
        raise ValueError(f"step_ticks 要求 ticks > 0，当前为 {ticks}")
    start_tick = query_gametime(rcon)
    target_tick = start_tick + ticks
    resp = rcon.command(f"tick step {ticks}")
    if "not frozen" in resp.lower() or "already" in resp.lower():
        raise TickSyncError(f"/tick step {ticks} 执行失败: {resp!r}")

    effective_timeout = timeout if timeout is not None else max(8.0, ticks * 0.35 + 5.0)
    deadline = time.monotonic() + effective_timeout
    while True:
        current = query_gametime(rcon)
        if current >= target_tick:
            return start_tick, current
        if time.monotonic() >= deadline:
            raise TickSyncError(
                f"等待 /tick step {ticks} 完成超时（{effective_timeout:.1f}s）：start={start_tick}, current={current}"
            )
        time.sleep(poll_interval)
