"""命名与铁砧，三条规则均适用于 settings.json 全部登记版本。

nameTagDuplicateNamingFix → NAMING-AND-ANVILS-01 关闭时同名消耗，开启时同名保留、异名消耗。
namedWanderingTraderPersistence → NAMING-AND-ANVILS-02 仅开启时命名游商停在 1，关闭后消失。
toughAnvil → NAMING-AND-ANVILS-03 高落差仅 true / fallOnly 无损，低落差原版无损。
toughAnvil → NAMING-AND-ANVILS-04 生存改名取物均扣级，仅 true / useOnly 连续 128 次无损。
人工复核：用原版客户端重复命名并在铁砧改名取物，检查挥手、界面同步与音效。
"""

import json
import subprocess
import time
from contextlib import contextmanager

from harness.runner import SuiteRegistry, TestContext
from harness.server import RUN_OWNER_FILENAME

SUITE = SuiteRegistry(
    name="naming_and_anvils",
    description="命名与铁砧",
    manual_only_notes=["原版客户端核对命名挥手、铁砧界面同步与使用音效。"],
)


def _version(ctx):
    marker = ctx.server.run_dir / RUN_OWNER_FILENAME
    return json.loads(marker.read_text(encoding="utf-8"))["mc_version"]


def _name(ctx, value):
    # 1.21.5 前文本组件以 JSON 字符串存储。
    if tuple(map(int, _version(ctx).split("."))) < (1, 21, 5):
        return f"""'"{value}"'"""
    return f'"{value}"'


@contextmanager
def _targets(ctx):
    try:
        yield
    finally:
        ctx.rcon("kill @e[tag=naming_and_anvils]")


@SUITE.case("NAMING-AND-ANVILS-01", title="生存命名牌同名消耗与异名改名")
def naming(ctx: TestContext):
    pos = ctx.alloc_pos(dx=4, dz=4)
    ctx.spawn_fake_player("anviltag", pos, pitch=15)
    cow = "@e[type=cow,tag=naming_and_anvils,limit=1]"
    with _targets(ctx):
        ctx.rcon_expect_success(
            f"summon cow {pos.x + 0.5} {pos.y} {pos.z + 2.5} "
            '{Tags:["naming_and_anvils"],NoAI:1b,Silent:1b,DeathLootTable:"minecraft:empty",'
            'death_loot_table:"minecraft:empty"}'
        )
        for enabled, name, remaining in (
            ("false", "Ice", 1),  # 首次命名
            ("false", "Ice", 1),  # 同名对照
            ("true", "Ice", 2), ("true", "Snow", 1),
        ):
            ctx.set_carpet_rule("nameTagDuplicateNamingFix", enabled, "false")
            tag = f"name_tag[custom_name={_name(ctx, name)}]"
            ctx.rcon_expect_success(f"item replace entity anviltag weapon.mainhand with {tag} 2")
            ctx.rcon_expect_success("player anviltag use once")
            ctx.wait_ticks(6)
            ctx.rcon_expect_success(f"clear anviltag {tag} 0", expected_result=remaining)
            ctx.rcon_expect_success(
                f"execute if data entity {cow} {{CustomName:{_name(ctx, name)}}}"
            )


@SUITE.case("NAMING-AND-ANVILS-02", title="游商仅在命名且剩余 1 刻时保留")
def traders(ctx: TestContext):
    pos = ctx.alloc_pos(dx=4, dz=4)
    ctx.wait_ticks(3)
    trader = "@e[type=wandering_trader,tag=naming_and_anvils,limit=1]"
    with ctx.frozen_ticks(), _targets(ctx):
        for enabled, named in (("false", True), ("true", False), ("true", True)):
            ctx.set_carpet_rule("namedWanderingTraderPersistence", enabled, "false")
            name = f",CustomName:{_name(ctx, 'Ice')}" if named else ""
            ctx.rcon_expect_success(
                f'summon wandering_trader {pos.xyz} {{Tags:["naming_and_anvils"],DespawnDelay:3{name}}}'
            )
            delay = f"data get entity {trader} DespawnDelay"
            ctx.rcon_expect_success(delay, expected_result=3)
            ctx.step_ticks(2)
            ctx.rcon_expect_success(delay, expected_result=1)
            if named and enabled == "true":
                ctx.step_ticks(5)
                ctx.rcon_expect_success(delay, expected_result=1)
                ctx.set_carpet_rule("namedWanderingTraderPersistence", "false", "false")
            ctx.step_ticks(1)
            ctx.rcon_expect_success(f"execute unless entity {trader}")


@SUITE.case("NAMING-AND-ANVILS-03", title="四种模式的高处坠落损伤与低落差边界")
def falling(ctx: TestContext):
    pos = ctx.alloc_pos(dx=4, dz=4)
    ctx.wait_ticks(3)
    ctx.set_block(pos.offset(dy=-1), "stone")
    ctx.track_region(pos, pos.offset(dy=48))
    with ctx.frozen_ticks():
        try:
            # 足够高使原版损伤概率超过 1，低落差则不触发损伤。
            for mode, height, expected in (
                ("false", 1, "anvil"), ("false", 48, "chipped_anvil"),
                ("true", 48, "anvil"), ("useOnly", 48, "chipped_anvil"),
                ("fallOnly", 48, "anvil"),
            ):
                ctx.set_carpet_rule("toughAnvil", mode, "false")
                top = pos.offset(dy=height)
                ctx.rcon_expect_success(f"setblock {top.xyz} anvil")
                ctx.step_ticks(60 if height > 1 else 15)
                ctx.assert_block(top, "air")
                ctx.assert_block(pos, expected, note=mode)
                ctx.rcon_expect_success(f"setblock {pos.xyz} air")
        finally:
            ctx.rcon(f"kill @e[type=falling_block,x={pos.x},y={pos.y},z={pos.z},dx=0,dy=49,dz=0]")


