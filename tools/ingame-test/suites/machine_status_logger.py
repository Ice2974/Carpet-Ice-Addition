"""机器状态记录器（machineStatus Logger）首批自动化验收测试套件。

包含：
- 20 项正向功能、边界与并发用例（MS-01 ~ MS-20），逐项映射自
  machine-status-logger-plan.md（§1、§6.2、§6.3）与 docs/loggers.md；
- 4 项受控反向验证用例（NEG-01 ~ NEG-04），证明测试工具能够可靠检出错误，杜绝虚假通过。

重要边界说明：
本套件通过无头原版客户端验证的是“服务端逻辑与网络协议发包层（文本、翻译、颜色字段、多玩家扇出与断连恢复）”，
不等价于真实 Minecraft 图形客户端渲染、字体排版、悬停/点击交互与主观刷屏体感已验收。
"""

from __future__ import annotations

import time

from harness.assertions import (
    BlockPos,
    TestAssertionError,
    assert_contains,
    assert_equal,
    assert_not_contains,
)
from harness.runner import SuiteRegistry, TestContext

SUITE = SuiteRegistry(
    name="machine_status_logger",
    description="机器状态记录器（machineStatus）全套自动化验收（MS-01~MS-20）与受控反向验证（NEG-01~NEG-04）",
    manual_only_notes=[
        "【真实图形客户端渲染与交互（MS-20 仅验证协议发包层）】需使用未安装本 Mod 的真实原版图形客户端直连服务端，人工确认中英文通知的字体渲染、CJK 换行、状态颜色视觉观感，以及 /machineStatus [i] 悬停与点击交互。",
        "【真实客户端按键交互手感（MS-10 通过假人验证服务端路径）】需人工在客户端右键拨动拉杆与破坏/放置方块，确认客户端预测与手部动画无异常。",
        "【高频场景主观体感】快速右键连点、高频红石时钟与多机同时联动下的聊天刷屏可接受度与公网多人联机体感，需人工体验确认。",
        "【无注入基线对照的实机三态 MSPT 性能对比】热点路径微基准已由 JUnit MachineStatusMonitorTest 覆盖；若需严格对比无注入基线下的大范围 /fill 实机 MSPT，需单独开展受控基线性能测试。",
    ],
)

LEVER_OFF = "minecraft:lever[face=floor,facing=north,powered=false]"
LEVER_ON = "minecraft:lever[face=floor,facing=north,powered=true]"
LAMP_OFF = "minecraft:redstone_lamp[lit=false]"
LAMP_ON = "minecraft:redstone_lamp[lit=true]"


def _register_machine(
    ctx: TestContext,
    name: str,
    pos: BlockPos,
    block_state: str,
    dimension: str = "minecraft:overworld",
) -> None:
    ctx.set_block(pos, block_state, dimension=dimension)
    ctx.assert_block(pos, block_state, dimension=dimension)
    ctx.track_machine(name)
    ctx.rcon_expect_success(f'machineStatus add {dimension} {pos.xyz} "{name}"', expected_result=1)


def _subscribe_machine_status(ctx: TestContext, player) -> None:
    mark = player.mark()
    player.send_command("log machineStatus")
    expected = f"{player.username} subscribed to machineStatus."
    msg = player.wait_chat_contains(expected, since_mark=mark, timeout=6.0)
    assert_contains(msg.plain, expected)
    ctx.sync_player(player)


def _unsubscribe_machine_status(ctx: TestContext, player) -> None:
    mark = player.mark()
    player.send_command("log machineStatus")
    expected = f"{player.username} unsubscribed from machineStatus."
    msg = player.wait_chat_contains(expected, since_mark=mark, timeout=6.0)
    assert_contains(msg.plain, expected)
    ctx.sync_player(player)


# =====================================================================
# A. 启动、注册与 /log 选项/权限（MS-01 ~ MS-04）
# =====================================================================


@SUITE.case("MS-01", title="服务端启动零异常且 /log 正确注册无子选项 machineStatus", tags=("core", "registration"), requires_client=True)
def ms01_startup_and_registration(ctx: TestContext) -> None:
    ctx.assert_no_server_errors(since_mark=0)
    alice = ctx.connect_player("Alice", op=True)

    mark = alice.mark()
    alice.send_command("log")
    ctx.sync_player(alice, extra_ticks=2)
    msgs = alice.messages_since(mark)
    joined = "\n".join(m.plain for m in msgs)
    assert_contains(joined, "machineStatus", channel="player_chat", note="/log 列表应包含 machineStatus")
    assert_contains(joined, "[Subscribe]", channel="player_chat", note="无子选项记录器应显示 [Subscribe]")


@SUITE.case("MS-02", title="/log machineStatus 订阅/退订切换且首次订阅静默", tags=("core", "subscription"), requires_client=True)
def ms02_toggle_and_silent_initial_subscribe(ctx: TestContext) -> None:
    pos = ctx.alloc_pos()
    _register_machine(ctx, "m02_farm", pos, LEVER_OFF)
    # 先切到 RUNNING，确认首次订阅不会补发历史/当前状态
    ctx.set_block(pos, LEVER_ON)
    alice = ctx.connect_player("Alice", op=True)

    mark = alice.mark()
    alice.send_command("log machineStatus")
    ctx.sync_player(alice, extra_ticks=2)
    msgs = alice.expect_messages_since(mark, 1, note="首次订阅应仅收到订阅确认，不补发当前机器状态")
    msgs[0].assert_contains("Alice subscribed to machineStatus.")
    msgs[0].assert_not_contains("m02_farm")

    # 再次执行应切换为退订
    mark2 = alice.mark()
    alice.send_command("log machineStatus")
    ctx.sync_player(alice, extra_ticks=2)
    msgs2 = alice.expect_messages_since(mark2, 1, note="二次调用应退订")
    msgs2[0].assert_contains("Alice unsubscribed from machineStatus.")

    # 退订后状态变化必须静默
    mark3 = alice.mark()
    ctx.set_block(pos, LEVER_OFF)
    ctx.sync_player(alice, extra_ticks=2)
    alice.assert_no_chat_since(mark3, note="退订后不得再收到通知")


