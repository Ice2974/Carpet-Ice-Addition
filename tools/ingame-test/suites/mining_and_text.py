"""玩家挖掘与文本输入，适用于 settings.json 全部登记版本。

disableAirborneMiningPenalty → MINING-AND-TEXT-01 → 裸手破坏泥土，地面均约 15 gt，空中约 75 → 15 gt。
disableIllegalTextCharacterCheck → MINING-AND-TEXT-02 → 命令写入合法文本，分节符由踢出变为保留，CR 仍踢出。
disableIllegalTextCharacterCheck → MINING-AND-TEXT-03 → 告示牌格式码由剥离变为保留，普通文本和 §z 不变。

人工验收时用图形客户端切换规则，比较地面和悬空挖掘动画与方块消失时机，
再检查告示牌与书本粘贴含 §a、回车的文本及重开后的显示，区分客户端输入限制。
"""
import json
import subprocess

from harness.assertions import assert_equal, assert_contains
from harness.runner import SuiteRegistry, TestContext

SUITE = SuiteRegistry(
    name="mining_and_text", description="玩家操作",
    manual_only_notes=["图形客户端挖掘预测、书本与告示牌剪贴板输入、格式渲染需人工验收。"],
)
TEXT = "disableIllegalTextCharacterCheck"


@SUITE.case("MINING-AND-TEXT-01", title="徒手挖泥土的地面与空中耗时")
def test_mining(ctx: TestContext) -> None:
    feet = ctx.alloc_pos(dy=12)
    floor = feet.offset(dy=-1)
    target = feet.offset(dy=1, dz=2)
    ctx.set_block(floor, "stone")

    # 降低重力以在整个挖掘窗口保持悬空和准星高度。
    gravity = "generic.gravity" if ctx.server.launch_spec["mcVersion"] == "1.21.1" else "gravity"

    try:
        for ground in (True, False):
            if not ground:
                ctx.set_block(floor, "air")
                ctx.wait_ticks(4)
            for enabled in (False, True):
                # 每次使用新假人，避免上一次破坏方块的冷却影响计时。
                bot = f"textmine{int(ground)}{int(enabled)}"
                ctx.spawn_fake_player(bot, feet)
                if not ground:
                    ctx.rcon_expect_success(f"attribute {bot} minecraft:{gravity} base set 0.004")
                    ctx.rcon_expect_success(f"tp {bot} {feet.x + 0.5} {feet.y} {feet.z + 0.5} 0 0")
                    ctx.wait_ticks(3)
                    ctx.rcon_expect_success(f"attribute {bot} minecraft:{gravity} base set 0")
                ctx.set_carpet_rule("disableAirborneMiningPenalty", str(enabled).lower(), "false")
                state = f"execute if entity @a[name={bot},nbt={{OnGround:{int(ground)}b}}]"
                ctx.rcon_expect_success(state)
                ctx.set_block(target, "dirt")
                ctx.assert_block(target, "dirt")
                start = ctx.gametime()
                ctx.rcon_expect_success(f"player {bot} attack continuous")
                while ctx.gametime() - start < 95 and ctx.check_block(target, "dirt"):
                    ctx.wait_ticks(1)
                elapsed = ctx.gametime() - start
                ctx.rcon(f"player {bot} stop")
                ctx.assert_block(target, "air")
                ctx.rcon_expect_success(state)
                # 徒手泥土硬度 0.5，空中原版速度为 1/5。轮询与起止命令允许 3 gt 偏差。
                expected = 15 if ground or enabled else 75
                note = f"ground={ground}, enabled={enabled}, {elapsed} gt (预期 {expected} gt)"
                print(note, flush=True)
                assert_equal(abs(elapsed - expected) <= 3, True, note=note)
                ctx.kill_fake_player(bot)
    finally:
        ctx.rcon(f"kill @e[type=item,x={target.x},y={target.y},z={target.z},distance=..20]")


@SUITE.case("MINING-AND-TEXT-02", title="命令包字符检查与回车边界", requires_client=True)
def test_commands(ctx: TestContext) -> None:
    for enabled in (False, True):
        ctx.set_carpet_rule(TEXT, str(enabled).lower(), "false")
        name = "TextOn" if enabled else "TextOff"
        player = ctx.connect_player(name, op=True)
        try:
            for value in ("合法 A~", "A§aB", "A\rB"):
                rejected = "\r" in value or ("§" in value and not enabled)
                player.send_command(f'data modify storage mining_and_text:test text set value "{value}"')
                for _ in range(40):
                    if not player.connected or ctx.exec_result("data get storage mining_and_text:test text").success:
                        break
                    ctx.wait_ticks(1)
                if rejected:
                    assert_equal(player.connected, False, note=repr(value))
                    assert_contains(player.disconnect_reason, "illegal_characters")
                    assert_equal(ctx.exec_result("data get storage mining_and_text:test text").success, 0)
                    if value == "A§aB":
                        # 关闭规则时分节符已触发断连，另建连接验证 CR。
                        player = ctx.connect_player("TextOffCR", op=True)
                    continue
                ctx.rcon_expect_success(f'execute if data storage mining_and_text:test {{text:"{value}"}}')
                ctx.rcon_expect_success("data remove storage mining_and_text:test text")
        finally:
            ctx.rcon("data remove storage mining_and_text:test text")


