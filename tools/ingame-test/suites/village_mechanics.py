"""村庄机制。三个规则均适用于 settings.json 全部登记版本，无 N/A。

villagerTradingOptimization → VILLAGE-MECHANICS-01 交易、售罄与补货，VILLAGE-MECHANICS-02 工作站距离与名称。
ironGolemSpawningOptimization → VILLAGE-MECHANICS-03 工作站过滤，VILLAGE-MECHANICS-04 睡眠与恐慌召唤。
ironGolemDropsRawIron → VILLAGE-MECHANICS-05 保留铁锭、额外粗铁及死亡掉落门控。
MANUAL（用户）：同规模交易所和刷铁机分别开关规则，预热后采样 MSPT、AI 任务耗时和 POI 搜索次数，比较开关差异。
黑盒行为断言不能直接量化性能。
"""
import json
import subprocess
from contextlib import contextmanager

from harness.assertions import assert_equal
from harness.runner import SuiteRegistry, TestContext
from harness.server import RUN_OWNER_FILENAME

SUITE = SuiteRegistry(
    "village_mechanics", "村庄机制",
    manual_only_notes=[line for line in __doc__.splitlines() if line.startswith("MANUAL")],
)
TRADE = "villagerTradingOptimization"
FARM = "ironGolemSpawningOptimization"
DROP = "ironGolemDropsRawIron"
V = "@e[type=villager,tag=village_mechanics,limit=1]"


def version(ctx):
    return json.loads((ctx.server.run_dir / RUN_OWNER_FILENAME).read_text("utf-8"))["mc_version"]


def nearby(p, kind, extra=""):
    return f"@e[type={kind},x={p.x},y={p.y},z={p.z},distance=..18{extra}]"


@contextmanager
def arena(ctx):
    p = ctx.alloc_pos(dx=8, dy=42, dz=8)
    ctx.fill(p.offset(-7, -1, -7), p.offset(7, -1, 7), "stone")
    ctx.assert_block(p.offset(dy=-1), "stone")
    day_q = "time query minecraft:day" if mc(ctx) >= (26, 1) else "time query daytime"
    day = ctx.rcon_expect_success(day_q).result
    try:
        # 加速等待，以游戏刻和实体状态为准，不以耗时评判优化效果。
        ctx.rcon_expect_success("tick rate 100")
        ctx.rcon_expect_success("time set 3000")
        yield p
    finally:
        ctx.rcon("tick rate 20")
        ctx.rcon(f"time set {day}")
        ctx.rcon("kill @e[tag=village_mechanics]")
        ctx.rcon(f"kill {nearby(p, 'iron_golem')}")
        ctx.rcon(f"kill {nearby(p, 'item')}")
        ctx.rcon(f"kill {nearby(p, 'experience_orb')}")
        ctx.wait_ticks(22)


def count(ctx, selector):
    return ctx.exec_result(f"execute if entity {selector}").result


