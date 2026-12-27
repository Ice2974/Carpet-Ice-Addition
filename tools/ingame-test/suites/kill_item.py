"""掉落物清理（commandKillItem），适用于 settings.json 全部登记版本。

KILL-ITEM-01 权限 → 普通玩家与 OP 在默认、关闭、开放时的反馈和实体存留。
KILL-ITEM-02 range → 球面、上下限、同坐标异维度的掉落物及堆叠数。
KILL-ITEM-03 dimension / all → 分维度存留、合计和空清理。
KILL-ITEM-04 配置与重启 → 配置查询、两种命名保护、黑名单优先级与清空、存档 JSON 和重载效果。
KILL-ITEM-05 detail → 摘要截断、点击命令、分页内容和新增掉落物存留。

MANUAL（用户）：无模组图形客户端以 OP 清理 11 种掉落物，再丢一件物品。
悬停并点击展开、下一页、上一页，核对提示、换行、按钮可读且新物品仍在。
无头客户端只能核验协议包与服务端状态。
"""

import re
from contextlib import contextmanager

from harness.assertions import BlockPos, TestAssertionError, assert_contains, assert_equal
from harness.player_client import ChatMessage, PlayerClient
from harness.runner import SuiteRegistry, TestContext

SUITE = SuiteRegistry(
    name="kill_item",
    description="掉落物清理权限、范围、配置持久化和明细分页",
    manual_only_notes=["无模组图形客户端核对展开与翻页按钮的悬停、点击和排版，步骤见 kill_item 模块。"],
)

OVERWORLD = "minecraft:overworld"
END = "minecraft:the_end"
CONFIG = "carpet-ice-addition/killitem.json"


@contextmanager
def _scene(ctx: TestContext, *, cross_dimension=False):
    ctx.set_carpet_rule("language", "en_us", "none")
    pos = ctx.alloc_pos(dx=4, dy=56, dz=4)
    if cross_dimension:
        ctx.ensure_chunk_loaded(pos, END)
    try:
        yield pos
    finally:
        ctx.rcon("kill @e[type=item,tag=kill_item]")


def _drop(ctx, pos: BlockPos, tag, count, item="stone", *, dim=OVERWORLD, named=None):
    # 禁止拾取与重力，避免玩家附近的边界样本移动或合堆。
    stack = f'id:"minecraft:{item}",count:{count}'
    extra = ""
    if named == "stack":
        stack += """,components:{"minecraft:custom_name":'"Kill"'}"""
    elif named == "entity":
        extra = """CustomName:'"Kill"',"""
    nbt = f'{{Tags:["kill_item","{tag}"],NoGravity:1b,PickupDelay:32767s,{extra}Item:{{{stack}}}}}'
    ctx.rcon_expect_success(f"execute in {dim} run summon item {pos.x}.0 {pos.y} {pos.z}.0 {nbt}")
    _remaining(ctx, tag, count, dim)


def _remaining(ctx, tag, count, dim=OVERWORLD):
    # distance 限定选择器在当前维度内执行。零件数要求实体彻底消失。
    filters = f"type=item,tag=kill_item,tag={tag},distance=0.."
    if not count:
        ctx.rcon_expect_success(f"execute in {dim} unless entity @e[{filters}]")
        return
    # 强加载后实体索引可能尚未就绪，尤其是新世界和同存档重启。
    query = f"execute in {dim} if entity @e[{filters}]"
    for _ in range(50):
        if ctx.exec_result(query).success:
            break
        ctx.wait_ticks(2)
    ctx.rcon_expect_success(query, expected_result=1)
    ctx.rcon_expect_success(
        f"execute in {dim} run data get entity @e[{filters},limit=1] Item.count",
        expected_result=count,
    )


def _summary(text, entities, items):
    assert_contains(text, f"Entities: {entities}\nItems: {items}\n")


def _clear(ctx, scope, entities, items):
    result = ctx.rcon_expect_success(f"killitem {scope}", expected_result=entities)
    _summary(result.feedback, entities, items)


def _config(ctx, cmd, expected, feedback=None):
    result = ctx.rcon_expect_success(f"killitem config {cmd}", expected_result=expected)
    if feedback is not None:
        assert_contains(result.feedback, feedback)


def _command(ctx, player: PlayerClient, cmd, expected="[KillItem]") -> ChatMessage:
    ctx.sync_player(player)
    mark = player.mark()
    player.send_command(cmd)
    try:
        msg = player.wait_chat_contains(expected, since_mark=mark)
    except TimeoutError as exc:
        raise TestAssertionError(str(exc), channel="player_chat") from exc
    msg.assert_no_untranslated_keys()
    return msg


