"""Kris 与 Susie 登录彩蛋（carpetIceAdditionEasterEgg），适用于 settings.json 全部登记版本。

同一用例连续观察服务器级标记，避免拆分后依赖用例顺序。
关闭、近似名、错开在线、无关登录均静默。重新开启后目标重登广播一次，
切换规则及重登不重复。同档重启后反序加入，混合大小写与假人再次触发。
人工验收：原版客户端旁观 Kris 和 Susie 入服，确认聊天栏台词排版。
"""

from harness.assertions import assert_equal
from harness.runner import SuiteRegistry, TestContext

RULE = "carpetIceAdditionEasterEgg"
LINE = "<Susie> GOD FXXKING damnit KRIS where the FXXK are we!?"
SUITE = SuiteRegistry(
    name="login_easter_egg",
    description="Kris 与 Susie 登录彩蛋",
    manual_only_notes=["原版客户端旁观两人入服，检查聊天栏台词排版。"],
)


def _check(ctx, player, count, note):
    # 保留整个会话的累计计数，过滤原版进退服通知。
    ctx.sync_player(player)
    lines = [
        (msg.plain, msg.overlay)
        for msg in player.messages_since()
        if msg.plain.startswith("<Susie>") or "FXXK" in msg.plain
    ]
    assert_equal(lines, [(LINE, False)] * count, channel="chat", note=f"{player.username} {note}")


def _leave(ctx, player):
    player.disconnect()
    for _ in range(40):
        if ctx.exec_result(f"execute if entity {player.username}").success == 0:
            return
        ctx.wait_ticks(1)
    raise TimeoutError(f"{player.username} 未离服")


@SUITE.case("LOGIN-EASTER-EGG-01", title="登录广播、单次触发与同档重启隔离", requires_client=True)
def test_easter_egg(ctx: TestContext) -> None:
    watcher = ctx.connect_player("EggWatcher")
    ctx.connect_player("Kris_")
    susie = ctx.connect_player("Susie")
    _check(ctx, watcher, 0, "近似 Kris")
    _leave(ctx, susie)
    kris = ctx.connect_player("Kris")
    ctx.connect_player("Susie1")
    _check(ctx, watcher, 0, "Susie 已离线，仅有近似名")

    ctx.set_carpet_rule(RULE, "false", "true")
    susie = ctx.connect_player("Susie")
    _check(ctx, watcher, 0, "关闭时凑齐")
    ctx.set_carpet_rule(RULE, "true", "true")
    ctx.connect_player("EggOther")
    _check(ctx, watcher, 0, "开启及无关登录不补发")
    _check(ctx, kris, 0, "参与者未提前收到")

    _leave(ctx, susie)
    ctx.connect_player("Susie")
    _check(ctx, watcher, 1, "关闭期间未消耗机会")
    _check(ctx, kris, 1, "参与者也收到同一广播")
    _leave(ctx, kris)
    kris = ctx.connect_player("Kris")
    _check(ctx, watcher, 1, "另一人重登不重复")
    ctx.set_carpet_rule(RULE, "false", "true")
    ctx.set_carpet_rule(RULE, "true", "true")
    _leave(ctx, kris)
    ctx.connect_player("Kris")
    _check(ctx, watcher, 1, "切换规则后目标重登不重复")

    ctx.restart_server()
    watcher = ctx.connect_player("EggWatcher")
    susie = ctx.connect_player("sUsIe")
    _check(ctx, watcher, 0, "重启后单人不触发")
    ctx.spawn_fake_player("kRiS", ctx.alloc_pos(), gamemode="creative")
    _check(ctx, watcher, 1, "默认开启，重启后反序凑齐")
    _check(ctx, susie, 1, "混合大小写与假人")