# 公共桥接不操作容器。在同一隔离依赖目录使用原版协议，仅连接本次回环服。
_MENU = r"""
const [version, port, x, y, z] = process.argv.slice(1);
console.log = console.error;
const mc = require('minecraft-protocol');
const data = require('minecraft-data')(version);
const protoVersion = mc.supportedVersions.includes(version) ? version : (data?.version?.minecraftVersion || version);
const customPackets = protoVersion === '1.21.1' && data ? {
    [data.version.majorVersion]: {
        play: { toClient: { types: { packet_declare_recipes: 'restBuffer' } } }
    }
} : undefined;
const client = mc.createClient({
    host: '127.0.0.1', port: Number(port), username: 'AnvilSmith', auth: 'offline', version: protoVersion, customPackets
});
const protocol = data.protocol;
const cursorItem = protocol.types.HashedSlot ? null : {itemCount: 0};
let windowId, stateId = 0, sequence = 0;
let timer;
function ready(value) {
    clearTimeout(timer);
    process.stdout.write(String(value) + '\n');
}
function shift(slot) {
    client.write('window_click', {
        windowId, stateId, slot, mouseButton: 0, mode: 1, changedSlots: [], cursorItem
    });
}
client.on('end', () => process.exit(1));
client.on('ping', ({id}) => client.write('pong', {id}));
client.on('position', ({teleportId}) => client.write('teleport_confirm', {teleportId}));
client.once('position', () => {
    if (protocol.play.toServer.types.packet_player_loaded) client.write('player_loaded', {});
});
client.on('open_window', packet => {
    windowId = packet.windowId;
    ready('open');
});
for (const event of ['window_items', 'set_slot']) {
    client.on(event, packet => {
        if (packet.windowId === windowId) stateId = packet.stateId;
    });
}
client.on('experience', ({level}) => {
    if (level > 0 && level < 130 && windowId != null) ready(level);
});
require('readline').createInterface({input: process.stdin}).on('line', action => {
    timer = setTimeout(() => process.exit(2), 8000);
    if (action === 'open') {
        client.write('block_place', {
            hand: 0, location: {x: +x, y: +y, z: +z}, direction: 1,
            cursorX: .5, cursorY: 1, cursorZ: .5, insideBlock: false,
            worldBorderHit: false, sequence: ++sequence
        });
    } else if (action === 'close') {
        client.write('close_window', {windowId});
        windowId = null;
        ready('closed');
    } else {
        // 快捷栏末格与铁砧输出格，快速移动取物后物品回到末格。
        shift(38);
        client.write('name_item', {name: action});
        shift(2);
    }
});
"""


@SUITE.case("NAMING-AND-ANVILS-04", title="四种模式下生存重命名取物、扣级和使用损伤", requires_client=True)
def taking(ctx: TestContext):
    pos = ctx.alloc_pos(dx=4, dz=4)
    ctx.set_block(pos.offset(dy=-1), "stone")
    args = ["node", "-e", _MENU, _version(ctx), str(ctx.server.mc_port), *pos.xyz.split()]
    with subprocess.Popen(
        args, cwd=ctx.server.run_dir.parent / "node-deps",
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    ) as client:
        def send(action, expected):
            print(action, file=client.stdin, flush=True)
            reply = client.stdout.readline().strip()
            if reply != str(expected):
                raise RuntimeError(f"铁砧协议 {action} 期望 {expected}，收到 {reply!r}")

        try:
            deadline = time.monotonic() + 20
            while not ctx.exec_result("execute if entity AnvilSmith").success:
                if client.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("铁砧玩家登录失败")
                ctx.wait_ticks(2)
            ctx.rcon_expect_success("gamemode survival AnvilSmith")
            ctx.rcon_expect_success(f"tp AnvilSmith {pos.x + .5} {pos.y} {pos.z - 1.5} 0 30")
            ctx.wait_ticks(5)
            for mode in ("false", "true", "useOnly", "fallOnly"):
                ctx.set_carpet_rule("toughAnvil", mode, "false")
                ctx.set_block(pos, "anvil")
                ctx.assert_block(pos, "anvil")
                ctx.rcon_expect_success("item replace entity AnvilSmith hotbar.8 with paper")
                ctx.rcon_expect_success("experience set AnvilSmith 130 levels")
                send("open", "open")
                protected = mode in ("true", "useOnly")
                # 原版每次独立损伤概率 12%，连续 128 次无损概率约 8e-8。
                for count in range(1, 129):
                    name = f"Ice{count}"
                    send(name, 130 - count)
                    if not protected and not ctx.check_block(pos, "anvil"):
                        break
                ctx.assert_block(pos, "anvil" if protected else "chipped_anvil", note=mode)
                ctx.rcon_expect_success("experience query AnvilSmith levels", expected_result=130 - count)
                ctx.rcon_expect_success(
                    f"clear AnvilSmith paper[custom_name={_name(ctx, name)}] 0", expected_result=1
                )
                send("close", "closed")
        finally:
            client.kill()
