"""末地平台、异维度点门、下落方块跨维度复制与末地传送门动量保留。

前三条规则适用于 settings.json 全部登记版本（1.21.1 使用独立的跨维度注入入口）；
endPortalMomentumPreservation 适用于 MC >= 1.21.2（已登记版本中为 1.21.3 起，1.21.1 采集阶段排除）。

- customEndPlatformPosition → DIMENSION-MECHANICS-01：原版、自定义及越界回退时，
  检查 5×5 黑曜石层和无重力石头掉落物精确落点。配置点在黑曜石层上方一格。
- disableNetherPortalDimensionCheck → DIMENSION-MECHANICS-02：末地完整框架由火变成六格门面，
  缺边框架即使开启也只留下火。
- disableFallingBlockDuplicationDimensionCheck → DIMENSION-MECHANICS-03：主世界到下界，
  关闭只在目标落沙，开启且同刻触地两端成块，悬空穿门仍只有目标成块。
- endPortalMomentumPreservation → DIMENSION-MECHANICS-04～06：
  - 04：主世界→末地高速掉落物（|x|>10.0）与 customEndPlatformPosition 联动，对比开关前后速度向量与平台落点。
  - 05：末地→主世界高速掉落物（|x|>10.0）在非零世界出生点角度下对比开关前后速度向量与朝向逻辑。
  - 06：传统矿车高速水平动量（|x|>0.4）主世界→末地对比开关前后速度截断与旋转。

人工步骤：无必需图形验收。可在隔离世界按上述开关顺序复核两端方块和实体位置。
"""

import argparse
import json
import re

from harness.assertions import BlockPos, TestAssertionError
from harness.runner import SuiteRegistry, TestContext
from harness.server import RUN_OWNER_FILENAME

SUITE = SuiteRegistry(name="dimension_mechanics", description="末地平台、异维度点门、下落方块跨维度复制与末地传送门动量保留")
OVERWORLD = "minecraft:overworld"
NETHER = "minecraft:the_nether"
END = "minecraft:the_end"
_FLOAT_RE = re.compile(r"[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?")


def frame(ctx: TestContext, dim: str, base: BlockPos, broken: bool = False):
    """base 为门内左下角，沿 X 轴搭建 2×3 门洞。"""
    ctx.fill(base.offset(-1, -1), base.offset(2, 3), "obsidian", dim)
    ctx.fill(base, base.offset(1, 2), "air", dim)
    if broken:
        ctx.set_block(base.offset(-1, 1), "air", dim)
    ctx.assert_block(base.offset(-1, 1), "air" if broken else "obsidian", dim)
    ctx.set_block(base, "fire", dim)


def check_frame(ctx: TestContext, dim: str, base: BlockPos, active: bool):
    for x in range(2):
        for y in range(3):
            block = "nether_portal[axis=x]" if active else ("fire" if x == y == 0 else "air")
            ctx.assert_block(base.offset(x, y), block, dim)


