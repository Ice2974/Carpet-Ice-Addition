package com.ice2974.carpeticeaddition.rules;

import carpet.api.settings.Rule;
import carpet.api.settings.RuleCategory;
import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import com.ice2974.carpeticeaddition.translation.CarpetIceAdditionTranslations;
import java.lang.reflect.Field;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import net.minecraft.world.damagesource.DamageSource;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 验证 {@code sonicBoomDropsEchoShards} 的规则元数据、翻译规范、
 * 完整条件真值表、动态开关行为与空参数安全性。
 *
 * <p>本测试验证共享纯逻辑与规则定义，不替代全版本运行期 Mixin 织入或游戏内实机验收。
 */
class SonicBoomDropsEchoShardsTest {

    private boolean originalRuleValue;

    @BeforeEach
    void setUp() {
        originalRuleValue = CarpetIceAdditionSettings.sonicBoomDropsEchoShards;
    }

    @AfterEach
    void tearDown() {
        CarpetIceAdditionSettings.sonicBoomDropsEchoShards = originalRuleValue;
    }

    @Test
    void ruleMetadataAndDefaultStateMatchRequirements() throws NoSuchFieldException {
        Field field = CarpetIceAdditionSettings.class.getField("sonicBoomDropsEchoShards");
        Rule rule = field.getAnnotation(Rule.class);

        assertNotNull(rule, "sonicBoomDropsEchoShards 字段必须带有 @Rule 注解");
        assertFalse(CarpetIceAdditionSettings.sonicBoomDropsEchoShards, "规则默认必须关闭");

        List<String> categories = Arrays.asList(rule.categories());
        assertTrue(categories.contains(CarpetIceAdditionSettings.ICE), "必须包含 ICE 分类");
        assertTrue(categories.contains(RuleCategory.FEATURE), "必须包含 FEATURE 分类");
        assertTrue(categories.contains(RuleCategory.SURVIVAL), "必须包含 SURVIVAL 分类");
    }

    @Test
    void translationsExistAndFollowConventions() {
        Map<String, String> zh = CarpetIceAdditionTranslations.get("zh_cn");
        Map<String, String> en = CarpetIceAdditionTranslations.get("en_us");

        assertEquals("音波击杀掉落回响碎片", zh.get("carpet.rule.sonicBoomDropsEchoShards.name"));
        assertEquals(
                "被坚守者音波攻击直接杀死且满足原版战利品掉落条件的非玩家生物会额外掉落一个回响碎片",
                zh.get("carpet.rule.sonicBoomDropsEchoShards.desc")
        );
        assertNull(en.get("carpet.rule.sonicBoomDropsEchoShards.name"), "英文规则名默认使用内部名，不额外新增 .name");
        assertEquals(
                "Non-player mobs directly killed by a warden's sonic boom drop one additional echo shard if vanilla loot-dropping conditions are met",
                en.get("carpet.rule.sonicBoomDropsEchoShards.desc")
        );
    }

    @Test
    void evaluatesCompleteTruthTableWithSingleValidCombination() {
        boolean[] flags = {false, true};
        int trueCount = 0;

        for (boolean ruleEnabled : flags) {
            for (boolean victimIsPlayer : flags) {
                for (boolean isSonicBoom : flags) {
                    for (boolean attackerIsWarden : flags) {
                        for (boolean directAttackerIsWarden : flags) {
                            boolean expected = ruleEnabled
                                    && !victimIsPlayer
                                    && isSonicBoom
                                    && attackerIsWarden
                                    && directAttackerIsWarden;
                            boolean actual = SonicBoomDropsEchoShardsHelper.shouldDropEchoShard(
                                    ruleEnabled,
                                    victimIsPlayer,
                                    isSonicBoom,
                                    attackerIsWarden,
                                    directAttackerIsWarden
                            );
                            assertEquals(expected, actual);
                            if (actual) {
                                trueCount++;
                            }
                        }
                    }
                }
            }
        }

        assertEquals(1, trueCount, "全部 32 种布尔组合中仅允许唯一合法组合触发额外掉落");
    }

    @Test
    void matchesApprovedDesignScenarios() {
        // 有效场景：规则开启 + 非玩家生物 + 坚守者音波直接击杀
        assertTrue(SonicBoomDropsEchoShardsHelper.shouldDropEchoShard(true, false, true, true, true));

        // 规则关闭：不触发
        assertFalse(SonicBoomDropsEchoShardsHelper.shouldDropEchoShard(false, false, true, true, true));

        // 玩家或 Carpet 假人（同属 Player）：排除
        assertFalse(SonicBoomDropsEchoShardsHelper.shouldDropEchoShard(true, true, true, true, true));

        // 坚守者近战击杀或击退后摔死（非 SONIC_BOOM 伤害类型）：排除
        assertFalse(SonicBoomDropsEchoShardsHelper.shouldDropEchoShard(true, false, false, true, true));
        assertFalse(SonicBoomDropsEchoShardsHelper.shouldDropEchoShard(true, false, false, false, false));

        // 无攻击者的 /damage sonic_boom 或非坚守者来源：排除
        assertFalse(SonicBoomDropsEchoShardsHelper.shouldDropEchoShard(true, false, true, false, false));
        assertFalse(SonicBoomDropsEchoShardsHelper.shouldDropEchoShard(true, false, true, true, false));
        assertFalse(SonicBoomDropsEchoShardsHelper.shouldDropEchoShard(true, false, true, false, true));
    }

    @Test
    void reflectsDynamicRuleToggleImmediately() {
        CarpetIceAdditionSettings.sonicBoomDropsEchoShards = false;
        assertFalse(SonicBoomDropsEchoShardsHelper.shouldDropEchoShard(
                CarpetIceAdditionSettings.sonicBoomDropsEchoShards, false, true, true, true));

        CarpetIceAdditionSettings.sonicBoomDropsEchoShards = true;
        assertTrue(SonicBoomDropsEchoShardsHelper.shouldDropEchoShard(
                CarpetIceAdditionSettings.sonicBoomDropsEchoShards, false, true, true, true));

        CarpetIceAdditionSettings.sonicBoomDropsEchoShards = false;
        assertFalse(SonicBoomDropsEchoShardsHelper.shouldDropEchoShard(
                CarpetIceAdditionSettings.sonicBoomDropsEchoShards, false, true, true, true));
    }

    @Test
    void handlesNullArgumentsSafelyAtRuntimeEntryPoints() {
        DamageSource dummySource = new DamageSource(null);

        CarpetIceAdditionSettings.sonicBoomDropsEchoShards = false;
        assertFalse(SonicBoomDropsEchoShardsHelper.shouldDropEchoShard(null, null));
        assertFalse(SonicBoomDropsEchoShardsHelper.shouldDropEchoShard(null, dummySource));
        assertDoesNotThrow(() -> SonicBoomDropsEchoShardsHelper.tryDropEchoShard(null, null, null));

        CarpetIceAdditionSettings.sonicBoomDropsEchoShards = true;
        assertFalse(SonicBoomDropsEchoShardsHelper.shouldDropEchoShard(null, null));
        assertFalse(SonicBoomDropsEchoShardsHelper.shouldDropEchoShard(null, dummySource));
        assertDoesNotThrow(() -> SonicBoomDropsEchoShardsHelper.tryDropEchoShard(null, null, dummySource));
    }
}
