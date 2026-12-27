"""冰块合成与雪砖切制，适用于 MC>=260400。

craftableIce → ICE-AND-SNOW-RECIPES-01 → 26.4.1 → 四冰锥合成一冰，缺料与关闭时保留输入。
stonecuttableSnowBricks → ICE-AND-SNOW-RECIPES-02 → 26.4.1 → 每次消耗一雪砖，得到台阶×2、
楼梯×1 或墙×1，普通雪块及关闭时无输出。
人工检查时用无模组客户端切换规则，核对配方书和切石机界面的显示与撤下。
"""

import json
import os
from pathlib import Path
import subprocess
from zipfile import ZipFile

from harness.assertions import assert_equal
from harness.runner import SuiteRegistry, TestContext

SUITE = SuiteRegistry(
    name="ice_and_snow_recipes",
    description="冰块合成与雪砖切制",
    manual_only_notes=["无模组客户端的配方书和切石机界面显示需人工确认。"],
)


def _prepare(ctx: TestContext, name: str, *, stonecutter: bool = False) -> None:
    # 复用 Loom 导出的类路径，只在本次隔离服安装一次菜单探针。
    server = ctx.server
    jar = server.server_dir / "mods" / "recipe_menu_probe.jar"
    if not jar.exists():
        spec = server.launch_spec
        source = Path(__file__).resolve().parents[1] / "cases/ice_and_snow_recipes/RecipeMenuProbe.java"
        work = server.run_dir / "ice_and_snow_recipes"
        work.mkdir()
        args = work / "classpath.args"
        cp = os.pathsep.join(spec["classpath"]).replace("\\", "/")
        args.write_text(f'-classpath "{cp}"', encoding="utf-8")
        javac = Path(spec["javaExecutable"]).with_name("javac.exe" if os.name == "nt" else "javac")
        subprocess.run([javac, f"@{args}", "-proc:none", "-encoding", "UTF-8", "-d", work, source],
                       check=True, timeout=60)
        jar.parent.mkdir(exist_ok=True)
        with ZipFile(jar, "x") as archive:
            archive.write(work / "ice_and_snow_recipes/RecipeMenuProbe.class", "ice_and_snow_recipes/RecipeMenuProbe.class")
            archive.writestr("fabric.mod.json", json.dumps({
                "schemaVersion": 1, "id": "recipe_menu_probe", "version": "1.0.0",
                "environment": "server", "entrypoints": {"main": ["ice_and_snow_recipes.RecipeMenuProbe"]},
            }))
        ctx.restart_server()
    pos = ctx.alloc_pos()
    if stonecutter:
        ctx.set_block(pos.offset(dx=1), "minecraft:stonecutter")
    ctx.spawn_fake_player(name, pos)


def _observe(ctx: TestContext, name: str, mode: str) -> str:
    """依次返回配方数（仅切石机）、结果预览、点击后光标和各输入格。"""
    return ctx.rcon_expect_success(f"execute as {name} run recipe_menu_probe {mode}").feedback


def _switch(ctx: TestContext, rule: str, enabled: bool, name: str, mode: str, expected: str) -> None:
    ctx.set_carpet_rule(rule, str(enabled).lower(), "false")
    # 数据包异步重载，等待真实菜单行为切换。
    for _ in range(40):
        actual = _observe(ctx, name, mode)
        if actual == expected:
            return
        ctx.wait_ticks(2)
    assert_equal(actual, expected, note=f"{rule}={enabled}")


@SUITE.case("ICE-AND-SNOW-RECIPES-01", title="四冰锥合成冰块、缺料与关闭恢复")
def ice(ctx: TestContext) -> None:
    name = "RecipeIce"
    _prepare(ctx, name)
    off = "- -" + " minecraft:icicle*1" * 4
    assert_equal(_observe(ctx, name, "ice"), off)
    _switch(ctx, "craftableIce", True, name, "ice", "minecraft:ice*1 minecraft:ice*1 - - - -")
    assert_equal(_observe(ctx, name, "short"), "- -" + " minecraft:icicle*1" * 3 + " -")
    _switch(ctx, "craftableIce", False, name, "ice", off)


@SUITE.case("ICE-AND-SNOW-RECIPES-02", title="雪砖三种切制产物、材料边界与关闭恢复")
def snow(ctx: TestContext) -> None:
    name = "RecipeSnow"
    _prepare(ctx, name, stonecutter=True)
    off = "0 - - minecraft:snow_bricks*2"
    assert_equal(_observe(ctx, name, "cut0"), off)
    expected = sorted(f"3 minecraft:snow_brick_{item} minecraft:snow_brick_{item} minecraft:snow_bricks*1"
                      for item in ("slab*2", "stairs*1", "wall*1"))
    ctx.set_carpet_rule("stonecuttableSnowBricks", "true", "false")
    for _ in range(40):
        if _observe(ctx, name, "cut0").startswith("3 "):
            break
        ctx.wait_ticks(2)
    assert_equal(sorted(_observe(ctx, name, f"cut{i}") for i in range(3)), expected)
    assert_equal(_observe(ctx, name, "snow"), "0 - - minecraft:snow_block*2")
    _switch(ctx, "stonecuttableSnowBricks", False, name, "cut0", off)