@SUITE.case("DIMENSION-MECHANICS-01", title="末地传送门生成平台并移动实体，越界时回退原版")
def platform(ctx: TestContext):
    gate = ctx.alloc_pos(dy=60)
    ctx.set_block(gate, "end_portal")
    ctx.assert_block(gate, "end_portal")
    vanilla = BlockPos(100, 49, 0)
    custom = BlockPos(-152, 90, 40)
    for pos in (vanilla, vanilla.offset(dz=-2), custom):
        ctx.ensure_chunk_loaded(pos, END)

    with ctx.frozen_ticks():
        for value, center in (("vanilla", vanilla), ("-152,90,40", custom), ("-152,0,40", vanilla)):
            ctx.set_carpet_rule("customEndPlatformPosition", value, "vanilla")
            for pos in (vanilla, custom):
                ctx.fill(pos.offset(-2, -1, -2), pos.offset(2, 2, 2), "air", END)
                ctx.assert_block(pos.offset(dy=-1), "air", END)
            try:
                ctx.rcon_expect_success(
                    f"summon item {gate.x + 0.5} {gate.y + 0.5} 0.5 "
                    '{Item:{id:"minecraft:stone",count:1},NoGravity:1b,Tags:["dim_traveler"]}'
                )
                ctx.step_ticks(4)
                ctx.rcon_expect_success("execute if entity @e[tag=dim_traveler]", expected_result=1)
                ctx.rcon_expect_success(
                    f"execute in {END} positioned {center.x + 0.5} {center.y + 1} {center.z + 0.5} "
                    "if entity @e[type=item,tag=dim_traveler,distance=..0.01]",
                    expected_result=1,
                )
                other = custom if center == vanilla else vanilla
                ctx.assert_block(other.offset(dy=-1), "air", END)
                # 清点整层，防止只生成中心或平台错位。
                ctx.rcon_expect_success(
                    f"execute in {END} run fill {center.offset(-2, -1, -2).xyz} "
                    f"{center.offset(2, -1, 2).xyz} air replace obsidian",
                    expected_result=25,
                )
            finally:
                ctx.rcon("kill @e[tag=dim_traveler]")


@SUITE.case("DIMENSION-MECHANICS-02", title="末地完整门框仅开启时点燃，缺边门框仍无法激活")
def ignition(ctx: TestContext):
    base = BlockPos(328, 140, 40)
    ctx.ensure_chunk_loaded(base, END)
    with ctx.frozen_ticks():
        for value, broken in (("false", False), ("true", False), ("true", True)):
            ctx.set_carpet_rule("disableNetherPortalDimensionCheck", value, "false")
            frame(ctx, END, base, broken)
            check_frame(ctx, END, base, value == "true" and not broken)


@SUITE.case("DIMENSION-MECHANICS-03", title="下落沙穿过主世界下界门，仅开启且同刻落地时源端也成块")
def falling(ctx: TestContext):
    source = BlockPos(4160, 100, 64)
    target = BlockPos(520, 100, 8)
    for dim, base in ((OVERWORLD, source), (NETHER, target)):
        ctx.ensure_chunk_loaded(base, dim)
        # 下界地形随种子变化，用封闭外壳隔开流体和上方掉落的沙砾。
        if dim == NETHER:
            ctx.fill(base.offset(-2, -2, -2), base.offset(3, 4, 3), "glass", dim)
        ctx.fill(base.offset(-1, -1, -1), base.offset(2, 3, 2), "air", dim)
        ctx.fill(base.offset(0, -1, 1), base.offset(1, -1, 1), "stone", dim)
        frame(ctx, dim, base)
        check_frame(ctx, dim, base, True)
    # 强加载区块后先用物品探针 Age>0 确认两端已进入实体刻阶段，再冻结游戏刻。
    for dim, base in ((OVERWORLD, source), (NETHER, target)):
        probe = f"@e[type=item,tag=dim_probe,x={base.x},y={base.y},z={base.z},distance=..4,limit=1]"
        ctx.rcon_expect_success(
            f'execute in {dim} run summon item {base.x + 0.5} {base.y} {base.z + 1.5} '
            '{Tags:["dim_probe"],NoGravity:1b,Item:{id:"minecraft:stone",count:1}}'
        )
        try:
            for _ in range(60):
                age = ctx.exec_result(f"execute in {dim} run data get entity {probe} Age")
                if age.success and age.result > 0:
                    break
                ctx.wait_ticks(2)
            ctx.rcon_expect_success(f"execute in {dim} if entity {probe}")
            if not (age.success and age.result > 0):
                raise AssertionError(f"{dim} {base.xyz} 强加载区块未进入实体刻阶段")
        finally:
            ctx.rcon(f"execute in {dim} run kill @e[tag=dim_probe]")

    with ctx.frozen_ticks():
        for value, height, duplicate in (("false", 0, False), ("true", 0, True), ("true", 1, False)):
            ctx.set_carpet_rule("disableFallingBlockDuplicationDimensionCheck", value, "false")
            for dim, base in ((OVERWORLD, source), (NETHER, target)):
                ctx.set_block(base.offset(dz=1), "air", dim)
                ctx.assert_block(base.offset(dz=1), "air", dim)
                ctx.assert_block(base.offset(0, -1, 1), "stone", dim)
                ctx.assert_block(base, "nether_portal[axis=x]", dim)
            try:
                ctx.rcon_expect_success(
                    f"summon falling_block {source.x + 0.5} {source.y + height} {source.z + 1.1} "
                    '{BlockState:{Name:"minecraft:sand"},Time:1,Tags:["dim_sand"]}'
                )
                # 沙的中心在门外支撑面上，碰撞箱仍与门相交。悬空时可直接观察目标实体。
                if height:
                    ctx.step_ticks(1)
                    ctx.rcon_expect_success(
                        f"execute in {NETHER} positioned {target.x + 0.5} {target.y + 1} {target.z + 1.1} "
                        "if entity @e[type=falling_block,tag=dim_sand,distance=..0.3]",
                        expected_result=1,
                    )
                ctx.step_ticks(12)
                ctx.rcon_expect_success("execute unless entity @e[tag=dim_sand]")
                ctx.assert_block(target.offset(dz=1), "sand", NETHER)
                ctx.assert_block(source.offset(dz=1), "sand" if duplicate else "air", OVERWORLD)
            finally:
                ctx.rcon("kill @e[tag=dim_sand]")


