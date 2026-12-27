"""下界门管理（commandNetherPortalCreationController）。

适用于 settings.json 全部登记版本（1.21.1 使用 DimensionTransition，其余使用
TeleportTransition）。NETHER-PORTAL-CONTROL-03 需要对应版本的客户端协议支持。
NETHER-PORTAL-CONTROL-01 模式与双名单：返回值、列表顺序、幂等和存档一致。
NETHER-PORTAL-CONTROL-02 非法输入：区分资源名错误和未注册实体，不改变名单。
NETHER-PORTAL-CONTROL-03 权限：在线玩家收到拒绝或成功反馈，只有获准操作落盘。
NETHER-PORTAL-CONTROL-04 新门：空地上按模式和成员关系生成出口，或实体留在入口。
NETHER-PORTAL-CONTROL-05 旧门：限制建门时点火和复用已有出口仍成功。
NETHER-PORTAL-CONTROL-06 重启：双名单和模式重载后仍决定实际传送。
MANUAL 用户可用原版图形客户端在隔离服切换权限，检查命令补全和反馈排版。
"""

from contextlib import contextmanager

from harness.assertions import BlockPos, assert_contains, assert_equal
from harness.runner import SuiteRegistry, TestContext

SUITE = SuiteRegistry(name="nether_portal_control", description="下界门创建控制、权限与跨维度传送",
                      manual_only_notes=["用户使用原版图形客户端核对命令补全和反馈排版。"])
CMD = "netherPortalCreationController"
RULE = "commandNetherPortalCreationController"
CONFIG = "carpet-ice-addition/nether_portal_creation_controller.json"
NETHER = "minecraft:the_nether"
WORLD = "minecraft:overworld"


def _command(ctx, args, result=1):
    return ctx.rcon_expect_success(f"{CMD} {args}", expected_result=result).feedback


@contextmanager
def _defaults(ctx):
    try:
        _command(ctx, "mode vanilla", 0)
        for name in ("whitelist", "blacklist"):
            _command(ctx, name, 0)
        yield
    finally:
        ctx.rcon(f"carpet {RULE} ops")
        for args in ("mode vanilla", "whitelist clear", "blacklist clear"):
            ctx.rcon_expect_success(f"{CMD} {args}")


def _state(ctx, mode, whitelist=(), blacklist=()):
    expected = {"mode": mode}
    for name, entries in (("whitelist", whitelist), ("blacklist", blacklist)):
        ids = [f"minecraft:{entry}" for entry in entries]
        expected[name] = ids
        message = f"Current {name} ({len(ids)}): {', '.join(ids) or 'none'}"
        for suffix in ("", " list"):
            assert_equal(_command(ctx, name + suffix, len(ids)), message, channel="feedback")
    assert_equal(ctx.read_world_json(CONFIG), expected, channel="disk_state")


@SUITE.case("NETHER-PORTAL-CONTROL-01", title="模式切换、名单增删清空、顺序及重复操作")
def test_lists(ctx: TestContext):
    ctx.set_carpet_rule("language", "en_us", "none")
    with _defaults(ctx):
        for name in ("whitelist", "blacklist"):
            _command(ctx, f"mode {name}")
            _command(ctx, f"mode {name}", 0)
            _state(ctx, name)
            _command(ctx, f"{name} add player")
            _command(ctx, f"{name} add minecraft:player", 0)
            _command(ctx, f"{name} add minecraft:cow")
            _state(ctx, name, **{name: ("player", "cow")})
            _command(ctx, f"{name} remove cow")
            _command(ctx, f"{name} remove minecraft:cow", 0)
            _state(ctx, name, **{name: ("player",)})
            _command(ctx, f"{name} clear")
            _command(ctx, f"{name} clear", 0)
            _state(ctx, name)
        _command(ctx, "mode vanilla")
        _state(ctx, "vanilla")


@SUITE.case("NETHER-PORTAL-CONTROL-02", title="拒绝选择器、标签、非法资源名与未注册实体")
def test_ids(ctx: TestContext):
    ctx.set_carpet_rule("language", "en_us", "none")
    with _defaults(ctx):
        _command(ctx, "whitelist add pig")
        _command(ctx, "blacklist add cow")
        for name in ("whitelist", "blacklist"):
            for op in ("add", "remove"):
                for raw in ("@e", "#minecraft:animals", "Bad:ID", "minecraft:", "nether_portal_control:missing"):
                    error = (f"Entity type {raw} does not exist" if raw == "nether_portal_control:missing"
                             else f"Invalid resource id: {raw}")
                    outcome = ctx.exec_result(f"{CMD} {name} {op} {raw}")
                    assert_equal((outcome.success, outcome.result), (0, 0), channel="brigadier")
                    assert_contains(outcome.feedback, error, channel="feedback")
                _state(ctx, "vanilla", ("pig",), ("cow",))


