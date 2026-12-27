"""监守者与幻翼，以下用例适用于 settings.json 全部登记版本。

meekWarden → WARDEN-AND-PHANTOMS-01 → 玩家仇恨、攻击目标与受伤，切换后遗忘，非玩家仍受攻击。
sonicBoomDropsEchoShards → WARDEN-AND-PHANTOMS-01、WARDEN-AND-PHANTOMS-02、WARDEN-AND-PHANTOMS-04 → 玩家死亡不掉落，直接音波击杀牛掉落一个，其他来源与死因无掉落。
phantomSpawnWarning → WARDEN-AND-PHANTOMS-03 → 失眠阈值、夜间窗口、全员广播和同夜去重。
人工验收：用两个原版客户端观察预警文字排版及监守者追击、攻击动画。
"""

import hashlib
import json
import uuid
from contextlib import contextmanager

from harness.assertions import assert_equal
from harness.runner import SuiteRegistry, TestContext

SUITE = SuiteRegistry("warden_and_phantoms", "监守者与幻翼", manual_only_notes=[__doc__.strip().splitlines()[-1]])
WARDEN = "@e[type=warden,tag=warden_and_phantoms,limit=1]"
COW = "@e[type=cow,tag=warden_and_phantoms,limit=1]"


def summon_fighter(ctx, pos):
    # 自定义 NBT 召唤时补齐掘地冷却，否则掘地活动会优先于战斗。
    data = '{Tags:["warden_and_phantoms"],Brain:{memories:{"minecraft:dig_cooldown":{value:{},ttl:1200L}}}}'
    ctx.rcon_expect_success(f"summon warden {pos.xyz} {data}")
    ctx.step_ticks(10)


@contextmanager
def arena(ctx):
    pos = ctx.alloc_pos(dx=6, dz=6)
    regen = "natural_health_regeneration"
    if not ctx.exec_result(f"gamerule {regen}").success:
        regen = "naturalRegeneration"
    try:
        ctx.rcon_expect_success("difficulty easy")
        ctx.rcon_expect_success("tick rate 100")
        ctx.rcon_expect_success(f"gamerule {regen} false")
        # 让新强加载区块进入实体刻并可查询实体的状态后再冻结。
        probe = f"@e[type=item,tag=night_probe,x={pos.x},y={pos.y},z={pos.z},distance=..6,limit=1]"
        ctx.rcon_expect_success(
            f'summon item {pos.xyz} {{Tags:["night_probe"],NoGravity:1b,Item:{{id:"minecraft:stone",count:1}}}}'
        )
        try:
            for _ in range(80):
                age = ctx.exec_result(f"data get entity {probe} Age")
                if age.success and age.result > 0:
                    break
                ctx.wait_ticks(2)
            assert_equal(age.success and age.result > 0, True, note="强加载区块未进入实体刻阶段")
        finally:
            ctx.rcon("kill @e[tag=night_probe]")
        yield pos
    finally:
        ctx.rcon("tick rate 20")
        ctx.rcon(f"gamerule {regen} true")
        ctx.rcon("kill @e[tag=warden_and_phantoms]")
        ctx.rcon(f"execute positioned {pos.xyz} run kill @e[type=item,distance=..10]")
        ctx.rcon("difficulty peaceful")


def health(ctx, target):
    return ctx.rcon_expect_success(f"data get entity {target} Health").result


@SUITE.case("WARDEN-AND-PHANTOMS-01", title="玩家仇恨与攻击目标的建立、清除和非玩家对照", requires_client=True)
def meek(ctx: TestContext):
    name = "NightTarget"
    ctx.connect_player(name)
    with arena(ctx) as pos:
        ctx.rcon_expect_success(f"tp {name} {pos.xyz}")
        ctx.rcon_expect_success(f"gamemode survival {name}")
        ctx.rcon_expect_success(f"effect give {name} resistance infinite 3 true")
        ctx.wait_ticks(65)
        assert_equal(health(ctx, name), 20)
        with ctx.frozen_ticks():
            ctx.set_carpet_rule("meekWarden", "false", "false")
            summon_fighter(ctx, pos.offset(dx=1))
            hit = f"damage {WARDEN} 1 player_attack by {name}"
            ctx.rcon_expect_success(hit)
            ctx.step_ticks(40)

            ctx.rcon_expect_success(f"execute as {WARDEN} on target if entity @s[name={name}]")
            assert_equal(health(ctx, name) < 20, True, note="关闭时监守者反击")
            ctx.rcon_expect_success(f"data get entity {WARDEN} anger.suspects[0].anger")

            ctx.set_carpet_rule("meekWarden", "true", "false")
            ctx.step_ticks(22)
            ctx.rcon_expect_success(f"execute unless data entity {WARDEN} anger.suspects[0]")
            assert_equal(ctx.exec_result(f"execute as {WARDEN} on target if entity @s").success, 0)
            ctx.rcon_expect_success(f"tp {name} {pos.xyz}")
            ctx.rcon_expect_success(f"effect give {name} instant_health 1 5")
            ctx.step_ticks(2)
            ctx.rcon_expect_success(hit)
            ctx.step_ticks(40)
            assert_equal(health(ctx, name), 20)
            ctx.rcon_expect_success(f"execute unless data entity {WARDEN} anger.suspects[0]")
            assert_equal(ctx.exec_result(f"execute as {WARDEN} on target if entity @s").success, 0)
            golem = "@e[type=iron_golem,tag=warden_and_phantoms,limit=1]"
            ctx.rcon_expect_success(f'summon iron_golem {pos.xyz} {{Tags:["warden_and_phantoms"],NoAI:1b}}')
            ctx.rcon_expect_success(f"damage {WARDEN} 1 mob_attack by {golem}")
            ctx.step_ticks(40)
            assert_equal(health(ctx, golem) < 100, True, note="非玩家仍会被反击")

            ctx.set_carpet_rule("sonicBoomDropsEchoShards", "true", "false")
            ctx.rcon_expect_success(f"damage {name} 1000 sonic_boom by {WARDEN}")
            ctx.rcon_expect_success(f"execute if entity @a[name={name},nbt={{Health:0.0f}}]")
            ctx.rcon_expect_success(
                f"execute positioned {pos.xyz} unless entity "
                '@e[type=item,distance=..10,nbt={Item:{id:"minecraft:echo_shard"}}]'
            )


