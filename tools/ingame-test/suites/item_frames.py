"""展示框固定与隐形，两条规则均适用于 settings.json 全部登记版本。

功能 → 用例 ID → 观察结果
双关闭 → ITEM-FRAMES-01 → 玻璃板、幻翼膜只旋转物品。
itemFrameFixed → ITEM-FRAMES-02 → 空框正常装物，固定阻止旋转和取物，重开后斧头解锁。
itemFrameInvisible → ITEM-FRAMES-03 → 荧光框隐形仍可旋转，拆除返还幻翼膜。
双开 → ITEM-FRAMES-04 / ITEM-FRAMES-05 → 生存先固定、创造先隐形，分开检查付费与返还。

MANUAL 由用户用原版图形客户端检查无头服无法观察的渲染和操作反馈。
双开后给两种框装物，依次用玻璃板、幻翼膜，确认框体消失且物品可见，
攻击不能取物。用斧解锁后应可旋转、取物，拆下重放应恢复可见。
"""

from contextlib import contextmanager

from harness.runner import SuiteRegistry, TestContext

SUITE = SuiteRegistry(
    name="item_frames", description="展示框固定与隐形",
    manual_only_notes=["原版客户端检查两种框隐形、物品显示及解锁操作，步骤见模块说明。"],
)
PANE = "glass_pane"
MEMBRANE = "phantom_membrane"
AXE = "iron_axe"


class Frame:
    def __init__(self, ctx: TestContext, bot, kind, mode, pos):
        self.ctx = ctx
        self.bot = bot
        self.creative = mode == "creative"
        self.area = f"x={pos.x},y={pos.y},z={pos.z},distance=..8"
        self.frames = f"@e[type=minecraft:{kind},{self.area}]"
        self.target = f"@e[type=minecraft:{kind},{self.area},limit=1]"

    def click(self, item=None, count=1, action="use"):
        if item:
            self.ctx.rcon_expect_success(
                f"item replace entity {self.bot} weapon.mainhand with minecraft:{item} {count}"
            )
        self.ctx.rcon_expect_success(f"player {self.bot} {action} once")
        # 先让假人执行，再固定新掉落物的位置，避免随机飞散或被拾取。
        # 仅调整运动和拾取，不修改物品种类、数量或展示框数据。
        self.ctx.wait_ticks(2)
        self.ctx.rcon(
            f"execute as @e[type=item,{self.area}] run data merge entity @s "
            "{Motion:[0d,0d,0d],NoGravity:1b,PickupDelay:32767s}"
        )
        self.ctx.wait_ticks(4)

    def inventory(self, item, count):
        self.ctx.rcon_expect_success(f"clear {self.bot} minecraft:{item} 0", expected_result=count)

    def drop(self, item, count):
        # 各次返还与同类展示物分开检查，避免合堆掩盖重复返还。
        selector = f'@e[type=item,{self.area},nbt={{Item:{{id:"minecraft:{item}"}}}}]'
        if not count:
            self.ctx.rcon_expect_success(f"execute unless entity {selector}")
            return
        self.ctx.rcon_expect_success(f"execute if entity {selector}", expected_result=1)
        self.ctx.rcon_expect_success(
            f"execute as {selector} run data get entity @s Item.count", expected_result=count
        )

    def destroyed(self):
        self.ctx.rcon_expect_success(f"execute unless entity {self.frames}")

    def check(self, item="diamond", *, fixed=False, invisible=False, rotation=0):
        self.ctx.rcon_expect_success(f"execute if entity {self.frames}", expected_result=1)
        fields = [f"Fixed:{int(fixed)}b", f"Invisible:{int(invisible)}b"]
        if item:
            fields.extend([f'Item:{{id:"minecraft:{item}",count:1}}', f"ItemRotation:{rotation}b"])
        else:
            self.ctx.rcon_expect_success(f"execute unless data entity {self.target} Item")
        for flag, enabled in (("Fixed", fixed), ("Invisible", invisible)):
            key = f"CarpetIceAddition{flag}FramePaid"
            if enabled and not self.creative:
                fields.append(f"{key}:1b")
            else:
                self.ctx.rcon_expect_success(f"execute unless data entity {self.target} {key}")
        self.ctx.rcon_expect_success(f"execute if data entity {self.target} {{{','.join(fields)}}}")


@contextmanager
def frame(ctx, bot, kind="item_frame", mode="survival"):
    pos = ctx.alloc_pos(dx=6, dy=4, dz=4)
    f = Frame(ctx, bot, kind, mode, pos)
    ctx.set_block(pos.offset(dy=-1), "minecraft:stone")
    ctx.set_block(pos.offset(dy=1, dz=3), "minecraft:stone")
    ctx.spawn_fake_player(bot, pos, gamemode=mode)
    try:
        f.click(kind)
        f.check(item=None)
        yield f
    finally:
        ctx.rcon(f"kill {f.frames}")
        ctx.rcon(f"kill @e[type=item,{f.area}]")


