"""假人 Tab 显示名与荆棘反伤，适用于 settings.json 全部登记版本（1.21.1 使用旧 hurt 入口）。

botTabListNamePrefix / botTabListNameSuffix → FAKE-PLAYERS-01 → 默认、单侧、组合、
    分步重置的 player_info 显示名和真人对照。
fakePlayerIgnoreThornsDamage → FAKE-PLAYERS-02 → 带荆棘护甲的目标受击，比较
    关闭、开启、再关闭时的假人血量，并检查普通伤害和真人反伤。

人工：用原版图形客户端打开 Tab，切换两侧格式码和 #none，检查颜色、排版及重置。
"""

import json
import shutil
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from harness.assertions import assert_equal
from harness.player_client import NodeProtocolClientManager
from harness.runner import SuiteRegistry, TestContext

SUITE = SuiteRegistry(
    name="fake_players",
    description="假人 Tab 显示名与荆棘反伤",
    manual_only_notes=["原版客户端检查 Tab 颜色、排版及重置，协议字段不代表渲染效果。"],
)


# 公共桥仅采集 Tab 页眉页脚。在运行目录的临时副本中按收包顺序记录玩家条目。
_PLAYER_INFO = """
  client.on('player_info', ({ action, data }) => {
    if (!action.update_display_name) return;
    for (const entry of data) {
      const name = entry.player?.name;
      const display = entry.displayName == null ? null : summarizeComponent(entry.displayName).plain;
      require('node:fs').appendFileSync(new URL('./info.jsonl', import.meta.url),
          JSON.stringify([entry.uuid, name, display]) + '\\n');
    }
  });
"""


@contextmanager
def _observer(ctx):
    backend = ctx._player_manager
    with TemporaryDirectory(dir=ctx.server.run_dir) as tmp:
        folder = Path(tmp)
        for filename in ("package.json", "package-lock.json"):
            shutil.copyfile(backend.bridge_dir / filename, folder / filename)
        bridge = (backend.bridge_dir / "bridge.mjs").read_text(encoding="utf-8")
        anchor = "  client.on('playerlist_header',"
        assert_equal(bridge.count(anchor), 1, note="公共桥接监听入口已变化")
        (folder / "bridge.mjs").write_text(bridge.replace(anchor, _PLAYER_INFO + anchor), encoding="utf-8")
        manager = NodeProtocolClientManager(folder, backend.deps_dir, backend.mc_version)
        try:
            viewer = manager.connect(host=ctx.server.host, port=ctx.server.mc_port, username="BotView")
            yield viewer, folder / "info.jsonl"
        finally:
            manager.close_all()


@SUITE.case("FAKE-PLAYERS-01", title="假人 Tab 单侧、组合、重置及真人条目", requires_client=True)
def test_tab(ctx: TestContext) -> None:
    bot, human = "cia_tab_dummy", "BotPeer"
    ctx.connect_player(human)
    ctx.spawn_fake_player(bot, ctx.alloc_pos(), gamemode="creative")
    prefix, suffix = "botTabListNamePrefix", "botTabListNameSuffix"
    with _observer(ctx) as (viewer, path):
        ctx.sync_player(viewer, extra_ticks=3)
        rows = path.read_text(encoding="utf-8").splitlines()
        initial = {name: (uid, display) for uid, name, display in map(json.loads, rows) if name}
        for name in (bot, human):
            assert_equal(name in initial, True, note=f"缺少 {name} 的入服条目 {initial}")
            assert_equal(initial[name][1], None, note=f"{name} 默认显示名")
        for rule, value, expected in (
            (prefix, "&a[Bot]&r", f"§a[Bot]§r{bot}"),
            (suffix, "&B[Fake]&z", f"§a[Bot]§r{bot}§B[Fake]&z"),
            (prefix, "#none", f"{bot}§B[Fake]&z"),
            (suffix, "#none", None),
        ):
            start = len(rows)
            ctx.set_carpet_rule(rule, value, "#none")
            ctx.sync_player(viewer)
            rows = path.read_text(encoding="utf-8").splitlines()
            updates = [(uid, display) for uid, _, display in map(json.loads, rows[start:])]
            assert_equal(updates, [(initial[bot][0], expected)], note=f"{rule}={value} 仅刷新假人")
            if rule == suffix and value != "#none":
                ctx.connect_player("BotLate")
                ctx.sync_player(viewer)
                joined = path.read_text(encoding="utf-8").splitlines()[len(rows):]
                assert_equal([(name, display) for _, name, display in map(json.loads, joined)],
                             [("BotLate", None)], note="双侧开启时新入服的真人无自定义显示名")
                rows.extend(joined)


