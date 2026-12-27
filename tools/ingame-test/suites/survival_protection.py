"""生存与保护，适用于 settings.json 全部登记版本。

- enchantedGoldenAppleEffectRollback → SURVIVAL-PROTECTION-01：实吃附魔金苹果，对照四种效果等级和刻数，普通金苹果不变。
- voidDamageTriggersTotem → SURVIVAL-PROTECTION-02：致死虚空伤害、图腾消耗与复活，非致死和其他绕过无敌的伤害作边界。
- disablePlayerAttackingTamedMobs → SURVIVAL-PROTECTION-03：狼和马的主人、其他玩家、未驯服及环境伤害，比较生命值。
  1.21.9 起切换 PVP，旧版隔离服固定关闭 PVP。
- SURVIVAL-PROTECTION-04（受控反向）：关闭保护后故意期待零伤害，必须捕获主人对狼造成的 2 点伤害。
MANUAL（维护者）：旧版另在开启 PVP 的测试服由主人和其他玩家分别攻击宠物，仅主人受限。
图形客户端可对照食用后的效果栏和图腾动画，自动断言只覆盖服务端。
"""

import json

from harness.assertions import TestAssertionError, assert_equal
from harness.runner import SuiteRegistry, TestContext
from harness.server import RUN_OWNER_FILENAME

SUITE = SuiteRegistry(
    name="survival_protection",
    description="生存与保护",
    manual_only_notes=["旧版固定关闭 PVP，开启分支及图形客户端验收见 survival_protection 模块说明。"],
)


def _eat(ctx: TestContext, item: str, expected: dict[str, tuple[int, int]]) -> None:
    player = "PetApple"
    ctx.rcon(f"effect clear {player}")
    ctx.rcon_expect_success(f"execute unless data entity {player} active_effects[0]")
    ctx.rcon_expect_success(f"item replace entity {player} weapon.mainhand with {item}")
    ctx.rcon_expect_success(f"execute if items entity {player} weapon.mainhand {item}")
    # 玩家在冻结时仍可推进效果。首次出现效果即整表快照，避免分次 RCON 读取引入刻差。
    snapshot = "storage survival_protection:test effects"
    try:
        ctx.rcon(f"player {player} use continuous")
        ctx.wait_ticks(28)
        for _ in range(20):
            if ctx.exec_result(f"data modify {snapshot} set from entity {player} active_effects").success:
                break
            ctx.wait_ticks(1)
        else:
            raise AssertionError(f"{item} 食用后未捕获效果")
        ctx.rcon_expect_success(f"execute unless items entity {player} weapon.mainhand *")
        ctx.rcon_expect_success(f"data get {snapshot}", expected_result=len(expected))
        delays = set()
        for effect, (level, ticks) in expected.items():
            path = snapshot + '[{id:"minecraft:' + effect + '"}]'
            duration = ctx.rcon_expect_success(f"data get {path}.duration").result
            # 零级 amplifier 可在序列化时省略。
            amp = ctx.exec_result(f"data get {path}.amplifier")
            assert_equal(amp.result + 1 if amp.success else 1, level, note=f"{item} {effect}")
            delays.add(ticks - duration)
        assert_equal(len(delays), 1, note=f"{item} 各效果耗时不一致 {delays}")
        assert_equal(delays.pop() in range(3), True, note=f"{item} 首次快照应在 0~2 刻内")
    finally:
        ctx.rcon(f"player {player} stop")
        ctx.rcon(f"effect clear {player}")
        ctx.rcon(f"clear {player}")
        ctx.rcon(f"data remove {snapshot}")


@SUITE.case("SURVIVAL-PROTECTION-01", title="实吃两种金苹果并核对效果等级和持续刻数")
def apple(ctx: TestContext) -> None:
    ctx.spawn_fake_player("PetApple", ctx.alloc_pos(dx=4, dz=4))
    common = {"resistance": (1, 6000), "fire_resistance": (1, 6000)}
    rule = "enchantedGoldenAppleEffectRollback"
    ctx.set_carpet_rule(rule, "false", "false")
    _eat(ctx, "enchanted_golden_apple", {**common, "regeneration": (2, 400), "absorption": (4, 2400)})
    ctx.set_carpet_rule(rule, "true", "false")
    _eat(ctx, "enchanted_golden_apple", {**common, "regeneration": (5, 600), "absorption": (1, 2400)})
    _eat(ctx, "golden_apple", {"regeneration": (2, 100), "absorption": (1, 2400)})


