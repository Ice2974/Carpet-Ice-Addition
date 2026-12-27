"""刷怪笼、海底废墟与持矛生物生成，适用版本以 settings.json 为准。

功能 → 用例 ID → 适用版本 → 观察结果
spawnersIgnoreInvisiblePlayers → MOB-SPAWNING-01 → 全部 → 普通笼 Delay 是否递减。
同上 → MOB-SPAWNING-02、MOB-SPAWNING-03 → 全部 → 试炼、不祥试炼等待或激活。
drownedSpawningInOceanRuins → MOB-SPAWNING-04、MOB-SPAWNING-05 → 全部 → 冷、暖废墟片段内外的自然生成。
mobsSpawnWithoutSpears → MOB-SPAWNING-06、MOB-SPAWNING-07、MOB-SPAWNING-08 → 1.21.11 起（此前 N/A）→ 五种生物主手矛、剑及命令生成对照，另查骆驼尸壳与僵尸马骑手。

人工补验（维护者）：在正常世界冷暖废墟内外观察长期刷新，区分遗迹初始实体。
隔离服只验证受控结构片段与生成流程，不验证地图生成和长期刷怪速率。
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import zipfile

from harness.server import RUN_OWNER_FILENAME
from harness.assertions import assert_equal
from harness.runner import SuiteRegistry, TestContext

SUITE = SuiteRegistry("mob_spawning", "生成限制", manual_only_notes=[__doc__.split("人工补验")[1]])


def _spawner(ctx: TestContext, ominous: bool | None):
    pos = ctx.alloc_pos(dx=5, dz=5)
    name = "SpawnPlayer"
    try:
        ctx.rcon_expect_success("difficulty hard")
        ctx.spawn_fake_player(name, pos.offset(dx=3))
        ctx.rcon_expect_success(f"effect give {name} invisibility infinite 0 true")
        ctx.wait_ticks(3)
        for enabled, invisible in [(False, True), (True, True), (True, False)]:
            ctx.set_carpet_rule("spawnersIgnoreInvisiblePlayers", str(enabled).lower(), "false")
            if not invisible:
                ctx.rcon_expect_success(f"effect clear {name} minecraft:invisibility")
                ctx.wait_ticks(3)
            active = not (enabled and invisible)
            with ctx.frozen_ticks():
                ctx.set_block(pos, "air")
                if ominous is None:
                    ctx.set_block(pos, 'spawner{Delay:100s,SpawnData:{entity:{id:"minecraft:pig"}}}')
                    ctx.step_ticks(5)
                    delay = ctx.rcon_expect_success(f"data get block {pos.xyz} Delay").result
                    assert_equal(delay, 95 if active else 100)
                else:
                    flag = str(ominous).lower()
                    block = f"trial_spawner[ominous={flag},trial_spawner_state="
                    ctx.set_block(pos, block + 'waiting_for_players]{spawn_data:{entity:{id:"minecraft:zombie"}}}')
                    ctx.assert_block(pos, block + "waiting_for_players]")
                    ctx.step_ticks(25)
                    ctx.assert_block(pos, block + ("active]" if active else "waiting_for_players]"))
                ctx.set_block(pos, "air")
    finally:
        ctx.rcon("difficulty peaceful")


@SUITE.case("MOB-SPAWNING-01", title="普通刷怪笼的隐身与可见玩家对照")
def regular(ctx):
    _spawner(ctx, None)


@SUITE.case("MOB-SPAWNING-02", title="试炼刷怪笼的隐身与可见玩家对照")
def trial(ctx):
    _spawner(ctx, False)


@SUITE.case("MOB-SPAWNING-03", title="不祥试炼刷怪笼的隐身与可见玩家对照")
def ominous_trial(ctx):
    _spawner(ctx, True)


def _version(ctx):
    meta = json.loads((ctx.server.run_dir / RUN_OWNER_FILENAME).read_text(encoding="utf-8"))
    return tuple(map(int, meta["mc_version"].split(".")))


def _install(ctx):
    # 仅在隔离服编译、加载测试命令，沿用本次 Loom 导出的命名空间和 JDK。
    spec = ctx.server.launch_spec
    root = ctx.server.server_dir
    jar = root / "mods/mob_spawning.jar"
    if jar.exists():
        return
    version = _version(ctx)
    names = ["Ruins"]
    if version >= (1, 21, 11):
        names.append("Spears")
    build = root / "mob_spawning"
    build.mkdir(exist_ok=True)
    classes = build / "classes"
    classes.mkdir(exist_ok=True)
    for name in names:
        file = name + ".java"
        source = (Path(__file__).parents[1] / "cases/mob_spawning" / file).read_text(encoding="utf-8")
        if version == (1, 21, 1):
            source = source.replace("lookupOrThrow(Registries.STRUCTURE).getOrThrow",
                                    "registryOrThrow(Registries.STRUCTURE).getHolderOrThrow")
        if version < (1, 21, 11):
            source = source.replace("Identifier", "ResourceLocation")
        if version >= (26, 1):
            source = source.replace(".toLong()", ".pack()")
        if version >= (26, 2):
            source = source.replace("EntityType.", "EntityTypes.").replace(
                "import net.minecraft.world.entity.EntityType;",
                "import net.minecraft.world.entity.EntityType;\nimport net.minecraft.world.entity.EntityTypes;")
        if version >= (26, 3):
            source = source.replace("level.getBiome(pos), manager", "level, manager")
            source = source.replace("getStructureManager()", "getStructureTemplateManager()")
            source = source.replace("(type, at, ignored) ->", "(type, lvl, at, ignored) ->")
            for point in ("pos", "at"):
                source = source.replace(f"getStructureWithPieceAt({point}, ruin)",
                                        f"getStructureWithPieceAt({point}.getX(), {point}.getY(), {point}.getZ(), ruin)")
        if version >= (26, 4):
            source = source.replace(".isValid()", " != null")
        (build / file).write_text(source, encoding="utf-8")
    cp = os.pathsep.join(spec["classpath"]).replace("\\", "/")
    (build / "args").write_text(f'-cp "{cp}"', encoding="utf-8")
    javac = Path(spec["javaExecutable"]).with_name("javac.exe" if os.name == "nt" else "javac")
    result = subprocess.run([javac, "-proc:none", "-encoding", "UTF-8", "-d", "classes", "@args",
                             *(name + ".java" for name in names)], cwd=build, capture_output=True, timeout=60)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace"))
    jar.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(jar, "x") as archive:
        archive.writestr("fabric.mod.json", json.dumps({
            "schemaVersion": 1, "id": "mob_spawning", "version": "1.0.0", "environment": "server",
            "entrypoints": {"main": ["mob_spawning." + name for name in names]},
        }))
        # 超平坦海平面为 -63。沿用原版河流的深度豁免，保留平原原本不含溺尸的生成表。
        archive.writestr("data/minecraft/tags/worldgen/biome/more_frequent_drowned_spawns.json",
                         json.dumps({"values": ["minecraft:plains"]}))
        for path in classes.rglob("*.class"):
            archive.write(path, path.relative_to(classes))
    ctx.restart_server()


def _ruin(ctx, climate):
    _install(ctx)
    pos = ctx.alloc_pos(dx=4, dy=-32, dz=5)
    name = "SpawnDiver"
    try:
        ctx.rcon_expect_success("difficulty hard")
        ctx.spawn_fake_player(name, pos.offset(dy=32))
        with ctx.frozen_ticks():
            for enabled, outside in [(False, False), (True, True), (True, False)]:
                at = pos.offset(dx=9 if outside else 0)
                lo, hi = at.offset(-2, -1, -2), at.offset(2, 2, 2)
                ctx.set_carpet_rule("drownedSpawningInOceanRuins", str(enabled).lower(), "false")
                selector = f"@e[type=drowned,x={at.x},y={at.y},z={at.z},distance=..5]"
                try:
                    ctx.rcon_expect_success(f"fill {lo.xyz} {hi.xyz} water")
                    assert_equal(ctx.exec_result(f"execute if entity {selector}").result, 0)
                    result = ctx.rcon(f"execute positioned {at.xyz} run ruins_probe_{climate}")
                    expected = enabled and not outside
                    assert_equal(result, f"inside={not outside} vanilla={not expected} spawned={expected}".lower())
                    assert_equal(ctx.exec_result(f"execute if entity {selector}").result > 0, expected)
                finally:
                    ctx.rcon(f"kill {selector}")
                    ctx.rcon(f"fill {lo.xyz} {hi.xyz} stone")
    finally:
        ctx.rcon("difficulty peaceful")


@SUITE.case("MOB-SPAWNING-04", title="冷水海底废墟内外的自然生成")
def cold(ctx):
    _ruin(ctx, "cold")


@SUITE.case("MOB-SPAWNING-05", title="暖水海底废墟内外的自然生成")
def warm(ctx):
    _ruin(ctx, "warm")


def spears(ctx):
    _install(ctx)
    pos = ctx.alloc_pos(dx=8, dy=-32, dz=8)
    try:
        ctx.rcon_expect_success("difficulty hard")
        for enabled in (False, True):
            ctx.set_carpet_rule("mobsSpawnWithoutSpears", str(enabled).lower(), "false")
            for reason in ("NATURAL", "CHUNK_GENERATION", "STRUCTURE", "COMMAND"):
                actual = ctx.rcon(f"execute positioned {pos.xyz} run spear_probe_{reason}")
                assert_equal(actual, "SSSSS" if enabled and reason != "COMMAND" else "PPPPP",
                             note=f"{reason} enabled={enabled}")
    finally:
        ctx.rcon("difficulty peaceful")


def rider(ctx):
    _install(ctx)
    pos = ctx.alloc_pos(dx=8, dz=8)
    try:
        ctx.rcon_expect_success("difficulty hard")
        with ctx.frozen_ticks():
            for enabled in (False, True):
                ctx.set_carpet_rule("mobsSpawnWithoutSpears", str(enabled).lower(), "false")
                result = ctx.rcon(f"execute positioned {pos.xyz} run spear_probe_camel_rider")
                if not enabled:
                    seed = result.partition(" ")[0]
                    assert_equal(seed.isdigit(), True, note=result)
                expected = "iron_sword" if enabled else "iron_spear"
                assert_equal(result, f"{seed} item.minecraft.{expected}", note=f"骑手 enabled={enabled}")
    finally:
        ctx.rcon("difficulty peaceful")


def horse_rider(ctx):
    _install(ctx)
    pos = ctx.alloc_pos(dx=8, dz=8)
    try:
        ctx.rcon_expect_success("difficulty hard")
        with ctx.frozen_ticks():
            for enabled in (False, True):
                ctx.set_carpet_rule("mobsSpawnWithoutSpears", str(enabled).lower(), "false")
                result = ctx.rcon(f"execute positioned {pos.xyz} run spear_probe_horse_rider")
                expected = "iron_sword" if enabled else "iron_spear"
                assert_equal(result, f"item.minecraft.{expected}", note=f"僵尸马骑手 enabled={enabled}")
    finally:
        ctx.rcon("difficulty peaceful")


# 运行器没有跳过状态，旧版在收集阶段排除持矛用例，避免空跑记为通过。
_parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
_parser.add_argument("--mc-version", default="1.21.11")
if tuple(map(int, _parser.parse_known_args()[0].mc_version.split("."))) >= (1, 21, 11):
    SUITE.case("MOB-SPAWNING-06", title="五种生物同种子装备对照及命令生成边界")(spears)
    SUITE.case("MOB-SPAWNING-07", title="自然生成的骆驼尸壳骑手装备")(rider)
    SUITE.case("MOB-SPAWNING-08", title="自然生成的僵尸马骑手装备")(horse_rider)