@SUITE.case("NETHER-PORTAL-CONTROL-03", title="在线 OP 和非 OP 动态权限与实际写入", requires_client=True)
def test_permissions(ctx: TestContext):
    ctx.set_carpet_rule("language", "en_us", "none")
    with _defaults(ctx):
        guest = ctx.connect_player("PortalGuest")
        admin = ctx.connect_player("PortalAdmin", op=True)

        def change(player, mode, allowed):
            mark = player.mark()
            player.send_command(f"{CMD} mode {mode}")
            ctx.sync_player(player, extra_ticks=3)
            if allowed:
                msg = player.expect_single_chat_since(mark)
                msg.assert_no_untranslated_keys()
                assert_equal(msg.plain, f"Set nether portal creation controller mode to {mode}")
            else:
                text = " ".join(m.plain for m in player.messages_since(mark))
                markers = ("command.unknown.command", "Unknown or incomplete command",
                           "Unknown command", "You do not have permission", "permissions.requires")
                assert_equal(any(marker in text for marker in markers), True, channel="player_chat", note=text)

        change(admin, "blacklist", True)
        change(guest, "whitelist", False)
        _state(ctx, "blacklist")
        for level in ("true", "0"):
            ctx.set_carpet_rule(RULE, level, "ops")
            change(guest, "whitelist", True)
            _state(ctx, "whitelist")
            ctx.set_carpet_rule(RULE, "false" if level == "true" else "1", "ops")
            change(guest, "vanilla", False)
            if level == "true":
                change(admin, "vanilla", False)
            ctx.set_carpet_rule(RULE, "ops", "ops")
            _state(ctx, "whitelist")
            change(admin, "blacklist", True)
            _state(ctx, "blacklist")


def _ignite(ctx, x, y, z, dim):
    ctx.fill(BlockPos(x - 1, y - 1, z), BlockPos(x + 2, y + 3, z), "obsidian", dim)
    ctx.fill(BlockPos(x, y, z), BlockPos(x + 1, y + 2, z), "air", dim)
    ctx.set_block(BlockPos(x, y, z), "fire", dim)
    ctx.assert_block(BlockPos(x, y, z), "nether_portal[axis=x]", dim)


class Crossing:
    """在下界基岩顶上点火，对应主世界超平坦地面。每次探测只用新实体。"""

    def __init__(self, ctx):
        self.ctx = ctx
        self.x = ctx.alloc_pos(dx=1, ensure_loaded=False).x
        ctx.ensure_chunk_loaded(BlockPos(self.x, 150, 1), NETHER)
        self.target = self.x * 8 + 4
        # 包含建门搜索半径、框架和用于整区比较的上方空气层。
        for dx in (-16, 0, 16):
            for dz in (-16, 0, 16):
                ctx.forceload_add(BlockPos(self.target + dx, 64, 12 + dz))
        lo = BlockPos(self.target - 20, 64, -8)
        hi = BlockPos(self.target + 19, 70, 31)
        self.area = f"{lo.xyz} {hi.xyz}"
        ctx.track_region(lo, hi)
        for _ in range(40):
            if ctx.check_block(lo, "air") and ctx.check_block(hi, "air"):
                break
            ctx.wait_ticks(2)
        self.empty()
        ctx.fill(BlockPos(self.target - 20, 64, -8), BlockPos(self.target + 19, 64, 31), "stone")
        self.area = f"{self.target - 20} 65 -8 {hi.xyz}"
        _ignite(ctx, self.x, 150, 1, NETHER)

    def empty(self):
        self.ctx.rcon_expect_success(f"execute if blocks {self.area} {self.target - 20} 80 -8 all")

    def check_exit(self):
        # 直接替换首块会触发整门消失，改用过滤复制统计原区域的门块。
        ctx = self.ctx
        start = BlockPos(self.target - 20, 96, -8)
        end = BlockPos(self.target + 19, 102, 31)
        ctx.track_region(start, end)
        ctx.rcon_expect_success(f"clone {self.area} {start.xyz} filtered nether_portal", expected_result=6)
        ctx.rcon(f"fill {start.xyz} {end.xyz} air")

    def probe(self, allowed, *, old=False, entity="pig"):
        ctx = self.ctx
        if not old:
            self.empty()
        selector = f"@e[type={entity},tag=nether_portal_control,distance=..5]"
        source = f"execute in {NETHER} positioned {self.x}.5 150 1.5"
        # 旧门偏离默认出口 10 格，避免误将另建的新门判作复用。
        exit_x = self.target + 10 if old else self.target
        dest = f"execute in {WORLD} positioned {exit_x} 65 12"
        try:
            ctx.rcon_expect_success(
                f'{source} run summon {entity} ~ ~4 ~ '
                '{Tags:["nether_portal_control"],NoAI:1b,PersistenceRequired:1b,DeathLootTable:"minecraft:empty",'
                'death_loot_table:"minecraft:empty"}'
            )
            # 区块可放方块时，实体未必已可查询。先在门框顶部确认实体就绪。
            ready = f"{source} positioned ~ ~4 ~ if entity @e[type={entity},tag=nether_portal_control,distance=..0.5]"
            for _ in range(40):
                ctx.wait_ticks(2)
                if ctx.exec_result(ready).success:
                    break
            ctx.rcon_expect_success(ready, expected_result=1)
            # 1.21.1 仅在实体发生位移时调用 checkInsideBlocks，且 NoAI 会跳过重力与 travel；
            # 传送前施加最高级缓慢防止走离门格，再解除 NoAI 使其自然下落 0.1 格触发进门判定。
            ctx.rcon_expect_success(f"{source} run effect give {selector} slowness infinite 255 true")
            ctx.rcon_expect_success(f"{source} run tp {selector} ~ ~0.1 ~", expected_result=1)
            ctx.rcon_expect_success(f"{source} run data merge entity @e[type={entity},tag=nether_portal_control,distance=..5,limit=1] {{NoAI:0b}}")
            ctx.wait_ticks(10)
            if allowed:
                ctx.rcon_expect_success(f"{dest} if entity {selector}", expected_result=1)
                ctx.rcon_expect_success(f"{dest} at {selector} if block ~ ~ ~ nether_portal")
                self.check_exit()
                if old:
                    ctx.assert_block(BlockPos(exit_x, 65, 12), "nether_portal[axis=x]")
                else:
                    ctx.rcon(f"fill {self.area} air")
                    ctx.rcon(f"fill {self.target - 20} 64 -8 {self.target + 19} 64 31 stone replace obsidian")
                    self.empty()
            else:
                ctx.rcon_expect_success(f"{source} if entity {selector}", expected_result=1)
                ctx.rcon_expect_success(f"{source} at {selector} if block ~ ~ ~ nether_portal")
                self.empty()
        finally:
            for dim in (NETHER, WORLD):
                # 先移出门区，避免死亡掉落物穿门并抢先创建出口。
                ctx.rcon(f"execute in {dim} as @e[tag=nether_portal_control,distance=0..] at @s run tp @s ~ ~10 ~6")
                ctx.rcon(f"execute in {dim} run kill @e[tag=nether_portal_control,distance=0..]")