def _cleanup(ctx: TestContext, xyz: str) -> None:
    ctx.rcon("kill @e[tag=pet_target]")
    for kind in ("item", "experience_orb"):
        ctx.rcon(f"execute positioned {xyz} run kill @e[type={kind},distance=..6]")


@SUITE.case("SURVIVAL-PROTECTION-02", title="虚空伤害仅在开启且致死时消耗图腾")
def totem(ctx: TestContext) -> None:
    pos = ctx.alloc_pos(dx=6, dz=6)
    target = "@e[type=cow,tag=pet_target,limit=1]"
    rule = "voidDamageTriggersTotem"
    hand = f"items entity {target} weapon.offhand totem_of_undying"
    # 空服首次强加载时，区块可能尚未开始追踪实体，先在正常刻速下确认目标可选。
    ctx.rcon_expect_success(f'summon cow {pos.xyz} {{Tags:["pet_target"],NoAI:1b}}')
    try:
        for _ in range(60):
            if ctx.exec_result(f"execute if entity {target}").success:
                break
            ctx.wait_ticks(1)
        else:
            raise AssertionError("强加载区块内未找到图腾测试实体")
    finally:
        _cleanup(ctx, pos.xyz)
    with ctx.frozen_ticks():
        for enabled, source, amount, hp in (
            ("false", "out_of_world", 40, 0),
            ("true", "out_of_world", 40, 1),
            ("true", "out_of_world", 4, 6),
            ("true", "generic_kill", 40, 0),
        ):
            ctx.set_carpet_rule(rule, enabled, "false")
            try:
                ctx.rcon_expect_success(f'summon cow {pos.xyz} {{Tags:["pet_target"],NoAI:1b}}')
                ctx.rcon_expect_success(f"data get entity {target} Health", expected_result=10)
                ctx.rcon_expect_success(f"item replace entity {target} weapon.offhand with totem_of_undying")
                ctx.rcon_expect_success(f"execute if {hand}", expected_result=1)
                ctx.rcon_expect_success(f"damage {target} {amount} {source}")
                if hp == 0:
                    ctx.rcon_expect_success(f"execute unless entity {target}")
                else:
                    ctx.rcon_expect_success(f"data get entity {target} Health 100", expected_result=hp * 100)
                    if hp == 1:
                        ctx.rcon_expect_success(f"execute unless items entity {target} weapon.offhand *")
                        ctx.rcon_expect_success(
                            f'execute if data entity {target} active_effects[{{id:"minecraft:regeneration"}}]'
                        )
                        ctx.rcon_expect_success(f"damage {target} 80 out_of_world")
                        ctx.rcon_expect_success(f"execute unless entity {target}")
                    else:
                        ctx.rcon_expect_success(f"execute if {hand}", expected_result=1)
            finally:
                _cleanup(ctx, pos.xyz)


def _attack(ctx: TestContext, xyz: str, kind: str, owner: str | None, source: str, blocked: bool) -> None:
    target = f"@e[type={kind},tag=pet_target,limit=1]"
    tame = ",Tame:1b" if kind == "horse" and owner else ""
    try:
        ctx.rcon_expect_success(f'summon {kind} {xyz} {{Tags:["pet_target"],NoAI:1b{tame}}}')
        if owner:
            ctx.rcon_expect_success(f"data modify entity {target} Owner set from entity {owner} UUID")
            ctx.rcon_expect_success(f"execute as {target} on owner if entity @s[name={owner}]")
        else:
            ctx.rcon_expect_success(f"execute unless data entity {target} Owner")
        if kind == "horse":
            ctx.rcon_expect_success(f"data get entity {target} Tame", expected_result=int(bool(owner)))
        health = f"data get entity {target} Health 100"
        before = ctx.rcon_expect_success(health).result
        outcome = ctx.exec_result(f"damage {target} 2 {source}")
        after = ctx.rcon_expect_success(health).result
        note = f"{kind} owner={owner} source={source} {outcome.feedback}"
        assert_equal(before - after, 0 if blocked else 200, channel="world", note=note)
        assert_equal(outcome.success, int(not blocked), note=note)
    finally:
        _cleanup(ctx, xyz)


