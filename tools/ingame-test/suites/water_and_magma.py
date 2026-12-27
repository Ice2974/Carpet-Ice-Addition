"""水与岩浆块，三条规则均适用于 settings.json 全部登记版本。

- easyWaterloggedBlockPlacement / WATER-AND-MAGMA-01～05：关闭、开启、空桶、完整方块、下界。
  检查半砖含水状态、放置消耗、副手保留和空桶取水。
- portableInfiniteWater / WATER-AND-MAGMA-06～09：关闭、双水桶连续倒水、单水桶、岩浆桶。
  检查源方块、双手及空桶数量。
- iceLikeMagmaBlocks / WATER-AND-MAGMA-10～17：关闭、固体、液体、空气、蛛网、竹笋、精准采集、创造。
  检查原位岩浆源、下方支撑和实际掉落。

MANUAL（用户）：无模组客户端重复放半砖、双桶倒水和挖岩浆块，核对含水渲染、桶图标及岩浆动画与服务端状态一致。自动化只验服务端。
"""

from harness.assertions import BlockPos, assert_equal
from harness.runner import SuiteRegistry, TestContext

SUITE = SuiteRegistry("water_and_magma", "水与岩浆块", manual_only_notes=["用户用无模组客户端核对含水渲染、桶图标和岩浆动画。"])
OVERWORLD = "minecraft:overworld"
NETHER = "minecraft:the_nether"


def _scene(ctx: TestContext, bot: str, dimension: str = OVERWORLD, mode: str = "survival") -> BlockPos:
    # 在下界基岩顶上方搭建同样的单格池。视线越过前沿，命中后壁下半部。
    pos = ctx.alloc_pos(dx=5, dy=96, dz=6, ensure_loaded=False)
    ctx.ensure_chunk_loaded(pos, dimension)
    ctx.fill(pos.offset(-1, -2, -1), pos.offset(1, 0, 1), "bedrock", dimension)
    ctx.set_block(pos, "air", dimension)
    ctx.set_block(pos.offset(dz=-2), "bedrock", dimension)
    ctx.assert_block(pos, "air", dimension)
    ctx.spawn_fake_player(bot, pos.offset(dy=1, dz=-2), pitch=45, dimension=dimension, gamemode=mode)
    ctx.rcon_expect_success(f"execute if entity @a[name={bot},gamemode={mode}]")
    ctx.rcon(f"clear {bot}")
    return pos


def _hand(ctx: TestContext, bot: str, hand: str, item: str, count: int = 1) -> None:
    ctx.rcon_expect_success(f"execute if items entity {bot} weapon.{hand}hand {item}", expected_result=count)


def _use(ctx: TestContext, bot: str) -> None:
    ctx.rcon_expect_success(f"player {bot} use once")
    ctx.wait_ticks(4)


def _placement(number, title, enabled, off, block, expected, dimension=OVERWORLD):
    @SUITE.case(f"WATER-AND-MAGMA-{number:02}", title=title)
    def place(ctx: TestContext) -> None:
        bot = f"cia_waterplace{number}"
        ctx.set_carpet_rule("easyWaterloggedBlockPlacement", enabled, "false")
        pos = _scene(ctx, bot, dimension)
        ctx.rcon_expect_success(f"item replace entity {bot} weapon.mainhand with {block} 2")
        ctx.rcon_expect_success(f"item replace entity {bot} weapon.offhand with {off}")
        _use(ctx, bot)
        ctx.assert_block(pos, expected, dimension)
        _hand(ctx, bot, "main", block)
        _hand(ctx, bot, "off", off)
        if expected == WET:
            ctx.rcon_expect_success(f"item replace entity {bot} weapon.mainhand with bucket")
            _use(ctx, bot)
            ctx.assert_block(pos, DRY, dimension)
            _hand(ctx, bot, "main", "water_bucket")
            _hand(ctx, bot, "off", off)


DRY = "stone_slab[type=bottom,waterlogged=false]"
WET = "stone_slab[type=bottom,waterlogged=true]"
_placement(1, "关闭时水桶不使半砖含水", "false", "water_bucket", "stone_slab", DRY)
_placement(2, "副手水桶使半砖含水且保留水桶", "true", "water_bucket", "stone_slab", WET)
_placement(3, "副手空桶不触发含水", "true", "bucket", "stone_slab", DRY)
_placement(4, "无含水属性的石头正常放置", "true", "water_bucket", "stone", "stone")
_placement(5, "下界水蒸发环境仍放置干半砖", "true", "water_bucket", "stone_slab", DRY, NETHER)


