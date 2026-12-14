package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.SonicBoomDropsEchoShardsHelper;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.LivingEntity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * 在 {@link LivingEntity#dropAllDeathLoot(ServerLevel, DamageSource)} 的原版掉落条件分支内
 * （{@code dropCustomDeathLoot} 调用点前）为被坚守者音波直接击杀的非玩家生物追加 1 个回响碎片掉落。
 *
 * <p>该注入点全版本共享、无需条件宏，天然受原版 {@code shouldDropLoot}、{@code doMobLoot}（{@code MOB_DROPS}）、
 * 不死图腾复活拦截与单次死亡防重入流程保护。
 */
@Mixin(LivingEntity.class)
public abstract class LivingEntitySonicBoomDropsEchoShardsMixin {

    @Inject(
            method = "dropAllDeathLoot",
            at = @At(
                    value = "INVOKE",
                    target = "Lnet/minecraft/world/entity/LivingEntity;dropCustomDeathLoot(Lnet/minecraft/server/level/ServerLevel;Lnet/minecraft/world/damagesource/DamageSource;Z)V"
            ),
            require = 1
    )
    private void carpetIceAddition$dropEchoShardOnSonicBoomKill(
            ServerLevel level,
            DamageSource source,
            CallbackInfo ci
    ) {
        LivingEntity self = (LivingEntity) (Object) this;
        SonicBoomDropsEchoShardsHelper.tryDropEchoShard(self, level, source);
    }
}
