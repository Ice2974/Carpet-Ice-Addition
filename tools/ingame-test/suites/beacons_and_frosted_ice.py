"""信标与霜冰，四条规则均适用于 settings.json 全部登记版本。

beaconIgnoresObstruction → BEACONS-AND-FROSTED-ICE-01：玻璃、石头遮挡和缺损底座下的实际速度效果。
beaconProperToolFix → BEACONS-AND-FROSTED-ICE-02：镐与斧挖信标的耗时和信标掉落。
frostedIceProperToolFix、silkTouchFrostedIce → BEACONS-AND-FROSTED-ICE-03/04：普通/精准工具耗时及普通冰数量。
silkTouchFrostedIce → BEACONS-AND-FROSTED-ICE-05：创造模式精准破坏无掉落。

MANUAL（用户）：图形渲染与挖掘预测无法由服务端断言。用安装模组的客户端
在完整底座的信标上放石头并切换忽略遮挡，核对光柱随规则出现、消失。
生存模式分别切换两条工具规则，用钻石镐和斧挖对应方块，确认仅镐的裂纹
进度加快且与实际破坏同步。用未装模组的客户端复核可加入及最终方块状态。
"""

from harness.assertions import BlockPos, assert_equal
from harness.runner import SuiteRegistry, TestContext

SUITE = SuiteRegistry(
    name="beacons_and_frosted_ice",
    description="信标遮挡、信标与霜冰挖掘速度、精准采集霜冰",
    manual_only_notes=["用户实机核对信标光柱、挖掘预测和未安装模组客户端，步骤见 beacons_and_frosted_ice 模块说明。"],
)


@SUITE.case("BEACONS-AND-FROSTED-ICE-01", title="遮挡规则可逆，忽略石头仍需完整底座")
def beacon_effect(ctx: TestContext) -> None:
    pos = ctx.alloc_pos(dx=6, dy=1, dz=6)
    ctx.fill(pos.offset(-1, -1, -1), pos.offset(1, -1, 1), "iron_block")
    ctx.set_block(pos, 'beacon{primary_effect:"minecraft:speed"}')
    roof = pos.offset(dy=2)
    ctx.spawn_fake_player("iceviewer", pos.offset(dy=-1, dz=4))

    def check(active: bool) -> None:
        # 等光柱重新扫描后清除旧效果，再覆盖完整的 80 刻发放周期。
        ctx.wait_ticks(10)
        ctx.rcon("effect clear iceviewer speed")
        speed = 'data entity iceviewer active_effects[{id:"minecraft:speed"}]'
        ctx.rcon_expect_success(f"execute unless {speed}")
        ctx.wait_ticks(82)
        ctx.rcon_expect_success("execute if entity iceviewer")
        condition = "if" if active else "unless"
        ctx.rcon_expect_success(f"execute {condition} {speed}")

    rule = "beaconIgnoresObstruction"
    ctx.set_carpet_rule(rule, "false", "false")
    ctx.set_block(roof, "glass")
    ctx.assert_block(roof, "glass")
    check(True)
    ctx.set_block(roof, "stone")
    ctx.assert_block(roof, "stone")
    check(False)
    ctx.set_carpet_rule(rule, "true", "false")
    check(True)
    ctx.set_carpet_rule(rule, "false", "false")
    check(False)
    ctx.set_carpet_rule(rule, "true", "false")
    ctx.set_block(pos.offset(1, -1, 1), "air")
    ctx.assert_block(pos.offset(1, -1, 1), "air")
    check(False)