@SUITE.case("MS-03", title="strictOptions=true 拒绝无效子选项", tags=("core", "options"), requires_client=True)
def ms03_reject_invalid_options(ctx: TestContext) -> None:
    pos = ctx.alloc_pos()
    _register_machine(ctx, "m03_farm", pos, LEVER_OFF)
    alice = ctx.connect_player("Alice", op=True)

    for bad_opt in ("all", "running"):
        mark = alice.mark()
        alice.send_command(f"log machineStatus {bad_opt}")
        ctx.sync_player(alice, extra_ticks=2)
        msgs = alice.messages_since(mark)
        assert len(msgs) >= 1, f"非法子选项 {bad_opt} 未收到拒绝反馈"
        joined = "\n".join(m.plain for m in msgs)
        assert_contains(joined, "Invalid option", channel="player_chat", note=f"非法子选项 {bad_opt} 必须被拒绝")

    # 确认未被误订阅
    mark_change = alice.mark()
    ctx.set_block(pos, LEVER_ON)
    ctx.sync_player(alice, extra_ticks=2)
    alice.assert_no_chat_since(mark_change, note="非法子选项失败后不得误激活订阅")


_COMMAND_REJECTION_MARKERS = (
    "command.unknown.command",
    "command.context.here",
    "Unknown or incomplete command",
    "Unknown command",
    "You do not have permission",
    "permissions.requires",
    "未知或不完整的命令",
)


def _assert_command_rejected(msgs, *, cmd_label: str, forbidden_output: str = "Machine Status List") -> None:
    """断言玩家命令收到了明确的权限/不可用拒绝反馈（严禁将空响应视为拒绝成功）。"""
    if not msgs:
        raise TestAssertionError(
            f"执行 {cmd_label} 后未收到任何服务端反馈（不得将空响应视为权限拒绝成功）",
            channel="player_chat",
            details={"command": cmd_label, "messages": []},
        )
    joined = "\n".join(m.plain for m in msgs)
    assert_not_contains(
        joined,
        forbidden_output,
        channel="player_chat",
        note=f"被拒绝的命令 {cmd_label} 不得返回正常结果",
    )
    if not any(marker in joined for marker in _COMMAND_REJECTION_MARKERS):
        raise TestAssertionError(
            f"执行 {cmd_label} 收到的反馈不包含明确的命令拒绝标识: actual={joined!r}",
            channel="player_chat",
            details={"command": cmd_label, "messages": [m.plain for m in msgs]},
        )


def _assert_carpet_rule_value(ctx: TestContext, rule: str, expected_value: str) -> None:
    """查询 Carpet 规则当前值，确认修改已实际生效。"""
    outcome = ctx.rcon_expect_success(f"carpet {rule}")
    assert_contains(
        outcome.feedback,
        f"current value: {expected_value}",
        channel="feedback",
        note=f"Carpet 规则 {rule} 当前值应为 {expected_value}",
    )


@SUITE.case("MS-04", title="权限独立性：commandMachineStatus=false 时非 OP 玩家仍可用 /log machineStatus", tags=("core", "permissions"), requires_client=True)
def ms04_permission_independence(ctx: TestContext) -> None:
    pos = ctx.alloc_pos()
    _register_machine(ctx, "m04_farm", pos, LEVER_OFF)
    ctx.set_carpet_rule("commandLog", "true", restore_value="true")
    _assert_carpet_rule_value(ctx, "commandLog", "true")
    ctx.set_carpet_rule("language", "en_us", restore_value="none")

    # 真实非 OP 无头玩家，真正走 ServerPlayer 权限等级 0
    viewer = ctx.connect_player("ViewerNoOp", op=False)

    # 1. 验证真实非 OP 权限：commandMachineStatus=ops 时，非 OP 必须收到明确拒绝反馈
    ctx.set_carpet_rule("commandMachineStatus", "ops", restore_value="ops")
    _assert_carpet_rule_value(ctx, "commandMachineStatus", "ops")
    mark_ops_deny = viewer.mark()
    viewer.send_command("machineStatus list")
    ctx.sync_player(viewer, extra_ticks=2)
    _assert_command_rejected(
        viewer.messages_since(mark_ops_deny),
        cmd_label="machineStatus list (commandMachineStatus=ops, non-op)",
    )

    # 2. 正向对照：commandMachineStatus=true 时，同一非 OP 玩家必须成功看到机器列表
    ctx.set_carpet_rule("commandMachineStatus", "true", restore_value="ops")
    _assert_carpet_rule_value(ctx, "commandMachineStatus", "true")
    mark_allow = viewer.mark()
    viewer.send_command("machineStatus list")
    ctx.sync_player(viewer, extra_ticks=2)
    allow_msgs = viewer.messages_since(mark_allow)
    allow_joined = "\n".join(m.plain for m in allow_msgs)
    assert_contains(
        allow_joined,
        "Machine Status List",
        channel="player_chat",
        note="commandMachineStatus=true 时非 OP 正向对照必须返回列表标题",
    )
    assert_contains(
        allow_joined,
        "m04_farm",
        channel="player_chat",
        note="commandMachineStatus=true 时非 OP 正向对照必须包含已注册机器",
    )

    # 3. 禁止态校验：commandMachineStatus=false 时，非 OP 必须再次收到明确拒绝反馈（不得为空响应）
    ctx.set_carpet_rule("commandMachineStatus", "false", restore_value="ops")
    _assert_carpet_rule_value(ctx, "commandMachineStatus", "false")
    mark_false_deny = viewer.mark()
    viewer.send_command("machineStatus list")
    ctx.sync_player(viewer, extra_ticks=2)
    _assert_command_rejected(
        viewer.messages_since(mark_false_deny),
        cmd_label="machineStatus list (commandMachineStatus=false, non-op)",
    )

    # 4. 权限独立性校验：commandMachineStatus=false 下非 OP 玩家仍可订阅 /log machineStatus 并收到通知
    _subscribe_machine_status(ctx, viewer)
    mark_evt = viewer.mark()
    ctx.set_block(pos, LEVER_ON)
    ctx.sync_player(viewer, extra_ticks=2)
    evt = viewer.expect_single_chat_since(mark_evt, note="非 OP 订阅者应正常收到状态转换通知")
    evt.assert_contains("[Machine Status] m04_farm: Stopped → Running")


