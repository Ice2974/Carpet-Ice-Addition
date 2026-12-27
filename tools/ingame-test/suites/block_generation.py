"""气泡柱生成凝灰岩与间歇泉生成朱砂。

tuffFromBubbleColumns，全部登记版本
- BLOCK-GENERATION-01 关闭时下沉柱保留，开启时仅接触格生成凝灰岩。
- BLOCK-GENERATION-02 开启时上升柱保留，普通水仍生成石头。

cinnabarFromGeysers，26.2 起（旧版 N/A，不注册）
- BLOCK-GENERATION-03 四格活跃水柱，关闭时不变，开启后每 20 gt 仅一处侧邻硫磺转为朱砂。
- BLOCK-GENERATION-04 一格水柱仅改变热源，湿润未喷发时不转化，持续喷发后转化。

人工步骤：无。仅验证服务端方块状态，不检查冷却音效或喷发粒子。
"""

import argparse

from harness.assertions import BlockPos, assert_equal
from harness.runner import SuiteRegistry, TestContext

SUITE = SuiteRegistry(name="block_generation", description="气泡柱生成凝灰岩与间歇泉生成朱砂")
DOWN = "bubble_column[drag=true]"
UP = "bubble_column[drag=false]"
WATER = "water[level=0]"
LAVA = "lava[level=0]"


def _lava_column(ctx: TestContext, base: BlockPos, support: str, column: str, result: str) -> None:
    # 封住侧面，留下两格水柱，独立检查接触格和下层。
    ctx.fill(base.offset(-1, 0, -1), base.offset(1, 3, 1), "glass")
    ctx.set_block(base, support)
    lower, target, source = (base.offset(dy=y) for y in (1, 2, 3))
    ctx.fill(lower, target, WATER)
    ctx.step_ticks(40)
    ctx.assert_block(lower, column)
    ctx.assert_block(target, column)
    ctx.set_block(source, LAVA)
    ctx.assert_block(source, LAVA)
    ctx.assert_block(target, column)
    ctx.step_ticks(40)
    ctx.assert_block(target, result)
    ctx.assert_block(lower, column)
    ctx.assert_block(base, support)
    ctx.assert_block(source, LAVA)


@SUITE.case("BLOCK-GENERATION-01", title="岩浆向下流入下沉气泡柱，开关对照")
def test_downward(ctx: TestContext) -> None:
    off = ctx.alloc_pos(dx=3, dz=4)
    on = ctx.alloc_pos(dx=3, dz=4)
    with ctx.frozen_ticks():
        ctx.set_carpet_rule("tuffFromBubbleColumns", "false", "false")
        _lava_column(ctx, off, "magma_block", DOWN, DOWN)
        ctx.set_carpet_rule("tuffFromBubbleColumns", "true", "false")
        _lava_column(ctx, on, "magma_block", DOWN, "tuff")


@SUITE.case("BLOCK-GENERATION-02", title="上升气泡柱和普通水保留原版行为")
def test_other_targets(ctx: TestContext) -> None:
    up = ctx.alloc_pos(dx=3, dz=4)
    water = ctx.alloc_pos(dx=3, dz=4)
    with ctx.frozen_ticks():
        ctx.set_carpet_rule("tuffFromBubbleColumns", "true", "false")
        _lava_column(ctx, up, "soul_sand", UP, UP)
        _lava_column(ctx, water, "glass", WATER, "stone")


def _geyser(ctx: TestContext, base: BlockPos, height: int, heat: str) -> None:
    ctx.fill(base.offset(-1, -2, -1), base.offset(1, height, 1), "glass")
    ctx.set_block(base.offset(dy=-1), heat)
    ctx.set_block(base, "potent_sulfur")
    ctx.fill(base.offset(dy=1), base.offset(dy=height), WATER)


def _assert_geyser(ctx: TestContext, base: BlockPos, height: int, heat: str) -> None:
    state = "continuous" if heat == LAVA else "wet"
    ctx.assert_block(base.offset(dy=-1), heat)
    ctx.assert_block(base, f"potent_sulfur[potent_sulfur_state={state}]")
    for y in range(1, height + 1):
        ctx.assert_block(base.offset(dy=y), WATER)
    ctx.assert_block(base.offset(dy=height + 1), "air")


def test_cadence(ctx: TestContext) -> None:
    base = ctx.alloc_pos(dx=4, dy=3, dz=4)
    candidates = (base.offset(1, 1, 0), base.offset(0, 4, -1))
    diagonal = base.offset(1, 1, 1)
    above = base.offset(1, 5, 0)

    def check(count: int) -> None:
        _assert_geyser(ctx, base, 4, LAVA)
        ctx.assert_block(diagonal, "sulfur")
        ctx.assert_block(above, "sulfur")
        ctx.assert_block(base.offset(-1, 1, 0), "glass")
        # 随机顺序不固定，逐格核对未中选位置仍是普通硫磺。
        converted = 0
        for pos in candidates:
            if ctx.check_block(pos, "cinnabar"):
                converted += 1
            else:
                ctx.assert_block(pos, "sulfur")
        assert_equal(converted, count, channel="world_state", note=f"世界刻 {ctx.gametime()} 的朱砂数量")

    with ctx.frozen_ticks():
        ctx.set_carpet_rule("cinnabarFromGeysers", "false", "false")
        _geyser(ctx, base, 4, LAVA)
        for pos in (*candidates, diagonal, above):
            ctx.set_block(pos, "sulfur")
        check(0)
        # 关闭时至少跨过一个完整周期，并对齐到世界时间的整秒。
        ctx.step_ticks(20 + (-ctx.gametime() % 20))
        check(0)
        ctx.set_carpet_rule("cinnabarFromGeysers", "true", "false")
        for count in (0, 1):
            ctx.step_ticks(19)
            check(count)
            ctx.step_ticks(1)
            check(count + 1)
        ctx.step_ticks(20)
        check(2)


def test_heat(ctx: TestContext) -> None:
    base = ctx.alloc_pos(dx=4, dy=3, dz=4)
    target = base.offset(-1, 1, 0)
    with ctx.frozen_ticks():
        ctx.set_carpet_rule("cinnabarFromGeysers", "true", "false")
        _geyser(ctx, base, 1, "stone")
        ctx.set_block(target, "sulfur")
        _assert_geyser(ctx, base, 1, "stone")
        ctx.step_ticks(20)
        _assert_geyser(ctx, base, 1, "stone")
        ctx.assert_block(target, "sulfur")
        ctx.set_block(base.offset(dy=-1), LAVA)
        _assert_geyser(ctx, base, 1, LAVA)
        ctx.assert_block(target, "sulfur")
        ctx.step_ticks(20)
        _assert_geyser(ctx, base, 1, LAVA)
        ctx.assert_block(target, "cinnabar")


# 运行器已校验版本，但注册用例时没有向套件传递版本参数。
def _supports_cinnabar() -> bool:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--mc-version", default="1.21.11")
    args, _ = parser.parse_known_args()
    return tuple(map(int, args.mc_version.split("."))) >= (26, 2)


if _supports_cinnabar():
    SUITE.case("BLOCK-GENERATION-03", title="活跃间歇泉按整秒矿化一块侧邻硫磺")(test_cadence)
    SUITE.case("BLOCK-GENERATION-04", title="单层水柱从湿润到持续喷发的热源对照")(test_heat)
