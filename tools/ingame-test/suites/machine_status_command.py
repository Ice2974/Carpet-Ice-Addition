"""机器管理权限、保存失败和默认订阅，适用于 settings.json 全部登记版本。

权限独立性 → machine_status_logger / MS-04 → ops、true、false 与手动订阅。
默认订阅 → MACHINE-STATUS-COMMAND-01 → 新玩家自动收到真实状态变化，旧玩家与退订后静默。
保存失败 → MACHINE-STATUS-COMMAND-02 → 五种写操作拒绝，磁盘、查询与监听仍使用旧记录。
权限与命令树 → MACHINE-STATUS-COMMAND-03 → 在线等级 0 至 4 的根节点和实际写权限一致。
人工检查见 SUITE.manual_only_notes。
"""

import json
import shutil
from contextlib import contextmanager


from harness.assertions import assert_contains, assert_equal, assert_no_server_errors
from harness.player_client import NodeProtocolClientManager
from harness.runner import SuiteRegistry, TestContext
from suites.machine_status_logger import (
    LEVER_OFF, LEVER_ON, _assert_carpet_rule_value, _assert_command_rejected,
    _register_machine, _subscribe_machine_status, _unsubscribe_machine_status,
)

SUITE = SuiteRegistry(
    name="machine_status_command",
    description="机器管理权限、保存失败与默认订阅",
    manual_only_notes=[
        "维护者用原版客户端保持在线，切换权限阈值后重新输入 /mach，确认补全随权限出现或消失，并检查聊天提示排版。",
    ],
)
CONFIG = "carpet-ice-addition/machine_status.json"
RULE = "commandMachineStatus"


@SUITE.case("MACHINE-STATUS-COMMAND-01", title="关闭管理命令时新玩家默认订阅与退订", requires_client=True)
def default_subscription(ctx: TestContext) -> None:
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    pos = ctx.alloc_pos()
    _register_machine(ctx, "MachineFarm", pos, LEVER_OFF)
    ctx.set_carpet_rule(RULE, "false", restore_value="ops")
    _assert_carpet_rule_value(ctx, "defaultLoggers", "none")
    control = ctx.connect_player("MachineControl")
    ctx.set_carpet_rule("defaultLoggers", "machineStatus", restore_value="none")
    viewer = ctx.connect_player("MachineNew")
    ctx.sync_player(control)
    before, after = control.mark(), viewer.mark()
    ctx.set_block(pos, LEVER_ON)
    ctx.assert_block(pos, LEVER_ON)
    ctx.sync_player(control)
    ctx.sync_player(viewer)
    control.assert_no_chat_since(before)
    viewer.expect_single_chat_since(after).assert_contains("[Machine Status] MachineFarm: Stopped → Running")

    _unsubscribe_machine_status(ctx, viewer)
    mark = viewer.mark()
    ctx.set_block(pos, LEVER_OFF)
    ctx.assert_block(pos, LEVER_OFF)
    ctx.sync_player(viewer)
    viewer.assert_no_chat_since(mark)


@SUITE.case("MACHINE-STATUS-COMMAND-02", title="写入失败时保留原配置、内存记录和监听索引", requires_client=True)
def failed_save(ctx: TestContext) -> None:
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    pos, other = ctx.alloc_pos(), ctx.alloc_pos()
    _register_machine(ctx, "MachineOld", pos, LEVER_OFF)
    ctx.set_block(other, LEVER_OFF)
    ctx.set_block(pos, LEVER_ON)
    viewer = ctx.connect_player("MachineWatch")
    _subscribe_machine_status(ctx, viewer)
    path = ctx.server.world_dir() / CONFIG
    saved = path.read_bytes()
    target = f"minecraft:overworld {other.xyz}"
    commands = (
        f"add {target} MachineNew", "rename MachineOld MachineNew", "update MachineOld",
        f"move MachineOld {target}", "remove MachineOld",
    )
    ctx.track_machine("MachineNew")
    # 只占用本次隔离世界的临时文件名，保留正式文件。
    obstacle = path.with_suffix(".json.tmp")
    ctx.assert_no_server_errors()
    start = ctx.server.log_mark()
    obstacle.mkdir()
    try:
        for command in commands:
            result = ctx.exec_result(f"machineStatus {command}")
            assert_equal(result.success, 0, note=command)
            assert_contains(result.feedback, "Failed to save /machineStatus data. Check the server log")
            assert_equal(path.read_bytes() == saved, True, note=command)
            info = ctx.rcon_expect_success("machineStatus info MachineOld", expected_result=1)
            assert_contains(info.feedback, "Running")
            assert_contains(ctx.exec_result("machineStatus info MachineNew").feedback, "was not found")
    finally:
        obstacle.rmdir()

    # 逐条核对预期的保存错误，其余异常仍须失败。
    expected = "Failed to save machine status config to "
    ctx.wait_ticks(2)
    end = ctx.server.log_mark()
    logs = ctx.server.logs_since(start)[:end - start]
    assert_equal(sum(expected in line and "machine_status.json" in line for line in logs), len(commands))
    assert_no_server_errors(logs, ignore_substrings=(expected,))
    ctx.log_mark = end
    mark = viewer.mark()
    ctx.set_block(other, LEVER_ON)
    ctx.set_block(pos, LEVER_OFF)
    ctx.sync_player(viewer)
    viewer.expect_single_chat_since(mark).assert_contains("[Machine Status] MachineOld: Running → Stopped")
    ctx.rcon_expect_success("machineStatus rename MachineOld MachineNew", expected_result=1)
    assert_equal([item["name"] for item in ctx.read_world_json(CONFIG)["machines"]], ["MachineNew"])


