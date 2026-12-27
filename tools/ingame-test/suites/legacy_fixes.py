"""切石机丢弃与单人退出修复，适用于 MC<12103（已登记版本中仅 1.21.1）。

ctrlQStonecuttingFix（平滑石头每份产出两块台阶）
LEGACY-FIXES-01 关闭 Ctrl+Q，4 份只消耗 1 份，掉落 2 块。
LEGACY-FIXES-02 开启 Ctrl+Q，4 份全部消耗，掉落 8 块。
LEGACY-FIXES-03 开启普通 Q，仍只消耗 1 份，掉落 2 块。
LEGACY-FIXES-04 开启 Ctrl+Q，最后 1 份耗尽，掉落 2 块且输出清空。
LEGACY-FIXES-06 受控反向，关闭时误判为耗尽必须被剩余材料断言拒绝。

carpetSingleplayerExitCrashFix → LEGACY-FIXES-05（MANUAL，用户验收）
独立服无法触发客户端的集成服务器关闭路径。用 1.21.1 + Carpet 1.4.147
和本模组，各组冷启动，使用允许命令的临时单人世界。先连接并退出 Carpet
多人服，同进程进入单人世界，分别设置 /carpet carpetSingleplayerExitCrashFix
false（对照）和 true（默认开启），保存退出、重进并再次退出。另测冷启动后
直接进单人世界的边界。每次检查 logs/latest.log 和 crash-reports，记录能否
返回标题和重进，留意 CarpetServer.onServerClosed / MinecraftServer_getScriptServer
的 NullPointerException。开启和直进均应正常；关闭未复现时标记对照未证实。
"""

from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import time

from harness.assertions import BlockPos, assert_equal
from harness.runner import SuiteRegistry, TestContext

SUITE = SuiteRegistry(
    name="legacy_fixes",
    description="1.21.1 切石机丢弃与单人退出专项",
    manual_only_notes=[__doc__.split("\n\n")[-1]],
)

_CLIENT = Path(__file__).resolve().parents[1] / "cases/legacy_fixes/stonecutter.cjs"


@contextmanager
def _click(ctx: TestContext, pos: BlockPos, name: str, count: int, ctrl: bool, count_left: int):
    snapshot = ctx.server.run_dir / f"{name}.json"
    args = [
        "node", str(_CLIENT), str(ctx.server.mc_port), name,
        str(pos.x), str(pos.y), str(pos.z), str(int(ctrl)), str(snapshot),
    ]
    with subprocess.Popen(
        args, cwd=ctx.server.run_dir.parent / "node-deps",
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True, encoding="utf-8",
    ) as client:
        try:
            deadline = time.monotonic() + 15
            while not ctx.exec_result(f"execute if entity {name}").success:
                if client.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError("切石机客户端未成功加入")
                time.sleep(0.1)
            ctx.rcon_expect_success(f"gamemode survival {name}")
            ctx.rcon_expect_success(f"give {name} smooth_stone {count}")
            ctx.rcon_expect_success(f"tp {name} {pos.x + 0.5} {pos.y} {pos.z + 2.5}")
            while not snapshot.exists():
                if client.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError("未收到切石机快照")
                time.sleep(0.05)
            yield json.loads(snapshot.read_text(encoding="utf-8"))
            client.stdin.write("close\n")
            client.stdin.flush()
            # 关窗后剩余材料应回到背包，在线时检查，避免断线清理干扰。
            while (returned := ctx.exec_result(f"clear {name} smooth_stone 0").result) != count_left:
                if client.poll() is not None or time.monotonic() >= deadline:
                    assert_equal(returned, count_left, note="关窗后背包中的剩余材料")
                time.sleep(0.05)
            client.communicate(timeout=5)
            if client.returncode:
                raise RuntimeError(f"切石机客户端退出码 {client.returncode}")
        finally:
            if client.poll() is None:
                client.kill()


def _cut(ctx: TestContext, name: str, enabled: bool, ctrl: bool, count: int, used: int) -> int:
    pos = ctx.alloc_pos(dx=8, dz=8)
    ctx.set_block(pos, "minecraft:stonecutter")
    ctx.assert_block(pos, "minecraft:stonecutter")
    ctx.set_carpet_rule("ctrlQStonecuttingFix", str(enabled).lower(), "false")
    area = f"x={pos.x},y={pos.y},z={pos.z},distance=..6"
    drops = f"@e[type=item,{area}]"
    with ctx.frozen_ticks():
        try:
            left = count - used
            with _click(ctx, pos, name, count, ctrl, left) as snapshot:
                remaining = snapshot.pop("left")
                assert_equal(remaining, left, note="切石机剩余材料")
                assert_equal(snapshot, {
                    "input": count, "output": 2 if left else 0,
                    "material": bool(left), "slab": bool(left), "carried": 0, "inventory": 0,
                }, note="切石机输入、输出、光标及背包")
                # 冻结期间物品不会合并，每份产物必须独立掉落且无额外物品。
                ctx.rcon_expect_success(f"execute if entity {drops}", expected_result=used)
                slabs = f'@e[type=item,{area},nbt={{Item:{{id:"minecraft:smooth_stone_slab",count:2}}}}]'
                ctx.rcon_expect_success(f"execute if entity {slabs}", expected_result=used)
            return remaining
        finally:
            ctx.rcon(f"kill {drops}")


@SUITE.case("LEGACY-FIXES-01", title="关闭修复时 Ctrl+Q 仅丢一份", requires_client=True)
def test_disabled(ctx: TestContext) -> None:
    _cut(ctx, "CutOff", False, True, 4, 1)


@SUITE.case("LEGACY-FIXES-02", title="开启修复时 Ctrl+Q 丢出全部产物", requires_client=True)
def test_enabled(ctx: TestContext) -> None:
    _cut(ctx, "CutAll", True, True, 4, 4)


@SUITE.case("LEGACY-FIXES-03", title="普通 Q 不触发循环", requires_client=True)
def test_single_drop(ctx: TestContext) -> None:
    _cut(ctx, "CutPlain", True, False, 4, 1)


@SUITE.case("LEGACY-FIXES-04", title="最后一份材料耗尽后停止", requires_client=True)
def test_last_input(ctx: TestContext) -> None:
    _cut(ctx, "CutLast", True, True, 1, 1)


@SUITE.case(
    "LEGACY-FIXES-06", title="反向验证关闭时不能误判为耗尽", requires_client=True,
    expect_failure=True, expected_error_types=(AssertionError,),
    expected_error_substring="误判材料耗尽）: expected=0, actual=3",
)
def test_negative(ctx: TestContext) -> None:
    remaining = _cut(ctx, "CutNeg", False, True, 4, 1)
    assert_equal(remaining, 0, note="误判材料耗尽")