def _mc_version(ctx: TestContext) -> tuple[int, ...]:
    meta = json.loads((ctx.server.run_dir / RUN_OWNER_FILENAME).read_text(encoding="utf-8"))
    return tuple(map(int, meta["mc_version"].split(".")))


def _read_vec(ctx: TestContext, dim: str, selector: str, path: str, expected_len: int) -> list[float]:
    raw = ctx.rcon(f"execute in {dim} run data get entity {selector} {path}")
    # data get entity 输出为 "... has the following entity data: [1.0d, 2.0d, 3.0d]"，只解析方括号内数值
    bracket = raw.partition("[")[2].partition("]")[0]
    values = [float(match.group(0)) for match in _FLOAT_RE.finditer(bracket)]
    if len(values) != expected_len:
        raise TestAssertionError(
            f"无法解析 {dim} 中 {selector} 的 {path}: {raw!r}",
            channel="world",
            details={"response": raw, "values": values},
        )
    return values


def _assert_close(actual: float, expected: float, tol: float, label: str) -> None:
    if abs(actual - expected) > tol:
        raise TestAssertionError(
            f"{label} 不符合预期: actual={actual:.6f}, expected={expected:.6f}, tol={tol}",
            channel="world",
            details={"actual": actual, "expected": expected, "tol": tol},
        )


def _summon_tnt_boost(
    ctx: TestContext,
    dim: str,
    x: float,
    y: float,
    z: float,
    count: int = 4,
) -> None:
    # 在目标实体 tick 1 移动后位置的正 -X 方向生成无重力、立即起爆的 TNT，将其 X 速度推过阈值
    for _ in range(count):
        ctx.rcon_expect_success(
            f"execute in {dim} run summon tnt {x:.2f} {y:.2f} {z:.2f} "
            '{fuse:0s,Fuse:0s,NoGravity:1b,Motion:[0.0d,0.0d,0.0d],Tags:["mom_tnt"]}'
        )