# =====================================================================
# B. 六种有效状态转换与多触发途径（MS-05 ~ MS-10）
# =====================================================================


@SUITE.case("MS-05", title="覆盖全部 6 种有效逻辑状态转换与精确协议配色段", tags=("core", "transitions"), requires_client=True)
def ms05_all_six_valid_transitions(ctx: TestContext) -> None:
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    pos = ctx.alloc_pos()
    _register_machine(ctx, "m05_farm", pos, LEVER_OFF)

    alice = ctx.connect_player("Alice", op=True)
    _subscribe_machine_status(ctx, alice)

    steps = [
        # (目标方块, 期望纯文本, 旧色, 新色, 期望 list 过滤类型)
        (LEVER_ON, "[Machine Status] m05_farm: Stopped → Running", "green", "yellow", "running"),
        (LEVER_OFF, "[Machine Status] m05_farm: Running → Stopped", "yellow", "green", "stopped"),
        ("minecraft:air", "[Machine Status] m05_farm: Stopped → Invalid", "green", "red", "invalid"),
        (LEVER_OFF, "[Machine Status] m05_farm: Invalid → Stopped", "red", "green", "stopped"),
        (LEVER_ON, "[Machine Status] m05_farm: Stopped → Running", "green", "yellow", "running"),
        ("minecraft:stone", "[Machine Status] m05_farm: Running → Invalid", "yellow", "red", "invalid"),
        (LEVER_ON, "[Machine Status] m05_farm: Invalid → Running", "red", "yellow", "running"),
    ]

    for target_block, expected_text, old_color, new_color, expected_filter in steps:
        mark = alice.mark()
        ctx.set_block(pos, target_block)
        ctx.assert_block(pos, target_block)
        ctx.sync_player(alice, extra_ticks=1)
        msg = alice.expect_single_chat_since(mark, note=f"目标方块 {target_block}")
        assert_equal(msg.plain, expected_text, channel="player_chat", note="通知纯文本精确匹配")
        msg.assert_no_untranslated_keys()
        msg.assert_segment_colors(
            ["gold", "gray", "white", "gray", old_color, "gray", new_color],
            note=f"转换 {expected_text} 的协议包 7 段配色校验",
        )
        # 跨通道核验：/machineStatus list <filter> 与事件通知一致（同时校验 success==1 与 result==1）
        ctx.rcon_expect_success(f"machineStatus list {expected_filter}", expected_result=1)


@SUITE.case("MS-06", title="真实红石电路驱动红石灯（含 4 gt 熄灭延迟）", tags=("triggers", "redstone"), requires_client=True)
def ms06_redstone_lamp_circuit(ctx: TestContext) -> None:
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    lamp_pos = ctx.alloc_pos()
    wire_pos = lamp_pos.offset(1, 0, 0)
    power_pos = lamp_pos.offset(2, 0, 0)

    _register_machine(ctx, "m06_lamp", lamp_pos, LAMP_OFF)
    ctx.set_block(wire_pos, "minecraft:redstone_wire")

    alice = ctx.connect_player("Alice", op=True)
    _subscribe_machine_status(ctx, alice)

    # 接通红石块点亮红石灯
    mark_on = alice.mark()
    ctx.set_block(power_pos, "minecraft:redstone_block")
    ctx.wait_ticks(3)
    ctx.assert_block(lamp_pos, LAMP_ON, note="红石电路应点亮红石灯")
    ctx.sync_player(alice, extra_ticks=1)
    on_msg = alice.expect_single_chat_since(mark_on, note="红石点亮应触发一次通知")
    assert_equal(on_msg.plain, "[Machine Status] m06_lamp: Stopped → Running", channel="player_chat")

    # 撤走红石块，等待超过红石灯 4 gt 熄灭延迟
    mark_off = alice.mark()
    ctx.set_block(power_pos, "minecraft:air")
    ctx.wait_ticks(8)
    ctx.assert_block(lamp_pos, LAMP_OFF, note="撤去红石信号后红石灯应熄灭")
    ctx.sync_player(alice, extra_ticks=1)
    off_msg = alice.expect_single_chat_since(mark_off, note="红石熄灭应触发一次通知")
    assert_equal(off_msg.plain, "[Machine Status] m06_lamp: Running → Stopped", channel="player_chat")


@SUITE.case("MS-07", title="活塞伸出/收回真实 moving_piston 中间态如实触发 INVALID", tags=("triggers", "piston"), requires_client=True)
def ms07_piston_moving_intermediate_state(ctx: TestContext) -> None:
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    lamp_pos = ctx.alloc_pos()
    piston_pos = lamp_pos.offset(-1, 0, 0)
    power_pos = lamp_pos.offset(-2, 0, 0)
    pushed_pos = lamp_pos.offset(1, 0, 0)

    _register_machine(ctx, "m07_piston_lamp", lamp_pos, LAMP_OFF)
    ctx.set_block(piston_pos, "minecraft:sticky_piston[extended=false,facing=east]")
    ctx.set_block(pushed_pos, "minecraft:air")

    alice = ctx.connect_player("Alice", op=True)
    _subscribe_machine_status(ctx, alice)

    with ctx.frozen_ticks():
        # 伸出粘性活塞：1~2 gt 内 lamp_pos 变为 moving_piston（真实中间态），随后变为 piston_head（仍 INVALID）
        mark_ext = alice.mark()
        ctx.set_block(power_pos, "minecraft:redstone_block")
        ctx.step_ticks(2)
        ctx.assert_block(pushed_pos, "minecraft:moving_piston", note="伸出瞬间目标位移格应为 moving_piston")
        ctx.step_ticks(3)
        ctx.assert_block(pushed_pos, LAMP_OFF, note="伸出完成后红石灯应落定于 pushed_pos")
        ctx.sync_player(alice, extra_ticks=0)
        ext_msg = alice.expect_single_chat_since(mark_ext, note="活塞推离目标方块应触发 STOPPED -> INVALID")
        assert_equal(ext_msg.plain, "[Machine Status] m07_piston_lamp: Stopped → Invalid", channel="player_chat")

        # 收回粘性活塞：经 moving_piston 暂态后红石灯回到 lamp_pos -> INVALID -> STOPPED
        mark_ret = alice.mark()
        ctx.set_block(power_pos, "minecraft:air")
        ctx.step_ticks(6)
        ctx.assert_block(lamp_pos, LAMP_OFF, note="收回完成后红石灯应回到 lamp_pos")
        ctx.sync_player(alice, extra_ticks=0)
        ret_msg = alice.expect_single_chat_since(mark_ret, note="活塞拉回原方块应触发 INVALID -> STOPPED")
        assert_equal(ret_msg.plain, "[Machine Status] m07_piston_lamp: Invalid → Stopped", channel="player_chat")


