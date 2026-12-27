"""末地平台、异维度点门与下落方块跨维度复制。

三条规则适用于 settings.json 全部登记版本（1.21.1 使用独立的跨维度注入入口）。

- customEndPlatformPosition → DIMENSION-MECHANICS-01：原版、自定义及越界回退时，
  检查 5×5 黑曜石层和无重力石头掉落物精确落点。配置点在黑曜石层上方一格。
- disableNetherPortalDimensionCheck → DIMENSION-MECHANICS-02：末地完整框架由火变成六格门面，
  缺边框架即使开启也只留下火。
- disableFallingBlockDuplicationDimensionCheck → DIMENSION-MECHANICS-03：主世界到下界，
  关闭只在目标落沙，开启且同刻触地两端成块，悬空穿门仍只有目标成块。

人工步骤：无必需图形验收。可在隔离世界按上述开关顺序复核两端方块和实体位置。
"""

from harness.assertions import BlockPos
from harness.runner import SuiteRegistry, TestContext

SUITE = SuiteRegistry(name="dimension_mechanics", description="末地平台、异维度点门与下落方块跨维度复制")
OVERWORLD = "minecraft:overworld"
NETHER = "minecraft:the_nether"
END = "minecraft:the_end"


def frame(ctx: TestContext, dim: str, base: BlockPos, broken: bool = False):
    """base 为门内左下角，沿 X 轴搭建 2×3 门洞。"""
    ctx.fill(base.offset(-1, -1), base.offset(2, 3), "obsidian", dim)
    ctx.fill(base, base.offset(1, 2), "air", dim)
    if broken:
        ctx.set_block(base.offset(-1, 1), "air", dim)
    ctx.assert_block(base.offset(-1, 1), "air" if broken else "obsidian", dim)
    ctx.set_block(base, "fire", dim)


def check_frame(ctx: TestContext, dim: str, base: BlockPos, active: bool):
    for x in range(2):
        for y in range(3):
            block = "nether_portal[axis=x]" if active else ("fire" if x == y == 0 else "air")
            ctx.assert_block(base.offset(x, y), block, dim)


@SUITE.case("DIMENSION-MECHANICS-01", title="末地传送门生成平台并移动实体，越界时回退原版")
def platform(ctx: TestContext):
    gate = ctx.alloc_pos(dy=60)
    ctx.set_block(gate, "end_portal")
    ctx.assert_block(gate, "end_portal")
    vanilla = BlockPos(100, 49, 0)
    custom = BlockPos(-152, 90, 40)
    for pos in (vanilla, vanilla.offset(dz=-2), custom):
        ctx.ensure_chunk_loaded(pos, END)

    with ctx.frozen_ticks():
        for value, center in (("vanilla", vanilla), ("-152,90,40", custom), ("-152,0,40", vanilla)):
            ctx.set_carpet_rule("customEndPlatformPosition", value, "vanilla")
            for pos in (vanilla, custom):
                ctx.fill(pos.offset(-2, -1, -2), pos.offset(2, 2, 2), "air", END)
                ctx.assert_block(pos.offset(dy=-1), "air", END)
            try:
                ctx.rcon_expect_success(
                    f"summon item {gate.x + 0.5} {gate.y + 0.5} 0.5 "
                    '{Item:{id:"minecraft:stone",count:1},NoGravity:1b,Tags:["dim_traveler"]}'
                )
                ctx.step_ticks(4)
                ctx.rcon_expect_success("execute if entity @e[tag=dim_traveler]", expected_result=1)
                ctx.rcon_expect_success(
                    f"execute in {END} positioned {center.x + 0.5} {center.y + 1} {center.z + 0.5} "
                    "if entity @e[type=item,tag=dim_traveler,distance=..0.01]",
                    expected_result=1,
                )
                other = custom if center == vanilla else vanilla
                ctx.assert_block(other.offset(dy=-1), "air", END)
                # 清点整层，防止只生成中心或平台错位。
                ctx.rcon_expect_success(
                    f"execute in {END} run fill {center.offset(-2, -1, -2).xyz} "
                    f"{center.offset(2, -1, 2).xyz} air replace obsidian",
                    expected_result=25,
                )
            finally:
                ctx.rcon("kill @e[tag=dim_traveler]")


