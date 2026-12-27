//#if MC>=12111

package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.MobsSpawnWithoutSpearsHelper;
import net.minecraft.world.DifficultyInstance;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.SpawnGroupData;
import net.minecraft.world.entity.monster.zombie.Husk;
import net.minecraft.world.entity.monster.zombie.Zombie;
import net.minecraft.world.entity.monster.zombie.ZombieVillager;
import net.minecraft.world.entity.monster.zombie.ZombifiedPiglin;
import net.minecraft.world.level.ServerLevelAccessor;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

@Mixin(Zombie.class)
public abstract class ZombieMobsSpawnWithoutSpearsMixin {
    // 使用常量表达式可在预处理时保留完整的选择器。
    @Inject(
            method = "finalizeSpawn(" + "Lnet/minecraft/world/level/ServerLevelAccessor;"
                    + "Lnet/minecraft/world/DifficultyInstance;Lnet/minecraft/world/entity/EntitySpawnReason;"
                    + "Lnet/minecraft/world/entity/SpawnGroupData;)Lnet/minecraft/world/entity/SpawnGroupData;",
            at = @At("RETURN")
    )
    private void carpetIceAddition$removeNaturalMobSpears(
            ServerLevelAccessor world,
            DifficultyInstance difficulty,
            EntitySpawnReason spawnReason,
            SpawnGroupData entityData,
            CallbackInfoReturnable<SpawnGroupData> cir
    ) {
        if (!MobsSpawnWithoutSpearsHelper.shouldRemoveSpears(spawnReason)) {
            return;
        }

        Object self = this;
        if (self instanceof ZombifiedPiglin zombifiedPiglin) {
            MobsSpawnWithoutSpearsHelper.replaceGoldenSpearIfPresent(zombifiedPiglin);
            return;
        }

        if (self.getClass() == Zombie.class
                || self instanceof ZombieVillager
                || self instanceof Husk) {
            MobsSpawnWithoutSpearsHelper.replaceIronSpearIfPresent((Zombie) self);
        }
    }
}

//#endif