# 公共桥接未导出命令树。在本次运行的副本中只记录根节点可见性，
# 与聊天通道分开，避免影响拒绝消息和静默断言。
_TREE_LISTENER = """
  client.on('declare_commands', ({ nodes, rootIndex }) => {
    const names = nodes[rootIndex].children.map(i => nodes[i].extraNodeData?.name);
    const file = new URL('./' + username + '.tree', import.meta.url);
    require('node:fs').appendFileSync(file, names.includes('machineStatus') ? '1' : '0');
  });
"""


@contextmanager
def _tree_clients(ctx, operators):
    base = ctx._player_factory()
    directory = ctx.server.run_dir / "machine_status_command-bridge"
    directory.mkdir()
    for name in ("package.json", "package-lock.json"):
        shutil.copyfile(base.bridge_dir / name, directory / name)
    source = (base.bridge_dir / "bridge.mjs").read_text(encoding="utf-8")
    anchor = "  clients.set(id, { client, username });"
    assert_equal(source.count(anchor), 1, note="桥接客户端创建位置")
    (directory / "bridge.mjs").write_text(source.replace(anchor, anchor + _TREE_LISTENER), encoding="utf-8")
    manager = NodeProtocolClientManager(directory, base.deps_dir, base.mc_version)
    try:
        yield manager, directory
    finally:
        manager.close_all()
        for name in operators:
            ctx.rcon_expect_success(f"deop {name}")


def _tree(directory, player):
    return (directory / f"{player.username}.tree").read_text(encoding="ascii")


@SUITE.case("MACHINE-STATUS-COMMAND-03", title="真实玩家等级 0 至 4 的命令树刷新与写入边界", requires_client=True)
def permission_levels(ctx: TestContext) -> None:
    names = [f"MachineLevel{i}" for i in range(5)]
    # 由服务端生成真实离线档案，再调整本次隔离服 ops.json 中的等级。
    ops = ctx.server.server_dir / "ops.json"
    for name in names[1:]:
        ctx.connect_player(name, op=True)
    records = json.loads(ops.read_text(encoding="utf-8"))
    assert_equal(sorted(item["name"] for item in records), names[1:])
    for item in records:
        item["level"] = names.index(item["name"])
    ops.write_text(json.dumps(records), encoding="utf-8")
    ctx.restart_server()
    ctx.set_carpet_rule("language", "en_us", restore_value="none")
    _assert_carpet_rule_value(ctx, RULE, "ops")
    pos = ctx.alloc_pos()
    ctx.set_block(pos, LEVER_OFF)

    with _tree_clients(ctx, names[1:]) as (manager, directory):
        players = [manager.connect(host=ctx.server.host, port=ctx.server.mc_port, username=n) for n in names]
        for player in players:
            ctx.sync_player(player)
        for threshold in range(5):
            previous = [len(_tree(directory, p)) for p in players]
            ctx.set_carpet_rule(RULE, str(threshold), restore_value="ops")
            for level, player in enumerate(players):
                ctx.sync_player(player, extra_ticks=2)
                fresh = _tree(directory, player)[previous[level]:]
                label = f"等级 {level}，阈值 {threshold}"
                assert_equal(fresh[-1:], str(int(level >= threshold)), note=label)
                if level not in (threshold - 1, threshold, threshold + 1):
                    continue
                name = f"MachineT{threshold}L{level}"
                ctx.track_machine(name)
                mark = player.mark()
                player.send_command(f"machineStatus add minecraft:overworld {pos.xyz} {name}")
                ctx.sync_player(player, extra_ticks=2)
                if level < threshold:
                    _assert_command_rejected(player.messages_since(mark), cmd_label=label, forbidden_output="Added machine")
                    assert_contains(ctx.exec_result(f"machineStatus info {name}").feedback, "was not found")
                else:
                    player.expect_single_chat_since(mark).assert_contains(f"Added machine {name}")
                    info = ctx.rcon_expect_success(f"machineStatus info {name}", expected_result=1)
                    assert_contains(info.feedback, "Stopped")
                    ctx.rcon_expect_success(f"machineStatus remove {name}", expected_result=1)
                assert_equal(ctx.read_world_json(CONFIG)["machines"], [], note=label)
        _register_machine(ctx, "MachineBoundary", pos, LEVER_ON)
        for invalid in ("-1", "5"):
            ctx.rcon(f"carpet {RULE} {invalid}")
            _assert_carpet_rule_value(ctx, RULE, "4")
            for player in players[3:]:
                mark = player.mark()
                player.send_command("machineStatus list")
                ctx.sync_player(player, extra_ticks=2)
                if player is players[3]:
                    _assert_command_rejected(player.messages_since(mark), cmd_label=f"非法值 {invalid}")
                else:
                    assert_contains("".join(m.plain for m in player.messages_since(mark)), "MachineBoundary")
