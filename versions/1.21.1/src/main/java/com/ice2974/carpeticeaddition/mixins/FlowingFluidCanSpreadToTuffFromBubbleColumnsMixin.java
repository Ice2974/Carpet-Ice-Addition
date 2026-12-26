package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.TuffFromBubbleColumnsHelper;
import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import com.llamalad7.mixinextras.injector.wrapoperation.WrapOperation;
import com.llamalad7.mixinextras.sugar.Local;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.world.level.BlockGetter;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.material.FlowingFluid;
import net.minecraft.world.level.material.Fluid;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;

/**
 * 在 1.21.1 的 {@code FlowingFluid#canSpreadTo} 中定向放行原版岩浆向下流入下沉气泡柱。
 *
 * <p>1.21.1 尚未拆分 {@code canMaybePassThrough}，向下流动直接经由 {@code canSpreadTo}
 * 调用 {@code canHoldFluid} 拒绝 {@code Blocks.BUBBLE_COLUMN}。本 Mixin 仅在
 * {@code tuffFromBubbleColumns} 开启且满足向下原版岩浆流入下沉气泡柱时放行，
 * 保留其余 {@code canBeReplacedWith} 与 {@code canPassThroughWall} 原版校验。
 */
@Mixin(FlowingFluid.class)
public abstract class FlowingFluidCanSpreadToTuffFromBubbleColumnsMixin {

    @WrapOperation(
            method = "canSpreadTo",
            at = @At(
                    value = "INVOKE",
                    target = "Lnet/minecraft/world/level/material/FlowingFluid;canHoldFluid(Lnet/minecraft/world/level/BlockGetter;Lnet/minecraft/core/BlockPos;Lnet/minecraft/world/level/block/state/BlockState;Lnet/minecraft/world/level/material/Fluid;)Z"
            ),
            require = 1
    )
    private boolean carpetIceAddition$allowDownwardLavaIntoDownwardBubbleColumn(
            FlowingFluid instance,
            BlockGetter level,
            BlockPos pos,
            BlockState state,
            Fluid fluid,
            Operation<Boolean> original,
            @Local(argsOnly = true) Direction direction
    ) {
        if (original.call(instance, level, pos, state, fluid)) {
            return true;
        }
        return TuffFromBubbleColumnsHelper.shouldConvertToTuff((Fluid) (Object) this, direction, state);
    }
}