@SUITE.case("VILLAGE-MECHANICS-05", title="铁傀儡死亡额外粗铁与原版掉落门控")
def drops(ctx: TestContext):
    loot = "minecraft:mob_drops" if mc(ctx) >= (1, 21, 11) else "doMobLoot"
    with arena(ctx) as p:
        # 冻结前先确认强加载区块的实体段已就绪并可查询。
        probe = f"@e[type=item,tag=trade_probe,x={p.x},y={p.y},z={p.z},distance=..4,limit=1]"
        ctx.rcon_expect_success(
            f'summon item {p.xyz} {{Tags:["trade_probe"],NoGravity:1b,Item:{{id:"minecraft:stone",count:1}}}}'
        )
        try:
            until(ctx, lambda: (r := ctx.exec_result(f"data get entity {probe} Age")).success and r.result > 0,
                  "区块实体刻未就绪")
        finally:
            ctx.rcon("kill @e[tag=trade_probe]")
        with ctx.frozen_ticks():
            def death(kind, ingot, raw):
                items = nearby(p, "item")
                assert_equal(count(ctx, items), 0)
                ctx.rcon_expect_success(f'summon {kind} {p.xyz} {{Tags:["village_mechanics"]}}')
                # 新加载区块内的实体需进入可查询状态。
                ctx.step_ticks(2)
                ctx.rcon_expect_success(f"kill @e[type={kind},tag=village_mechanics]", expected_result=1)
                ctx.step_ticks(22)
                for name, expected in (("iron_ingot", ingot), ("raw_iron", raw)):
                    target = nearby(p, "item", f',nbt={{Item:{{id:"minecraft:{name}"}}}}')
                    assert_equal(count(ctx, target), int(expected), note=name)
                    if expected:
                        size = ctx.rcon_expect_success(
                            f"data get entity {target[:-1]},limit=1] Item.count").result
                        assert_equal(3 <= size <= 5, True, note=f"{name} 数量 {size}")
                ctx.rcon(f"kill {items}")

            ctx.set_carpet_rule(DROP, "false", "false")
            death("iron_golem", True, False)
            ctx.set_carpet_rule(DROP, "true", "false")
            for _ in range(3):
                death("iron_golem", True, True)
            death("cow", False, False)
            try:
                ctx.rcon_expect_success(f"gamerule {loot} false")
                death("iron_golem", False, False)
            finally:
                ctx.rcon_expect_success(f"gamerule {loot} true")


def villager(ctx, p, name, data=""):
    plain = name if mc(ctx) >= (1, 21, 5) else json.dumps({"text": name})
    ctx.rcon_expect_success(
        f"summon villager {p.x}.5 {p.y} {p.z}.5 "
        f"""{{Tags:["village_mechanics"],CustomName:'{plain}'{data}}}""")


def mc(ctx):
    return tuple(map(int, version(ctx).split(".")))


def until(ctx, condition, note, ticks=400):
    end = ctx.gametime() + ticks
    while not condition():
        assert_equal(ctx.gametime() < end, True, note=note)
        ctx.wait_ticks(10)


def employed(ctx):
    return count(ctx, '@e[tag=village_mechanics,nbt={VillagerData:{profession:"minecraft:farmer"}}]') == 1


def workplace(ctx, rule, name, distance):
    with arena(ctx) as p:
        far = p.offset(dx=distance)
        ctx.set_block(far, "composter")
        ctx.assert_block(far, "composter")
        for enabled, label in ((False, name), (True, name.capitalize()), (True, name)):
            ctx.set_carpet_rule(rule, str(enabled).lower(), "false")
            villager(ctx, p, label)
            if not enabled or label != name:
                until(ctx, lambda: employed(ctx), f"{label} 未认领堆肥桶")
                ctx.rcon_expect_success(f"kill {V}")
                ctx.wait_ticks(25)
                continue
            ctx.wait_ticks(180)
            ctx.rcon_expect_success(
                'execute if entity @e[tag=village_mechanics,nbt={VillagerData:{profession:"minecraft:none"}}]')
            ctx.rcon_expect_success(f"execute positioned {p.x}.5 {p.y} {p.z}.5 "
                                    "if entity @e[tag=village_mechanics,distance=..0.1]")
            if rule == TRADE:
                ctx.set_block(far, "air")
                near = p.offset(dx=1)
                ctx.set_block(near, "composter")
                until(ctx, lambda: employed(ctx), "近处工作站未赋职")
                ctx.set_block(near, "air")
                until(ctx, lambda: count(ctx, '@e[tag=village_mechanics,nbt={VillagerData:{profession:"minecraft:none"}}]') == 1,
                      "撤站未失业")
            else:
                ctx.set_carpet_rule(rule, "false", "false")
                until(ctx, lambda: employed(ctx), "关规则未恢复认领")


@SUITE.case("VILLAGE-MECHANICS-02", title="trade 区分大小写，远站不寻路，近站赋职及失业")
def trading_ai(ctx: TestContext):
    workplace(ctx, TRADE, "trade", 3)