def _health(ctx, entity):
    return ctx.rcon_expect_success(f"data get entity {entity} Health 100").result


@SUITE.case("FAKE-PLAYERS-02", title="假人荆棘免疫开关、普通伤害与真人对照", requires_client=True)
def test_thorns(ctx: TestContext) -> None:
    bot, human = "botfighter", "BotHuman"
    rule = "fakePlayerIgnoreThornsDamage"
    pos = ctx.alloc_pos(dx=4, dz=4)
    ctx.connect_player(human)
    ctx.spawn_fake_player(bot, pos)
    ctx.rcon_expect_success(f"tp {human} {pos.x + 2.5} {pos.y} {pos.z + 2.5} 90 0")
    ctx.rcon_expect_success(f"gamemode survival {human}")
    target = "@e[type=iron_golem,tag=bot_target,limit=1]"
    # 荆棘 VII 使触发概率达到上限，伤害量仍随机，只比较是否扣血。
    enchant = "{thorns:7}"
    if ctx._player_manager.mc_version in ("1.21.1", "1.21.3", "1.21.4"):
        enchant = "{levels:" + enchant + "}"
    try:
        # 使用普通难度，避免和平难度干扰生物反伤对照。
        ctx.rcon_expect_success("difficulty normal")
        ctx.rcon_expect_success(
            f'summon iron_golem {pos.x + 0.5} {pos.y} {pos.z + 2.5} '
            '{Tags:["bot_target"],NoAI:1b,NoGravity:1b,Silent:1b}'
        )
        ctx.rcon_expect_success(
            f"item replace entity {target} armor.chest with diamond_chestplate[enchantments={enchant}]"
        )
        # 等待入服保护结束。假人朝南、真人朝西，均距铁傀儡两格。
        ctx.wait_ticks(65)
        for value, attacker, reflected in (
            ("false", bot, True), ("true", bot, False),
            ("true", human, True), ("false", bot, True),
        ):
            ctx.set_carpet_rule(rule, value, "false")
            ctx.rcon_expect_success(f"effect give {attacker} instant_health 1 2")
            ctx.wait_ticks(22)
            before = _health(ctx, attacker)
            assert_equal(before, 2000, note="满血且已过伤害冷却")
            target_before = _health(ctx, target)
            ctx.rcon(f"player {attacker} attack once")
            ctx.wait_ticks(2)
            after = _health(ctx, attacker)
            assert_equal(_health(ctx, target) < target_before, True, note="目标必须实际扣血")
            assert_equal(after < before if reflected else after == before, True,
                         note=f"{value} {attacker} 荆棘反伤，血量 {before} → {after}")
            if not reflected:
                ctx.rcon_expect_success(f"damage {bot} 2 minecraft:generic")
                assert_equal(_health(ctx, bot) < after, True, note="普通伤害仍应扣血")
    finally:
        ctx.rcon("difficulty peaceful")
        ctx.rcon(f"kill {target}")
        for kind in ("item", "experience_orb"):
            ctx.rcon(f"execute positioned {pos.xyz} run kill @e[type={kind},distance=..6]")
