"""铜氧化与幽匿蔓延，两条规则均适用于 settings.json 全部登记版本。

功能 | 套件 / ID | 观察结果
easyCopperOxidation | copper_and_sculk / COPPER-AND-SCULK-01 | 关闭时原样发射，开启后仅正前方铜推进一级并留下玻璃瓶
easyCopperOxidation | copper_and_sculk / COPPER-AND-SCULK-02 | 涂蜡、完全氧化、遮挡及非水药水均走原版发射
woolSuppressesSculkSpread | copper_and_sculk / COPPER-AND-SCULK-03 | 无催发体掉经验，关闭规则时顶盖羊毛仍蔓延
woolSuppressesSculkSpread | copper_and_sculk / COPPER-AND-SCULK-04 | 开启时侧面羊毛允许蔓延，正上方羊毛阻止蔓延且仍吸收经验
woolSuppressesSculkSpread | copper_and_sculk / COPPER-AND-SCULK-05 | 进行中加盖清空游标，移除羊毛后不再蔓延

人工复核（可选）：向铜块发射水瓶并检查槽位。在石台上击杀生物，
对比催发体侧面和顶部放羊毛时的幽匿方块、经验球，再于蔓延中加盖后揭开。
"""

from harness.assertions import BlockPos
from harness.runner import SuiteRegistry, TestContext

SUITE = SuiteRegistry(name="copper_and_sculk", description="发射器水瓶氧化与羊毛抑制幽匿蔓延")


def _cleanup(ctx: TestContext, pos: BlockPos) -> None:
    for kind in ("cow", "item", "experience_orb"):
        ctx.rcon(f"execute positioned {pos.xyz} run kill @e[type={kind},distance=..12]")


def _fire(ctx: TestContext, target: str, expected: str, potion: str = "water") -> None:
    pos = ctx.alloc_pos(dy=20, dz=8)
    front = pos.offset(dx=1)
    side = pos.offset(dz=1)
    behind = pos.offset(dx=2)
    # 新旧版本的游戏规则名称不同，排除自然氧化。
    speed = "minecraft:random_tick_speed"
    if not ctx.exec_result(f"gamerule {speed}").success:
        speed = "randomTickSpeed"
    previous = ctx.rcon_expect_success(f"gamerule {speed}").result
    try:
        ctx.rcon_expect_success(f"gamerule {speed} 0")
        with ctx.frozen_ticks():
            ctx.set_block(pos, "dispenser[facing=east]")
            for block, state in ((front, target), (side, "copper_block"), (behind, "copper_block")):
                ctx.set_block(block, state)
                ctx.assert_block(block, state)
            ctx.rcon_expect_success(
                f'item replace block {pos.xyz} container.0 with potion[potion_contents={{potion:"minecraft:{potion}"}}]'
            )
            ctx.set_block(pos.offset(dy=1), "redstone_block")
            ctx.step_ticks(6)
            ctx.assert_block(front, expected)
            ctx.assert_block(side, "copper_block")
            ctx.assert_block(behind, "copper_block")
            if expected != target:
                ctx.assert_block(pos, 'dispenser{Items:[{Slot:0b,id:"minecraft:glass_bottle",count:1}]}')
            else:
                ctx.assert_block(pos, "dispenser{Items:[]}")
                ctx.rcon_expect_success(
                    f'execute positioned {pos.xyz} if entity @e[type=item,distance=..4,nbt={{Item:{{id:"minecraft:potion"}}}}]'
                )
    finally:
        ctx.rcon_expect_success(f"gamerule {speed} {previous}")
        ctx.set_block(pos, "air")
        _cleanup(ctx, pos)


@SUITE.case("COPPER-AND-SCULK-01", title="水瓶只氧化正前方一级并返还空瓶")
def test_oxidation(ctx: TestContext) -> None:
    ctx.set_carpet_rule("easyCopperOxidation", "false", "false")
    _fire(ctx, "copper_block", "copper_block")
    ctx.set_carpet_rule("easyCopperOxidation", "true", "false")
    _fire(ctx, "copper_block", "exposed_copper")
    _fire(ctx, "weathered_copper", "oxidized_copper")


@SUITE.case("COPPER-AND-SCULK-02", title="无效目标和非水药水保留原版发射行为")
def test_ineligible(ctx: TestContext) -> None:
    ctx.set_carpet_rule("easyCopperOxidation", "true", "false")
    for target in ("waxed_copper_block", "oxidized_copper", "stone"):
        _fire(ctx, target, target)
    _fire(ctx, "copper_block", "copper_block", "awkward")


