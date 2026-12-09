//#if MC<260000
package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionFluidSettings;
import net.minecraft.world.level.LevelReader;
import net.minecraft.world.level.material.Fluid;
import net.minecraft.world.level.material.Fluids;
import net.minecraft.world.level.material.WaterFluid;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/**
 * 根据 {@code waterFluidTickDelay} 规则覆盖原版水（含源头与流动状态）的
 * {@code getTickDelay}。
 *
 * <p>规则为 {@code vanilla}（默认值）或 {@code freeze} 时，照常执行原版方法，
 * 其他模组对同一方法的注入仍会生效。规则为 {@code freeze} 时，
 * 由 {@code FlowingFluidFreezeMixin} 冻结流动，并以运行时的
 * {@code getTickDelay} 结果安排后续流体刻。其余情况下，强制使用配置的延迟。
 *
 * <p>通过实例判等（{@code self == Fluids.WATER || self == Fluids.FLOWING_WATER}）
 * 限定原版水，避免影响继承 {@link WaterFluid} 的第三方流体。
 */
@Mixin(WaterFluid.class)
public abstract class WaterFluidTickDelayMixin {

    @Inject(method = "getTickDelay", at = @At("HEAD"), cancellable = true)
    private void carpetIceAddition$waterTickRate(LevelReader world, CallbackInfoReturnable<Integer> cir) {
        Fluid self = (Fluid) (Object) this;
        if (self != Fluids.WATER && self != Fluids.FLOWING_WATER) {
            return;
        }
        if (CarpetIceAdditionFluidSettings.waterFrozen) {
            return;
        }
        if (CarpetIceAdditionFluidSettings.waterVanilla) {
            return;
        }
        cir.setReturnValue(CarpetIceAdditionFluidSettings.waterDelay);
    }
}
//#endif