@SUITE.case("MS-08", title="/fill 与 Carpet fillUpdates=false 仍正常触发通知", tags=("triggers", "fill"), requires_client=True)
def ms08_fill_and_fill_updates_false(ctx: TestContext) -> None:
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    pos = ctx.alloc_pos()
    _register_machine(ctx, "m08_fill_farm", pos, LEVER_OFF)

    alice = ctx.connect_player("Alice", op=True)
    _subscribe_machine_status(ctx, alice)

    ctx.set_carpet_rule("fillUpdates", "false", restore_value="true")
    mark = alice.mark()
    ctx.fill(pos, pos.offset(1, 0, 0), LEVER_ON)
    ctx.assert_block(pos, LEVER_ON)
    ctx.sync_player(alice, extra_ticks=2)
    msg = alice.expect_single_chat_since(mark, note="fillUpdates=false 时 /fill 仍经 Level.setBlock 触发")
    assert_equal(msg.plain, "[Machine Status] m08_fill_farm: Stopped → Running", channel="player_chat")


@SUITE.case("MS-09", title="同步嵌套/级联更新无重复通知且无重入残留", tags=("triggers", "nesting"), requires_client=True)
def ms09_synchronous_nested_update(ctx: TestContext) -> None:
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    support_pos = ctx.alloc_pos(dy=1)
    lever_pos = support_pos.offset(1, 0, 0)
    wall_lever_off = "minecraft:lever[face=wall,facing=east,powered=false]"

    # 构造附着在支撑块侧面的墙面拉杆：破坏支撑块将在同一 setBlock 邻居更新栈内同步破坏拉杆
    ctx.set_block(support_pos, "minecraft:stone")
    _register_machine(ctx, "m09_attached_lever", lever_pos, wall_lever_off)
    _register_machine(ctx, "m09_support_stone", support_pos, "minecraft:stone")

    alice = ctx.connect_player("Alice", op=True)
    _subscribe_machine_status(ctx, alice)

    mark = alice.mark()
    ctx.set_block(support_pos, "minecraft:air")
    ctx.wait_ticks(2)
    ctx.assert_block(support_pos, "minecraft:air")
    ctx.assert_block(lever_pos, "minecraft:air", note="失去支撑的墙面拉杆应同步掉落为空气")
    ctx.sync_player(alice, extra_ticks=1)

    msgs = alice.expect_messages_since(mark, 2, note="同步级联的两台机器应各自精确收到 1 条通知，无重复")
    texts = {m.plain for m in msgs}
    assert_equal(
        texts,
        {
            "[Machine Status] m09_support_stone: Stopped → Invalid",
            "[Machine Status] m09_attached_lever: Stopped → Invalid",
        },
        channel="player_chat",
        note="两台级联机器各收到唯一净转换通知",
    )


@SUITE.case("MS-10", title="假人真实玩家交互（use 拨拉杆）与破坏（attack）触发服务端路径", tags=("triggers", "interaction"), requires_client=True)
def ms10_fake_player_interact_and_break(ctx: TestContext) -> None:
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    lever_pos = ctx.alloc_pos()
    bot_pos = lever_pos.offset(0, 0, 1)
    _register_machine(ctx, "m10_lever", lever_pos, LEVER_OFF)

    # 先召唤假人并等待异步 profile 完成入服，再连接观察者避免入服广播混入事件窗口
    ctx.spawn_fake_player("bot_m10", bot_pos, gamemode="creative")
    ctx.rcon(f"player bot_m10 look at {lever_pos.x + 0.5} {lever_pos.y + 0.15} {lever_pos.z + 0.5}")
    ctx.wait_ticks(2)

    alice = ctx.connect_player("Alice", op=True)
    _subscribe_machine_status(ctx, alice)

    mark_use = alice.mark()
    ctx.rcon("player bot_m10 use once")
    ctx.wait_ticks(3)
    ctx.assert_block(lever_pos, LEVER_ON, note="假人右键 use 应实际拨动拉杆")
    ctx.sync_player(alice, extra_ticks=1)
    use_msg = alice.expect_single_chat_since(mark_use, note="假人右键拨拉杆应触发 STOPPED -> RUNNING")
    assert_equal(use_msg.plain, "[Machine Status] m10_lever: Stopped → Running", channel="player_chat")

    mark_atk = alice.mark()
    ctx.rcon("player bot_m10 attack once")
    ctx.wait_ticks(3)
    ctx.assert_block(lever_pos, "minecraft:air", note="创造模式假人 attack 应破坏拉杆")
    ctx.sync_player(alice, extra_ticks=1)
    atk_msg = alice.expect_single_chat_since(mark_atk, note="假人破坏拉杆应触发 RUNNING -> INVALID")
    assert_equal(atk_msg.plain, "[Machine Status] m10_lever: Running → Invalid", channel="player_chat")


# =====================================================================
# C. 全部静默边界条件（MS-11 ~ MS-15）
# =====================================================================


