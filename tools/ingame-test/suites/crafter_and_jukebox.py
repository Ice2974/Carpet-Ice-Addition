"""背压合成器与唱片世界事件，适用于 settings.json 全部登记版本。

backpressureCrafter → CRAFTER-AND-JUKEBOX-01 关闭时部分接收并弹出，CRAFTER-AND-JUKEBOX-02 开启时差一件拒绝、
刚好容纳后恢复，CRAFTER-AND-JUKEBOX-03 主产物占满末槽时余物仍弹出。
recordWorldEventFix → CRAFTER-AND-JUKEBOX-04 对照即时播放与停止，CRAFTER-AND-JUKEBOX-05 同刻取出、
换片及跨刻停止，核对事件顺序、曲目与次数。
MANUAL 用户用原版图形客户端开启修复，快速插拔、换片，确认无残音和叠音。
"""

import json
import subprocess
from contextlib import contextmanager
from pathlib import Path
from queue import Queue
from threading import Thread

from harness.assertions import assert_equal
from harness.runner import SuiteRegistry, TestContext

SUITE = SuiteRegistry("crafter_and_jukebox", "背压合成器与唱片世界事件", manual_only_notes=[
    "用户用原版客户端开启修复后快速插拔和换片，确认无残音和叠音。协议事件不代表听感。"
])


def _put(ctx, pos, slot, item):
    ctx.rcon_expect_success(f"item replace block {pos.xyz} container.{slot} with {item}")


def _pulse(ctx, pos):
    power = pos.offset(-1, 0, 0)
    # 相同区块内的红石灯也延迟四刻，防止区块未开始执行计划刻时误判为背压。
    lamp = power.offset(0, 0, 3)
    timer = lamp.offset(-1, 0, 0)
    ctx.set_block(timer, "redstone_block")
    ctx.set_block(lamp, "redstone_lamp[lit=true]")
    ctx.set_block(timer, "air")
    ctx.assert_block(lamp, "redstone_lamp[lit=true]")
    ctx.set_block(power, "redstone_block")
    ctx.assert_block(pos, "crafter[triggered=true]")
    ctx.step_ticks(4)
    ctx.assert_block(lamp, "redstone_lamp[lit=false]")
    ctx.set_block(power, "air")
    ctx.assert_block(pos, "crafter[triggered=false]")


def _drops(pos):
    return f"@e[type=item,x={pos.x},y={pos.y},z={pos.z},distance=..8]"


@contextmanager
def _machine(ctx, enabled, cake=False):
    ctx.set_carpet_rule("backpressureCrafter", str(enabled).lower(), "false")
    pos = ctx.alloc_pos(dx=4, dz=4)
    out = pos.offset(1, 0, 0)
    ctx.set_block(pos, "crafter[orientation=east_up]")
    ctx.set_block(out, "dropper")
    for slot in range(8):
        _put(ctx, out, slot, "stone 64")
    if cake:
        for slot, item in enumerate(["milk_bucket"] * 3 + ["sugar", "egg", "sugar"] + ["wheat"] * 3):
            _put(ctx, pos, slot, item)
    else:
        _put(ctx, pos, 0, "oak_log")
        _put(ctx, out, 8, "oak_planks 61")
    ctx.wait_ticks(10)
    try:
        with ctx.frozen_ticks():
            yield pos, out
    finally:
        ctx.rcon(f"kill {_drops(pos)}")


def _assert_drops(ctx, pos, item, count):
    selector = _drops(pos)
    match = selector[:-1] + ',nbt={Item:{id:"minecraft:%s",count:1}}]' % item
    ctx.rcon_expect_success(f"execute if entity {selector}", expected_result=count)
    ctx.rcon_expect_success(f"execute if entity {match}", expected_result=count)


def _planks(ctx, out, count):
    ctx.assert_block(out, 'dropper{Items:[{Slot:8b,id:"minecraft:oak_planks",count:%d}]}' % count)


@SUITE.case("CRAFTER-AND-JUKEBOX-01", title="关闭背压时插入三块木板并弹出一块")
def vanilla(ctx: TestContext):
    with _machine(ctx, False) as (pos, out):
        _pulse(ctx, pos)
        ctx.assert_block(pos, "crafter{Items:[]}")
        _planks(ctx, out, 64)
        _assert_drops(ctx, pos, "oak_planks", 1)


@SUITE.case("CRAFTER-AND-JUKEBOX-02", title="背压拒绝部分接收，释放一格容量后再次触发")
def blocked(ctx: TestContext):
    with _machine(ctx, True) as (pos, out):
        _pulse(ctx, pos)
        ctx.assert_block(pos, 'crafter{Items:[{Slot:0b,id:"minecraft:oak_log",count:1}]}')
        _planks(ctx, out, 61)
        ctx.rcon_expect_success(f"execute unless entity {_drops(pos)}")
        _put(ctx, out, 8, "oak_planks 60")
        _pulse(ctx, pos)
        ctx.assert_block(pos, "crafter{Items:[]}")
        _planks(ctx, out, 64)
        ctx.rcon_expect_success(f"execute unless entity {_drops(pos)}")


