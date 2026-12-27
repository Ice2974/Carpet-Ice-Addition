"""村民事件记录器（/log villagerEvents），适用于 settings.json 全部登记版本。

VILLAGER-EVENTS-01 英文、VILLAGER-EVENTS-02 中文：五名非 OP 同时订阅默认、all 和三个单项。
第六人不订阅。核对死亡、感染、雷击后的实体和各连接的唯一消息或静默，以及退订后的对照。
VILLAGER-EVENTS-03 无订阅与非致死边界：真实死亡静默，受伤存活静默，随后致死才通知。
VILLAGER-EVENTS-04 受控反向：故意要求死亡订阅者静默，必须由实际死亡包触发计数失败。
人工：用无模组客户端切换中英文，订阅默认项，核对死亡句式、职业、引号与坐标排版。
"""

import json

from harness.assertions import assert_equal
from harness.runner import SuiteRegistry, TestContext
from harness.server import RUN_OWNER_FILENAME

SUITE = SuiteRegistry(
    name="villager_events",
    description="村民死亡、感染和雷击的订阅过滤与双语发包",
    manual_only_notes=["无模组图形客户端核对中英文死亡原因、职业翻译和排版。"],
)


def _toggle(ctx, player, option=""):
    mark = player.mark()
    player.send_command(("log villagerEvents " + option).strip())
    # 默认切换与显式选项的回显不同，仅作同步，订阅结果由后续事件包验证。
    player.wait_chat_contains("villagerEvents", since_mark=mark)
    ctx.sync_player(player)


def _villager_data(ctx, event):
    # 1.21.5 起 CustomName 直接存储文本组件，旧版使用 JSON 字符串。
    meta = json.loads((ctx.server.run_dir / RUN_OWNER_FILENAME).read_text(encoding="utf-8"))
    name = """CustomName:'"Mira"'""" if meta["mc_version"] in ("1.21.1", "1.21.3", "1.21.4") else 'CustomName:"Mira"'
    return {
        "death": name + ",Age:-24000",
        "hurt": 'VillagerData:{type:"minecraft:plains",profession:"minecraft:none",level:1}',
        "zombified": name + ',VillagerData:{type:"minecraft:plains",profession:"minecraft:nitwit",level:1}',
        "witch": 'VillagerData:{type:"minecraft:plains",profession:"minecraft:farmer",level:1}',
    }[event]


def _expected(pos, event, chinese):
    detail = {
        "death": "%1$s died(“Mira”（幼年村民）)" if chinese else '%1$s died("Mira" (Baby Villager))',
        "hurt": "%1$s died(Unemployed Villager)",
        "zombified": "“Mira”（傻子村民）被感染为僵尸村民" if chinese else
                     '"Mira" (Nitwit) was infected and converted into a zombie villager',
        "witch": "Farmer因雷击转化为女巫" if chinese else "Farmer was converted into a witch by lightning",
    }[event]
    dimension = "主世界" if chinese else "Overworld"
    return f"[VillagerEvents] {detail} | {dimension} | {pos.x}, {pos.y}, {pos.z}"


def _wait_for_entities(ctx, xyz, near):
    # 强加载返回时，区块中的实体可能尚不可查询。冻结前等待选择器能找到探针。
    probe = f"@e[type=marker,tag=villager_probe,{near}]"
    ctx.rcon_expect_success(f'summon marker {xyz} {{Tags:["villager_probe"]}}')
    try:
        for _ in range(60):
            if ctx.exec_result(f"execute if entity {probe}").success:
                return
            ctx.wait_ticks(1)
        ctx.rcon_expect_success(f"execute if entity {probe}")
    finally:
        ctx.rcon(f"kill {probe}")