@SUITE.case("MS-11", title="静默边界：同逻辑状态方块变化与相同状态写入均不通知", tags=("silent",), requires_client=True)
def ms11_same_logical_state_silent(ctx: TestContext) -> None:
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    pos = ctx.alloc_pos()
    rep_1 = "minecraft:repeater[delay=1,facing=north,locked=false,powered=false]"
    rep_2 = "minecraft:repeater[delay=2,facing=north,locked=false,powered=false]"
    rep_3 = "minecraft:repeater[delay=3,facing=north,locked=false,powered=false]"

    _register_machine(ctx, "m11_repeater", pos, rep_1)
    alice = ctx.connect_player("Alice", op=True)
    _subscribe_machine_status(ctx, alice)

    # delay=1 -> delay=2（STOPPED -> RUNNING，有效转换）
    mark1 = alice.mark()
    ctx.set_block(pos, rep_2)
    ctx.sync_player(alice, extra_ticks=1)
    alice.expect_single_chat_since(mark1).assert_contains("Stopped → Running")

    # delay=2 -> delay=3（RUNNING -> RUNNING，必须静默）
    mark2 = alice.mark()
    ctx.set_block(pos, rep_3)
    ctx.assert_block(pos, "minecraft:repeater[delay=3]", note="确认世界方块状态确实从 delay=2 变为 delay=3")
    ctx.sync_player(alice, extra_ticks=2)
    alice.assert_no_chat_since(mark2, note="同逻辑态 RUNNING->RUNNING 必须静默")

    # 写入相同状态 delay=3 -> delay=3（必须静默）
    mark3 = alice.mark()
    ctx.set_block(pos, rep_3)
    ctx.sync_player(alice, extra_ticks=2)
    alice.assert_no_chat_since(mark3, note="写入相同状态必须静默")

    # 变为 stone（RUNNING -> INVALID，有效转换）
    mark4 = alice.mark()
    ctx.set_block(pos, "minecraft:stone")
    ctx.sync_player(alice, extra_ticks=1)
    alice.expect_single_chat_since(mark4).assert_contains("Running → Invalid")

    # stone -> cobblestone（INVALID -> INVALID，必须静默）
    mark5 = alice.mark()
    ctx.set_block(pos, "minecraft:cobblestone")
    ctx.assert_block(pos, "minecraft:cobblestone")
    ctx.sync_player(alice, extra_ticks=2)
    alice.assert_no_chat_since(mark5, note="同逻辑态 INVALID->INVALID 必须静默")


@SUITE.case("MS-12", title="静默边界：add/update/rename/move/remove 全套管理命令静默且索引即时生效", tags=("silent", "management"), requires_client=True)
def ms12_management_commands_silent_and_effective(ctx: TestContext) -> None:
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    pos1 = ctx.alloc_pos()
    pos2 = ctx.alloc_pos()
    ctx.set_block(pos1, LEVER_OFF)
    ctx.set_block(pos2, LAMP_OFF)

    alice = ctx.connect_player("Alice", op=True)
    _subscribe_machine_status(ctx, alice)

    # 1. add 静默
    mark_add = alice.mark()
    ctx.track_machine("m12_old")
    ctx.rcon_expect_success(f"machineStatus add minecraft:overworld {pos1.xyz} m12_old", expected_result=1)
    ctx.sync_player(alice, extra_ticks=1)
    alice.assert_no_chat_since(mark_add, note="/machineStatus add 必须静默")

    # 实际变化 -> RUNNING（验证生效）
    mark_run = alice.mark()
    ctx.set_block(pos1, LEVER_ON)
    ctx.sync_player(alice, extra_ticks=1)
    alice.expect_single_chat_since(mark_run).assert_contains("[Machine Status] m12_old: Stopped → Running")

    # 2. update（将 RUNNING 刷新为新关机基准 STOPPED）必须静默
    mark_upd = alice.mark()
    ctx.rcon_expect_success("machineStatus update m12_old", expected_result=1)
    ctx.sync_player(alice, extra_ticks=1)
    alice.assert_no_chat_since(mark_upd, note="/machineStatus update 改变逻辑状态时也必须静默")

    # 3. rename 必须静默
    mark_ren = alice.mark()
    ctx.rcon_expect_success("machineStatus rename m12_old m12_new", expected_result=1)
    ctx.untrack_machine("m12_old")
    ctx.track_machine("m12_new")
    ctx.sync_player(alice, extra_ticks=1)
    alice.assert_no_chat_since(mark_ren, note="/machineStatus rename 必须静默")

    # 4. move 到 pos2 必须静默
    mark_mov = alice.mark()
    ctx.rcon_expect_success(f"machineStatus move m12_new minecraft:overworld {pos2.xyz}", expected_result=1)
    ctx.sync_player(alice, extra_ticks=1)
    alice.assert_no_chat_since(mark_mov, note="/machineStatus move 必须静默")

    # 旧位置变化不再触发
    mark_oldpos = alice.mark()
    ctx.set_block(pos1, LEVER_OFF)
    ctx.sync_player(alice, extra_ticks=1)
    alice.assert_no_chat_since(mark_oldpos, note="move 后旧位置变化不得再触发通知")

    # 新位置变化立即使用新名称与新基准触发
    mark_newpos = alice.mark()
    ctx.set_block(pos2, LAMP_ON)
    ctx.sync_player(alice, extra_ticks=1)
    msg_new = alice.expect_single_chat_since(mark_newpos, note="move 后新位置应立即生效")
    assert_equal(msg_new.plain, "[Machine Status] m12_new: Stopped → Running", channel="player_chat")

    # 5. remove 必须静默且不再触发，且落盘 JSON 已移除
    mark_rem = alice.mark()
    ctx.rcon_expect_success("machineStatus remove m12_new", expected_result=1)
    ctx.untrack_machine("m12_new")
    ctx.set_block(pos2, LAMP_OFF)
    ctx.sync_player(alice, extra_ticks=1)
    alice.assert_no_chat_since(mark_rem, note="remove 及删除后变化均必须静默")

    disk = ctx.read_world_json("carpet-ice-addition/machine_status.json")
    assert all(item["name"] != "m12_new" for item in disk.get("machines", [])), f"落盘未删除 m12_new: {disk}"


