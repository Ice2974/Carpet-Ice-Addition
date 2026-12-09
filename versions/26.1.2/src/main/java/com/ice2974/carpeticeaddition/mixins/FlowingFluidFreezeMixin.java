package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionFluidSettings;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.material.Fluid;
import net.minecraft.world.level.material.FluidState;
import net.minecraft.world.level.material.Fluids;
import net.minecraft.world.level.material.FlowingFluid;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * 取消已计划的流体刻（流动入口）以冻结原版水或岩浆的流动，
 * 并重新安排一次流体刻以维持调度（26.x Mojang 映射）。
 *
 * <p>仅在目标为原版水或岩浆且对应规则为 {@code freeze} 时进入冻结分支。
 * 其他流体及未冻结的流体继续按原流程处理。
 *
 * <p>续排时使用当前位置的流体。方块被替换后，旧流体的调度会自然终止，
 * 避免为已失效的 {@code this} 继续安排流体刻。
 *
 * <p>续排延迟在运行时通过 {@code currentFluid.getTickDelay(level)} 获取。
 * 规则为 {@code freeze} 时，流体刻延迟 Mixin 保留 {@code getTickDelay} 的原有调用，
 * 因此注入该方法的其他模组仍可改变续排周期，流体本身继续保持冻结。
 */
@Mixin(FlowingFluid.class)
public abstract class FlowingFluidFreezeMixin {

    @Inject(method = "tick", at = @At("HEAD"), cancellable = true)
    private void carpetIceAddition$freezeFluidTick(
            ServerLevel level, BlockPos pos, BlockState blockState, FluidState fluidState, CallbackInfo ci) {
        Fluid self = (Fluid) (Object) this;

        boolean isWater = self == Fluids.WATER || self == Fluids.FLOWING_WATER;
        boolean isLava = self == Fluids.LAVA || self == Fluids.FLOWING_LAVA;

        boolean shouldFreeze = (isWater && CarpetIceAdditionFluidSettings.waterFrozen)
                || (isLava && CarpetIceAdditionFluidSettings.lavaFrozen);
        if (!shouldFreeze) {
            return;
        }

        Fluid currentFluid = level.getFluidState(pos).getType();
        boolean stillTarget = (isWater && (currentFluid == Fluids.WATER || currentFluid == Fluids.FLOWING_WATER))
                || (isLava && (currentFluid == Fluids.LAVA || currentFluid == Fluids.FLOWING_LAVA));

        if (stillTarget) {
            int keepAliveDelay = currentFluid.getTickDelay(level);
            level.scheduleTick(pos, currentFluid, keepAliveDelay);
        }

        ci.cancel();
    }
}
