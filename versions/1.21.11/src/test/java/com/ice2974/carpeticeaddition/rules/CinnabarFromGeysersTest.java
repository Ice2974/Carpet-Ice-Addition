package com.ice2974.carpeticeaddition.rules;

import carpet.api.settings.Rule;
import carpet.api.settings.RuleCategory;
import com.ice2974.carpeticeaddition.settings.CarpetIceAddition2602Settings;
import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import com.ice2974.carpeticeaddition.translation.CarpetIceAdditionTranslations;
import java.lang.reflect.Field;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Random;
import java.util.Set;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 验证 {@code cinnabarFromGeysers} 的规则元数据、翻译规范、20 gt 节拍与同刻去重、
 * 1–4 格有效水柱水平扫描范围、确定性单格转化及蓄水池均匀随机抽样。
 *
 * <p>本测试覆盖共享纯逻辑与规则定义，不替代 MC >= 26.2 运行期 Mixin 织入或游戏内实机验收。
 */
class CinnabarFromGeysersTest {

    private boolean originalRuleValue;

    @BeforeEach
    void setUp() {
        originalRuleValue = CarpetIceAddition2602Settings.cinnabarFromGeysers;
    }

    @AfterEach
    void tearDown() {
        CarpetIceAddition2602Settings.cinnabarFromGeysers = originalRuleValue;
    }

    @Test
    void ruleMetadataAndDefaultStateMatchRequirements() throws NoSuchFieldException {
        Field field = CarpetIceAddition2602Settings.class.getField("cinnabarFromGeysers");
        Rule rule = field.getAnnotation(Rule.class);

        assertNotNull(rule, "cinnabarFromGeysers 字段必须带有 @Rule 注解");
        assertFalse(CarpetIceAddition2602Settings.cinnabarFromGeysers, "规则默认必须关闭");

        List<String> categories = Arrays.asList(rule.categories());
        assertTrue(categories.contains(CarpetIceAdditionSettings.ICE), "必须包含 ICE 分类");
        assertTrue(categories.contains(RuleCategory.FEATURE), "必须包含 FEATURE 分类");
        assertTrue(categories.contains(RuleCategory.SURVIVAL), "必须包含 SURVIVAL 分类");
    }

    @Test
    void translationsExistAndFollowConventions() {
        Map<String, String> zh = CarpetIceAdditionTranslations.get("zh_cn");
        Map<String, String> en = CarpetIceAdditionTranslations.get("en_us");

        assertEquals("间歇泉生成朱砂", zh.get("carpet.rule.cinnabarFromGeysers.name"));
        assertEquals(
                "活跃的间歇泉每秒将其水柱侧面的一块普通硫磺转化为朱砂",
                zh.get("carpet.rule.cinnabarFromGeysers.desc")
        );
        assertNull(en.get("carpet.rule.cinnabarFromGeysers.name"), "英文规则名默认使用内部名，不额外新增 .name");
        assertEquals(
                "Active geysers convert one adjacent sulfur block into cinnabar every second",
                en.get("carpet.rule.cinnabarFromGeysers.desc")
        );
    }

