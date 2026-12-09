package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.FluidTickDelayUtil;
import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionFluidSettings;
import net.minecraft.world.attribute.EnvironmentAttributes;
import net.minecraft.world.level.material.Fluid;
import net.minecraft.world.level.material.Fluids;
import net.minecraft.world.level.material.LavaFluid;
import net.minecraft.world.level.LevelReader;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/**
 * 根据 {@code lavaFluidTickDelay} 规则覆盖原版岩浆（含源头与流动状态）的
 * {@code getTickDelay}（26.x Mojang 映射）。
 *
 * <p>规则为 {@code vanilla}（默认值）或 {@code freeze} 时，照常执行原版方法，
 * 其他模组对同一方法的注入仍会生效。规则为 {@code freeze} 时，
 * 由 {@code FlowingFluidFreezeMixin} 冻结流动，并以运行时的
 * {@code getTickDelay} 结果安排后续流体刻。其余情况下，强制使用配置的延迟，
 * 在岩浆加速维度中将其除以 3，最小为 1。
 *
 * <p>通过实例判等（{@code self == Fluids.LAVA || self == Fluids.FLOWING_LAVA}）
 * 限定原版岩浆，避免影响继承 {@link LavaFluid} 的第三方流体。
 */
@Mixin(LavaFluid.class)
public abstract class LavaFluidTickDelayMixin {

    @Inject(method = "getTickDelay", at = @At("HEAD"), cancellable = true)
    private void carpetIceAddition$lavaTickDelay(LevelReader level, CallbackInfoReturnable<Integer> cir) {
        Fluid self = (Fluid) (Object) this;
        if (self != Fluids.LAVA && self != Fluids.FLOWING_LAVA) {
            return;
        }
        if (CarpetIceAdditionFluidSettings.lavaFrozen) {
            return;
        }
        if (CarpetIceAdditionFluidSettings.lavaVanilla) {
            return;
        }
        boolean fastLava = carpetIceAddition$isFastLava(level);
        cir.setReturnValue(FluidTickDelayUtil.getLavaDelay(CarpetIceAdditionFluidSettings.lavaDelay, fastLava));
    }

    /**
     * 使用 26.x 的 {@link EnvironmentAttributes#FAST_LAVA} 环境属性复现原版岩浆加速逻辑。
     *
     * <p>使用 {@link Unique} 避免覆盖原版私有方法 {@code LavaFluid.isFastLava(LevelReader)}。
     */
    @Unique
    private static boolean carpetIceAddition$isFastLava(LevelReader level) {
        Boolean value = level.environmentAttributes().getDimensionValue(EnvironmentAttributes.FAST_LAVA);
        return value != null && value;
    }
}