@SUITE.case("WARDEN-AND-PHANTOMS-02", title="音波直接击杀、非致死、其他死因和掉落开关")
def drops(ctx: TestContext):
    with arena(ctx) as pos, ctx.frozen_ticks():
        ctx.rcon_expect_success(f'summon warden {pos.xyz} {{Tags:["warden_and_phantoms"],NoAI:1b}}')
        ctx.rcon_expect_success(f'summon pig {pos.xyz} {{Tags:["warden_and_phantoms"],NoAI:1b}}')
        pig = "@e[type=pig,tag=warden_and_phantoms,limit=1]"
        shards = '@e[type=item,distance=..5,nbt={Item:{id:"minecraft:echo_shard"}}]'
        here = f"execute positioned {pos.xyz}"

        def check_shards(count):
            found = ctx.exec_result(f"{here} if entity {shards}")
            assert_equal(found.result, count, note="回响碎片实体数")
            if count:
                single = shards[:-1] + ",limit=1]"
                ctx.rcon_expect_success(f"{here} run data get entity {single} Item.count", expected_result=1)
                ctx.rcon_expect_success(f"{here} run kill {shards}")

        def kill_cow(source, expected, wound=False):
            ctx.rcon_expect_success(f'summon cow {pos.offset(dx=2).xyz} {{Tags:["warden_and_phantoms"],NoAI:1b}}')
            assert_equal(health(ctx, COW), 10)
            if wound:
                ctx.rcon_expect_success(f"damage {COW} 2 sonic_boom by {WARDEN}")
                assert_equal(health(ctx, COW), 8)
                check_shards(0)
                ctx.step_ticks(12)
            ctx.rcon_expect_success(f"damage {COW} 100 {source}")
            ctx.step_ticks(21)
            ctx.rcon_expect_success(f"execute unless entity {COW}")
            check_shards(expected)

        direct = f"sonic_boom by {WARDEN}"
        ctx.set_carpet_rule("sonicBoomDropsEchoShards", "false", "false")
        kill_cow(direct, 0)
        ctx.set_carpet_rule("sonicBoomDropsEchoShards", "true", "false")
        kill_cow(direct, 1)
        kill_cow(f"mob_attack by {WARDEN}", 0)
        kill_cow("generic", 0, wound=True)
        kill_cow(f"sonic_boom by {pig} from {WARDEN}", 0)
        kill_cow(f"sonic_boom by {WARDEN} from {pig}", 0)
        rule = "mob_drops" if ctx.exec_result("gamerule mob_drops").success else "doMobLoot"
        ctx.rcon_expect_success(f"gamerule {rule} false")
        try:
            kill_cow(direct, 0)
        finally:
            ctx.rcon_expect_success(f"gamerule {rule} true")


def stats_filename(name):
    digest = hashlib.md5(f"OfflinePlayer:{name}".encode()).digest()
    return f"{uuid.UUID(bytes=digest, version=3)}.json"


def seed_insomnia(ctx, name):
    # 离线服在首次登录时按玩家 UUID 读取统计，只在本次隔离存档中新建。
    ctx.rcon_expect_success("save-all flush")
    world = ctx.server.world_dir()
    # 新版将 stats 移到 players 下，用先登录的观察者存档确定路径及数据版本。
    filename = stats_filename("NightRested")
    stats = world / "stats"
    if not (stats / filename).is_file():
        stats = world / "players/stats"
    sample = json.loads((stats / filename).read_text(encoding="utf-8"))
    rested = sample["stats"].get("minecraft:custom", {}).get("minecraft:time_since_rest", 0)
    assert_equal(rested < 72000, True, note="观察者尚未达到失眠阈值")
    with (stats / stats_filename(name)).open("x", encoding="utf-8") as stream:
        json.dump({"stats": {"minecraft:custom": {"minecraft:time_since_rest": 72000}},
                   "DataVersion": sample["DataVersion"]}, stream)


