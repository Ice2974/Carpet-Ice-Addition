//#if MC<260000
package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.FluidTickDelayUtil;
import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionFluidSettings;
//#if MC>=12111
import net.minecraft.world.attribute.EnvironmentAttributeReader;
import net.minecraft.world.attribute.EnvironmentAttributes;
//#endif
import net.minecraft.world.level.LevelReader;
import net.minecraft.world.level.material.Fluid;
import net.minecraft.world.level.material.Fluids;
import net.minecraft.world.level.material.LavaFluid;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/**
 * 根据 {@code lavaFluidTickDelay} 规则覆盖原版岩浆（含源头与流动状态）的
 * {@code getTickDelay}。
 *
 * <p>从 1.21.11 起，使用环境属性 {@code EnvironmentAttributes.FAST_LAVA}
 * 代替 {@code DimensionType.ultrawarm()}，判断当前维度中的岩浆是否流动得更快。
 *
 * <p>规则为 {@code vanilla}（默认值）或 {@code freeze} 时，照常执行原版方法，
 * 其他模组对同一方法的注入仍会生效。规则为 {@code freeze} 时，
 * 由 {@code FlowingFluidFreezeMixin} 冻结流动，并以运行时的
 * {@code getTickDelay} 结果安排后续流体刻。其余情况下，强制使用配置的延迟，
 * 在超热维度中将其除以 3，最小为 1。
 *
 * <p>通过实例判等（{@code self == Fluids.LAVA || self == Fluids.FLOWING_LAVA}）
 * 限定原版岩浆，避免影响继承 {@link LavaFluid} 的第三方流体。
 */
@Mixin(LavaFluid.class)
public abstract class LavaFluidTickDelayMixin {

    @Inject(method = "getTickDelay", at = @At("HEAD"), cancellable = true)
    private void carpetIceAddition$lavaTickRate(LevelReader world, CallbackInfoReturnable<Integer> cir) {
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
//#if MC>=12111
        EnvironmentAttributeReader access = world.environmentAttributes();
        Boolean fastLava = access.getDimensionValue(EnvironmentAttributes.FAST_LAVA);
        boolean ultrawarm = fastLava != null && fastLava;
//#else
//$$        boolean ultrawarm = world.dimensionType().ultraWarm();
//#endif
        cir.setReturnValue(FluidTickDelayUtil.getLavaDelay(CarpetIceAdditionFluidSettings.lavaDelay, ultrawarm));
    }
}
//#endif
