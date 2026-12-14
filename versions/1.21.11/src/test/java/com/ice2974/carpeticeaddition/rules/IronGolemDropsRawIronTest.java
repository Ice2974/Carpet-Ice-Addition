package com.ice2974.carpeticeaddition.rules;

import carpet.api.settings.Rule;
import carpet.api.settings.RuleCategory;
import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import com.ice2974.carpeticeaddition.translation.CarpetIceAdditionTranslations;
import java.lang.reflect.Field;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import net.minecraft.util.RandomSource;
import net.minecraft.world.entity.LivingEntity;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 验证 {@code ironGolemDropsRawIron} 的规则元数据、翻译规范、
 * 条件判定真值表、3～5 闭区间掉落掷骰、动态开关与空参数安全性。
 *
 * <p>本测试验证共享纯逻辑与规则定义，不替代全版本运行期 Mixin 织入或游戏内实机验收。
 */
class IronGolemDropsRawIronTest {

    private boolean originalRuleValue;

    @BeforeEach
    void setUp() {
        originalRuleValue = CarpetIceAdditionSettings.ironGolemDropsRawIron;
    }

    @AfterEach
    void tearDown() {
        CarpetIceAdditionSettings.ironGolemDropsRawIron = originalRuleValue;
    }

    @Test
    void ruleMetadataAndDefaultStateMatchRequirements() throws NoSuchFieldException {
        Field field = CarpetIceAdditionSettings.class.getField("ironGolemDropsRawIron");
        Rule rule = field.getAnnotation(Rule.class);

        assertNotNull(rule, "ironGolemDropsRawIron 字段必须带有 @Rule 注解");
        assertFalse(CarpetIceAdditionSettings.ironGolemDropsRawIron, "规则默认必须关闭");

        List<String> categories = Arrays.asList(rule.categories());
        assertEquals(3, categories.size(), "分类集合应保持 {ICE, FEATURE, SURVIVAL}");
        assertTrue(categories.contains(CarpetIceAdditionSettings.ICE), "必须包含 ICE 分类");
        assertTrue(categories.contains(RuleCategory.FEATURE), "必须包含 FEATURE 分类");
        assertTrue(categories.contains(RuleCategory.SURVIVAL), "必须包含 SURVIVAL 分类");
    }

    @Test
    void oldRuleFieldIsRemoved() {
        assertThrows(
                NoSuchFieldException.class,
                () -> CarpetIceAdditionSettings.class.getField("renewableRawIron")
        );
    }

    @Test
    void translationsExistAndFollowConventions() {
        Map<String, String> zh = CarpetIceAdditionTranslations.get("zh_cn");
        Map<String, String> en = CarpetIceAdditionTranslations.get("en_us");

        assertEquals("铁傀儡掉落粗铁", zh.get("carpet.rule.ironGolemDropsRawIron.name"));
        assertEquals("铁傀儡死亡时额外掉落 3-5 个粗铁", zh.get("carpet.rule.ironGolemDropsRawIron.desc"));
        assertNull(en.get("carpet.rule.ironGolemDropsRawIron.name"), "英文规则名默认使用内部名，不额外新增 .name");
        assertEquals(
                "Iron golems drop 3 to 5 additional raw iron on death",
                en.get("carpet.rule.ironGolemDropsRawIron.desc")
        );

        assertNull(zh.get("carpet.rule.renewableRawIron.name"));
        assertNull(zh.get("carpet.rule.renewableRawIron.desc"));
        assertNull(en.get("carpet.rule.renewableRawIron.desc"));
    }

    @Test
    void evaluatesCompleteTruthTable() {
        boolean[] flags = {false, true};
        int trueCount = 0;

        for (boolean ruleEnabled : flags) {
            for (boolean isIronGolem : flags) {
                boolean expected = ruleEnabled && isIronGolem;
                boolean actual = IronGolemDropsRawIronHelper.shouldDropRawIron(ruleEnabled, isIronGolem);
                assertEquals(expected, actual);
                if (actual) {
                    trueCount++;
                }
            }
        }

        assertEquals(1, trueCount, "仅当规则开启且实体为铁傀儡时才触发额外掉落");
    }

    @Test
    void rolledCountAlwaysStaysWithinClosedRangeAndCoversAllValues() {
        RandomSource random = RandomSource.create(20261214L);
        boolean[] seen = new boolean[IronGolemDropsRawIronHelper.RAW_IRON_MAX + 2];

        for (int i = 0; i < 10_000; i++) {
            int count = IronGolemDropsRawIronHelper.rollRawIronCount(random);
            assertTrue(
                    count >= IronGolemDropsRawIronHelper.RAW_IRON_MIN
                            && count <= IronGolemDropsRawIronHelper.RAW_IRON_MAX,
                    "rolled count out of range: " + count
            );
            seen[count] = true;
        }

        for (int count = IronGolemDropsRawIronHelper.RAW_IRON_MIN;
                count <= IronGolemDropsRawIronHelper.RAW_IRON_MAX;
                count++) {
            assertTrue(seen[count], "count " + count + " must be reachable");
        }
        assertFalse(seen[IronGolemDropsRawIronHelper.RAW_IRON_MIN - 1]);
        assertFalse(seen[IronGolemDropsRawIronHelper.RAW_IRON_MAX + 1]);
    }

    @Test
    void reflectsDynamicRuleToggleImmediately() {
        CarpetIceAdditionSettings.ironGolemDropsRawIron = false;
        assertFalse(IronGolemDropsRawIronHelper.shouldDropRawIron(
                CarpetIceAdditionSettings.ironGolemDropsRawIron, true));

        CarpetIceAdditionSettings.ironGolemDropsRawIron = true;
        assertTrue(IronGolemDropsRawIronHelper.shouldDropRawIron(
                CarpetIceAdditionSettings.ironGolemDropsRawIron, true));

        CarpetIceAdditionSettings.ironGolemDropsRawIron = false;
        assertFalse(IronGolemDropsRawIronHelper.shouldDropRawIron(
                CarpetIceAdditionSettings.ironGolemDropsRawIron, true));
    }

    @Test
    void handlesNullArgumentsSafely() {
        CarpetIceAdditionSettings.ironGolemDropsRawIron = false;
        assertFalse(IronGolemDropsRawIronHelper.shouldDropRawIron((LivingEntity) null));
        assertDoesNotThrow(() -> IronGolemDropsRawIronHelper.tryDropRawIron(null, null));

        CarpetIceAdditionSettings.ironGolemDropsRawIron = true;
        assertFalse(IronGolemDropsRawIronHelper.shouldDropRawIron((LivingEntity) null));
        assertDoesNotThrow(() -> IronGolemDropsRawIronHelper.tryDropRawIron(null, null));

        assertThrows(IllegalArgumentException.class, () -> IronGolemDropsRawIronHelper.rollRawIronCount(null));
    }
}
