//#if MC>=12103
package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.TuffFromBubbleColumnsHelper;
import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import com.llamalad7.mixinextras.injector.wrapoperation.WrapOperation;
import com.llamalad7.mixinextras.sugar.Local;
import net.minecraft.core.Direction;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.material.FlowingFluid;
import net.minecraft.world.level.material.Fluid;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;

/**
 * 在 1.21.3+ 的 {@code FlowingFluid#canMaybePassThrough} 中定向放行原版岩浆向下流入下沉气泡柱。
 *
 * <p>原版 {@code canHoldAnyFluid} 会拒绝 {@code Blocks.BUBBLE_COLUMN}，导致熔岩向下流动
 * 无法进入 {@code LavaFluid#spreadTo}。此处仅在 {@code tuffFromBubbleColumns} 开启且
 * 方向为 {@code Direction.DOWN}、流体为原版岩浆、目标为下沉气泡柱时放行，
 * 保留其余 {@code isSourceBlockOfThisType} 与 {@code canPassThroughWall} 校验，
 * 不影响普通水、上升气泡柱、含水方块及水平流动。
 */
@Mixin(FlowingFluid.class)
public abstract class FlowingFluidTuffFromBubbleColumnsMixin {

    @WrapOperation(
            method = "canMaybePassThrough",
            at = @At(
                    value = "INVOKE",
                    target = "Lnet/minecraft/world/level/material/FlowingFluid;canHoldAnyFluid(Lnet/minecraft/world/level/block/state/BlockState;)Z"
            ),
            require = 1
    )
    private boolean carpetIceAddition$allowDownwardLavaIntoDownwardBubbleColumn(
            BlockState testState,
            Operation<Boolean> original,
            @Local(argsOnly = true) Direction direction
    ) {
        if (original.call(testState)) {
            return true;
        }
        return TuffFromBubbleColumnsHelper.shouldConvertToTuff((Fluid) (Object) this, direction, testState);
    }
}
//#endif