def _set_pvp(ctx: TestContext, enabled: bool, *, note_prefix: str = "") -> None:
    # 26.3 起重复设置相同 gamerule 值返回 success=0，随后统一读回校验实际生效值。
    outcome = ctx.exec_result(f"gamerule pvp {str(enabled).lower()}")
    actual = ctx.rcon_expect_success("gamerule pvp").result
    expected = int(enabled)
    if actual != expected:
        prefix = f"{note_prefix}: " if note_prefix else ""
        raise TestAssertionError(
            f"{prefix}gamerule pvp 未生效: expected={expected}, actual={actual}, feedback={outcome.feedback!r}",
            channel="brigadier",
            details={"expected": expected, "actual": actual, "feedback": outcome.feedback},
        )


@SUITE.case("SURVIVAL-PROTECTION-03", title="PVP 与驯服归属决定玩家对狼和马的实际伤害")
def pets(ctx: TestContext) -> None:
    pos = ctx.alloc_pos(dx=6, dz=6)
    ctx.spawn_fake_player("petowner", pos.offset(dx=2))
    ctx.spawn_fake_player("petother", pos.offset(dx=4))
    version = json.loads((ctx.server.run_dir / RUN_OWNER_FILENAME).read_text(encoding="utf-8"))["mc_version"]
    toggle = tuple(map(int, version.split("."))) >= (1, 21, 9)
    original = ctx.rcon_expect_success("gamerule pvp").result if toggle else 0
    rule = "disablePlayerAttackingTamedMobs"
    attack = "player_attack by petowner"
    primary_exc: BaseException | None = None
    try:
        with ctx.frozen_ticks():
            for pvp in (True, False) if toggle else (False,):
                if toggle:
                    _set_pvp(ctx, pvp)
                for kind in ("wolf", "horse"):
                    ctx.set_carpet_rule(rule, "false", "false")
                    _attack(ctx, pos.xyz, kind, "petowner", attack, False)
                    ctx.set_carpet_rule(rule, "true", "false")
                    _attack(ctx, pos.xyz, kind, "petowner", attack, True)
                    _attack(ctx, pos.xyz, kind, "petother", attack, not pvp)
                    _attack(ctx, pos.xyz, kind, None, attack, False)
                    _attack(ctx, pos.xyz, kind, "petowner", "generic", False)
    except BaseException as exc:
        primary_exc = exc
        raise
    finally:
        if toggle:
            try:
                _set_pvp(ctx, bool(original), note_prefix="清理恢复失败")
            except TestAssertionError as cleanup_exc:
                if isinstance(primary_exc, TestAssertionError):
                    raise TestAssertionError(
                        f"{primary_exc}；同时{cleanup_exc}",
                        channel=getattr(primary_exc, "channel", cleanup_exc.channel),
                        details={
                            "primary_error": str(primary_exc),
                            "cleanup_error": cleanup_exc.details,
                        },
                    ) from primary_exc
                if primary_exc is not None:
                    # 保留运行器依赖的异常类型，清理失败随异常链进入回溯。
                    raise primary_exc from cleanup_exc
                raise


@SUITE.case(
    "SURVIVAL-PROTECTION-04",
    title="反向验证：关闭保护时不能把实际扣血误判为免伤",
    expect_failure=True,
    expected_error_substring="expected=0, actual=200",
)
def detect_damage(ctx: TestContext) -> None:
    pos = ctx.alloc_pos(dx=6, dz=6)
    ctx.spawn_fake_player("petprobe", pos.offset(dx=2))
    ctx.set_carpet_rule("disablePlayerAttackingTamedMobs", "false", "false")
    with ctx.frozen_ticks():
        _attack(ctx, pos.xyz, "wolf", "petprobe", "player_attack by petprobe", True)
