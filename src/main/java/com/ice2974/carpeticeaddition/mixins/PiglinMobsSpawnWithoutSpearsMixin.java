//#if MC>=12111

package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.MobsSpawnWithoutSpearsHelper;
import net.minecraft.world.DifficultyInstance;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.SpawnGroupData;
import net.minecraft.world.entity.monster.piglin.Piglin;
import net.minecraft.world.level.ServerLevelAccessor;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

@Mixin(Piglin.class)
public abstract class PiglinMobsSpawnWithoutSpearsMixin {
    // 使用常量表达式可在预处理时保留完整的选择器。
    @Inject(
            method = "finalizeSpawn(" + "Lnet/minecraft/world/level/ServerLevelAccessor;"
                    + "Lnet/minecraft/world/DifficultyInstance;Lnet/minecraft/world/entity/EntitySpawnReason;"
                    + "Lnet/minecraft/world/entity/SpawnGroupData;)Lnet/minecraft/world/entity/SpawnGroupData;",
            at = @At("RETURN")
    )
    private void carpetIceAddition$removeNaturalPiglinSpears(
            ServerLevelAccessor world,
            DifficultyInstance difficulty,
            EntitySpawnReason spawnReason,
            SpawnGroupData entityData,
            CallbackInfoReturnable<SpawnGroupData> cir
    ) {
        if (!MobsSpawnWithoutSpearsHelper.shouldRemoveSpears(spawnReason)) {
            return;
        }

        MobsSpawnWithoutSpearsHelper.replaceGoldenSpearIfPresent((Piglin) (Object) this);
    }
}

//#endif