def _momentum_to_end(ctx: TestContext):
    ver = _mc_version(ctx)
    gate = ctx.alloc_pos(dy=64)
    # 1.21.3~1.21.4 的实体方块碰撞检测只采样移动终点，故同时在 tick 1 终点处铺设 3×3 末地门确保进入传送门标记
    ctx.set_block(gate, "end_portal")
    ctx.ensure_chunk_loaded(gate.offset(dx=10, dz=2), OVERWORLD)
    ctx.fill(gate.offset(dx=9, dz=1), gate.offset(dx=11, dz=3), "end_portal")
    ctx.assert_block(gate.offset(dx=10, dz=2), "end_portal")
    vanilla = BlockPos(100, 49, 0)
    custom = BlockPos(-152, 140, 40)
    for pos in (vanilla, vanilla.offset(dx=16), custom):
        ctx.ensure_chunk_loaded(pos, END)

    try:
        with ctx.frozen_ticks():
            # 使用高空自定义平台 (-152,140,40) 避免关闭对照时旋转后的 +Z 高速物品撞上主岛地形导致 Z 分量被碰撞清零；
            # 另覆盖 vanilla 平台（清理 +X 飞行走廊）确认原版平台路径同样保留 +X 高速动量。
            for enabled, platform_value, center in (
                (False, "-152,140,40", custom),
                (True, "-152,140,40", custom),
                (True, "vanilla", vanilla),
            ):
                ctx.set_carpet_rule("endPortalMomentumPreservation", str(enabled).lower(), "false")
                ctx.set_carpet_rule("customEndPlatformPosition", platform_value, "vanilla")
                ctx.fill(center.offset(-2, -1, -2), center.offset(2, 2, 2), "air", END)
                if platform_value == "vanilla":
                    ctx.fill(vanilla.offset(-2, 0, -2), vanilla.offset(20, 6, 6), "air", END)
                try:
                    # /summon 会经过 Entity.load() 清零 |v|>10.0，故以 9.5 生成再用 TNT 在 tick 1 移动后位置正后方推过 10.0
                    ctx.rcon_expect_success(
                        f"summon item {gate.x + 0.5} {gate.y + 0.2} {gate.z + 0.5} "
                        '{Item:{id:"minecraft:stone",count:1},NoGravity:1b,Invulnerable:1b,'
                        'Rotation:[0.0f,0.0f],Motion:[9.5d,0.0d,2.0d],Tags:["mom_to_end"]}'
                    )
                    _summon_tnt_boost(ctx, OVERWORLD, gate.x + 9.2, gate.y + 0.2, gate.z + 2.5, count=6)
                    ctx.step_ticks(2)
                    target_sel = f"@e[type=item,tag=mom_to_end,x={center.x},y={center.y},z={center.z},distance=..64,limit=1]"
                    ctx.rcon_expect_success(f"execute in {END} if entity {target_sel}", expected_result=1)
                    motion = _read_vec(ctx, END, target_sel, "Motion", 3)
                    pos = _read_vec(ctx, END, target_sel, "Pos", 3)
                    rot = _read_vec(ctx, END, target_sel, "Rotation", 2)
                    # 原版进入末地后朝向固定为 WEST (90°)
                    _assert_close(rot[0], 90.0, 0.5, f"enabled={enabled} platform={platform_value} yaw")
                    if enabled:
                        # 经过 TNT 加速与空气阻力后 X 仍须明显大于 10.0，且保持 +X/+Z 方向
                        if motion[0] <= 10.0 or motion[2] <= 1.5:
                            raise TestAssertionError(
                                f"开启后进末地动量未完整保留 (platform={platform_value}): {motion}",
                                channel="world",
                                details={"motion": motion},
                            )
                        if platform_value != "vanilla":
                            # 自定义平台中心 (-152,140,40)，实体落地 Y 应处于中心上方一格附近（含 TNT 轻微抬升）
                            if not (center.y <= pos[1] <= center.y + 4.0):
                                raise TestAssertionError(
                                    f"自定义平台 Y 落点异常: pos={pos}, center={center}",
                                    channel="world",
                                    details={"pos": pos, "center": (center.x, center.y, center.z)},
                                )
                            ctx.assert_block(center.offset(dy=-1), "obsidian", END)
                    else:
                        if ver < (1, 21, 9):
                            # 1.21.3~1.21.8: Entity.load 清零 |x|>10.0，剩余 z≈2.0 经 ROTATE_DELTA 转到 X 轴附近
                            if abs(motion[0]) > 2.5 or abs(motion[2]) > 0.5:
                                raise TestAssertionError(
                                    f"关闭时 1.21.3~1.21.8 对照未体现高速清零/旋转: {motion}",
                                    channel="world",
                                    details={"motion": motion},
                                )
                        else:
                            # 1.21.9+: ROTATE_DELTA 按 -90° 旋转，原本主轴 X 应转至 Z 主轴且 |z|>10.0
                            if abs(motion[2]) <= 10.0 or abs(motion[2]) <= abs(motion[0]):
                                raise TestAssertionError(
                                    f"关闭时 1.21.9+ 对照未体现旋转: {motion}",
                                    channel="world",
                                    details={"motion": motion},
                                )
                finally:
                    ctx.rcon("execute in minecraft:the_end run kill @e[tag=mom_to_end]")
                    ctx.rcon("kill @e[tag=mom_to_end]")
                    ctx.rcon("kill @e[tag=mom_tnt]")
    finally:
        ctx.rcon("execute in minecraft:the_end run fill -154 139 38 -150 142 42 air")


