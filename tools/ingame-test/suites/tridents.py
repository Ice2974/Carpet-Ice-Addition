"""三叉戟穿刺、消失与强化，适用于 settings.json 全部登记版本。

bedrockImpalingPort → TRIDENTS-01 水中铁傀儡与干燥美西螈互换穿刺资格，TRIDENTS-02 雨中与遮雨对照。
enhancedTrident → TRIDENTS-03 同段多目标、墙体和已命中限制，TRIDENTS-04 插地再落，TRIDENTS-05 活塞推移。
betterTridentDespawnCondition → TRIDENTS-06 原版寿命与连续静止 1199/1200 刻、位移重计。
三规则组合 → TRIDENTS-07 同一支穿刺戟在寿命阈值留存，脱离支撑后命中水中目标。
人工步骤（可选）：维护者用原版客户端旁观投掷与活塞场景，核对受击动画与服务端扣血一致。
"""

import json
from contextlib import contextmanager

from harness.assertions import BlockPos, assert_equal
from harness.runner import SuiteRegistry, TestContext
from harness.server import RUN_OWNER_FILENAME

SUITE = SuiteRegistry("tridents", "三叉戟穿刺、静止消失与强化攻击")
IMPALING = "bedrockImpalingPort"
DESPAWN = "betterTridentDespawnCondition"
ENHANCED = "enhancedTrident"
TRIDENT = "@e[type=trident,tag=tridents,limit=1]"