@SUITE.case("VILLAGE-MECHANICS-03", title="iron_golem 精确命名跳过近处工作站，关闭后恢复")
def farm_ai(ctx: TestContext):
    workplace(ctx, FARM, "iron_golem", 1)


@SUITE.case("VILLAGE-MECHANICS-04", title="铁场村民自行认床入睡，受惊后自然召唤铁傀儡")
def panic(ctx: TestContext):
    with arena(ctx) as p:
        ctx.rcon_expect_success("difficulty normal")
        try:
            for x in (-2, 2):
                ctx.fill(p.offset(x, 0, -2), p.offset(x, 1, 1), "glass")
            for z in (-2, 1):
                ctx.fill(p.offset(-1, 0, z), p.offset(1, 1, z), "glass")
            for x in (-1, 0, 1):
                ctx.set_block(p.offset(x, 0, -1), "red_bed[facing=south,part=foot]")
                ctx.set_block(p.offset(dx=x), "red_bed[facing=south,part=head]")
                ctx.assert_block(p.offset(dx=x), "red_bed[part=head]")
            golem = nearby(p, "iron_golem")
            for enabled in ("false", "true"):
                ctx.set_carpet_rule(FARM, enabled, "false")
                ctx.rcon_expect_success("time set midnight")
                for x in (-1, 0, 1):
                    villager(ctx, p.offset(x, 1), "iron_golem")
                until(ctx, lambda: all(ctx.check_block(p.offset(dx=x), "red_bed[occupied=true]")
                                       for x in (-1, 0, 1)),
                      "三名村民未全部入睡")
                ctx.wait_ticks(120)
                assert_equal(count(ctx, golem), 0)
                ctx.fill(p.offset(-1, 1, 1), p.offset(1, 1, 1), "air")
                ctx.rcon_expect_success(f'summon zombie {p.x}.5 {p.y+1} {p.z+4}.5 '
                                        '{Tags:["village_mechanics"],NoAI:1b,NoGravity:1b,PersistenceRequired:1b}')
                until(ctx, lambda: count(ctx, golem) == 1, f"{enabled} 恐慌未召唤")
                ctx.wait_ticks(150)
                assert_equal(count(ctx, golem), 1, note="冷却期间重复召唤")
                # 铁傀儡可能已击杀僵尸。
                ctx.rcon("kill @e[tag=village_mechanics,type=zombie]")
                ctx.rcon_expect_success("kill @e[tag=village_mechanics,type=villager]", expected_result=3)
                ctx.rcon_expect_success(f"kill {golem}")
                ctx.fill(p.offset(-1, 1, 1), p.offset(1, 1, 1), "glass")
                ctx.wait_ticks(25)
        finally:
            ctx.rcon("difficulty peaceful")