@SUITE.case("NETHER-PORTAL-CONTROL-04", title="新门：原版、空名单、命中与未命中")
def test_creation(ctx: TestContext):
    with _defaults(ctx):
        gate = Crossing(ctx)
        gate.probe(True)
        _command(ctx, "mode whitelist")
        # 禁用管理命令不应解除已配置的建门限制。
        ctx.set_carpet_rule(RULE, "false", "ops")
        gate.probe(False)
        ctx.set_carpet_rule(RULE, "ops", "ops")
        gate.probe(False)
        _command(ctx, "whitelist add pig")
        gate.probe(False, entity="cow")
        gate.probe(True)
        _command(ctx, "mode blacklist")
        gate.probe(True)
        _command(ctx, "blacklist add pig")
        gate.probe(False)
        gate.probe(True, entity="cow")
        _command(ctx, "mode vanilla")
        gate.probe(True)


@SUITE.case("NETHER-PORTAL-CONTROL-05", title="旧门：空白名单与命中黑名单仍能到达点燃的出口")
def test_existing(ctx: TestContext):
    with _defaults(ctx):
        _command(ctx, "mode whitelist")
        gate = Crossing(ctx)
        gate.probe(False)
        _ignite(ctx, gate.target + 10, 65, 12, WORLD)
        gate.probe(True, old=True)
        _command(ctx, "blacklist add pig")
        _command(ctx, "mode blacklist")
        gate.probe(True, old=True)
        _command(ctx, "mode vanilla")
        gate.probe(True, old=True)


@SUITE.case("NETHER-PORTAL-CONTROL-06", title="重启后名单、模式与建门行为保持一致")
def test_restart(ctx: TestContext):
    with _defaults(ctx):
        _command(ctx, "whitelist add cow")
        _command(ctx, "blacklist add pig")
        _command(ctx, "mode whitelist")
        _command(ctx, "blacklist add cow")
        for restart in (False, True):
            if restart:
                ctx.restart_server()
            ctx.set_carpet_rule("language", "en_us", "none")
            _state(ctx, "whitelist", ("cow",), ("pig", "cow"))
            _command(ctx, "mode whitelist", 0)
            gate = Crossing(ctx)
            gate.probe(False)
            gate.probe(True, entity="cow")
        _command(ctx, "mode blacklist")
        gate.probe(False)
        gate.probe(False, entity="cow")
        _command(ctx, "blacklist remove cow")
        gate.probe(True, entity="cow")