def _platform(ctx: TestContext) -> BlockPos:
    pos = ctx.alloc_pos(dx=5, dy=20, dz=8)
    ctx.set_block(pos.offset(dy=11), "stone")
    ctx.spawn_fake_player("SculkHunter", pos.offset(dy=12), gamemode="creative")
    return pos


def _spread(ctx: TestContext, pos: BlockPos, cover: str, *, spreads: bool, interrupt: bool = False) -> None:
    start = pos.offset(-4, 0, -5)
    end = pos.offset(9, 0, 5)
    top = pos.offset(dy=1)
    mob = pos.offset(3, 1)
    catalyst = cover != "none"
    try:
        with ctx.frozen_ticks():
            ctx.fill(start, end, "stone")
            ctx.track_region(start, end.offset(dy=3))
            if catalyst:
                ctx.set_block(pos, "sculk_catalyst")
                wool = top if cover == "top" else pos.offset(dx=-1)
                ctx.set_block(wool, "blue_wool")
                ctx.assert_block(wool, "blue_wool")
                ctx.step_ticks(2)
            # 同一落点多次真实击杀，给随机蔓延提供充足能量。
            for _ in range(10):
                ctx.rcon_expect_success(
                    f"execute positioned {mob.x + 0.5} {mob.y} {mob.z + 0.5} summon cow "
                    "run damage @s 100 player_attack by SculkHunter"
                )
            xp = "@e[type=experience_orb,distance=..6]"
            condition = "unless" if catalyst else "if"
            ctx.rcon_expect_success(f"execute positioned {mob.xyz} {condition} entity {xp}")
            if not catalyst:
                return
            ctx.assert_block(pos, "sculk_catalyst[bloom=true]")
            cursor = f"data block {pos.xyz} cursors[0]"
            ctx.rcon_expect_success(f"execute {'if' if spreads or interrupt else 'unless'} {cursor}")
            if spreads:
                # 与中途加盖用例在同一刻比较，排除游标自然耗尽。
                ctx.step_ticks(2)
                ctx.rcon_expect_success(f"execute if {cursor}")
            if interrupt:
                ctx.step_ticks(1)
                ctx.rcon_expect_success(f"execute if {cursor}")
                ctx.set_block(top, "red_wool")
                ctx.assert_block(top, "red_wool")
                ctx.step_ticks(1)
                ctx.rcon_expect_success(f"execute unless {cursor}")
                ctx.set_block(top, "air")
                ctx.assert_block(top, "air")

            # 在另一高度留存基准，取消时允许已经生成的方块保留。
            snapshot = start.offset(dy=20)
            upper = end.offset(dy=2)
            ctx.track_region(snapshot, upper.offset(dy=20))
            if not spreads:
                ctx.rcon_expect_success(f"clone {start.xyz} {upper.xyz} {snapshot.xyz}")
                # 原催发体的开花状态会自然消退。
                ctx.set_block(pos.offset(dy=20), "sculk_catalyst[bloom=false]")
            ctx.step_ticks(30)
            if spreads:
                ctx.rcon_expect_success(f"clone {start.xyz} {end.xyz} {snapshot.xyz} filtered sculk")
            else:
                ctx.rcon_expect_success(f"execute unless {cursor}")
                ctx.rcon_expect_success(f"execute if blocks {start.xyz} {upper.xyz} {snapshot.xyz} all")
    finally:
        ctx.fill(start, end.offset(dy=3), "air")
        _cleanup(ctx, pos)


@SUITE.case("COPPER-AND-SCULK-03", title="死亡掉经验对照与规则关闭时顶盖羊毛下的真实蔓延")
def test_vanilla(ctx: TestContext) -> None:
    ctx.set_carpet_rule("woolSuppressesSculkSpread", "false", "false")
    pos = _platform(ctx)
    _spread(ctx, pos, "none", spreads=False)
    _spread(ctx, pos, "top", spreads=True)


@SUITE.case("COPPER-AND-SCULK-04", title="侧面可蔓延，顶部阻止新蔓延且仍抑制经验")
def test_wool_position(ctx: TestContext) -> None:
    ctx.set_carpet_rule("woolSuppressesSculkSpread", "true", "false")
    pos = _platform(ctx)
    _spread(ctx, pos, "side", spreads=True)
    _spread(ctx, pos, "top", spreads=False)


@SUITE.case("COPPER-AND-SCULK-05", title="蔓延途中加盖后移除羊毛，已有游标不会恢复")
def test_interrupt(ctx: TestContext) -> None:
    ctx.set_carpet_rule("woolSuppressesSculkSpread", "true", "false")
    _spread(ctx, _platform(ctx), "side", spreads=False, interrupt=True)