    @Test
    void respectsRuleToggleServerSideActiveStateIntervalAndSameTickGuard() {
        // 默认关闭时不尝试矿化
        assertFalse(CinnabarFromGeysersLogic.shouldAttemptMineralization(false, true, true, 20L, Long.MIN_VALUE));
        // 客户端不执行矿化
        assertFalse(CinnabarFromGeysersLogic.shouldAttemptMineralization(true, false, true, 20L, Long.MIN_VALUE));
        // 非活跃状态（DRY / WET / DORMANT）不执行矿化
        assertFalse(CinnabarFromGeysersLogic.shouldAttemptMineralization(true, true, false, 20L, Long.MIN_VALUE));

        // 仅在 20 gt 对齐刻允许矿化
        for (long tick = 0L; tick < 60L; tick++) {
            boolean expected = (tick % 20L) == 0L;
            assertEquals(
                    expected,
                    CinnabarFromGeysersLogic.shouldAttemptMineralization(true, true, true, tick, Long.MIN_VALUE),
                    "游戏刻 " + tick + " 的节拍对齐判定不符合预期"
            );
        }

        // 同刻去重守卫：同一间歇泉在相同 gameTime 内不得重复触发
        assertFalse(CinnabarFromGeysersLogic.shouldAttemptMineralization(true, true, true, 40L, 40L));
        // 下一个 20 gt 对齐刻允许继续触发
        assertTrue(CinnabarFromGeysersLogic.shouldAttemptMineralization(true, true, true, 60L, 40L));

        // 动态开关立即反映在规则字段上
        CarpetIceAddition2602Settings.cinnabarFromGeysers = true;
        assertTrue(CinnabarFromGeysersLogic.shouldAttemptMineralization(
                CarpetIceAddition2602Settings.cinnabarFromGeysers, true, true, 80L, 60L));
        CarpetIceAddition2602Settings.cinnabarFromGeysers = false;
        assertFalse(CinnabarFromGeysersLogic.shouldAttemptMineralization(
                CarpetIceAddition2602Settings.cinnabarFromGeysers, true, true, 100L, 80L));
    }

    @Test
    void clampsWaterColumnHeightToVanillaRangeOneToFour() {
        int originY = 64;
        assertEquals(0, CinnabarFromGeysersLogic.clampWaterColumnHeight(originY, originY));
        assertEquals(0, CinnabarFromGeysersLogic.clampWaterColumnHeight(originY, originY + 1));
        assertEquals(1, CinnabarFromGeysersLogic.clampWaterColumnHeight(originY, originY + 2));
        assertEquals(2, CinnabarFromGeysersLogic.clampWaterColumnHeight(originY, originY + 3));
        assertEquals(3, CinnabarFromGeysersLogic.clampWaterColumnHeight(originY, originY + 4));
        assertEquals(4, CinnabarFromGeysersLogic.clampWaterColumnHeight(originY, originY + 5));
        assertEquals(0, CinnabarFromGeysersLogic.clampWaterColumnHeight(originY, originY + 6));
    }

    @Test
    void inspectsExactHorizontalNeighborsForHeightsOneThroughFourAndExcludesNonAdjacentPositions() {
        BlockPos origin = new BlockPos(10, 64, -5);

        for (int height = 1; height <= 4; height++) {
            Set<BlockPos> visited = new HashSet<>();
            BlockPos selected = CinnabarFromGeysersLogic.selectSulfurCandidate(
                    origin,
                    height,
                    pos -> {
                        visited.add(pos.immutable());
                        return false;
                    },
                    bound -> 0
            );
            assertNull(selected);
            assertEquals(4 * height, visited.size(), "水柱高度 " + height + " 应精确扫描 " + (4 * height) + " 个水平邻接位置");

            for (int dy = 1; dy <= height; dy++) {
                for (Direction dir : Direction.Plane.HORIZONTAL) {
                    assertTrue(visited.contains(origin.offset(dir.getStepX(), dy, dir.getStepZ())));
                }
                // 排除水柱自身与对角线位置
                assertFalse(visited.contains(origin.above(dy)));
                assertFalse(visited.contains(origin.offset(1, dy, 1)));
                assertFalse(visited.contains(origin.offset(1, dy, -1)));
                assertFalse(visited.contains(origin.offset(-1, dy, 1)));
                assertFalse(visited.contains(origin.offset(-1, dy, -1)));
            }
            // 排除热源层、强效硫磺层及喷口空气层
            assertFalse(visited.contains(origin.offset(1, -1, 0)));
            assertFalse(visited.contains(origin.offset(1, 0, 0)));
            assertFalse(visited.contains(origin.offset(1, height + 1, 0)));
        }
    }

