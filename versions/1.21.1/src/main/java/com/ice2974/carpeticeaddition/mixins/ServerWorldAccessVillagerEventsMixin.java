package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.villagerevents.VillagerEventConversionScope121;
import com.ice2974.carpeticeaddition.villagerevents.VillagerEventsCompatibility;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.entity.Entity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/**
 * 1.21.1 的 {@code ServerWorldAccess.spawnEntityAndPassengers} 通过 invokedynamic
 * 调度 lambda，因此没有可重定向的实体生成调用。此处观察实际执行的
 * {@link ServerLevel#addFreshEntity(Entity)} 的返回值，转化作用域仅匹配
 * 作为根实体的同一个女巫实例。
 */
@Mixin(ServerLevel.class)
public abstract class ServerWorldAccessVillagerEventsMixin {
    @Inject(method = "addFreshEntity(Lnet/minecraft/world/entity/Entity;)Z", at = @At("RETURN"))
    private void carpetIceAddition$observePassengerSpawn(Entity entity, CallbackInfoReturnable<Boolean> cir) {
        try { VillagerEventConversionScope121.recordSpawn(entity, cir.getReturnValue()); }
        catch (Throwable error) { VillagerEventsCompatibility.report("conversion_spawn", error); }
    }
}
