package com.ice2974.carpeticeaddition.rules;

import com.google.common.collect.ImmutableList;
import com.mojang.datafixers.util.Pair;
import net.minecraft.core.Holder;
import net.minecraft.world.entity.ai.ActivityData;
import net.minecraft.world.entity.ai.memory.MemoryModuleType;
import net.minecraft.world.entity.ai.memory.MemoryStatus;
import net.minecraft.world.entity.npc.villager.Villager;
import net.minecraft.world.entity.npc.villager.VillagerProfession;
import net.minecraft.world.entity.schedule.Activity;

import java.util.Set;

/** 组装新版村民活动，并保留进入 WORK 所需的工作站记忆门控。 */
final class VillagerTradingOptimizationActivities {
    private VillagerTradingOptimizationActivities() {
    }

    static ImmutableList<ActivityData<Villager>> createActivities(Villager villager) {
        Holder<VillagerProfession> profession = villager.getVillagerData().profession();
        ImmutableList.Builder<ActivityData<Villager>> builder = ImmutableList.builder();
        builder.add(ActivityData.<Villager>create(Activity.CORE, VillagerTradingOptimizationTasks.createCoreTasks(profession, 0.5F), Set.of()));
        if (!villager.isBaby()) {
            builder.add(ActivityData.<Villager>create(
                    Activity.WORK,
                    VillagerTradingOptimizationTasks.createWorkTasks(0.5F),
                    Set.of(Pair.of(MemoryModuleType.JOB_SITE, MemoryStatus.VALUE_PRESENT))));
        }
        builder.add(ActivityData.<Villager>create(Activity.IDLE, ImmutableList.of(), Set.of()));
        return builder.build();
    }
}
