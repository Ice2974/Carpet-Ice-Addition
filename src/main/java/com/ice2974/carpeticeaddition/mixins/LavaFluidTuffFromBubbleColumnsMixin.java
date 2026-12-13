package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.TuffFromBubbleColumnsHelper;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.world.level.LevelAccessor;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.material.Fluid;
import net.minecraft.world.level.material.FluidState;
import net.minecraft.world.level.material.LavaFluid;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * 在 {@code LavaFluid#spreadTo} 的原版冷却反馈 {@code fizz} 调用前，将目标下沉气泡柱转化为凝灰岩。
 *
 * <p>原版在 {@code Direction.DOWN} 遇水分支内仅对 {@code LiquidBlock} 放置石头，
 * {@code BubbleColumnBlock} 不继承 {@code LiquidBlock} 故未放置任何方块。
 * 在 {@code fizz} 调用前注入可完整保留原版水流体标签校验、冷却反馈及后续返回流程，
 * 且不改变普通水（仍生成石头）、上升气泡柱或含水方块的原版行为。
 */
@Mixin(LavaFluid.class)
public abstract class LavaFluidTuffFromBubbleColumnsMixin {

    @Inject(
            method = "spreadTo",
            at = @At(
                    value = "INVOKE",
                    target = "Lnet/minecraft/world/level/material/LavaFluid;fizz(Lnet/minecraft/world/level/LevelAccessor;Lnet/minecraft/core/BlockPos;)V"
            ),
            require = 1
    )
    private void carpetIceAddition$generateTuffInDownwardBubbleColumn(
            LevelAccessor level,
            BlockPos pos,
            BlockState state,
            Direction direction,
            FluidState target,
            CallbackInfo ci
    ) {
        if (TuffFromBubbleColumnsHelper.shouldConvertToTuff((Fluid) (Object) this, direction, state)) {
            level.setBlock(pos, Blocks.TUFF.defaultBlockState(), Block.UPDATE_ALL);
        }
    }
}