@SUITE.case("ITEM-FRAMES-01", title="关闭对照：两种材料仅旋转展示物")
def control(ctx: TestContext):
    with frame(ctx, "FrameControl") as f:
        f.click("diamond")
        f.click(PANE, 2)
        f.check(rotation=1)
        f.inventory(PANE, 2)
        f.click(MEMBRANE, 2)
        f.check(rotation=2)
        f.inventory(MEMBRANE, 2)


@SUITE.case("ITEM-FRAMES-02", title="固定：空框、重复使用、禁止旋转和取物、关规则与解锁")
def fixed(ctx: TestContext):
    ctx.set_carpet_rule("itemFrameFixed", "true", "false")
    with frame(ctx, "FrameFixed") as f:
        f.click(PANE, 3)
        f.check(PANE)
        f.inventory(PANE, 2)
        f.click()
        f.check(PANE, fixed=True)
        f.inventory(PANE, 1)
        f.click()
        f.inventory(PANE, 1)
        f.check(PANE, fixed=True)
        f.click(MEMBRANE, 2)
        f.inventory(MEMBRANE, 2)
        f.check(PANE, fixed=True)
        f.click(action="attack")
        f.check(PANE, fixed=True)
        f.drop(PANE, 0)
        ctx.set_carpet_rule("itemFrameFixed", "false", "false")
        f.click(AXE)
        f.check(PANE, fixed=True)
        f.drop(PANE, 0)
        ctx.set_carpet_rule("itemFrameFixed", "true", "false")
        f.click()
        f.check(PANE)
        f.drop(PANE, 1)
        f.click()
        f.check(PANE, rotation=1)
        f.drop(PANE, 1)


@SUITE.case("ITEM-FRAMES-03", title="隐形：荧光空框、重复使用、关闭后仍可旋转、拆除返还")
def invisible(ctx: TestContext):
    ctx.set_carpet_rule("itemFrameInvisible", "true", "false")
    with frame(ctx, "FrameHidden", "glow_item_frame") as f:
        f.click(MEMBRANE, 3)
        f.check(MEMBRANE)
        f.inventory(MEMBRANE, 2)
        f.click()
        f.check(MEMBRANE, invisible=True)
        f.inventory(MEMBRANE, 1)
        f.click()
        f.inventory(MEMBRANE, 1)
        f.check(MEMBRANE, invisible=True)
        ctx.set_carpet_rule("itemFrameInvisible", "false", "false")
        f.click()
        f.check(MEMBRANE, invisible=True, rotation=1)
        ctx.set_carpet_rule("itemFrameInvisible", "true", "false")
        f.click(action="attack")
        f.check(None, invisible=True)
        f.drop(MEMBRANE, 1)
        ctx.rcon_expect_success(f"kill @e[type=item,{f.area}]", expected_result=1)
        f.click(action="attack")
        f.destroyed()
        f.drop(MEMBRANE, 1)
        f.drop("glow_item_frame", 1)
        f.click("glow_item_frame")
        f.check(None)


@SUITE.case("ITEM-FRAMES-04", title="生存组合：先固定后隐形，解锁只返还玻璃板")
def combined(ctx: TestContext):
    ctx.set_carpet_rule("itemFrameFixed", "true", "false")
    ctx.set_carpet_rule("itemFrameInvisible", "true", "false")
    with frame(ctx, "FrameBoth") as f:
        f.click("diamond")
        f.click(PANE, 2)
        f.inventory(PANE, 1)
        f.check(fixed=True)
        f.click(MEMBRANE, 2)
        f.inventory(MEMBRANE, 1)
        f.check(fixed=True, invisible=True)
        f.click(action="attack")
        f.check(fixed=True, invisible=True)
        f.click(AXE)
        f.check(invisible=True)
        f.drop(PANE, 1)
        f.drop(MEMBRANE, 0)
        f.click()
        f.check(invisible=True, rotation=1)
        f.click(action="attack")
        f.check(None, invisible=True)
        f.drop("diamond", 1)
        f.click(action="attack")
        f.destroyed()
        f.drop(PANE, 1)
        f.drop(MEMBRANE, 1)


@SUITE.case("ITEM-FRAMES-05", title="创造组合：荧光框先隐形后固定，免付费且无返还")
def creative(ctx: TestContext):
    ctx.set_carpet_rule("itemFrameFixed", "true", "false")
    ctx.set_carpet_rule("itemFrameInvisible", "true", "false")
    with frame(ctx, "FrameCreative", "glow_item_frame", "creative") as f:
        f.click("diamond")
        f.click(MEMBRANE, 2)
        f.inventory(MEMBRANE, 2)
        f.check(invisible=True)
        f.click(PANE, 2)
        f.inventory(PANE, 2)
        f.check(fixed=True, invisible=True)
        f.click(AXE)
        f.check(invisible=True)
        f.drop(PANE, 0)
        f.click(action="attack")
        f.check(None, invisible=True)
        f.click(action="attack")
        f.destroyed()
        f.drop(MEMBRANE, 0)