@SUITE.case("MS-13", title="静默边界：区块卸载与重新加载涉及 UNLOADED 全程静默", tags=("silent", "chunks"), requires_client=True)
def ms13_chunk_unload_and_reload_silent(ctx: TestContext) -> None:
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    # 远离出生点与玩家加载视距（view-distance=6）的独立远坐标
    far_pos = BlockPos(3200, 64, 3200)
    ctx.forceload_add(far_pos)
    ctx.wait_ticks(3)
    _register_machine(ctx, "m13_far", far_pos, LEVER_OFF)

    alice = ctx.connect_player("Alice", op=True)
    _subscribe_machine_status(ctx, alice)

    # 卸载区块：轮询直到 /machineStatus list unloaded 返回 success==1 且 result==1
    mark_unload = alice.mark()
    ctx.forceload_remove(far_pos)
    unloaded = False
    for _ in range(30):
        ctx.wait_ticks(5)
        if ctx.rcon_expect_success("machineStatus list unloaded").result == 1:
            unloaded = True
            break
    assert unloaded, "撤去 forceload 后远区块未在预期时间内卸载（list unloaded 未变为 1）"
    ctx.sync_player(alice, extra_ticks=1)
    alice.assert_no_chat_since(mark_unload, note="区块卸载（STOPPED->UNLOADED）必须静默")

    # 重新加载区块：确认恢复 STOPPED 且 0 通知
    mark_reload = alice.mark()
    ctx.forceload_add(far_pos)
    reloaded = False
    for _ in range(20):
        ctx.wait_ticks(3)
        if ctx.rcon_expect_success("machineStatus list stopped").result == 1:
            reloaded = True
            break
    assert reloaded, "重新 forceload 后远区块未恢复为 STOPPED"
    ctx.sync_player(alice, extra_ticks=1)
    alice.assert_no_chat_since(mark_reload, note="区块重载（UNLOADED->STOPPED）必须静默")

    # 重载后实际修改方块恢复正常通知
    mark_evt = alice.mark()
    ctx.set_block(far_pos, LEVER_ON)
    ctx.sync_player(alice, extra_ticks=1)
    msg = alice.expect_single_chat_since(mark_evt, note="重载后状态变更应恢复通知")
    assert_equal(msg.plain, "[Machine Status] m13_far: Stopped → Running", channel="player_chat")


@SUITE.case("MS-14", title="服务端重启生命周期：启动静默、无订阅残留且重订后恢复正常", tags=("lifecycle", "restart"), requires_client=True)
def ms14_server_restart_lifecycle(ctx: TestContext) -> None:
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    pos = ctx.alloc_pos()
    _register_machine(ctx, "m14_restart", pos, LEVER_OFF)

    alice = ctx.connect_player("Alice", op=True)
    _subscribe_machine_status(ctx, alice)

    # 重启前先确认工作正常
    mark_pre = alice.mark()
    ctx.set_block(pos, LEVER_ON)
    ctx.sync_player(alice, extra_ticks=1)
    alice.expect_single_chat_since(mark_pre).assert_contains("Stopped → Running")

    # 同存档重启服务端
    ctx.restart_server()
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    ctx.ensure_chunk_loaded(pos)
    ctx.assert_no_server_errors()

    # 重启后重新连接：未重新订阅前，修改方块必须静默（验证 onServerClosed 清理了 __machineStatus）
    alice2 = ctx.connect_player("Alice", op=True)
    mark_post_unsub = alice2.mark()
    ctx.set_block(pos, LEVER_OFF)
    ctx.sync_player(alice2, extra_ticks=2)
    alice2.assert_no_chat_since(mark_post_unsub, note="重启后未重新订阅不得因残留状态触发通知")

    # 重新订阅后恢复正常通知
    _subscribe_machine_status(ctx, alice2)
    mark_post_sub = alice2.mark()
    ctx.set_block(pos, LEVER_ON)
    ctx.sync_player(alice2, extra_ticks=1)
    msg = alice2.expect_single_chat_since(mark_post_sub, note="重启并重新订阅后应正常通知")
    assert_equal(msg.plain, "[Machine Status] m14_restart: Stopped → Running", channel="player_chat")


@SUITE.case("MS-15", title="无订阅者短路静默及既有 /machineStatus 命令无回归", tags=("silent", "regression"), requires_client=False)
def ms15_no_subscribers_and_command_regression(ctx: TestContext) -> None:
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    pos = ctx.alloc_pos()
    _register_machine(ctx, "m15_reg", pos, LEVER_OFF)

    # 无任何订阅者时连续切换全部状态，日志应零错误
    ctx.set_block(pos, LEVER_ON)
    info_run = ctx.rcon_expect_success("machineStatus info m15_reg", expected_result=1)
    assert_contains(info_run.feedback, "Running")
    ctx.rcon_expect_success("machineStatus list running", expected_result=1)

    ctx.set_block(pos, "minecraft:stone")
    info_inv = ctx.rcon_expect_success("machineStatus info m15_reg", expected_result=1)
    assert_contains(info_inv.feedback, "Invalid")
    ctx.rcon_expect_success("machineStatus list invalid", expected_result=1)

    ctx.set_block(pos, LEVER_OFF)
    ctx.rcon_expect_success("machineStatus list stopped", expected_result=1)
    ctx.assert_no_server_errors()


# =====================================================================
# D. 多机、多维、多玩家与语言/纯原版客户端协议兼容（MS-16 ~ MS-20）
# =====================================================================