# 公共桥接没有商人菜单接口。复用其锁定依赖，只连接本轮回环服。
BUYER = """
const [version, port, username] = process.argv.slice(1)
const mc = require('minecraft-protocol')
const data = require('minecraft-data')(version)
const protoVersion = mc.supportedVersions.includes(version) ? version : (data?.version?.minecraftVersion || version)
const customPackets = protoVersion === '1.21.1' && data ? {
  [data.version.majorVersion]: {
    play: { toClient: { types: { packet_declare_recipes: 'restBuffer' } } }
  }
} : undefined
const c = mc.createClient({
  version: protoVersion, port: Number(port), host: '127.0.0.1', username, auth: 'offline', customPackets
})
c.on('position', p => c.write('teleport_confirm', {teleportId: p.teleportId}))
c.once('position', () => {
  if (data.protocol.play.toServer.types.packet_player_loaded) c.write('player_loaded', {})
})
c.on('chunk_batch_finished', () => c.write('chunk_batch_received', {chunksPerTick: 20}))
c.on('ping', p => c.write('pong', {id: p.id}))
const useEntityHasLocation = data.protocol.play.toServer.types.packet_use_entity[1].some(f => f.name === 'location')
c.on('spawn_entity', p => {
  if (p.type === data.entitiesByName.villager.id)
    c.write('use_entity', useEntityHasLocation
      ? {target: p.entityId, hand: 'main_hand', location: {x: 0, y: 0, z: 0}, sneaking: false}
      : {target: p.entityId, mouse: 0, hand: 0, sneaking: false})
})
let menu
c.once('trade_list', p => {
  menu = p.windowId
  c.write('select_trade', {slot: 0})
})
c.on('set_slot', p => {
  if (p.windowId !== menu || p.slot !== 2 || p.item?.itemId !== data.itemsByName.apple.id) return
  const click = {windowId: menu, stateId: p.stateId, slot: 2, mouseButton: 0,
    mode: 1, changedSlots: [], cursorItem: data.version['>=']('1.21.5') ? null : {itemCount: 0}}
  // 余款足够再买一次，售罄后第二次点击不应再扣款或给出产物。
  c.write('window_click', click)
  c.write('select_trade', {slot: 0})
  c.write('window_click', click)
  c.write('close_window', {windowId: menu})
  menu = undefined
})
c.on('error', console.error)
c.on('kicked', console.error)
setTimeout(() => process.exit(1), 30000)
"""


@SUITE.case("VILLAGE-MECHANICS-01", title="真实玩家交易扣款、售罄与工作站补货", requires_client=True)
def buy(ctx: TestContext):
    with arena(ctx) as p:
        ctx.set_block(p.offset(dx=1), "composter")
        for enabled, player in (("false", "TradeOff"), ("true", "TradeOn")):
            ctx.set_carpet_rule(TRADE, enabled, "false")
            ctx.rcon_expect_success("time set midnight")
            with subprocess.Popen(
                ["node", "-e", BUYER, version(ctx), str(ctx.server.mc_port), player],
                cwd=ctx.server.run_dir.parent / "node-deps",
            ) as client:
                try:
                    until(ctx, lambda: count(ctx, f"@a[name={player}]") == 1, "买家未登录", 1200)
                    ctx.rcon_expect_success(f"tp {player} {p.x}.5 {p.y} {p.z+2}.5")
                    ctx.rcon_expect_success(f"gamemode survival {player}")
                    ctx.rcon_expect_success(f"give {player} emerald 2")
                    ctx.wait_ticks(20)
                    villager(ctx, p, "trade",
                             ',VillagerData:{type:"minecraft:plains",profession:"minecraft:farmer",level:2},'
                             'Xp:10,Offers:{Recipes:[{buy:{id:"minecraft:emerald",count:1},'
                             'sell:{id:"minecraft:apple",count:2},maxUses:1,uses:0,xp:1}]}')
                    until(ctx, lambda: ctx.exec_result(f"clear {player} apple 0").result > 0,
                          "未收到交易产物", 600)
                    ctx.wait_ticks(15)
                    ctx.rcon_expect_success(f"clear {player} apple 0", expected_result=2)
                    ctx.rcon_expect_success(f"clear {player} emerald 0", expected_result=1)
                    uses = f"data get entity {V} Offers.Recipes[0].uses"
                    ctx.rcon_expect_success(uses, expected_result=1)
                finally:
                    ctx.rcon(f"kick {player}")
                    if client.poll() is None:
                        client.terminate()
            ctx.rcon_expect_success("time set 3000")
            until(ctx, lambda: ctx.rcon_expect_success(f"data get entity {V} RestocksToday").result == 1,
                  "工作时段未补货", 2400)
            # 交易次数复位为默认值 0 时，序列化可能省略 uses，先确认原配方仍在。
            ctx.rcon_expect_success(f'data get entity {V} Offers.Recipes[0].sell{{id:"minecraft:apple"}}.count',
                                    expected_result=2)
            assert_equal(ctx.exec_result(uses).result, 0, note="补货后交易次数未复位")
            ctx.rcon_expect_success(f"kill {V}")
            ctx.wait_ticks(25)
