package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.IronGolemDropsRawIronHelper;
import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.LivingEntity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * 在 {@link LivingEntity#dropAllDeathLoot(ServerLevel, DamageSource)} 的原版掉落条件分支内
 * （{@code dropCustomDeathLoot} 调用点前）为死亡的铁傀儡额外掉落 3～5 个粗铁。
 *
 * <p>该注入点全版本共享、无需条件宏，保留原版铁锭与虞美人掉落，并天然受原版
 * {@code shouldDropLoot}、{@code doMobLoot}（{@code MOB_DROPS}）与单次死亡防重入流程保护。
 */
@Mixin(LivingEntity.class)
public abstract class LivingEntityIronGolemDropsRawIronMixin {

    @Inject(
            method = "dropAllDeathLoot",
            at = @At(
                    value = "INVOKE",
                    target = "Lnet/minecraft/world/entity/LivingEntity;dropCustomDeathLoot(Lnet/minecraft/server/level/ServerLevel;Lnet/minecraft/world/damagesource/DamageSource;Z)V"
            ),
            require = 1
    )
    private void carpetIceAddition$dropRawIronOnIronGolemDeath(
            ServerLevel level,
            DamageSource source,
            CallbackInfo ci
    ) {
        if (!CarpetIceAdditionSettings.ironGolemDropsRawIron) {
            return;
        }
        LivingEntity self = (LivingEntity) (Object) this;
        IronGolemDropsRawIronHelper.tryDropRawIron(self, level);
    }
}
