"""水与岩浆流动时序，适用于 settings.json 全部登记版本。

waterFluidTickDelay
  FLUID-TICK-DELAY-01 主世界与下界均为原版 5 刻、自定义 8 刻、下限 1 刻。
  FLUID-TICK-DELAY-03 冻结跨过原版流体刻，解除后同一水源恢复流动。
  FLUID-TICK-DELAY-05 非法值被拒后仍按 3 刻流动，上限 72000 在原版窗口内不流动。
lavaFluidTickDelay
  FLUID-TICK-DELAY-02 主世界与下界分别为原版 30/10 刻、自定义 8/2 刻、下限 1/1 刻。
  FLUID-TICK-DELAY-04 下界冻结跨过原版流体刻，解除后同一岩浆源恢复流动。
  FLUID-TICK-DELAY-06 非法值被拒后仍按 3 刻流动，上限 72000 在原版窗口内不流动。

人工长时复核：在隔离世界设为 72000，冻结游戏后放置新源头，步进至
主世界第 71999 刻（下界岩浆第 23999 刻），确认下方为空，再推进一刻
确认出现下落流体。恢复 vanilla 并解除游戏冻结。
"""

from harness.assertions import assert_contains, assert_equal
from harness.runner import SuiteRegistry, TestContext

OVERWORLD = "minecraft:overworld"
NETHER = "minecraft:the_nether"

SUITE = SuiteRegistry(
    name="fluid_tick_delay",
    description="逐刻检查水和岩浆首次向下流动的时间",
    manual_only_notes=["72000 的精确到期时刻需长时复核，步骤见 fluid_tick_delay 模块说明。"],
)


def _probe(ctx: TestContext, fluid: str, dimension: str, value: str, delay: int,
           *, invalid: bool = False) -> None:
    rule = f"{fluid}FluidTickDelay"
    # 下界顶层基岩以上搭建封闭竖井，每次换新位置，避免旧计划刻干扰。
    source = ctx.alloc_pos(dx=2, dy=96, dz=4, ensure_loaded=False)
    target = source.offset(dy=-1)
    ctx.ensure_chunk_loaded(source, dimension)
    # 首次生成下界区块时 if loaded 仅表示 FULL，需用物品探针 Age>0 确认已进入实体/方块刻阶段再冻结。
    for _ in range(100):
        if ctx.exec_result(f"execute in {dimension} if loaded {source.xyz}").success:
            break
        ctx.wait_ticks(2)
    ctx.rcon_expect_success(f"execute in {dimension} if loaded {source.xyz}")
    probe = f"@e[type=item,tag=fluid_probe,x={source.x},y={source.y},z={source.z},distance=..4,limit=1]"
    ctx.rcon_expect_success(
        f'execute in {dimension} run summon item {source.xyz} '
        '{Tags:["fluid_probe"],NoGravity:1b,Item:{id:"minecraft:stone",count:1}}'
    )
    try:
        for _ in range(60):
            age = ctx.exec_result(f"execute in {dimension} run data get entity {probe} Age")
            if age.success and age.result > 0:
                break
            ctx.wait_ticks(2)
        assert_equal(age.success and age.result > 0, True, note=f"{dimension} {source.xyz} 区块未进入刻更新阶段")
    finally:
        ctx.rcon(f"execute in {dimension} run kill @e[tag=fluid_probe]")
    ctx.fill(source.offset(-1, -2, -1), source.offset(1, 1, 1), "stone", dimension)
    ctx.set_block(target, "air", dimension)
    ctx.set_carpet_rule(rule, value, "vanilla")
    # Carpet 拒绝非法值时仍可能返回 1，核对拒绝原因并实测旧值。
    if invalid:
        for bad in ("0", "-1", "1.5", "72001", "abc", "Vanilla"):
            outcome = ctx.exec_result(f"carpet {rule} {bad}")
            assert_contains(outcome.feedback, f"Wrong value for {rule}: {bad}", channel="feedback")

    with ctx.frozen_ticks():
        start = ctx.gametime()
        ctx.set_block(source, fluid, dimension)
        ctx.assert_block(source, f"{fluid}[level=0]", dimension)
        ctx.assert_block(target, "air", dimension)
        # freeze 在首个原版流体刻重新排程，解除后应在第二个周期到期。
        end = delay * 2 if value == "freeze" else delay
        for tick in range(1, end + 1):
            note = f"{dimension} {rule}={value} 第 {tick} 刻"
            assert_equal(ctx.step_ticks(1), (start + tick - 1, start + tick), note=note)
            expected = f"{fluid}[level=8]" if tick == end and value != "72000" else "air"
            ctx.assert_block(target, expected, dimension, note=note)
            if value == "freeze" and tick == delay:
                ctx.assert_block(source, f"{fluid}[level=0]", dimension)
                ctx.set_carpet_rule(rule, "vanilla", "vanilla")
        ctx.assert_block(source, f"{fluid}[level=0]", dimension)


@SUITE.case("FLUID-TICK-DELAY-01", title="水的原版、自定义和最小延迟不随维度变化")
def water_delay(ctx: TestContext) -> None:
    for dimension in (OVERWORLD, NETHER):
        for value, delay in (("vanilla", 5), ("8", 8), ("1", 1)):
            _probe(ctx, "water", dimension, value, delay)


@SUITE.case("FLUID-TICK-DELAY-02", title="岩浆在下界缩短延迟，向下取整且至少一刻")
def lava_delay(ctx: TestContext) -> None:
    for dimension, vanilla, custom in ((OVERWORLD, 30, 8), (NETHER, 10, 2)):
        for value, delay in (("vanilla", vanilla), ("8", custom), ("1", 1)):
            _probe(ctx, "lava", dimension, value, delay)


@SUITE.case("FLUID-TICK-DELAY-03", title="冻结水源后解除，下一次计划刻恢复流动")
def water_freeze(ctx: TestContext) -> None:
    _probe(ctx, "water", OVERWORLD, "freeze", 5)


@SUITE.case("FLUID-TICK-DELAY-04", title="冻结下界岩浆后解除，下一次计划刻恢复流动")
def lava_freeze(ctx: TestContext) -> None:
    _probe(ctx, "lava", NETHER, "freeze", 10)


@SUITE.case("FLUID-TICK-DELAY-05", title="水的非法值不覆盖有效延迟，接受上限")
def water_limits(ctx: TestContext) -> None:
    _probe(ctx, "water", OVERWORLD, "3", 3, invalid=True)
    _probe(ctx, "water", OVERWORLD, "72000", 6)


@SUITE.case("FLUID-TICK-DELAY-06", title="岩浆的非法值不覆盖有效延迟，接受上限")
def lava_limits(ctx: TestContext) -> None:
    _probe(ctx, "lava", OVERWORLD, "3", 3, invalid=True)
    _probe(ctx, "lava", OVERWORLD, "72000", 31)