# 公共桥接只发送命令，复用其锁定依赖，单独模拟非 OP 玩家右键并提交告示牌。
_SIGN_CLIENT = r"""
const [version, port, username, x, y, z] = process.argv.slice(1);
const location = {x:+x, y:+y, z:+z};
const mc = require('minecraft-protocol');
const data = require('minecraft-data')(version);
const protoVersion = mc.supportedVersions.includes(version) ? version : (data?.version?.minecraftVersion || version);
const customPackets = protoVersion === '1.21.1' && data ? {
  [data.version.majorVersion]: {
    play: { toClient: { types: { packet_declare_recipes: 'restBuffer' } } }
  }
} : undefined;
const c = mc.createClient({
  host:'127.0.0.1', port:+port, username, version: protoVersion, auth:'offline', customPackets
});
c.on('ping', p => c.write('pong', {id:p.id}));
c.on('position', p => {
  c.write('teleport_confirm', {teleportId:p.teleportId});
  if (p.x === +x + 0.5 && p.z === +z + 2.5) {
    if (require('minecraft-data')(version).protocol.play.toServer.types.packet_player_loaded)
      c.write('player_loaded', {});
    c.write('block_place', {location, hand:0, direction:3, cursorX:0.5, cursorY:0.5,
      cursorZ:0.5, insideBlock:false, worldBorderHit:false, sequence:1});
  }
});
c.once('open_sign_entity', p => {
  c.write('update_sign', {location:p.location, isFrontText:p.isFrontText,
    text1:'Text', text2:'A§aB', text3:'§z', text4:''});
});
c.on('error', e => { console.error(e); process.exit(1); });
process.stdin.once('data', () => { c.end(); process.exit(0); });
"""


@SUITE.case("MINING-AND-TEXT-03", title="告示牌更新保留合法文本与非格式码，按开关过滤格式码", requires_client=True)
def test_sign(ctx: TestContext) -> None:
    version = ctx.server.launch_spec["mcVersion"]
    for enabled in (False, True):
        ctx.set_carpet_rule(TEXT, str(enabled).lower(), "false")
        pos = ctx.alloc_pos(dy=5)
        ctx.set_block(pos.offset(dy=-1), "stone")
        ctx.set_block(pos, "oak_sign[rotation=0]")
        ctx.set_block(pos.offset(dy=-1, dz=2), "stone")
        name = "TextSignOn" if enabled else "TextSignOff"
        args = ["node", "-e", _SIGN_CLIENT, version, str(ctx.server.mc_port), name, *pos.xyz.split()]
        with subprocess.Popen(args, cwd=ctx.server.run_dir.parent / "node-deps",
                              stdin=subprocess.PIPE) as client:
            try:
                for _ in range(200):
                    if client.poll() is not None:
                        raise RuntimeError(f"告示牌客户端退出 {client.returncode}")
                    if ctx.exec_result(f"execute if entity {name}").success:
                        break
                    ctx.wait_ticks(1)
                else:
                    raise TimeoutError(f"等待告示牌客户端 {name} 登录超时")
                ctx.rcon_expect_success(f"tp {name} {pos.x + 0.5} {pos.y} {pos.z + 2.5} 180 0")
                path = f"block {pos.xyz} front_text.messages"
                for _ in range(60):
                    if "Text" in ctx.rcon(f"data get {path}[0]"):
                        break
                    ctx.wait_ticks(1)
                for index, line in enumerate(("Text", "A§aB" if enabled else "AB", "§z")):
                    if tuple(map(int, version.split("."))) < (1, 21, 5):
                        line = json.dumps(line, ensure_ascii=False)
                    # 逐行比较原始 NBT，避免 RCON 反馈清除格式码或列表匹配忽略顺序。
                    ctx.rcon_expect_success(f"data modify storage mining_and_text:test line set from {path}[{index}]")
                    ctx.rcon_expect_success(f"execute if data storage mining_and_text:test {{line:'{line}'}}")
            finally:
                try:
                    client.communicate(b"quit", timeout=5)
                except subprocess.TimeoutExpired:
                    client.kill()
                    raise
                finally:
                    ctx.rcon("data remove storage mining_and_text:test line")