def _event(ctx, viewers, event, chinese=False):
    pos = ctx.alloc_pos(dx=3, dy=12, dz=-7)
    xyz = f"{pos.x + .5} {pos.y} {pos.z + .5}"
    near = f"x={pos.x},y={pos.y},z={pos.z},distance=..4"
    victim = f"@e[type=villager,{near},limit=1]"
    _wait_for_entities(ctx, xyz, near)
    data = _villager_data(ctx, event)
    expected = _expected(pos, event, chinese)
    category = "death" if event == "hurt" else event
    marks = {}
    for player in viewers:
        ctx.sync_player(player)
        marks[player] = player.mark()

    with ctx.frozen_ticks():
        try:
            for kind in ("villager", "zombie_villager", "witch"):
                ctx.rcon_expect_success(f"execute unless entity @e[type={kind},{near}]")
            ctx.rcon_expect_success(f"summon villager {xyz} {{NoAI:1b,NoGravity:1b,{data}}}")
            ctx.rcon_expect_success(f"execute if entity {victim}")
            if event == "zombified":
                ctx.rcon_expect_success(f"summon zombie {xyz} {{NoAI:1b,NoGravity:1b}}")
                ctx.rcon_expect_success(f"damage {victim} 100 minecraft:mob_attack by @e[type=zombie,{near},limit=1]")
            elif event == "witch":
                # 简单难度仍能转化，但雷击不会点火。
                ctx.rcon_expect_success("difficulty easy")
                ctx.rcon_expect_success(f"summon lightning_bolt {xyz}")
                ctx.step_ticks(1)
            else:
                if event == "hurt":
                    ctx.rcon_expect_success(f"damage {victim} 1 minecraft:generic")
                    ctx.rcon_expect_success(f"data get entity {victim} Health", expected_result=19)
                    for player in viewers:
                        ctx.sync_player(player, extra_ticks=0)
                        player.assert_no_chat_since(marks[player])
                ctx.rcon_expect_success(f"damage {victim} 100 minecraft:generic")

            ctx.rcon_expect_success(f"execute unless entity @e[type=villager,{near}]")
            for kind, option in (("zombie_villager", "zombified"), ("witch", "witch")):
                if option == event:
                    ctx.rcon_expect_success(f"execute if entity @e[type={kind},{near}]", expected_result=1)
                else:
                    ctx.rcon_expect_success(f"execute unless entity @e[type={kind},{near}]")
        finally:
            ctx.rcon(f"kill @e[type=!player,{near}]")

    for player, option in viewers.items():
        ctx.sync_player(player)
        note = f"{player.username} / {option} / {event}"
        if option not in ("", "all", category):
            player.assert_no_chat_since(marks[player], note=note)
            continue
        msg = player.expect_single_chat_since(marks[player], note=note)
        msg.assert_no_untranslated_keys()
        assert_equal(msg.plain, expected, channel="player_chat", note=note)
        keys = [s.translate for s in msg.segments if s.translate]
        # 桥接器将原版翻译组件展平为 fallback(参数)，另核对原版键。
        wanted = {"death": ["death.attack.generic"], "witch": ["entity.minecraft.villager.farmer"]}
        assert_equal(keys, wanted.get(category, []), channel="player_chat", note=note)


def _matrix(ctx, chinese):
    ctx.set_carpet_rule("language", "zh_cn" if chinese else "en_us", restore_value="none")
    viewers = {}
    for i, option in enumerate(("", "all", "death", "zombified", "witch")):
        player = ctx.connect_player(f"VillagerUser{i}")
        _toggle(ctx, player, option)
        viewers[player] = option
    default = next(iter(viewers))
    viewers[ctx.connect_player("VillagerObserver")] = None
    ctx.rcon_expect_success("difficulty hard")
    try:
        for event in ("death", "zombified", "witch"):
            _event(ctx, viewers, event, chinese)
        _toggle(ctx, default)
        viewers[default] = None
        _event(ctx, viewers, "death", chinese)
    finally:
        ctx.rcon("difficulty peaceful")


@SUITE.case("VILLAGER-EVENTS-01", title="英文三事件互斥、多人过滤及退订", requires_client=True)
def english(ctx: TestContext):
    _matrix(ctx, False)


@SUITE.case("VILLAGER-EVENTS-02", title="中文三事件互斥、多人过滤及退订", requires_client=True)
def chinese(ctx: TestContext):
    _matrix(ctx, True)


@SUITE.case("VILLAGER-EVENTS-03", title="未订阅死亡与已订阅非致死伤害静默", requires_client=True)
def boundary(ctx: TestContext):
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    player = ctx.connect_player("VillagerBoundary")
    _event(ctx, {player: None}, "death")
    _toggle(ctx, player, "death")
    _event(ctx, {player: "death"}, "hurt")


@SUITE.case(
    "VILLAGER-EVENTS-04", title="受控反向：死亡订阅者不应静默", requires_client=True,
    expect_failure=True, expected_error_substring="expected=0, actual=1, messages=['[VillagerEvents] %1$s died(",
)
def negative(ctx: TestContext):
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    player = ctx.connect_player("VillagerNegative")
    _toggle(ctx, player, "death")
    _event(ctx, {player: None}, "death")
