package com.ice2974.carpeticeaddition.rules;

import carpet.api.settings.Rule;
import carpet.api.settings.RuleCategory;
import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import com.ice2974.carpeticeaddition.translation.CarpetIceAdditionTranslations;
import java.lang.reflect.Field;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import net.minecraft.SharedConstants;
import net.minecraft.core.Direction;
import net.minecraft.server.Bootstrap;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.BubbleColumnBlock;
import net.minecraft.world.level.block.LiquidBlock;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.level.material.Fluids;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 验证 {@code tuffFromBubbleColumns} 规则的判定边界、元数据、翻译键及 Mixin 注解声明。
 *
 * <p>本测试覆盖共享判定逻辑与原版真实方块/流体实例，不替代 Mixin 运行时织入或游戏内实机测试。
 */
class TuffFromBubbleColumnsTest {

    private boolean originalRuleValue;

    @BeforeAll
    static void bootstrap() {
        SharedConstants.tryDetectVersion();
        Bootstrap.bootStrap();
    }

    @BeforeEach
    void setUp() {
        originalRuleValue = CarpetIceAdditionSettings.tuffFromBubbleColumns;
    }

    @AfterEach
    void tearDown() {
        CarpetIceAdditionSettings.tuffFromBubbleColumns = originalRuleValue;
    }

    @Test
    void ruleMetadataAndDefaultStateMatchRequirements() throws NoSuchFieldException {
        Field field = CarpetIceAdditionSettings.class.getField("tuffFromBubbleColumns");
        Rule rule = field.getAnnotation(Rule.class);

        assertNotNull(rule, "tuffFromBubbleColumns 字段必须带有 @Rule 注解");
        assertFalse(CarpetIceAdditionSettings.tuffFromBubbleColumns, "规则默认必须关闭");

        List<String> categories = Arrays.asList(rule.categories());
        assertTrue(categories.contains(CarpetIceAdditionSettings.ICE), "必须包含 ICE 分类");
        assertTrue(categories.contains(RuleCategory.FEATURE), "必须包含 FEATURE 分类");
        assertTrue(categories.contains(RuleCategory.SURVIVAL), "必须包含 SURVIVAL 分类");
    }

    @Test
    void translationsExistAndFollowConventions() {
        Map<String, String> zh = CarpetIceAdditionTranslations.get("zh_cn");
        Map<String, String> en = CarpetIceAdditionTranslations.get("en_us");

        assertEquals("气泡柱生成凝灰岩", zh.get("carpet.rule.tuffFromBubbleColumns.name"));
        assertEquals("岩浆向下流入下沉气泡柱时生成凝灰岩", zh.get("carpet.rule.tuffFromBubbleColumns.desc"));
        assertNull(en.get("carpet.rule.tuffFromBubbleColumns.name"), "英文规则名默认使用内部名，不额外新增 .name");
        assertEquals(
                "Lava flowing downward into a downward bubble column generates tuff",
                en.get("carpet.rule.tuffFromBubbleColumns.desc")
        );
    }

    @Test
    void ruleToggleControlsConversionImmediately() {
        BlockState downwardBubble = downwardBubbleColumn();

        CarpetIceAdditionSettings.tuffFromBubbleColumns = false;
        assertFalse(TuffFromBubbleColumnsHelper.shouldConvertToTuff(Fluids.LAVA, Direction.DOWN, downwardBubble));
        assertFalse(TuffFromBubbleColumnsHelper.shouldConvertToTuff(Fluids.FLOWING_LAVA, Direction.DOWN, downwardBubble));

        CarpetIceAdditionSettings.tuffFromBubbleColumns = true;
        assertTrue(TuffFromBubbleColumnsHelper.shouldConvertToTuff(Fluids.LAVA, Direction.DOWN, downwardBubble));
        assertTrue(TuffFromBubbleColumnsHelper.shouldConvertToTuff(Fluids.FLOWING_LAVA, Direction.DOWN, downwardBubble));

        CarpetIceAdditionSettings.tuffFromBubbleColumns = false;
        assertFalse(TuffFromBubbleColumnsHelper.shouldConvertToTuff(Fluids.LAVA, Direction.DOWN, downwardBubble));
    }

    @Test
    void onlyDownwardFlowDirectionTriggersConversion() {
        CarpetIceAdditionSettings.tuffFromBubbleColumns = true;
        BlockState downwardBubble = downwardBubbleColumn();

        for (Direction direction : Direction.values()) {
            boolean expected = direction == Direction.DOWN;
            assertEquals(
                    expected,
                    TuffFromBubbleColumnsHelper.shouldConvertToTuff(Fluids.LAVA, direction, downwardBubble),
                    "岩浆源在方向 " + direction + " 上的判定不符合预期"
            );
            assertEquals(
                    expected,
                    TuffFromBubbleColumnsHelper.shouldConvertToTuff(Fluids.FLOWING_LAVA, direction, downwardBubble),
                    "流动岩浆在方向 " + direction + " 上的判定不符合预期"
            );
        }
        assertFalse(TuffFromBubbleColumnsHelper.shouldConvertToTuff(Fluids.LAVA, null, downwardBubble));
    }