def _momentum_to_overworld(ctx: TestContext):
    ver = _mc_version(ctx)
    end_gate = BlockPos(160, 120, 0)
    spawn = BlockPos(4200, 140, 0)
    ctx.ensure_chunk_loaded(end_gate, END)
    ctx.ensure_chunk_loaded(end_gate.offset(dx=10, dz=2), END)
    ctx.ensure_chunk_loaded(spawn, OVERWORLD)
    ctx.set_block(end_gate, "end_portal", END)
    ctx.fill(end_gate.offset(dx=9, dz=1), end_gate.offset(dx=11, dz=3), "end_portal", END)
    ctx.assert_block(end_gate.offset(dx=10, dz=2), "end_portal", END)
    ctx.fill(spawn.offset(-16, -2, -16), spawn.offset(16, 6, 16), "air", OVERWORLD)

    try:
        if ver >= (1, 21, 9):
            ctx.rcon_expect_success(f"setworldspawn {spawn.xyz} 90 30")
        elif ver >= (1, 21, 6):
            ctx.rcon_expect_success(f"setworldspawn {spawn.xyz} 90")
        else:
            ctx.rcon_expect_success(f"setworldspawn {spawn.xyz}")

        with ctx.frozen_ticks():
            for enabled in (False, True):
                ctx.set_carpet_rule("endPortalMomentumPreservation", str(enabled).lower(), "false")
                try:
                    ctx.rcon_expect_success(
                        f"execute in {END} run summon item {end_gate.x + 0.5} {end_gate.y + 0.2} {end_gate.z + 0.5} "
                        '{Item:{id:"minecraft:stone",count:1},NoGravity:1b,Invulnerable:1b,'
                        'Rotation:[0.0f,0.0f],Motion:[9.5d,0.0d,2.0d],Tags:["mom_to_ow"]}'
                    )
                    _summon_tnt_boost(ctx, END, end_gate.x + 9.2, end_gate.y + 0.2, end_gate.z + 2.5, count=6)
                    ctx.step_ticks(2)
                    # adjustSpawnLocation 会落到出生点柱状高度图表面（可能远低于 y=140），使用 distance=..256 覆盖整条 Y 轴且排除末地端
                    target_sel = f"@e[type=item,tag=mom_to_ow,x={spawn.x},y=64,z={spawn.z},distance=..256,limit=1]"
                    ctx.rcon_expect_success(f"execute in {OVERWORLD} if entity {target_sel}", expected_result=1)
                    motion = _read_vec(ctx, OVERWORLD, target_sel, "Motion", 3)
                    rot = _read_vec(ctx, OVERWORLD, target_sel, "Rotation", 2)
                    # 校验朝向仍按原版出生点角度逻辑变化
                    expected_yaw = 90.0 if ver >= (1, 21, 6) else 0.0
                    _assert_close(rot[0], expected_yaw, 0.5, f"enabled={enabled} 回主世界 yaw")
                    if ver >= (1, 21, 9):
                        _assert_close(rot[1], 30.0, 0.5, f"enabled={enabled} 回主世界 pitch")
                    if enabled:
                        if motion[0] <= 10.0 or motion[2] <= 1.5:
                            raise TestAssertionError(
                                f"开启后回主世界动量未完整保留: {motion}",
                                channel="world",
                                details={"motion": motion},
                            )
                    else:
                        if ver >= (1, 21, 9):
                            # xRot(-30°) + yRot(-90°) 将原本主轴 +X 旋转至 +Z，且 |z| > 10.0、|z| > |x|
                            if abs(motion[2]) <= 10.0 or abs(motion[2]) <= abs(motion[0]) or abs(motion[0]) <= 1.0:
                                raise TestAssertionError(
                                    f"关闭时 1.21.9+ 回主世界对照未体现出生点 yaw/pitch 旋转: {motion}",
                                    channel="world",
                                    details={"motion": motion},
                                )
                        elif ver >= (1, 21, 6):
                            # 1.21.6~1.21.8: |x|>10.0 清零且 z≈2.0 被按 -90° 旋转
                            if abs(motion[0]) > 2.5 or abs(motion[2]) > 0.5:
                                raise TestAssertionError(
                                    f"关闭时 1.21.6~1.21.8 回主世界对照未体现清零/旋转: {motion}",
                                    channel="world",
                                    details={"motion": motion},
                                )
                        else:
                            # 1.21.3~1.21.5: |x|>10.0 被 Entity.load 清零
                            if abs(motion[0]) > 0.1:
                                raise TestAssertionError(
                                    f"关闭时 1.21.3~1.21.5 回主世界对照未体现 >10.0 清零: {motion}",
                                    channel="world",
                                    details={"motion": motion},
                                )
                finally:
                    ctx.rcon(f"execute in {OVERWORLD} run kill @e[tag=mom_to_ow]")
                    ctx.rcon(f"execute in {END} run kill @e[tag=mom_to_ow]")
                    ctx.rcon(f"execute in {END} run kill @e[tag=mom_tnt]")
    finally:
        ctx.rcon(f"execute in {END} run fill {end_gate.xyz} {end_gate.offset(dx=11, dz=3).xyz} air")
        if ver >= (1, 21, 9):
            ctx.rcon("setworldspawn 0 64 0 0 0")
        elif ver >= (1, 21, 6):
            ctx.rcon("setworldspawn 0 64 0 0")
        else:
            ctx.rcon("setworldspawn 0 64 0")