@SUITE.case("DIMENSION-MECHANICS-02", title="末地完整门框仅开启时点燃，缺边门框仍无法激活")
def ignition(ctx: TestContext):
    base = BlockPos(328, 140, 40)
    ctx.ensure_chunk_loaded(base, END)
    with ctx.frozen_ticks():
        for value, broken in (("false", False), ("true", False), ("true", True)):
            ctx.set_carpet_rule("disableNetherPortalDimensionCheck", value, "false")
            frame(ctx, END, base, broken)
            check_frame(ctx, END, base, value == "true" and not broken)


@SUITE.case("DIMENSION-MECHANICS-03", title="下落沙穿过主世界下界门，仅开启且同刻落地时源端也成块")
def falling(ctx: TestContext):
    source = BlockPos(4160, 100, 64)
    target = BlockPos(520, 100, 8)
    for dim, base in ((OVERWORLD, source), (NETHER, target)):
        ctx.ensure_chunk_loaded(base, dim)
        # 下界地形随种子变化，用封闭外壳隔开流体和上方掉落的沙砾。
        if dim == NETHER:
            ctx.fill(base.offset(-2, -2, -2), base.offset(3, 4, 3), "glass", dim)
        ctx.fill(base.offset(-1, -1, -1), base.offset(2, 3, 2), "air", dim)
        ctx.fill(base.offset(0, -1, 1), base.offset(1, -1, 1), "stone", dim)
        frame(ctx, dim, base)
        check_frame(ctx, dim, base, True)
    # 强加载区块后先用物品探针 Age>0 确认两端已进入实体刻阶段，再冻结游戏刻。
    for dim, base in ((OVERWORLD, source), (NETHER, target)):
        probe = f"@e[type=item,tag=dim_probe,x={base.x},y={base.y},z={base.z},distance=..4,limit=1]"
        ctx.rcon_expect_success(
            f'execute in {dim} run summon item {base.x + 0.5} {base.y} {base.z + 1.5} '
            '{Tags:["dim_probe"],NoGravity:1b,Item:{id:"minecraft:stone",count:1}}'
        )
        try:
            for _ in range(60):
                age = ctx.exec_result(f"execute in {dim} run data get entity {probe} Age")
                if age.success and age.result > 0:
                    break
                ctx.wait_ticks(2)
            ctx.rcon_expect_success(f"execute in {dim} if entity {probe}")
            if not (age.success and age.result > 0):
                raise AssertionError(f"{dim} {base.xyz} 强加载区块未进入实体刻阶段")
        finally:
            ctx.rcon(f"execute in {dim} run kill @e[tag=dim_probe]")

    with ctx.frozen_ticks():
        for value, height, duplicate in (("false", 0, False), ("true", 0, True), ("true", 1, False)):
            ctx.set_carpet_rule("disableFallingBlockDuplicationDimensionCheck", value, "false")
            for dim, base in ((OVERWORLD, source), (NETHER, target)):
                ctx.set_block(base.offset(dz=1), "air", dim)
                ctx.assert_block(base.offset(dz=1), "air", dim)
                ctx.assert_block(base.offset(0, -1, 1), "stone", dim)
                ctx.assert_block(base, "nether_portal[axis=x]", dim)
            try:
                ctx.rcon_expect_success(
                    f"summon falling_block {source.x + 0.5} {source.y + height} {source.z + 1.1} "
                    '{BlockState:{Name:"minecraft:sand"},Time:1,Tags:["dim_sand"]}'
                )
                # 沙的中心在门外支撑面上，碰撞箱仍与门相交。悬空时可直接观察目标实体。
                if height:
                    ctx.step_ticks(1)
                    ctx.rcon_expect_success(
                        f"execute in {NETHER} positioned {target.x + 0.5} {target.y + 1} {target.z + 1.1} "
                        "if entity @e[type=falling_block,tag=dim_sand,distance=..0.3]",
                        expected_result=1,
                    )
                ctx.step_ticks(12)
                ctx.rcon_expect_success("execute unless entity @e[tag=dim_sand]")
                ctx.assert_block(target.offset(dz=1), "sand", NETHER)
                ctx.assert_block(source.offset(dz=1), "sand" if duplicate else "air", OVERWORLD)
            finally:
                ctx.rcon("kill @e[tag=dim_sand]")