@SUITE.case("CRAFTER-AND-JUKEBOX-03", title="蛋糕占满末槽，三个空桶沿用原版弹出行为")
def remainders(ctx: TestContext):
    with _machine(ctx, True, cake=True) as (pos, out):
        _pulse(ctx, pos)
        ctx.assert_block(pos, "crafter{Items:[]}")
        ctx.assert_block(out, 'dropper{Items:[{Slot:8b,id:"minecraft:cake",count:1}]}')
        _assert_drops(ctx, pos, "bucket", 3)


@contextmanager
def _observer(ctx, pos, name):
    # 共用运行器校验过的版本与依赖目录，独立连接只采集世界事件和屏障。
    manager = ctx._player_factory()
    script = Path(__file__).resolve().parents[1] / "cases/crafter_and_jukebox/observer.cjs"
    cmd = ["node", str(script), str(ctx.server.mc_port), manager.mc_version, name]
    with subprocess.Popen(cmd, cwd=manager.deps_dir, stdout=subprocess.PIPE, text=True, encoding="utf8") as proc:
        lines = Queue()

        def read():
            for line in proc.stdout:
                lines.put(line)
            lines.put(None)

        def receive():
            line = lines.get(timeout=15)
            if line is None:
                raise RuntimeError("唱片协议客户端已断开")
            return json.loads(line)

        Thread(target=read, daemon=True).start()
        try:
            assert_equal(receive(), "login")
            ctx.wait_ticks(3)
            ctx.rcon_expect_success(f"tp {name} {pos.x + 3} {pos.y + 2} {pos.z}")
            ctx.wait_ticks(2)
            yield receive
        finally:
            try:
                ctx.rcon(f"kick {name}")
            finally:
                if proc.poll() is None:
                    proc.terminate()


def _records(ctx, enabled):
    ctx.set_carpet_rule("recordWorldEventFix", str(enabled).lower(), "false")
    pos = ctx.alloc_pos(dx=4, dz=4)
    ctx.set_block(pos, "jukebox")
    name = "RecordFix" if enabled else "RecordVanilla"
    with _observer(ctx, pos, name) as receive, ctx.frozen_ticks():
        def frame(*items):
            # 同一条 Scarpet 表达式内完成全部操作并发送标记，避免多条 RCON 跨越世界刻尾。
            if items:
                commands = [f"item replace block {pos.xyz} container.0 with {item}" for item in items]
                commands.append(f'tellraw {name} "RECORD_OBSERVER_inside"')
                ctx.rcon_expect_success("script run " + ";".join(f"run('{c}')" for c in commands))
            ctx.step_ticks(1)
            ctx.rcon_expect_success(f'tellraw {name} "RECORD_OBSERVER_end"')
            events = []
            while (event := receive()) != "end":
                events.append(event)
            return events

        stop = [1011, pos.x, pos.y, pos.z, 0]
        first = frame("music_disc_cat")
        ctx.assert_block(pos, "jukebox[has_record=true]")
        assert_equal(len(first), 2, note=str(first))
        start = first[1 if enabled else 0]
        assert_equal(start[:4], [1010, pos.x, pos.y, pos.z])
        assert_equal(first, ["inside", start] if enabled else [start, "inside"])
        assert_equal(frame(), [])
        assert_equal(frame("air"), [stop, "inside"])
        ctx.assert_block(pos, "jukebox[has_record=false]")
        assert_equal(frame("music_disc_cat", "air"), [stop, "inside"] if enabled else [start, stop, "inside"])
        assert_equal(frame(), [])
        second = frame("music_disc_13")
        assert_equal(len(second), 2, note=str(second))
        other = second[1 if enabled else 0]
        assert_equal(other[:4], start[:4])
        assert_equal(other != start, True)
        assert_equal(second, ["inside", other] if enabled else [other, "inside"])
        assert_equal(frame("air"), [stop, "inside"])
        swapped = frame("music_disc_cat", "air", "music_disc_13")
        assert_equal(swapped, [stop, "inside", other] if enabled else [start, stop, other, "inside"])
        ctx.rcon_expect_success(f"execute if items block {pos.xyz} container.0 music_disc_13")
        assert_equal(frame(), [])
        assert_equal(frame("air"), [stop, "inside"])
        ctx.assert_block(pos, "jukebox[has_record=false]")
        assert_equal(frame(), [])


@SUITE.case("CRAFTER-AND-JUKEBOX-04", title="关闭修复时同刻即时播放、停止与换片", requires_client=True)
def vanilla_records(ctx: TestContext):
    _records(ctx, False)


@SUITE.case("CRAFTER-AND-JUKEBOX-05", title="开启修复时同刻撤销、刻尾换片与跨刻停止", requires_client=True)
def fixed_records(ctx: TestContext):
    _records(ctx, True)