def _momentum_minecart(ctx: TestContext):
    ver = _mc_version(ctx)
    # 使用末地→主世界方向：因主世界先于末地 tick，step_ticks(2) 结束时可直接观测传送后、comeOffTrack 截断前的原始速度
    end_gate = BlockPos(160, 120, 0)
    spawn = BlockPos(4200, 140, 0)
    ctx.ensure_chunk_loaded(end_gate, END)
    ctx.ensure_chunk_loaded(end_gate.offset(dx=10, dz=2), END)
    ctx.ensure_chunk_loaded(spawn, OVERWORLD)
    ctx.set_block(end_gate, "end_portal", END)
    ctx.assert_block(end_gate, "end_portal", END)
    ctx.fill(spawn.offset(-8, -2, -8), spawn.offset(8, 6, 8), "air", OVERWORLD)

    try:
        if ver >= (1, 21, 9):
            ctx.rcon_expect_success(f"setworldspawn {spawn.xyz} 90 0")
        elif ver >= (1, 21, 6):
            ctx.rcon_expect_success(f"setworldspawn {spawn.xyz} 90")
        else:
            ctx.rcon_expect_success(f"setworldspawn {spawn.xyz}")

        with ctx.frozen_ticks():
            for enabled in (False, True):
                ctx.set_carpet_rule("endPortalMomentumPreservation", str(enabled).lower(), "false")
                try:
                    ctx.rcon_expect_success(
                        f"execute in {END} run summon minecart {end_gate.x + 0.5} {end_gate.y + 0.2} {end_gate.z + 0.5} "
                        '{NoGravity:1b,Invulnerable:1b,Rotation:[0.0f,0.0f],Motion:[0.4d,0.0d,0.0d],Tags:["mom_cart"]}'
                    )
                    _summon_tnt_boost(ctx, END, end_gate.x + 0.1, end_gate.y + 0.2, end_gate.z + 0.5, count=4)
                    ctx.step_ticks(2)
                    target_sel = f"@e[type=minecart,tag=mom_cart,x={spawn.x},y=64,z={spawn.z},distance=..256,limit=1]"
                    ctx.rcon_expect_success(f"execute in {OVERWORLD} if entity {target_sel}", expected_result=1)
                    motion = _read_vec(ctx, OVERWORLD, target_sel, "Motion", 3)
                    if enabled:
                        if motion[0] <= 0.8 or abs(motion[2]) >= 0.05:
                            raise TestAssertionError(
                                f"开启后矿车高速水平动量未完整保留: {motion}",
                                channel="world",
                                details={"motion": motion},
                            )
                    else:
                        if ver >= (1, 21, 6):
                            # OldMinecartBehavior.getKnownMovement 截断至 [-0.4, 0.4]，且 yaw=90 旋转至 Z 轴
                            if abs(motion[0]) > 0.05 or abs(motion[2]) > 0.41 or abs(motion[2]) < 0.3:
                                raise TestAssertionError(
                                    f"关闭时矿车对照未体现截断/旋转: {motion}",
                                    channel="world",
                                    details={"motion": motion},
                                )
                        else:
                            # 1.21.3~1.21.5 无出生点角度旋转，仅体现水平截断至 0.4
                            if motion[0] > 0.41 or motion[0] < 0.3:
                                raise TestAssertionError(
                                    f"关闭时 1.21.3~1.21.5 矿车对照未体现截断至 0.4: {motion}",
                                    channel="world",
                                    details={"motion": motion},
                                )
                finally:
                    ctx.rcon(f"execute in {OVERWORLD} run kill @e[tag=mom_cart]")
                    ctx.rcon(f"execute in {END} run kill @e[tag=mom_cart]")
                    ctx.rcon(f"execute in {END} run kill @e[tag=mom_tnt]")
    finally:
        ctx.rcon(f"execute in {END} run setblock {end_gate.xyz} air")
        if ver >= (1, 21, 9):
            ctx.rcon("setworldspawn 0 64 0 0 0")
        elif ver >= (1, 21, 6):
            ctx.rcon("setworldspawn 0 64 0 0")
        else:
            ctx.rcon("setworldspawn 0 64 0")


# 运行器没有跳过状态，1.21.1 在收集阶段排除 MC >= 1.21.2 规则用例，避免空跑记为通过。
_parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
_parser.add_argument("--mc-version", default="1.21.11")
if tuple(map(int, _parser.parse_known_args()[0].mc_version.split("."))) >= (1, 21, 3):
    SUITE.case("DIMENSION-MECHANICS-04", title="末地传送门进末地高速动量保留与自定义平台联动")(_momentum_to_end)
    SUITE.case("DIMENSION-MECHANICS-05", title="末地传送门回主世界动量保留及出生点角度隔离")(_momentum_to_overworld)
    SUITE.case("DIMENSION-MECHANICS-06", title="传统矿车高速水平动量穿过末地传送门")(_momentum_minecart)