@SUITE.case("KILL-ITEM-01", title="默认 ops、禁用与开放的真实玩家权限", requires_client=True)
def permissions(ctx: TestContext):
    with _scene(ctx) as pos:
        guest = ctx.connect_player("KillGuest")
        op = ctx.connect_player("KillAdmin", op=True)
        _drop(ctx, pos, "gate", 6)
        _command(ctx, guest, "killitem all", "command.unknown.command")
        _remaining(ctx, "gate", 6)
        _summary(_command(ctx, op, "killitem all").plain, 1, 6)
        _remaining(ctx, "gate", 0)

        _drop(ctx, pos, "gate", 7)
        ctx.set_carpet_rule("commandKillItem", "false", "ops")
        _command(ctx, op, "killitem all", "command.unknown.command")
        _remaining(ctx, "gate", 7)
        ctx.set_carpet_rule("commandKillItem", "true", "ops")
        _summary(_command(ctx, guest, "killitem all").plain, 1, 7)
        _remaining(ctx, "gate", 0)


@SUITE.case("KILL-ITEM-02", title="半径上下限、球面与玩家维度", requires_client=True)
def radius(ctx: TestContext):
    with _scene(ctx, cross_dimension=True) as pos:
        player = ctx.connect_player("KillRange", op=True)
        ctx.rcon_expect_success("gamemode spectator KillRange")
        ctx.rcon_expect_success(f"tp KillRange {pos.x}.0 {pos.y} {pos.z}.0")
        _drop(ctx, pos, "center", 2)
        _drop(ctx, pos.offset(1), "edge", 3)
        _drop(ctx, pos.offset(1, 1), "corner", 4)
        _drop(ctx, pos, "other", 5, dim=END)
        for invalid in ("0.99", "1024.01"):
            result = ctx.exec_result(f"execute as KillRange run killitem range {invalid}")
            assert_equal(result.success, 0, note=result.feedback)
            _remaining(ctx, "center", 2)
        _summary(_command(ctx, player, "killitem range 1").plain, 2, 5)
        _remaining(ctx, "center", 0)
        _remaining(ctx, "edge", 0)
        _remaining(ctx, "corner", 4)
        _remaining(ctx, "other", 5, END)
        far = pos.offset(1024)
        ctx.ensure_chunk_loaded(far)
        _drop(ctx, far, "maximum", 6)
        _drop(ctx, far.offset(1), "outside", 7)
        _summary(_command(ctx, player, "killitem range 1024").plain, 2, 10)
        _remaining(ctx, "maximum", 0)
        _remaining(ctx, "outside", 7)
        _remaining(ctx, "corner", 0)
        _remaining(ctx, "other", 5, END)


@SUITE.case("KILL-ITEM-03", title="指定维度、全部维度与空清理")
def dimensions(ctx: TestContext):
    with _scene(ctx, cross_dimension=True) as pos:
        _drop(ctx, pos, "local", 3)
        _drop(ctx, pos, "remote", 7, dim=END)
        _clear(ctx, f"dimension {END}", 1, 7)
        _remaining(ctx, "local", 3)
        _remaining(ctx, "remote", 0, END)
        _clear(ctx, f"dimension {END}", 0, 0)
        _drop(ctx, pos, "remote", 11, dim=END)
        _clear(ctx, "all", 2, 14)
        _remaining(ctx, "local", 0)
        _remaining(ctx, "remote", 0, END)
        _clear(ctx, "all", 0, 0)


@SUITE.case("KILL-ITEM-04", title="命名保护、黑名单优先级及同存档重启", tags=("restart",))
def persistence(ctx: TestContext):
    with _scene(ctx) as pos:
        try:
            _drop(ctx, pos, "plain", 2)
            _drop(ctx, pos.offset(2), "stack", 3, named="stack")
            _drop(ctx, pos.offset(4), "entity", 4, named="entity")
            _clear(ctx, "all", 1, 2)
            _remaining(ctx, "plain", 0)
            _remaining(ctx, "stack", 3)
            _remaining(ctx, "entity", 4)

            _config(ctx, "blacklist add diamond", 1)
            _config(ctx, "blacklist add minecraft:diamond", 0)
            _config(ctx, "clearNamedItems true", 1, "Set clearNamedItems to true")
            saved = {"blacklist": ["minecraft:diamond"], "clearNamedItems": True}
            assert_equal(ctx.read_world_json(CONFIG), saved)
            ctx.restart_server()
            ctx.set_carpet_rule("language", "en_us", "none")
            ctx.ensure_chunk_loaded(pos)
            assert_equal(ctx.read_world_json(CONFIG), saved)
            _config(ctx, "blacklist", 1, "Current blacklist (1): minecraft:diamond")
            _config(ctx, "clearNamedItems", 1, "Current clearNamedItems: true")
            _remaining(ctx, "stack", 3)
            _remaining(ctx, "entity", 4)
            _drop(ctx, pos, "protected", 5, "diamond", named="stack")
            _drop(ctx, pos.offset(6), "ordinary", 6, "diamond")
            _clear(ctx, "all", 2, 7)
            _remaining(ctx, "stack", 0)
            _remaining(ctx, "entity", 0)
            _remaining(ctx, "protected", 5)
            _remaining(ctx, "ordinary", 6)
            _config(ctx, "blacklist remove diamond", 1)
            _clear(ctx, "all", 2, 11)
            _remaining(ctx, "protected", 0)
            _remaining(ctx, "ordinary", 0)

            # 同时移除两项保护，确认关闭命名清理后只有命名样本留下。
            _config(ctx, "blacklist add diamond", 1)
            _config(ctx, "blacklist add stone", 1)
            _config(ctx, "blacklist", 2, "Current blacklist (2): minecraft:diamond, minecraft:stone")
            _config(ctx, "blacklist clear", 1, "Cleared the blacklist")
            _config(ctx, "blacklist", 0, "Current blacklist (0): none")
            _config(ctx, "clearNamedItems false", 0, "Set clearNamedItems to false")
            _config(ctx, "clearNamedItems", 0, "Current clearNamedItems: false")
            assert_equal(ctx.read_world_json(CONFIG), {"blacklist": [], "clearNamedItems": False})
            _drop(ctx, pos, "diamond", 5, "diamond")
            _drop(ctx, pos.offset(2), "stone", 6)
            _drop(ctx, pos.offset(4), "stack", 3, named="stack")
            _drop(ctx, pos.offset(6), "entity", 4, "diamond", named="entity")
            _clear(ctx, "all", 2, 11)
            _remaining(ctx, "diamond", 0)
            _remaining(ctx, "stone", 0)
            _remaining(ctx, "stack", 3)
            _remaining(ctx, "entity", 4)
        finally:
            ctx.rcon("killitem config blacklist clear")
            ctx.rcon("killitem config clearNamedItems false")


