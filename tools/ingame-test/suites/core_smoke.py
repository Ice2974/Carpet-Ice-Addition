"""Phase 1A 基础命令测试运行器自检套件（仅使用 RCON + 日志，不依赖无头客户端）。

用于独立验证：
- 隔离无头服务端启动、Mixin 加载与零异常；
- 基于 /time query gametime 与 /tick freeze|step 的确定性游戏刻同步；
- 四通道断言（命令反馈、Brigadier success/result、真实世界方块、存档 JSON）；
- 同存档服务端重启持久化；
- 受控反向验证能够真实捕获命令失败。
"""

from __future__ import annotations

from harness.assertions import assert_contains, assert_equal
from harness.runner import SuiteRegistry, TestContext

SUITE = SuiteRegistry(
    name="core_smoke",
    description="Phase 1A 基础命令运行器自检（纯 RCON + 日志，不依赖无头客户端）",
    manual_only_notes=[
        "本套件仅验证基础服务端启停、RCON 命令、游戏刻同步与世界/磁盘断言，不包含玩家聊天或真实图形客户端渲染验收。",
    ],
)


@SUITE.case("SMOKE-01", title="无头服务端启动与基础命令注册检查", tags=("smoke", "lifecycle"))
def smoke_startup_and_commands(ctx: TestContext) -> None:
    resp_carpet = ctx.rcon("carpet commandMachineStatus")
    assert_contains(resp_carpet, "commandMachineStatus", note="Carpet 规则已注册")
    # 合法空列表在 MC 1.21.11 中返回 Brigadier success=1, result=0；命令未注册或失败返回 success=0
    ctx.rcon_expect_success("machineStatus list", expected_result=0)
    # 显式从游标 0 开始校验，覆盖服务端启动、Mixin 加载与世界初始化全阶段日志
    ctx.assert_no_server_errors(since_mark=0)


@SUITE.case("SMOKE-02", title="实时游戏刻等待与冻结步进确定性验证", tags=("smoke", "ticks"))
def smoke_tick_synchronization(ctx: TestContext) -> None:
    t0, t1 = ctx.wait_ticks(5)
    assert t1 - t0 >= 5, f"wait_ticks(5) 未满足至少 5 gt: start={t0}, end={t1}"

    with ctx.frozen_ticks():
        s0, s1 = ctx.step_ticks(4)
        assert_equal(s1 - s0, 4, channel="ticks", note="冻结状态下 /tick step 4 必须精确推进 4 gt")


@SUITE.case("SMOKE-03", title="四通道联合校验：/machineStatus 增查改删与磁盘持久化", tags=("smoke", "four_channel"))
def smoke_four_channel_machine_status(ctx: TestContext) -> None:
    pos = ctx.alloc_pos()
    ctx.set_block(pos, "minecraft:lever[face=floor,facing=north,powered=false]")
    ctx.assert_block(pos, "minecraft:lever[face=floor,facing=north,powered=false]", note="放置拉杆关机基准")

    ctx.track_machine("smoke_farm")
    add_res = ctx.rcon_expect_success(
        f"machineStatus add minecraft:overworld {pos.xyz} smoke_farm", expected_result=1
    )
    assert_contains(add_res.feedback, "smoke_farm", note="add 反馈含机器名")

    # 校验落盘 JSON 持久化
    disk_data = ctx.read_world_json("carpet-ice-addition/machine_status.json")
    names = [m["name"] for m in disk_data.get("machines", [])]
    assert "smoke_farm" in names, f"落盘配置未包含 smoke_farm: {disk_data}"

    # 初始为 STOPPED
    ctx.rcon_expect_success("machineStatus list stopped", expected_result=1)

    # 切换方块状态后变为 RUNNING
    ctx.set_block(pos, "minecraft:lever[face=floor,facing=north,powered=true]")
    ctx.assert_block(pos, "minecraft:lever[face=floor,facing=north,powered=true]")
    ctx.rcon_expect_success("machineStatus list running", expected_result=1)

    # 删除后归零（同时断言 Brigadier success==1 且 result==0）
    ctx.rcon_expect_success("machineStatus remove smoke_farm", expected_result=1)
    ctx.untrack_machine("smoke_farm")
    ctx.rcon_expect_success("machineStatus list", expected_result=0)


@SUITE.case("SMOKE-04", title="同存档服务端重启持久化验证", tags=("smoke", "restart"))
def smoke_server_restart_persistence(ctx: TestContext) -> None:
    pos = ctx.alloc_pos()
    ctx.set_block(pos, "minecraft:redstone_lamp[lit=false]")
    ctx.track_machine("persist_lamp")
    ctx.rcon_expect_success(
        f"machineStatus add minecraft:overworld {pos.xyz} persist_lamp", expected_result=1
    )

    ctx.restart_server()

    # 重启后机器记录与方块状态均保持完整；ctx.log_mark 早于停服，覆盖停服、重启启动与重载后全阶段日志
    ctx.assert_block(pos, "minecraft:redstone_lamp[lit=false]", note="重启后世界方块仍存在")
    ctx.rcon_expect_success("machineStatus list stopped", expected_result=1)
    ctx.assert_no_server_errors()


@SUITE.case(
    "SMOKE-NEG-01",
    title="受控反向验证：重复添加机器时断言成功必须失败",
    tags=("smoke", "negative"),
    expect_failure=True,
    expected_error_substring="already exists",
)
def smoke_negative_duplicate_add(ctx: TestContext) -> None:
    pos = ctx.alloc_pos()
    ctx.set_block(pos, "minecraft:stone")
    ctx.track_machine("dup_machine")
    ctx.rcon_expect_success(f"machineStatus add minecraft:overworld {pos.xyz} dup_machine", expected_result=1)
    # 故意断言重复添加成功 -> 必须抛出 TestAssertionError
    ctx.rcon_expect_success(f"machineStatus add minecraft:overworld {pos.xyz} dup_machine", expected_result=1)