@SUITE.case("MS-16", title="同维度同坐标多台机器各自独立判定并按名称排序通知", tags=("multi_machine",), requires_client=True)
def ms16_multiple_machines_same_position(ctx: TestContext) -> None:
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    pos = ctx.alloc_pos()

    # 同坐标按逆序登记 beta(基准开)、alpha(基准关)、stoneRef(基准石头)
    ctx.set_block(pos, LEVER_ON)
    ctx.track_machine("beta_m16")
    ctx.rcon_expect_success(f"machineStatus add minecraft:overworld {pos.xyz} beta_m16", expected_result=1)

    ctx.set_block(pos, LEVER_OFF)
    ctx.track_machine("alpha_m16")
    ctx.rcon_expect_success(f"machineStatus add minecraft:overworld {pos.xyz} alpha_m16", expected_result=1)

    ctx.set_block(pos, "minecraft:stone")
    ctx.track_machine("stoneRef_m16")
    ctx.rcon_expect_success(f"machineStatus add minecraft:overworld {pos.xyz} stoneRef_m16", expected_result=1)

    # 回到 LEVER_OFF：alpha=STOPPED, beta=RUNNING, stoneRef=INVALID
    ctx.set_block(pos, LEVER_OFF)

    alice = ctx.connect_player("Alice", op=True)
    _subscribe_machine_status(ctx, alice)

    mark = alice.mark()
    ctx.set_block(pos, LEVER_ON)
    ctx.sync_player(alice, extra_ticks=1)
    msgs = alice.expect_messages_since(mark, 2, note="alpha 与 beta 应独立通知，stoneRef 保持 INVALID 静默")
    assert_equal(
        [m.plain for m in msgs],
        [
            "[Machine Status] alpha_m16: Stopped → Running",
            "[Machine Status] beta_m16: Running → Stopped",
        ],
        channel="player_chat",
        note="同坐标多机应按名称不区分大小写排序依次通知",
    )


@SUITE.case("MS-17", title="跨维度隔离：主世界与下界相同坐标互不串扰", tags=("dimensions",), requires_client=True)
def ms17_cross_dimension_isolation(ctx: TestContext) -> None:
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    pos = ctx.alloc_pos(dy=4)
    ctx.ensure_chunk_loaded(pos, dimension="minecraft:the_nether")

    _register_machine(ctx, "ow_m17", pos, LAMP_OFF, dimension="minecraft:overworld")
    _register_machine(ctx, "nether_m17", pos, LAMP_OFF, dimension="minecraft:the_nether")

    alice = ctx.connect_player("Alice", op=True)
    _subscribe_machine_status(ctx, alice)

    # 修改下界，仅通知 nether_m17
    mark_n = alice.mark()
    ctx.set_block(pos, LAMP_ON, dimension="minecraft:the_nether")
    ctx.sync_player(alice, extra_ticks=1)
    msg_n = alice.expect_single_chat_since(mark_n, note="修改下界不得触发主世界机器")
    assert_equal(msg_n.plain, "[Machine Status] nether_m17: Stopped → Running", channel="player_chat")

    # 修改主世界，仅通知 ow_m17
    mark_o = alice.mark()
    ctx.set_block(pos, LAMP_ON, dimension="minecraft:overworld")
    ctx.sync_player(alice, extra_ticks=1)
    msg_o = alice.expect_single_chat_since(mark_o, note="修改主世界不得触发下界机器")
    assert_equal(msg_o.plain, "[Machine Status] ow_m17: Stopped → Running", channel="player_chat")


@SUITE.case("MS-18", title="多玩家并发订阅、部分退订、全部退订归零与重新订阅", tags=("multiplayer",), requires_client=True)
def ms18_multi_player_fanout_and_unsubscribe(ctx: TestContext) -> None:
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    pos = ctx.alloc_pos()
    _register_machine(ctx, "m18_shared", pos, LEVER_OFF)

    alice = ctx.connect_player("Alice", op=True)
    bob = ctx.connect_player("Bob", op=True)
    charlie = ctx.connect_player("Charlie", op=True)

    _subscribe_machine_status(ctx, alice)
    _subscribe_machine_status(ctx, bob)

    # 1. Alice 与 Bob 订阅，Charlie 未订阅
    ma, mb, mc = alice.mark(), bob.mark(), charlie.mark()
    ctx.set_block(pos, LEVER_ON)
    for p in (alice, bob, charlie):
        ctx.sync_player(p, extra_ticks=1)
    alice.expect_single_chat_since(ma).assert_contains("Stopped → Running")
    bob.expect_single_chat_since(mb).assert_contains("Stopped → Running")
    charlie.assert_no_chat_since(mc, note="未订阅玩家 Charlie 不得收到通知")

    # 2. Alice 退订，仅 Bob 继续接收
    _unsubscribe_machine_status(ctx, alice)

    ma, mb, mc = alice.mark(), bob.mark(), charlie.mark()
    ctx.set_block(pos, LEVER_OFF)
    for p in (alice, bob, charlie):
        ctx.sync_player(p, extra_ticks=1)
    alice.assert_no_chat_since(ma, note="Alice 退订后不得收到")
    bob.expect_single_chat_since(mb).assert_contains("Running → Stopped")
    charlie.assert_no_chat_since(mc)

    # 3. Bob 也退订（全体归零）
    _unsubscribe_machine_status(ctx, bob)

    ma, mb, mc = alice.mark(), bob.mark(), charlie.mark()
    ctx.set_block(pos, LEVER_ON)
    for p in (alice, bob, charlie):
        ctx.sync_player(p, extra_ticks=1)
    alice.assert_no_chat_since(ma)
    bob.assert_no_chat_since(mb, note="最后一名订阅者退订后不得收到")
    charlie.assert_no_chat_since(mc)

    # 4. Bob 重新订阅后恢复通知
    _subscribe_machine_status(ctx, bob)
    mb = bob.mark()
    ctx.set_block(pos, LEVER_OFF)
    ctx.sync_player(bob, extra_ticks=1)
    bob.expect_single_chat_since(mb).assert_contains("Running → Stopped")


