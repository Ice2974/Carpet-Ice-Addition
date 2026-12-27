"""方解石切制与珊瑚块合成，适用于 settings.json 全部登记版本（1.21.1 使用旧原料格式）。

calciteFromDripstoneBlock → CALCITE-AND-CORAL-RECIPES-01 切石 1:1、错误原料、切换与重载。
craftableCoralBlocks → CALCITE-AND-CORAL-RECIPES-02 十种活死珊瑚扇 9:1、缺料、混料、切换与重载。
calciteFromDripstoneBlock → CALCITE-AND-CORAL-RECIPES-03，craftableCoralBlocks → CALCITE-AND-CORAL-RECIPES-04 外部配方锁定、恢复与显式关闭。
MANUAL 由维护者在图形客户端保持菜单打开并切换规则，核对配方图标及结果槽刷新。
"""

from collections import Counter
from contextlib import contextmanager
import json
from pathlib import Path
import re
import subprocess
from threading import Timer
import time
from zipfile import ZipFile

from harness.assertions import TestAssertionError, assert_contains, assert_equal
from harness.runner import SuiteRegistry, TestContext
from harness.server import RUN_OWNER_FILENAME

SUITE = SuiteRegistry(
    name="calcite_and_coral_recipes", description="切石机与工作台配方、重载和冲突锁定",
    manual_only_notes=["维护者用图形客户端检查规则切换时菜单图标和结果槽刷新。"],
)
CALCITE = "calciteFromDripstoneBlock"
CORAL = "craftableCoralBlocks"
ROCK = ["dripstone_block"]
FANS = ["tube_coral_fan"] * 9
MENU = Path(__file__).resolve().parents[1] / "cases/calcite_and_coral_recipes/menu.cjs"


def _version(ctx):
    return json.loads((ctx.server.run_dir / RUN_OWNER_FILENAME).read_text("utf-8"))["mc_version"]


def _reload(ctx, command="reload", cycles=1):
    mark = ctx.server.log_mark()
    ctx.rcon_expect_success(command)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if sum(bool(re.search(r"Loaded \d+ advancements", s)) for s in ctx.server.logs_since(mark)) >= cycles:
            ctx.wait_ticks(2)
            return
        ctx.wait_ticks(2)
    raise TestAssertionError(f"{command} 未完成 {cycles} 次重载")


def _switch(ctx, rule, enabled):
    _reload(ctx, f"carpet {rule} {str(enabled).lower()}")


class Menu:
    def __init__(self, ctx, proc, pos, name, cutting):
        self.ctx, self.proc, self.pos = ctx, proc, pos
        self.name, self.cutting = name, cutting

    def exchange(self, action=None, **kwargs):
        timer = Timer(25, self.proc.kill)
        timer.start()
        try:
            if action:
                self.proc.stdin.write(json.dumps(dict(action=action, cutting=self.cutting, **kwargs)) + "\n")
                self.proc.stdin.flush()
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError(f"Recipe 客户端退出或超时，操作 {action}")
            return json.loads(line)
        finally:
            timer.cancel()

    def check(self, inputs, product=None, *, change=None, amount=1):
        ctx = self.ctx
        ctx.rcon(f"clear {self.name}")
        for i, item in enumerate(inputs):
            ctx.rcon_expect_success(f"item replace entity {self.name} hotbar.{i} with {item}")
        slots = self.exchange("open", location=vars(self.pos), count=len(inputs))
        expected = [[item, 1] for item in inputs] + [None] * ((1 if self.cutting else 9) - len(inputs))
        assert_equal(slots, expected, note="输入格")
        if change:
            change()
        output, remaining = self.exchange("take")
        assert_equal(output, [product, amount] if product else None, note=f"结果槽 {inputs}")
        empty = [None] * (2 if self.cutting else 10)
        unchanged = slots + [None] if self.cutting else [None] + slots
        assert_equal(remaining, empty if product else unchanged, note="取出后的原料与结果槽")
        ctx.wait_ticks(2)
        inventory = {product: amount} if product else Counter(inputs)
        for item, count in inventory.items():
            ctx.rcon_expect_success(f"clear {self.name} {item} 0", expected_result=count)
        ctx.rcon_expect_success(f"clear {self.name}", expected_result=sum(inventory.values()))