def _mine(ctx: TestContext, bot: str, pos: BlockPos, block: str, tool: str,
          silk: bool, drop: str | None, expected: int) -> None:
    items = f"@e[type=item,x={pos.x},y={pos.y},z={pos.z},distance=..5]"
    ctx.rcon_expect_success(f"execute unless entity {items}")
    ctx.rcon_expect_success(f"item replace entity {bot} weapon.mainhand with diamond_{tool}")
    if silk:
        ctx.rcon_expect_success(f"enchant {bot} silk_touch 1")
    # 连挖冷却不会因空等或挥空而消失，用不可挖的基岩消耗上一轮的冷却。
    if expected > 1:  # 创造模式会直接破坏基岩。
        ctx.set_block(pos, "bedrock")
        ctx.rcon_expect_success(f"player {bot} attack continuous")
        try:
            ctx.wait_ticks(8)
        finally:
            ctx.rcon(f"player {bot} stop")
        ctx.assert_block(pos, "bedrock")
    ctx.set_block(pos, block)
    ctx.assert_block(pos, block)
    try:
        start = ctx.gametime()
        ctx.rcon(f"player {bot} attack continuous")
        try:
            for _ in range(110):
                if ctx.check_block(pos, "air"):
                    break
                ctx.wait_ticks(1)
            else:
                ctx.assert_block(pos, "air", note=f"{bot} 未破坏 {block}")
            elapsed = ctx.gametime() - start
        finally:
            ctx.rcon(f"player {bot} stop")
        print(f"{bot} {block} {tool} silk={silk} {elapsed} gt, expected={expected}")
        # 生存模式从发起攻击到观察到空气还包含起挖刻，允许 RCON 采样跨一刻。
        assert_equal(1 <= elapsed and abs(elapsed - expected) <= 1, True,
                     note=f"{block} {tool} 实测 {elapsed} gt，预计 {expected} gt")
        ctx.wait_ticks(2)
        if drop is None:
            ctx.rcon_expect_success(f"execute unless entity {items}")
        else:
            ctx.rcon_expect_success(f"execute if entity {items}", expected_result=1)
            entity = items[:-1] + ",limit=1]"
            ctx.rcon_expect_success(f'execute if data entity {entity} Item{{id:"minecraft:{drop}",count:1}}')
    finally:
        ctx.rcon(f"kill {items}")


def _setup(ctx: TestContext, bot: str, creative: bool = False) -> BlockPos:
    pos = ctx.alloc_pos(dx=8, dy=1, dz=8)
    # 遮光防止霜冰自然融化，视线水平且目标下方留空，避免破坏地面或生成流水。
    ctx.fill(pos.offset(-6, 2, -6), pos.offset(6, 2, 6), "stone")
    mode = "creative" if creative else "survival"
    ctx.spawn_fake_player(bot, pos.offset(dy=-1, dz=-3), gamemode=mode)
    ctx.rcon_expect_success(f"execute if entity @a[name={bot},gamemode={mode}]")
    return pos


@SUITE.case("BEACONS-AND-FROSTED-ICE-02", title="信标只对镐加速，掉落始终为一个信标")
def beacon_tools(ctx: TestContext) -> None:
    bot = "cia_ice_beacon"
    pos = _setup(ctx, bot)
    for fix in (False, True):
        ctx.set_carpet_rule("beaconProperToolFix", str(fix).lower(), "false")
        # 硬度 3，钻石镐生效时速度为 8，向上取整后加起挖刻。
        for tool in ("pickaxe", "axe"):
            _mine(ctx, bot, pos, "beacon", tool, False, "beacon", 13 if fix and tool == "pickaxe" else 91)


def _frost(ctx: TestContext, silk: bool) -> None:
    bot = "icesilk" if silk else "iceplain"
    pos = _setup(ctx, bot)
    for fix in (False, True):
        ctx.set_carpet_rule("frostedIceProperToolFix", str(fix).lower(), "false")
        for collect in (False, True):
            ctx.set_carpet_rule("silkTouchFrostedIce", str(collect).lower(), "false")
            print(f"frostedIceProperToolFix={fix} silkTouchFrostedIce={collect}")
            # 霜冰硬度 0.5，同样按 ceil(硬度 × 30 / 速度) + 1 计时。
            for tool in ("pickaxe", "axe"):
                _mine(ctx, bot, pos, "frosted_ice", tool, silk, "ice" if collect and silk else None,
                      3 if fix and tool == "pickaxe" else 16)


@SUITE.case("BEACONS-AND-FROSTED-ICE-03", title="无精准采集时霜冰只对镐加速且不掉落")
def plain_frost(ctx: TestContext) -> None:
    _frost(ctx, False)


@SUITE.case("BEACONS-AND-FROSTED-ICE-04", title="精准采集镐和斧仅在采集规则开启时掉落一个普通冰")
def silk_frost(ctx: TestContext) -> None:
    _frost(ctx, True)


@SUITE.case("BEACONS-AND-FROSTED-ICE-05", title="创造模式精准采集霜冰无掉落")
def creative_frost(ctx: TestContext) -> None:
    bot = "icecreative"
    pos = _setup(ctx, bot, creative=True)
    ctx.set_carpet_rule("silkTouchFrostedIce", "true", "false")
    _mine(ctx, bot, pos, "frosted_ice", "pickaxe", True, None, 1)
