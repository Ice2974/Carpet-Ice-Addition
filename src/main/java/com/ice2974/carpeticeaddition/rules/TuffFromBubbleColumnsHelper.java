package com.ice2974.carpeticeaddition.rules;

import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import net.minecraft.core.Direction;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.BubbleColumnBlock;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.material.Fluid;

/**
 * {@code tuffFromBubbleColumns} 规则的共享判定逻辑。
 *
 * <p>同时供上游流体通行门控 Mixin 与 {@code LavaFluid#spreadTo} Mixin 调用，
 * 确保两个注入点的触发边界完全一致：仅在规则开启、流动方向为向下、流体为原版岩浆
 * （含源头与流动状态）且目标方块本身为下沉气泡柱时生效。
 */
public final class TuffFromBubbleColumnsHelper {
    private TuffFromBubbleColumnsHelper() {
    }

    /** 按当前全局规则状态判断是否应触发下沉气泡柱生成凝灰岩。 */
    public static boolean shouldConvertToTuff(Fluid fluid, Direction direction, BlockState targetState) {
        return shouldConvertToTuff(CarpetIceAdditionSettings.tuffFromBubbleColumns, fluid, direction, targetState);
    }

    /** 可测试的纯判定入口，仅检查规则开关、向下方向、原版岩浆与目标气泡柱的下沉属性。 */
    static boolean shouldConvertToTuff(
            boolean ruleEnabled,
            Fluid fluid,
            Direction direction,
            BlockState targetState
    ) {
        if (!ruleEnabled || direction != Direction.DOWN || targetState == null) {
            return false;
        }
        if (!FlowingFluidFreeze.isVanillaLava(fluid)) {
            return false;
        }
        return isDownwardBubbleColumn(targetState);
    }

    /** 仅根据目标方块自身状态判断是否为下沉气泡柱，不向下遍历气泡柱来源方块。 */
    public static boolean isDownwardBubbleColumn(BlockState state) {
        return state != null
                && state.is(Blocks.BUBBLE_COLUMN)
                && state.getValue(BubbleColumnBlock.DRAG_DOWN);
    }
}