@contextmanager
def _scene(ctx: TestContext, *enabled: str):
    p = ctx.alloc_pos(dy=8, dz=3)
    # 将同一区块内的子场景沿 Z 排开，留出向东扫掠 10 格的空间。
    column = p.x % 16
    p = p.offset(dx=2 - column, dz=5 * (column // 6))
    # 强加载返回时区块可能尚未开始处理实体，等探针物品实际老化再冻结。
    probe = "@e[type=item,tag=trident_probe,limit=1]"
    ctx.rcon_expect_success(f'summon item {p.xyz} {{Tags:["trident_probe"],Item:{{id:"minecraft:stone",count:1}}}}')
    try:
        for _ in range(60):
            ctx.wait_ticks(2)
            age = ctx.exec_result(f"data get entity {probe} Age")
            if age.success and age.result > 0:
                break
        else:
            assert_equal((age.success, age.result > 0), (1, True), note="强加载区块未开始处理实体")
    finally:
        ctx.rcon(f"kill {probe}")
    for rule in (IMPALING, DESPAWN, ENHANCED):
        ctx.set_carpet_rule(rule, str(rule in enabled).lower(), "false")
    with ctx.frozen_ticks():
        try:
            yield p
        finally:
            # 在解冻前移除穿刺对照的单格水源，避免水流扩散。
            if ctx.check_block(p.offset(2), "water"):
                ctx.set_block(p.offset(2), "air")
            ctx.rcon("kill @e[tag=tridents]")
            ctx.rcon(f"execute positioned {p.xyz} run kill @e[type=item,distance=..14]")


def _target(ctx, p: BlockPos, tag="near", kind="iron_golem", wet=False):
    if wet:
        ctx.set_block(p, "water")
        ctx.assert_block(p, "water")
    ctx.rcon_expect_success(
        f'summon {kind} {p.x + .5} {p.y} {p.z + .5} '
        f'{{Tags:["tridents","{tag}"],NoAI:1b,NoGravity:1b,Silent:1b,PersistenceRequired:1b}}'
    )
    _health(ctx, tag, 14 if kind == "axolotl" else 100)


def _health(ctx, tag, expected):
    ctx.rcon_expect_success(
        f"data get entity @e[tag=tridents,tag={tag},limit=1] Health 100",
        expected_result=int(expected * 100),
    )


def _throw(ctx, p, *, impaling=0, motion="3d,0d,0d", extra="", gravity=False):
    item = 'id:"minecraft:trident",count:1'
    if impaling:
        # 1.21.5 起附魔等级表不再嵌套在 levels 下。
        version = json.loads((ctx.server.run_dir / RUN_OWNER_FILENAME).read_text("utf-8"))["mc_version"]
        levels = f'{{"minecraft:impaling":{impaling}}}'
        if version in ("1.21.1", "1.21.3", "1.21.4"):
            levels = f"{{levels:{levels}}}"
        item += f',components:{{"minecraft:enchantments":{levels}}}'
    ctx.rcon_expect_success(
        f'summon trident {p.x + .5} {p.y + .25} {p.z + .5} '
        f'{{Tags:["tridents"],Motion:[{motion}],NoGravity:{int(not gravity)}b,{extra}item:{{{item}}}}}'
    )
    ctx.rcon_expect_success("execute if entity @e[type=trident,tag=tridents]", expected_result=1)


@SUITE.case("TRIDENTS-01", title="穿刺 II 按湿润替代生物类型，无附魔不加伤")
def test_water(ctx):
    for enabled, kind, wet, level, remaining in (
        (False, "iron_golem", True, 2, 92),
        (True, "iron_golem", True, 2, 87),
        (True, "iron_golem", False, 2, 92),
        (True, "iron_golem", True, 0, 92),
        (False, "axolotl", False, 2, 1),
        (True, "axolotl", False, 2, 6),
    ):
        with _scene(ctx, *([IMPALING] if enabled else [])) as p:
            target = p.offset(2)
            _target(ctx, target, kind=kind, wet=wet)
            ctx.step_ticks(1)
            _throw(ctx, p, impaling=level)
            ctx.step_ticks(1)
            _health(ctx, "near", remaining)


@SUITE.case("TRIDENTS-02", title="穿刺 I 仅对露天淋雨目标增加 2.5 点伤害")
def test_rain(ctx):
    try:
        ctx.rcon_expect_success("weather rain 60s")
        ctx.wait_ticks(110)
        for enabled, roof, remaining in ((False, False, 92), (True, False, 89.5), (True, True, 92)):
            with _scene(ctx, *([IMPALING] if enabled else [])) as p:
                if roof:
                    ctx.set_block(p.offset(2, 4), "stone")
                _target(ctx, p.offset(2))
                _throw(ctx, p, impaling=1)
                ctx.step_ticks(1)
                _health(ctx, "near", remaining)
    finally:
        ctx.rcon("weather clear")
        ctx.wait_ticks(110)


@SUITE.case("TRIDENTS-03", title="单刻扫掠命中前两者，墙后和已消费的攻击轮不造成伤害")
def test_sweep(ctx):
    for enabled, spent in ((False, False), (True, False), (True, True)):
        with _scene(ctx, *([ENHANCED] if enabled else [])) as p:
            _target(ctx, p.offset(2))
            _target(ctx, p.offset(5), "far")
            _target(ctx, p.offset(9), "behind")
            ctx.set_block(p.offset(7), "stone")
            ctx.assert_block(p.offset(7), "stone")
            _throw(ctx, p, motion="10d,0d,0d", extra="DealtDamage:1b," if spent else "")
            ctx.step_ticks(1)
            _health(ctx, "near", 100 if spent else 92)
            _health(ctx, "far", 92 if enabled and not spent else 100)
            _health(ctx, "behind", 100)


def _embed(ctx, p, life=1199, impaling=0):
    ctx.set_block(p, "stone")
    ctx.assert_block(p, "stone")
    _throw(ctx, p, motion="0d,0d,0d", gravity=True, impaling=impaling,
           extra=f'inGround:1b,inBlockState:{{Name:"minecraft:stone"}},life:{life}s,DealtDamage:1b,')


def _check_ground(ctx, life):
    ctx.rcon_expect_success(f"data get entity {TRIDENT} inGround", expected_result=1)
    ctx.rcon_expect_success(f"data get entity {TRIDENT} life", expected_result=life)


@SUITE.case("TRIDENTS-04", title="已命中三叉戟插地静止不伤人，失去支撑后重新攻击")
def test_falling(ctx):
    for enabled in (False, True):
        with _scene(ctx, *([ENHANCED] if enabled else [])) as p:
            _target(ctx, p.offset(dy=-5))
            _embed(ctx, p, life=0)
            ctx.step_ticks(8)
            _check_ground(ctx, 8)
            _health(ctx, "near", 100)
            ctx.set_block(p, "air")
            ctx.step_ticks(18)
            _health(ctx, "near", 92 if enabled else 100)
            y = ctx.rcon_expect_success(f"data get entity {TRIDENT} Pos[1]").result
            assert_equal(y < p.y - 1, True, note=f"撤去支撑后应下落，实际 y={y}")


@SUITE.case("TRIDENTS-05", title="活塞推动已命中三叉戟，仅开启强化时重新造成伤害")
def test_piston(ctx):
    for enabled in (False, True):
        with _scene(ctx, *([ENHANCED] if enabled else [])) as p:
            ctx.set_block(p, "piston[facing=east]")
            _target(ctx, p.offset(2))
            _throw(ctx, p.offset(1), motion="0d,0d,0d", extra="DealtDamage:1b,")
            ctx.step_ticks(2)
            _health(ctx, "near", 100)
            ctx.set_block(p.offset(dy=-1), "redstone_block")
            ctx.step_ticks(4)
            ctx.assert_block(p, "piston[extended=true]")
            x = ctx.rcon_expect_success(f"data get entity {TRIDENT} Pos[0] 100").result
            assert_equal(x > (p.x + 1.5) * 100, True, note=f"活塞实际推动，x={x / 100}")
            _health(ctx, "near", 92 if enabled else 100)


def _gone(ctx):
    ctx.rcon_expect_success("execute unless entity @e[type=trident,tag=tridents]")


@SUITE.case("TRIDENTS-06", title="原版 life 到期与位移后连续静止 1199/1200 刻")
def test_despawn(ctx):
    with _scene(ctx) as p:
        _embed(ctx, p, life=1198)
        ctx.step_ticks(1)
        _check_ground(ctx, 1199)
        ctx.step_ticks(1)
        _gone(ctx)

    with _scene(ctx, DESPAWN) as p:
        _embed(ctx, p, life=1198)
        ctx.step_ticks(2)
        _check_ground(ctx, 1200)
        # 在同一实心方块内移动，保持插地且原版寿命已经到期。
        ctx.rcon_expect_success(f"tp {TRIDENT} {p.x + .75} {p.y + .25} {p.z + .5}")
        ctx.rcon_expect_success(f"data get entity {TRIDENT} Pos[0] 4", expected_result=p.x * 4 + 3)
        try:
            ctx.rcon_expect_success("tick rate 200")
            ctx.step_ticks(1199, timeout=90)
            _check_ground(ctx, 1200)
            ctx.step_ticks(1)
            _gone(ctx)
        finally:
            ctx.rcon("tick rate 20")


@SUITE.case("TRIDENTS-07", title="三规则组合：到期留存、脱离支撑后重新命中水中目标")
def test_combined(ctx):
    for rules, remaining in (
        ((DESPAWN, IMPALING), 100),
        ((DESPAWN, ENHANCED), 92),
        ((DESPAWN, ENHANCED, IMPALING), 87),
    ):
        _drop_into_water(ctx, rules, remaining)


def _drop_into_water(ctx, rules, remaining):
    with _scene(ctx, *rules) as p:
        target = p.offset(dy=-5)
        ctx.fill(target.offset(-2, -1, -2), target.offset(2, -1, 2), "stone")
        ctx.fill(target.offset(-2, 0, -2), target.offset(2, 0, 2), "glass")
        ctx.fill(target.offset(-1, 0, -1), target.offset(1, 0, 1), "water")
        _target(ctx, target)
        _embed(ctx, p, impaling=2)
        ctx.step_ticks(8)
        _check_ground(ctx, 1200)
        _health(ctx, "near", 100)
        ctx.assert_block(target, "water")
        ctx.set_block(p, "air")
        ctx.step_ticks(18)
        _health(ctx, "near", remaining)