@contextmanager
def _menu(ctx, cutting, name):
    pos = ctx.alloc_pos(dy=40)
    ctx.set_block(pos, "stonecutter" if cutting else "crafting_table")
    ctx.set_block(pos.offset(dz=1, dy=-1), "stone")
    args = ["node", str(MENU), _version(ctx), str(ctx.server.mc_port), name]
    with subprocess.Popen(args, cwd=ctx.server.run_dir.parent / "node-deps",
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8") as proc:
        menu = Menu(ctx, proc, pos, name, cutting)
        try:
            assert_equal(menu.exchange(), "ready")
            ctx.rcon_expect_success(f"tp {name} {pos.x + 0.5} {pos.y} {pos.z + 1.5}")
            ctx.rcon_expect_success(f"gamemode survival {name}")
            ctx.wait_ticks(3)
            yield menu
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
            ctx.wait_ticks(2)
            assert_equal(ctx.exec_result(f"execute if entity {name}").success, 0, note="玩家断开")


@SUITE.case("CALCITE-AND-CORAL-RECIPES-01", title="滴水石块切制方解石与菜单刷新", requires_client=True)
def calcite(ctx: TestContext):
    with _menu(ctx, True, "RecipeStone") as menu:
        menu.check(ROCK)
        try:
            menu.check(ROCK, "calcite", change=lambda: _switch(ctx, CALCITE, True))
            menu.check(["pointed_dripstone"])
            menu.check(ROCK, "calcite", change=lambda: _reload(ctx))
            menu.check(ROCK, change=lambda: _switch(ctx, CALCITE, False))
        finally:
            ctx.rcon(f"carpet {CALCITE} false")


@SUITE.case("CALCITE-AND-CORAL-RECIPES-02", title="十种珊瑚块配方与缺料、混料边界", requires_client=True)
def coral(ctx: TestContext):
    with _menu(ctx, False, "RecipeCoral") as menu:
        menu.check(FANS)
        try:
            menu.check(FANS, "tube_coral_block", change=lambda: _switch(ctx, CORAL, True))
            for prefix in ("", "dead_"):
                for species in ("tube", "brain", "bubble", "fire", "horn"):
                    base = f"{prefix}{species}_coral"
                    menu.check([base + "_fan"] * 9, base + "_block")
            menu.check(FANS[:-1])
            menu.check(FANS[:-1] + ["brain_coral_fan"])
            menu.check(FANS[:-1] + ["dead_tube_coral_fan"])
            menu.check(FANS, "tube_coral_block", change=lambda: _reload(ctx))
            menu.check(FANS, change=lambda: _switch(ctx, CORAL, False))
        finally:
            ctx.rcon(f"carpet {CORAL} false")


def _conflict(ctx, rule, name):
    cutting = rule == CALCITE
    inputs, product = (ROCK, "calcite") if cutting else (FANS, "tube_coral_block")
    version = _version(ctx)
    meta = MENU.parents[4] / "versions" / version / "src/main/resources/resourcepacks/calcite_stonecutting/pack.mcmeta"
    ingredient = {"item": "minecraft:dirt"} if version == "1.21.1" else "minecraft:dirt"
    recipe = ({"type": "minecraft:stonecutting", "ingredient": ingredient} if cutting else
              {"type": "minecraft:crafting_shapeless", "ingredients": [ingredient]})
    recipe["result"] = {"id": f"minecraft:{product}", "count": 2}
    pack = ctx.server.world_dir() / "datapacks" / f"{name.lower()}.zip"
    disable = f'datapack disable "file/{pack.name}"'
    with _menu(ctx, cutting, name) as menu:
        try:
            _switch(ctx, rule, True)
            menu.check(inputs, product)
            with ZipFile(pack, "x") as archive:
                archive.write(meta, "pack.mcmeta")
                archive.writestr("data/calcite_and_coral_recipes/recipe/conflict.json", json.dumps(recipe))
            # 首次 reload 发现新包，冲突锁会再触发一次内置包卸载。
            for keep_off in (False, True):
                command = f'datapack enable "file/{pack.name}"' if keep_off else "reload"
                _reload(ctx, command, cycles=2)
                menu.check(inputs)
                menu.check(["dirt"], product, amount=2)
                _reload(ctx)
                assert_contains(ctx.rcon(f"carpet {rule} true"), "locked to false")
                menu.check(inputs)
                if keep_off:
                    ctx.rcon_expect_success(f"carpet {rule} false")
                _reload(ctx, disable, cycles=1 if keep_off else 2)
                menu.check(["dirt"])
                menu.check(inputs, None if keep_off else product)
            _switch(ctx, rule, True)
            menu.check(inputs, product)
            _switch(ctx, rule, False)
        finally:
            ctx.rcon(f"carpet {rule} false")
            if pack.name in ctx.rcon("datapack list enabled"):
                _reload(ctx, disable)
            pack.unlink(missing_ok=True)


@SUITE.case("CALCITE-AND-CORAL-RECIPES-03", title="外部方解石切石配方冲突与解锁", requires_client=True)
def calcite_conflict(ctx: TestContext):
    _conflict(ctx, CALCITE, "RecipeCutLock")


@SUITE.case("CALCITE-AND-CORAL-RECIPES-04", title="外部珊瑚块合成配方冲突与解锁", requires_client=True)
def coral_conflict(ctx: TestContext):
    _conflict(ctx, CORAL, "RecipeFanLock")
