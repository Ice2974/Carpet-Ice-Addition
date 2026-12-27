"""F07 新版本配方。MC>=260400，当前仅 26.4.1，其他已登记版本均为 N/A。

craftableIce → f07 → F07-01 → 26.4.1 → 四冰锥合成一冰，缺料与关闭时保留输入。
stonecuttableSnowBricks → f07 → F07-02 → 26.4.1 → 每次消耗一雪砖，得到台阶×2、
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
    name="f07",
    description="26.4.1 冰块合成与雪砖切制",
    manual_only_notes=["无模组客户端的配方书和切石机界面显示需人工确认。"],
)


def _prepare(ctx: TestContext, name: str, *, stonecutter: bool = False) -> None:
    # 复用 Loom 导出的类路径，只在本次隔离服安装一次菜单探针。
    server = ctx.server
    jar = server.server_dir / "mods" / "f07probe.jar"
    if not jar.exists():
        spec = server.launch_spec
        source = Path(__file__).resolve().parents[1] / "cases/f07/F07Probe.java"
        work = server.run_dir / "f07"
        work.mkdir()
        args = work / "classpath.args"
        cp = os.pathsep.join(spec["classpath"]).replace("\\", "/")
        args.write_text(f'-classpath "{cp}"', encoding="utf-8")
        javac = Path(spec["javaExecutable"]).with_name("javac.exe" if os.name == "nt" else "javac")
        subprocess.run([javac, f"@{args}", "-proc:none", "-encoding", "UTF-8", "-d", work, source],
                       check=True, timeout=60)
        jar.parent.mkdir(exist_ok=True)
        with ZipFile(jar, "x") as archive:
            archive.write(work / "f07/F07Probe.class", "f07/F07Probe.class")
            archive.writestr("fabric.mod.json", json.dumps({
                "schemaVersion": 1, "id": "f07probe", "version": "1.0.0",
                "environment": "server", "entrypoints": {"main": ["f07.F07Probe"]},
            }))
        ctx.restart_server()
    pos = ctx.alloc_pos()
    if stonecutter:
        ctx.set_block(pos.offset(dx=1), "minecraft:stonecutter")
    ctx.spawn_fake_player(name, pos)


def _observe(ctx: TestContext, name: str, mode: str) -> str:
    """依次返回配方数（仅切石机）、结果预览、点击后光标和各输入格。"""
    return ctx.rcon_expect_success(f"execute as {name} run f07probe {mode}").feedback


def _switch(ctx: TestContext, rule: str, enabled: bool, name: str, mode: str, expected: str) -> None:
    ctx.set_carpet_rule(rule, str(enabled).lower(), "false")
    # 数据包异步重载，等待真实菜单行为切换。
    for _ in range(40):
        actual = _observe(ctx, name, mode)
        if actual == expected:
            return
        ctx.wait_ticks(2)
    assert_equal(actual, expected, note=f"{rule}={enabled}")


@SUITE.case("F07-01", title="四冰锥合成冰块、缺料与关闭恢复")
def ice(ctx: TestContext) -> None:
    name = "F07Ice"
    _prepare(ctx, name)
    off = "- -" + " minecraft:icicle*1" * 4
    assert_equal(_observe(ctx, name, "ice"), off)
    _switch(ctx, "craftableIce", True, name, "ice", "minecraft:ice*1 minecraft:ice*1 - - - -")
    assert_equal(_observe(ctx, name, "short"), "- -" + " minecraft:icicle*1" * 3 + " -")
    _switch(ctx, "craftableIce", False, name, "ice", off)


@SUITE.case("F07-02", title="雪砖三种切制产物、材料边界与关闭恢复")
def snow(ctx: TestContext) -> None:
    name = "F07Snow"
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