@SUITE.case("MS-19", title="玩家真实 TCP 断线与重连自动恢复订阅", tags=("multiplayer", "reconnect"), requires_client=True)
def ms19_disconnect_and_reconnect_recovery(ctx: TestContext) -> None:
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    pos = ctx.alloc_pos()
    _register_machine(ctx, "m19_reconn", pos, LEVER_OFF)

    bob = ctx.connect_player("Bob", op=True)
    _subscribe_machine_status(ctx, bob)

    # 真实断开 Bob 的 TCP 连接
    bob.disconnect()
    ctx.wait_ticks(5)

    # 断线期间发生状态变更，服务端不得报错
    ctx.set_block(pos, LEVER_ON)
    ctx.wait_ticks(3)
    ctx.assert_no_server_errors()

    # Bob 重新连接（不再次执行 /log machineStatus），Carpet 应自动恢复其订阅
    bob2 = ctx.connect_player("Bob", op=True)
    mark = bob2.mark()
    ctx.set_block(pos, LEVER_OFF)
    ctx.sync_player(bob2, extra_ticks=1)
    msg = bob2.expect_single_chat_since(mark, note="断线重连后应自动恢复订阅并收到通知")
    assert_equal(msg.plain, "[Machine Status] m19_reconn: Running → Stopped", channel="player_chat")


@SUITE.case("MS-20", title="纯原版无 Mod 客户端协议层中英文服务端翻译与颜色字段校验", tags=("i18n", "vanilla_compat"), requires_client=True)
def ms20_vanilla_client_i18n_and_colors(ctx: TestContext) -> None:
    pos = ctx.alloc_pos()
    _register_machine(ctx, "m20_i18n", pos, LEVER_OFF)

    # 无头客户端不宣告任何 Mod 通道，模拟未安装本 Mod 的原版客户端协议连接
    vanilla_player = ctx.connect_player("VanillaClient", op=True)
    _subscribe_machine_status(ctx, vanilla_player)

    # 1. 中文环境验证
    ctx.set_carpet_rule("language", "zh_cn", restore_value="none")
    mark_zh = vanilla_player.mark()
    ctx.set_block(pos, LEVER_ON)
    ctx.sync_player(vanilla_player, extra_ticks=1)
    msg_zh = vanilla_player.expect_single_chat_since(mark_zh, note="中文通知")
    assert_equal(msg_zh.plain, "[机器状态] m20_i18n：关机 → 运行中", channel="player_chat")
    msg_zh.assert_no_untranslated_keys()
    msg_zh.assert_segment_colors(["gold", "gray", "white", "gray", "green", "gray", "yellow"], note="中文通知配色段")

    # 2. 英文环境验证
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    mark_en = vanilla_player.mark()
    ctx.set_block(pos, "minecraft:stone")
    ctx.sync_player(vanilla_player, extra_ticks=1)
    msg_en = vanilla_player.expect_single_chat_since(mark_en, note="英文通知")
    assert_equal(msg_en.plain, "[Machine Status] m20_i18n: Running → Invalid", channel="player_chat")
    msg_en.assert_no_untranslated_keys()
    msg_en.assert_segment_colors(["gold", "gray", "white", "gray", "yellow", "gray", "red"], note="英文通知配色段")


# =====================================================================
# E. 受控反向验证（NEG-01 ~ NEG-04：证明工具可检出错误，绝不虚假通过）
# =====================================================================


@SUITE.case(
    "NEG-01",
    title="反向验证：故意断言错误的转换方向与文本必须判 FAIL",
    tags=("negative",),
    expect_failure=True,
    expected_error_substring="值不相等",
    requires_client=True,
)
def neg01_wrong_transition_text_must_fail(ctx: TestContext) -> None:
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    pos = ctx.alloc_pos()
    _register_machine(ctx, "neg01_farm", pos, LEVER_OFF)
    alice = ctx.connect_player("Alice", op=True)
    _subscribe_machine_status(ctx, alice)

    mark = alice.mark()
    ctx.set_block(pos, LEVER_ON)
    ctx.sync_player(alice, extra_ticks=1)
    msg = alice.expect_single_chat_since(mark)
    # 实际是 Stopped → Running，故意断言相反方向 Running → Stopped
    assert_equal(msg.plain, "[Machine Status] neg01_farm: Running → Stopped", channel="player_chat")


@SUITE.case(
    "NEG-02",
    title="反向验证：发生有效转换时故意断言静默（0 条通知）必须判 FAIL",
    tags=("negative",),
    expect_failure=True,
    expected_error_substring="消息数量不符",
    requires_client=True,
)
def neg02_unexpected_notification_must_fail_silent_assertion(ctx: TestContext) -> None:
    pos = ctx.alloc_pos()
    _register_machine(ctx, "neg02_farm", pos, LEVER_OFF)
    alice = ctx.connect_player("Alice", op=True)
    _subscribe_machine_status(ctx, alice)

    mark = alice.mark()
    ctx.set_block(pos, LEVER_ON)
    ctx.sync_player(alice, extra_ticks=1)
    # 实际产生了 1 条通知，故意断言静默 -> 必须失败
    alice.assert_no_chat_since(mark)


@SUITE.case(
    "NEG-03",
    title="反向验证：重复添加机器失败时故意断言 Brigadier success==1 必须判 FAIL",
    tags=("negative",),
    expect_failure=True,
    expected_error_substring="already exists",
    requires_client=False,
)
def neg03_brigadier_failure_must_be_detected(ctx: TestContext) -> None:
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    pos = ctx.alloc_pos()
    _register_machine(ctx, "neg03_dup", pos, LEVER_OFF)
    # 重复名称添加必然抛出 CommandSyntaxException，故意要求 success==1
    ctx.rcon_expect_success(f"machineStatus add minecraft:overworld {pos.xyz} neg03_dup", expected_result=1)


@SUITE.case(
    "NEG-04",
    title="反向验证：等待永不出现的消息（短超时）必须触发超时并正常清理",
    tags=("negative",),
    expect_failure=True,
    expected_error_types=(TimeoutError,),
    expected_error_substring="未收到包含",
    requires_client=True,
)
def neg04_timeout_detection_and_clean_teardown(ctx: TestContext) -> None:
    alice = ctx.connect_player("Alice", op=True)
    mark = alice.mark()
    # 不做任何触发，等待一条绝不会到达的消息（1.0s 短超时）
    alice.wait_chat_contains("__NEVER_HAPPENS_TOKEN__", since_mark=mark, timeout=1.0)
