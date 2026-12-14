package com.ice2974.carpeticeaddition.rules;

import carpet.api.settings.Rule;
import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Field;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 验证从分散 {@code *Settings} 类拆分出的辅助类与 {@code CarpetIceAdditionSettings} 合并结果。
 */
class SettingsRefactorHelpersTest {
    private String originalWaterDelay;
    private String originalLavaDelay;
    private boolean originalCoralBlocks;
    private boolean originalCalcite;

    @BeforeEach
    void setUp() {
        originalWaterDelay = CarpetIceAdditionSettings.waterFluidTickDelay;
        originalLavaDelay = CarpetIceAdditionSettings.lavaFluidTickDelay;
        originalCoralBlocks = CarpetIceAdditionSettings.craftableCoralBlocks;
        originalCalcite = CarpetIceAdditionSettings.calciteFromDripstoneBlock;
    }

    @AfterEach
    void tearDown() {
        CarpetIceAdditionSettings.waterFluidTickDelay = originalWaterDelay;
        CarpetIceAdditionSettings.lavaFluidTickDelay = originalLavaDelay;
        FluidTickDelayCache.refreshCachedValues();

        CarpetIceAdditionSettings.craftableCoralBlocks = originalCoralBlocks;
        CarpetIceAdditionSettings.calciteFromDripstoneBlock = originalCalcite;
        CraftableCoralBlocksState.LOCK.reset();
        CalciteFromDripstoneBlockState.LOCK.reset();
    }

    @Test
    void fluidTickDelayCacheRefreshesFromUnifiedSettings() {
        CarpetIceAdditionSettings.waterFluidTickDelay = FluidTickDelayUtil.FREEZE;
        CarpetIceAdditionSettings.lavaFluidTickDelay = "12";
        FluidTickDelayCache.refreshCachedValues();

        assertTrue(FluidTickDelayCache.waterFrozen);
        assertFalse(FluidTickDelayCache.waterVanilla);
        assertEquals(FluidTickDelayUtil.DEFAULT_WATER_DELAY, FluidTickDelayCache.waterDelay);

        assertFalse(FluidTickDelayCache.lavaFrozen);
        assertFalse(FluidTickDelayCache.lavaVanilla);
        assertEquals(12, FluidTickDelayCache.lavaDelay);

        CarpetIceAdditionSettings.waterFluidTickDelay = "3";
        CarpetIceAdditionSettings.lavaFluidTickDelay = FluidTickDelayUtil.VANILLA;
        FluidTickDelayCache.refreshCachedValues();

        assertFalse(FluidTickDelayCache.waterFrozen);
        assertFalse(FluidTickDelayCache.waterVanilla);
        assertEquals(3, FluidTickDelayCache.waterDelay);

        assertFalse(FluidTickDelayCache.lavaFrozen);
        assertTrue(FluidTickDelayCache.lavaVanilla);
        assertEquals(FluidTickDelayUtil.DEFAULT_LAVA_DELAY, FluidTickDelayCache.lavaDelay);
    }

    @Test
    void customEndPlatformPositionValidatorNormalizesAndRejectsInvalidValues() {
        CustomEndPlatformPositionValidator validator = new CustomEndPlatformPositionValidator();

        assertEquals("vanilla", validator.validate(null, null, " vanilla ", "vanilla"));
        assertEquals("-100,49,0", validator.validate(null, null, " -100,49,0 ", "-100,49,0"));
        assertEquals("0,64,-12", validator.validate(null, null, "0,64,-12", "0,64,-12"));

        assertNull(validator.validate(null, null, null, "null"));
        assertNull(validator.validate(null, null, "", ""));
        assertNull(validator.validate(null, null, "10,20", "10,20"));
        assertNull(validator.validate(null, null, "10,20.5,30", "10,20.5,30"));
        assertEquals("Must be 'vanilla' or three integers in x,y,z format", validator.description());
    }

    @Test
    void stateEffectiveCombinesRuleFieldAndConflictLock() {
        CraftableCoralBlocksState.LOCK.reset();
        CalciteFromDripstoneBlockState.LOCK.reset();

        CarpetIceAdditionSettings.craftableCoralBlocks = false;
        CarpetIceAdditionSettings.calciteFromDripstoneBlock = false;
        assertFalse(CraftableCoralBlocksState.effective());
        assertFalse(CalciteFromDripstoneBlockState.effective());

        CarpetIceAdditionSettings.craftableCoralBlocks = true;
        CarpetIceAdditionSettings.calciteFromDripstoneBlock = true;
        assertTrue(CraftableCoralBlocksState.effective());
        assertTrue(CalciteFromDripstoneBlockState.effective());

        CraftableCoralBlocksState.LOCK.apply(
                RecipeConflictLock.Detection.CONFLICT,
                () -> CarpetIceAdditionSettings.craftableCoralBlocks,
                v -> CarpetIceAdditionSettings.craftableCoralBlocks = v
        );
        CalciteFromDripstoneBlockState.LOCK.apply(
                RecipeConflictLock.Detection.CONFLICT,
                () -> CarpetIceAdditionSettings.calciteFromDripstoneBlock,
                v -> CarpetIceAdditionSettings.calciteFromDripstoneBlock = v
        );
        assertFalse(CraftableCoralBlocksState.effective());
        assertFalse(CalciteFromDripstoneBlockState.effective());
    }

    @Test
    void unifiedSettingsClassDeclaresMergedCoreRules() throws NoSuchFieldException {
        assertRuleValidator("craftableCoralBlocks", CraftableCoralBlocksValidator.class);
        assertRuleValidator("calciteFromDripstoneBlock", CalciteFromDripstoneBlockValidator.class);
        assertRuleValidator("customEndPlatformPosition", CustomEndPlatformPositionValidator.class);
        assertRuleValidator("waterFluidTickDelay", FluidTickDelayValidator.class);
        assertRuleValidator("lavaFluidTickDelay", FluidTickDelayValidator.class);

        Field spearsField = CarpetIceAdditionSettings.class.getField("mobsSpawnWithoutSpears");
        Rule spearsRule = spearsField.getAnnotation(Rule.class);
        assertNotNull(spearsRule);
        assertTrue(List.of(spearsRule.categories()).contains(CarpetIceAdditionSettings.ICE));
    }

    private static void assertRuleValidator(String fieldName, Class<?> expectedValidator) throws NoSuchFieldException {
        Field field = CarpetIceAdditionSettings.class.getField(fieldName);
        Rule rule = field.getAnnotation(Rule.class);
        assertNotNull(rule, fieldName + " 必须声明 @Rule");
        assertTrue(List.of(rule.validators()).contains(expectedValidator),
                fieldName + " 必须绑定校验器 " + expectedValidator.getSimpleName());
    }
}