@SUITE.case("WARDEN-AND-PHANTOMS-03", title="幻翼预警窗口、失眠受众与同夜去重", requires_client=True)
def warning(ctx: TestContext):
    observer = ctx.connect_player("NightRested")
    players = [observer]
    # 26.1 起 /time query daytime 与 day 改为时间线查询语法。
    daytime_q = "time query daytime"
    day_q = "time query day"
    if not ctx.exec_result(daytime_q).success:
        daytime_q = "time query minecraft:day"
        day_q = "time query minecraft:day repetition"
    start = ctx.rcon_expect_success(daytime_q).result
    day = ctx.rcon_expect_success(day_q).result
    rule = "spawn_phantoms" if ctx.exec_result("gamerule spawn_phantoms").success else "doInsomnia"

    def observe(night, tick, expected=False, steps=1):
        marks = []
        for player in players:
            ctx.sync_player(player, extra_ticks=0)
            marks.append(player.mark())
        ctx.rcon_expect_success(f"time set {(day + night) * 24000 + tick}")
        ctx.step_ticks(steps)
        ctx.rcon_expect_success(daytime_q, expected_result=tick + steps)
        for player, mark in zip(players, marks):
            ctx.sync_player(player, extra_ticks=0)
            note = f"第 {night} 夜 {tick}+{steps}，{player.username}"
            if expected:
                message = player.expect_single_chat_since(mark, note=note)
                message.assert_no_untranslated_keys()
                assert_equal(message.plain in ("今晚可能会生成幻翼，建议睡觉",
                                               "Phantoms may spawn tonight. You should sleep"), True, note=note)
            else:
                player.assert_no_chat_since(mark, note=note)

    try:
        ctx.rcon_expect_success("difficulty easy")
        ctx.set_carpet_rule("phantomSpawnWarning", "true", "false")
        with ctx.frozen_ticks():
            observe(1, 12999, steps=1)
        seed_insomnia(ctx, "NightAwake")
        players.append(ctx.connect_player("NightAwake"))
        with ctx.frozen_ticks():
            ctx.set_carpet_rule("phantomSpawnWarning", "false", "false")
            observe(2, 12999, steps=1)
            ctx.set_carpet_rule("phantomSpawnWarning", "true", "false")
            observe(2, 13010, steps=1)
            observe(3, 12998, steps=1)
            observe(3, 12999, True, steps=1)
            observe(3, 13001, steps=18)
            observe(4, 13020)
            observe(5, 13018, True, steps=1)
            ctx.rcon_expect_success("difficulty peaceful")
            observe(6, 12999, steps=1)
            ctx.rcon_expect_success("difficulty easy")
            ctx.rcon_expect_success(f"gamerule {rule} false")
            observe(7, 12999, steps=1)
            ctx.rcon_expect_success(f"gamerule {rule} true")
            observe(8, 12999, True, steps=1)
    finally:
        ctx.rcon("difficulty peaceful")
        ctx.rcon(f"gamerule {rule} true")
        ctx.rcon(f"time set {day * 24000 + start}")


@SUITE.case("WARDEN-AND-PHANTOMS-04", title="监守者自行释放音波击杀高处目标")
def natural_boom(ctx: TestContext):
    for enabled in ("false", "true"):
        with arena(ctx) as pos, ctx.frozen_ticks():
            ctx.set_carpet_rule("sonicBoomDropsEchoShards", enabled, "false")
            summon_fighter(ctx, pos)
            # 目标处于音波范围内且无法近战接触。只伤害监守者，牛的死亡由 AI 造成。
            ctx.rcon_expect_success(
                f'summon cow {pos.offset(dy=8).xyz} {{Tags:["warden_and_phantoms"],NoAI:1b,NoGravity:1b,Health:1f}}'
            )
            ctx.step_ticks(5)
            assert_equal(health(ctx, COW), 1)
            ctx.rcon_expect_success(f"damage {WARDEN} 1 mob_attack by {COW}")
            ctx.step_ticks(200)
            assert_equal(health(ctx, COW), 1)
            ctx.step_ticks(80)
            ctx.rcon_expect_success(f"execute unless entity {COW}")
            shards = '@e[type=item,distance=..10,nbt={Item:{id:"minecraft:echo_shard"}}]'
            ctx.rcon_expect_success(
                f"execute positioned {pos.xyz} {'if' if enabled == 'true' else 'unless'} entity {shards}",
                expected_result=1,
            )