    @Test
    void distinguishesDownwardAndUpwardBubbleColumns() {
        CarpetIceAdditionSettings.tuffFromBubbleColumns = true;
        BlockState downwardBubble = downwardBubbleColumn();
        BlockState upwardBubble = Blocks.BUBBLE_COLUMN.defaultBlockState().setValue(BubbleColumnBlock.DRAG_DOWN, false);

        assertTrue(TuffFromBubbleColumnsHelper.isDownwardBubbleColumn(downwardBubble));
        assertFalse(TuffFromBubbleColumnsHelper.isDownwardBubbleColumn(upwardBubble));

        assertTrue(TuffFromBubbleColumnsHelper.shouldConvertToTuff(Fluids.LAVA, Direction.DOWN, downwardBubble));
        assertTrue(TuffFromBubbleColumnsHelper.shouldConvertToTuff(Fluids.FLOWING_LAVA, Direction.DOWN, downwardBubble));
        assertFalse(TuffFromBubbleColumnsHelper.shouldConvertToTuff(Fluids.LAVA, Direction.DOWN, upwardBubble));
        assertFalse(TuffFromBubbleColumnsHelper.shouldConvertToTuff(Fluids.FLOWING_LAVA, Direction.DOWN, upwardBubble));
    }

    @Test
    void acceptsVanillaLavaSourceAndFlowingLavaAndRejectsOtherFluids() {
        CarpetIceAdditionSettings.tuffFromBubbleColumns = true;
        BlockState downwardBubble = downwardBubbleColumn();

        assertTrue(TuffFromBubbleColumnsHelper.shouldConvertToTuff(Fluids.LAVA, Direction.DOWN, downwardBubble));
        assertTrue(TuffFromBubbleColumnsHelper.shouldConvertToTuff(Fluids.FLOWING_LAVA, Direction.DOWN, downwardBubble));

        assertFalse(TuffFromBubbleColumnsHelper.shouldConvertToTuff(Fluids.WATER, Direction.DOWN, downwardBubble));
        assertFalse(TuffFromBubbleColumnsHelper.shouldConvertToTuff(Fluids.FLOWING_WATER, Direction.DOWN, downwardBubble));
        assertFalse(TuffFromBubbleColumnsHelper.shouldConvertToTuff(Fluids.EMPTY, Direction.DOWN, downwardBubble));
        assertFalse(TuffFromBubbleColumnsHelper.shouldConvertToTuff(null, Direction.DOWN, downwardBubble));
    }

    @Test
    void preservesVanillaWaterWaterloggedBlocksAndOtherBlocks() {
        CarpetIceAdditionSettings.tuffFromBubbleColumns = true;

        BlockState plainWater = Blocks.WATER.defaultBlockState();
        BlockState waterloggedStairs = Blocks.OAK_STAIRS.defaultBlockState()
                .setValue(BlockStateProperties.WATERLOGGED, true);
        BlockState magmaBlock = Blocks.MAGMA_BLOCK.defaultBlockState();
        BlockState stone = Blocks.STONE.defaultBlockState();
        BlockState air = Blocks.AIR.defaultBlockState();

        for (BlockState nonTarget : List.of(plainWater, waterloggedStairs, magmaBlock, stone, air)) {
            assertFalse(
                    TuffFromBubbleColumnsHelper.isDownwardBubbleColumn(nonTarget),
                    "非下沉气泡柱方块不应被识别为下沉气泡柱: " + nonTarget
            );
            assertFalse(
                    TuffFromBubbleColumnsHelper.shouldConvertToTuff(Fluids.LAVA, Direction.DOWN, nonTarget),
                    "原版方块不应触发凝灰岩生成: " + nonTarget
            );
            assertFalse(
                    TuffFromBubbleColumnsHelper.shouldConvertToTuff(Fluids.FLOWING_LAVA, Direction.DOWN, nonTarget),
                    "原版方块不应触发流动岩浆生成凝灰岩: " + nonTarget
            );
        }
        assertFalse(TuffFromBubbleColumnsHelper.isDownwardBubbleColumn(null));
        assertFalse(TuffFromBubbleColumnsHelper.shouldConvertToTuff(Fluids.LAVA, Direction.DOWN, null));
    }

    @Test
    void vanillaBubbleColumnInvariantsHoldForFluidInteraction() {
        BlockState downwardBubble = downwardBubbleColumn();
        BlockState upwardBubble = Blocks.BUBBLE_COLUMN.defaultBlockState().setValue(BubbleColumnBlock.DRAG_DOWN, false);

        assertSame(Fluids.WATER, downwardBubble.getFluidState().getType(), "下沉气泡柱的流体状态必须为原版水源");
        assertTrue(downwardBubble.getFluidState().isSource(), "下沉气泡柱的流体状态必须为水源");
        assertSame(Fluids.WATER, upwardBubble.getFluidState().getType(), "上升气泡柱的流体状态必须为原版水源");
        assertFalse(downwardBubble.getBlock() instanceof LiquidBlock, "气泡柱不继承 LiquidBlock，原版 spreadTo 不会放置石头");
        assertTrue(Blocks.WATER.defaultBlockState().getBlock() instanceof LiquidBlock, "普通水继承 LiquidBlock，保持原版石头生成");
    }

    private static BlockState downwardBubbleColumn() {
        return Blocks.BUBBLE_COLUMN.defaultBlockState().setValue(BubbleColumnBlock.DRAG_DOWN, true);
    }
}