    @Test
    void singleCandidateIsAlwaysSelectedDeterministically() {
        BlockPos origin = new BlockPos(0, 10, 0);
        Random random = new Random(202604L);

        for (int dy = 1; dy <= 4; dy++) {
            for (Direction dir : Direction.Plane.HORIZONTAL) {
                BlockPos target = origin.offset(dir.getStepX(), dy, dir.getStepZ());
                for (int trial = 0; trial < 20; trial++) {
                    BlockPos chosen = CinnabarFromGeysersLogic.selectSulfurCandidate(
                            origin,
                            4,
                            pos -> pos.equals(target),
                            random::nextInt
                    );
                    assertEquals(target, chosen, "存在唯一候选时必须 100% 确定性选中该位置");
                }
            }
        }

        // 无效参数或无候选时返回 null
        assertNull(CinnabarFromGeysersLogic.selectSulfurCandidate(null, 1, pos -> true, random::nextInt));
        assertNull(CinnabarFromGeysersLogic.selectSulfurCandidate(origin, 0, pos -> true, random::nextInt));
        assertNull(CinnabarFromGeysersLogic.selectSulfurCandidate(origin, 5, pos -> true, random::nextInt));
    }

    @Test
    void reservoirSamplingSelectsUniformlyAcrossAllSixteenPositions() {
        BlockPos origin = new BlockPos(0, 64, 0);
        Random random = new Random(123456789L);
        Map<BlockPos, Integer> counts = new HashMap<>();
        int trials = 16_000;

        for (int i = 0; i < trials; i++) {
            BlockPos chosen = CinnabarFromGeysersLogic.selectSulfurCandidate(
                    origin,
                    4,
                    pos -> true,
                    random::nextInt
            );
            assertNotNull(chosen);
            counts.merge(chosen, 1, Integer::sum);
        }

        assertEquals(16, counts.size(), "16 个有效位置均应被选中");
        for (Map.Entry<BlockPos, Integer> entry : counts.entrySet()) {
            int count = entry.getValue();
            assertTrue(
                    count >= 850 && count <= 1150,
                    "蓄水池抽样应对 16 个候选保持均匀分布（期望 1000），位置 " + entry.getKey() + " 实际次数: " + count
            );
        }
    }

    @Test
    void sharedCandidatesBetweenAdjacentGeysersConvertDistinctBlocksWithoutConflict() {
        BlockPos geyserA = new BlockPos(0, 64, 0);
        BlockPos geyserB = new BlockPos(2, 64, 0);
        BlockPos sharedMid = new BlockPos(1, 65, 0);
        BlockPos extraB = new BlockPos(3, 65, 0);

        Set<BlockPos> sulfurBlocks = new HashSet<>(List.of(sharedMid, extraB));
        Random random = new Random(42L);

        // 第一座间歇泉转化共享位置 sharedMid
        BlockPos first = CinnabarFromGeysersLogic.selectSulfurCandidate(
                geyserA, 1, pos -> sulfurBlocks.contains(pos.immutable()), random::nextInt);
        assertEquals(sharedMid, first);
        assertTrue(sulfurBlocks.remove(first));

        // 同一游戏刻第二座间歇泉实时重读剩余候选，只能选中未转化的 extraB，不会重复转化 sharedMid
        BlockPos second = CinnabarFromGeysersLogic.selectSulfurCandidate(
                geyserB, 1, pos -> sulfurBlocks.contains(pos.immutable()), random::nextInt);
        assertEquals(extraB, second);
        assertNotEquals(first, second);
        assertTrue(sulfurBlocks.remove(second));

        // 候选耗尽后不再执行转化
        BlockPos third = CinnabarFromGeysersLogic.selectSulfurCandidate(
                geyserB, 1, pos -> sulfurBlocks.contains(pos.immutable()), random::nextInt);
        assertNull(third);
    }
}
