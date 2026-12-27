"""机器状态回档警告（machineStatusRollbackWarning），适用于 settings.json 全部登记版本。

ROLLBACK-WARNING-01 默认关闭、开启、再次关闭与命令词边界，只有发起者收到运行警告。
ROLLBACK-WARNING-02 关机静默，运行与异常分组，中文文本和修复后静默。
ROLLBACK-WARNING-03 同存档重启并重连静默，随后匹配命令仍能收到警告。
人工：在隔离服用原版客户端检查中英文换行、颜色和 [i] 悬停与点击。
协议桥只发无签名命令，签名命令和普通聊天 !!qb/!!pb/!!cb back 需另验。
"""

from harness.assertions import assert_equal
from harness.runner import SuiteRegistry, TestContext

SUITE = SuiteRegistry(
    name="rollback_warning",
    description="回档命令触发的机器状态警告",
    manual_only_notes=[
        "检查原版客户端警告排版、颜色和 [i] 交互，另验签名命令与 MCDR 聊天入口。",
    ],
)

RULE = "machineStatusRollbackWarning"
OFF = "minecraft:lever[face=floor,facing=north,powered=false]"
ON = "minecraft:lever[face=floor,facing=north,powered=true]"
BACK = "qb back Rollback"


def _machine(ctx, name):
    pos = ctx.alloc_pos()
    ctx.set_block(pos, OFF)
    ctx.assert_block(pos, OFF)
    ctx.track_machine(name)
    ctx.rcon_expect_success(f"machineStatus add minecraft:overworld {pos.xyz} {name}", expected_result=1)
    return pos


def _send(ctx, player, command, rows=(), *, observer=None, chinese=False):
    ctx.sync_player(player)
    mark = player.mark()
    if observer:
        ctx.sync_player(observer)
        other_mark = observer.mark()
    player.send_command(command)
    # 隔离服未安装备份模组，原版拒绝回包证明输入已处理，不能把丢包当静默。
    player.wait_chat_contains("command.context.here", since_mark=mark)
    ctx.sync_player(player, extra_ticks=3)
    messages = [m for m in player.messages_since(mark)
                if not any(s.translate in ("command.unknown.command", "command.context.here")
                           for s in m.segments)]
    if observer:
        ctx.sync_player(observer)
        observer.assert_no_chat_since(other_mark)

    expected = []
    if rows:
        expected = [
            "=========== 回档前机器状态警告 ===========" if chinese else "===== Rollback Machine Status Warning =====",
            ("检测到回档命令：" if chinese else "Detected rollback command: ") + command,
            "以下机器可能仍在运行：" if chinese else "The following machines may still be running:",
            *[f"[{status}] {name} - minecraft:overworld {pos.xyz} [i]" for status, name, pos in rows],
            "请确认后再继续回档" if chinese else "Please check the machine status before confirming rollback",
        ]
    assert_equal([m.plain for m in messages], expected, channel="player_chat")
    for msg in messages:
        msg.assert_no_untranslated_keys()
        assert_equal(msg.overlay, False, channel="player_chat")


@SUITE.case("ROLLBACK-WARNING-01", title="规则对照、命令词边界与接收者隔离", requires_client=True)
def command_gate(ctx: TestContext):
    ctx.set_carpet_rule("language", "en_us", "none")
    pos = _machine(ctx, "rollback_gate")
    ctx.set_block(pos, ON)
    ctx.assert_block(pos, ON)
    admin = ctx.connect_player("RollbackAdmin", op=True)
    user = ctx.connect_player("RollbackUser")
    _send(ctx, user, BACK, observer=admin)
    ctx.set_carpet_rule(RULE, "true", "false")
    rows = [("Running", "rollback_gate", pos)]
    _send(ctx, user, BACK, rows, observer=admin)
    _send(ctx, admin, "qb backup Rollback", observer=user)
    _send(ctx, admin, "quickbackupmulti restore Rollback", rows, observer=user)
    ctx.set_carpet_rule(RULE, "false", "false")
    _send(ctx, user, BACK, observer=admin)


@SUITE.case("ROLLBACK-WARNING-02", title="关机、异常、混合状态与恢复关机", requires_client=True)
def machine_filter(ctx: TestContext):
    ctx.set_carpet_rule("language", "zh_cn", "none")
    ctx.set_carpet_rule(RULE, "true", "false")
    player = ctx.connect_player("RollbackFilter")
    bad = _machine(ctx, "rollback_bad")
    run = _machine(ctx, "rollback_run")
    _machine(ctx, "rollback_idle")
    _send(ctx, player, BACK)
    ctx.set_block(bad, "minecraft:stone")
    ctx.assert_block(bad, "minecraft:stone")
    invalid = ("异常", "rollback_bad", bad)
    _send(ctx, player, BACK, [invalid], chinese=True)
    ctx.set_block(run, ON)
    ctx.assert_block(run, ON)
    _send(ctx, player, BACK, [("运行中", "rollback_run", run), invalid], chinese=True)
    for pos in (run, bad):
        ctx.set_block(pos, OFF)
        ctx.assert_block(pos, OFF)
    _send(ctx, player, BACK)


@SUITE.case("ROLLBACK-WARNING-03", title="启用警告时同存档正常重启静默", requires_client=True)
def restart(ctx: TestContext):
    ctx.set_carpet_rule("language", "en_us", "none")
    pos = _machine(ctx, "rollback_restart")
    ctx.set_block(pos, ON)
    ctx.assert_block(pos, ON)
    rows = [("Running", "rollback_restart", pos)]
    player = ctx.connect_player("RollbackRestart")
    try:
        ctx.rcon_expect_success(f"carpet setDefault {RULE} true")
        _send(ctx, player, BACK, rows)
        ctx.restart_server()
        ctx.ensure_chunk_loaded(pos)
        ctx.assert_block(pos, ON)
        # connect_player 会清空登录消息，直接复用本用例的协议管理器保留完整窗口。
        client = ctx._player_manager.connect(
            host=ctx.server.host, port=ctx.server.mc_port, username=player.username
        )
        try:
            ctx.sync_player(client, extra_ticks=20)
            for msg in client.messages_since(0):
                msg.assert_not_contains("Rollback")
                msg.assert_not_contains("回档")
                msg.assert_not_contains("rollback_restart")
                msg.assert_no_untranslated_keys()
            ctx.set_carpet_rule("language", "en_us", "none")
            _send(ctx, client, BACK, rows)
        finally:
            client.disconnect()
    finally:
        ctx.rcon_expect_success(f"carpet removeDefault {RULE}")