def _bucket(number, title, enabled, main, off, result, fluid, uses=1):
    @SUITE.case(f"WATER-AND-MAGMA-{number:02}", title=title)
    def pour(ctx: TestContext) -> None:
        bot = f"cia_waterpour{number}"
        ctx.set_carpet_rule("portableInfiniteWater", enabled, "false")
        pos = _scene(ctx, bot)
        ctx.rcon_expect_success(f"item replace entity {bot} weapon.mainhand with {main}")
        ctx.rcon_expect_success(f"item replace entity {bot} weapon.offhand with {off}")
        for i in range(uses):
            if i:
                ctx.set_block(pos, "air")
                ctx.assert_block(pos, "air")
            _use(ctx, bot)
            ctx.assert_block(pos, f"{fluid}[level=0]")
            _hand(ctx, bot, "main", result)
            _hand(ctx, bot, "off", off)
            assert_equal(ctx.exec_result(f"clear {bot} bucket 0").result, int(result == "bucket"))


_bucket(6, "关闭时双水桶消耗主手水", "false", "water_bucket", "water_bucket", "bucket", "water")
_bucket(7, "双水桶连续两次放出水源", "true", "water_bucket", "water_bucket", "water_bucket", "water", 2)
_bucket(8, "仅主手水桶照常消耗", "true", "water_bucket", "stick", "bucket", "water")
_bucket(9, "副手水桶不保留主手岩浆", "true", "lava_bucket", "water_bucket", "bucket", "lava")


def _magma(number, title, support, expected, drops, *, enabled="true", silk=False, mode="survival"):
    @SUITE.case(f"WATER-AND-MAGMA-{number:02}", title=title)
    def mine(ctx: TestContext) -> None:
        bot = f"cia_watermine{number}"
        ctx.set_carpet_rule("iceLikeMagmaBlocks", enabled, "false")
        pos = _scene(ctx, bot, mode=mode)
        below = pos.offset(dy=-1)
        if support == "bamboo_sapling":
            ctx.set_block(pos.offset(dy=-2), "dirt")
        ctx.set_block(below, support)
        ctx.set_block(pos, "magma_block")
        ctx.rcon_expect_success(f"item replace entity {bot} weapon.mainhand with diamond_pickaxe")
        if silk:
            ctx.rcon_expect_success(f"enchant {bot} silk_touch 1")
        ctx.assert_block(below, support)
        ctx.assert_block(pos, "magma_block")
        region = f"type=item,x={pos.x},y={pos.y},z={pos.z},distance=..4"
        items = f"@e[{region}]"
        try:
            ctx.rcon_expect_success(f"player {bot} attack continuous")
            try:
                for _ in range(20):
                    ctx.wait_ticks(1)
                    if not ctx.check_block(pos, "magma_block"):
                        break
            finally:
                ctx.rcon(f"player {bot} stop")
            ctx.assert_block(pos, expected)
            ctx.assert_block(below, support)
            if drops:
                ctx.rcon_expect_success(f"execute if entity {items}", expected_result=1)
                ctx.rcon_expect_success(
                    f"execute if items entity @e[{region},limit=1] contents magma_block", expected_result=1
                )
            else:
                ctx.rcon_expect_success(f"execute unless entity {items}")
            ctx.rcon_expect_success(f"execute unless items entity {bot} inventory.* magma_block")
            ctx.rcon_expect_success(f"execute unless items entity {bot} hotbar.* magma_block")
        finally:
            ctx.rcon(f"kill {items}")


_magma(10, "关闭时正常掉落且不生成岩浆", "stone", "air", 1, enabled="false")
_magma(11, "固体支撑生成岩浆源", "stone", "lava[level=0]", 0)
_magma(12, "液体支撑生成岩浆源", "lava[level=0]", "lava[level=0]", 0)
_magma(13, "悬空时无岩浆且无掉落", "air", "air", 0)
_magma(14, "蛛网不提供支撑", "cobweb", "air", 0)
_magma(15, "竹笋不提供支撑", "bamboo_sapling", "air", 0)
_magma(16, "精准采集保留岩浆块掉落", "stone", "air", 1, silk=True)
_magma(17, "创造模式不生成岩浆或掉落", "stone", "air", 0, mode="creative")
