"""紫水晶和海带生长与菌岩退化，适用于 settings.json 全部登记版本。

disableAmethystGrowth → GROWTH-AND-DECAY-01 → 空面生成、已有芽进阶至晶簇、实心遮挡。
disableKelpNaturalGrowth → GROWTH-AND-DECAY-02 → 水中生长、年龄上限、缺水及缠怨藤对照。
disableNyliumDecay → GROWTH-AND-DECAY-03 → 两种菌岩受遮挡退化，露天保持原状。

人工步骤：无。以隔离服务端实际方块状态判定，不涉及客户端显示。
"""

from contextlib import contextmanager

from harness.assertions import BlockPos
from harness.runner import SuiteRegistry, TestContext

SUITE = SuiteRegistry(name="growth_and_decay", description="紫水晶、海带自然生长与菌岩退化")


@contextmanager
def _plot(ctx: TestContext):
    base = ctx.alloc_pos(dx=2, dy=4, dz=4)
    low, high = base.offset(-1, -1, -1), base.offset(11, 3, 1)
    ctx.track_region(low, high)
    # 1.21.1–1.21.4 仅在附近存在非旁观玩家时触发区块随机刻
    ctx.spawn_fake_player("growticker", base.offset(dx=4, dy=4, dz=4), gamemode="creative")
    with ctx.frozen_ticks():
        key = "minecraft:random_tick_speed"
        current = ctx.exec_result(f"gamerule {key}")
        if current.success != 1:
            key = "randomTickSpeed"
            current = ctx.rcon_expect_success(f"gamerule {key}")
        try:
            ctx.rcon_expect_success(f"gamerule {key} 32768")
            yield base
        finally:
            ctx.rcon_expect_success(f"gamerule {key} {current.result}")
            # 解冻前清空水槽及自然生成的方块，防止拆除围墙时水流外泄。
            ctx.rcon(f"fill {low.xyz} {high.xyz} air")


def _advance(ctx: TestContext, base: BlockPos, rule: str, enabled: bool, ticks: int) -> None:
    ctx.set_carpet_rule(rule, str(enabled).lower(), "false")
    # 同一区段内的遮光草方块每轮都必须变成泥土，排除随机刻未运行的假通过。
    grass = base.offset(dx=11)
    ctx.set_block(grass, "grass_block")
    ctx.set_block(grass.offset(dy=1), "stone")
    ctx.assert_block(grass, "grass_block")
    ctx.step_ticks(ticks)
    ctx.assert_block(grass, "dirt", note=f"{rule}={enabled} 随机刻对照")


@SUITE.case("GROWTH-AND-DECAY-01", title="紫水晶母岩生成新芽与已有芽进阶", tags=("amethyst",))
def test_amethyst(ctx: TestContext) -> None:
    with _plot(ctx) as base:
        ctx.fill(base.offset(-1, -1, -1), base.offset(7, 1, 1), "stone")
        fresh, bud, blocked = (base.offset(dx=x, dy=1) for x in (0, 3, 6))
        for top in (fresh, bud, blocked):
            ctx.set_block(top.offset(dy=-1), "budding_amethyst")
        ctx.set_block(fresh, "air")
        small = "small_amethyst_bud[facing=up,waterlogged=false]"
        ctx.set_block(bud, small)
        ctx.assert_block(fresh, "air")
        ctx.assert_block(bud, small)
        for enabled in (True, False):
            # 仅朝上可生长，留出从空面到晶簇所需的多次成功随机刻。
            _advance(ctx, base, "disableAmethystGrowth", enabled, 120)
            cluster = "amethyst_cluster[facing=up,waterlogged=false]"
            ctx.assert_block(fresh, "air" if enabled else cluster)
            ctx.assert_block(bud, small if enabled else cluster)
            ctx.assert_block(blocked, "stone")
            for top in (fresh, bud, blocked):
                ctx.assert_block(top.offset(dy=-1), "budding_amethyst")


@SUITE.case("GROWTH-AND-DECAY-02", title="海带自然生长的水源和年龄边界及缠怨藤对照", tags=("kelp",))
def test_kelp(ctx: TestContext) -> None:
    with _plot(ctx) as base:
        ctx.fill(base.offset(-1, -1, -1), base.offset(7, 1, 1), "stone")
        young, mature, dry, vine = (base.offset(dx=x) for x in (0, 3, 6, 9))
        for plant in (young, mature, dry):
            state = "kelp[age=25]" if plant == mature else "kelp[age=24]"
            ctx.set_block(plant, state)
            ctx.set_block(plant.offset(dy=1), "air" if plant == dry else "water")
            ctx.assert_block(plant, state)
        ctx.set_block(vine.offset(dy=-1), "stone")
        ctx.set_block(vine, "twisting_vines[age=24]")
        ctx.assert_block(vine, "twisting_vines[age=24]")
        ctx.assert_block(vine.offset(dy=1), "air")
        for enabled in (True, False):
            ctx.assert_block(young.offset(dy=1), "water[level=0]")
            _advance(ctx, base, "disableKelpNaturalGrowth", enabled, 48)
            ctx.assert_block(young, "kelp[age=24]" if enabled else "kelp_plant")
            ctx.assert_block(young.offset(dy=1), "water[level=0]" if enabled else "kelp[age=25]")
            ctx.assert_block(mature, "kelp[age=25]")
            ctx.assert_block(mature.offset(dy=1), "water[level=0]")
            ctx.assert_block(dry, "kelp[age=24]")
            ctx.assert_block(dry.offset(dy=1), "air")
            # 同属 GrowingPlantHeadBlock，规则开启时仍应生长。
            ctx.assert_block(vine, "twisting_vines_plant")
            ctx.assert_block(vine.offset(dy=1), "twisting_vines[age=25]")


@SUITE.case("GROWTH-AND-DECAY-03", title="绯红与诡异菌岩的遮挡退化及露天对照", tags=("nylium",))
def test_nylium(ctx: TestContext) -> None:
    with _plot(ctx) as base:
        samples = []
        for x, kind in ((0, "crimson_nylium"), (4, "warped_nylium")):
            covered, exposed = base.offset(dx=x), base.offset(dx=x + 2)
            ctx.set_block(covered, kind)
            ctx.set_block(exposed, kind)
            ctx.set_block(covered.offset(dy=1), "stone")
            ctx.assert_block(covered, kind)
            ctx.assert_block(exposed, kind)
            samples.append((kind, covered, exposed))
        for enabled in (True, False):
            _advance(ctx, base, "disableNyliumDecay", enabled, 8)
            for kind, covered, exposed in samples:
                ctx.assert_block(covered.offset(dy=1), "stone")
                ctx.assert_block(exposed.offset(dy=1), "air")
                ctx.assert_block(covered, kind if enabled else "netherrack")
                ctx.assert_block(exposed, kind)