def _button(msg: ChatMessage, label: str) -> str:
    msg.assert_contains(label)
    # 兼容新旧文本组件的点击事件字段，使用服务端实际下发的命令。
    for node in msg.raw["extra"]:
        if isinstance(node, dict) and node.get("text") == label:
            event = node.get("click_event") or node.get("clickEvent", {})
            assert_equal(event.get("action"), "run_command")
            return event.get("command") or event["value"]
    raise TestAssertionError(f"未找到按钮 {label}: {msg.raw}", channel="player_chat")


@SUITE.case("KILL-ITEM-05", title="摘要与缓存翻页不重复清理", requires_client=True)
def detail(ctx: TestContext):
    with _scene(ctx) as pos:
        player = ctx.connect_player("KillDetail", op=True)
        items = ("stone", "dirt", "diamond", "sand", "glass", "apple",
                 "coal", "stick", "emerald", "paper", "bread")
        for i, item in enumerate(items[:5]):
            _drop(ctx, pos.offset(i), f"short{i}", 1, item)
        short = _command(ctx, player, "killitem all")
        _summary(short.plain, 5, 5)
        short.assert_not_contains("[Expand]")
        for i in range(5):
            _remaining(ctx, f"short{i}", 0)

        for i, item in enumerate(items):
            _drop(ctx, pos.offset(i), f"group{i}", 11 - i, item)
        summary = _command(ctx, player, "killitem all")
        _summary(summary.plain, 11, 66)
        summary.assert_contains("Details: Stone x11, Dirt x10, Diamond x9, Sand x8, Glass x7\n")
        summary.assert_contains("6 more item groups not shown")
        for i in range(11):
            _remaining(ctx, f"group{i}", 0)

        _drop(ctx, pos, "fresh", 13)
        expand = _button(summary, "[Expand]")
        assert_equal(bool(re.fullmatch(r"/killitem detail [0-9a-f]{32} 1", expand)), True, note=expand)
        base = expand[1:].rsplit(" ", 1)[0]
        other = ctx.connect_player("KillReader", op=True)
        denied = _command(ctx, other, f"{base} 1")
        denied.assert_contains("Cleanup details have expired")
        denied.assert_not_contains("Total:")
        _remaining(ctx, "fresh", 13)

        entries = [f"{i + 1:02}. {item.title()} x{11 - i}" for i, item in enumerate(items)]
        for requested, page in ((1, 1), (2, 2), (1, 1), (0, 1), (3, 2)):
            msg = _command(ctx, player, f"{base} {requested}")
            msg.assert_contains(f"Cleanup Details {page} / 2")
            msg.assert_contains("Total: 11 entities / 66 items")
            lines = [line for line in msg.plain.splitlines() if re.match(r"^\d+\. ", line)]
            assert_equal(lines, entries[(page - 1) * 10:page * 10])
            if page == 1:
                assert_equal(_button(msg, "[Next]"), f"/{base} 2")
                msg.assert_not_contains("[Previous]")
            else:
                assert_equal(_button(msg, "[Previous]"), expand)
                msg.assert_not_contains("[Next]")
            _remaining(ctx, "fresh", 13)
        _clear(ctx, "all", 1, 13)
        _remaining(ctx, "fresh", 0)
