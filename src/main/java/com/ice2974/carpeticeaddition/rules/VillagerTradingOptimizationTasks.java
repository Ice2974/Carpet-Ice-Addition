package com.ice2974.carpeticeaddition.rules;

import com.google.common.collect.ImmutableList;
import com.mojang.datafixers.util.Pair;
//#if MC>=12105
import net.minecraft.core.Holder;
//#endif
//#if MC>=260000
//$$ import net.minecraft.world.entity.ai.ActivityData;
//#endif
import net.minecraft.world.entity.ai.behavior.AssignProfessionFromJobSite;
import net.minecraft.world.entity.ai.behavior.BehaviorControl;
import net.minecraft.world.entity.ai.behavior.ResetProfession;
import net.minecraft.world.entity.ai.behavior.Swim;
import net.minecraft.world.entity.ai.behavior.UpdateActivityFromSchedule;
import net.minecraft.world.entity.ai.behavior.ValidateNearbyPoi;
import net.minecraft.world.entity.ai.behavior.WorkAtPoi;
import net.minecraft.world.entity.ai.memory.MemoryModuleType;
import net.minecraft.world.entity.npc.villager.Villager;
import net.minecraft.world.entity.npc.villager.VillagerProfession;

/**
 * villagerTradingOptimization 规则的极简任务列表。
 * 面向固定式村民交易所：CORE 保留防溺水、工作站有效性校验、无寻路的近距离工作站认领链
 * （NearbyJobSiteAcquireTask 占票写 POTENTIAL_JOB_SITE，由原版 UpdateJobSiteTask 转换为 JOB_SITE
 * 并在失业时按工作站类型赋职业）、原版失业重置 LoseJobOnSiteLossTask 与日程切换；
 * WORK 仅保留补货唯一入口 VillagerWorkTask（不再保留原版随机组包装与移动分支，
 * WorkAtPoi 自身的启动冷却与村民每日补货次数、间隔、跨日重置等硬语义不变）。
 * 村民不会为工作站寻路或移动，工作站需位于补货判定距离（约 1.73 格）内才会被认领。
 */
public final class VillagerTradingOptimizationTasks {

    private VillagerTradingOptimizationTasks() {
    }

//#if MC>=260000
//$$     public static ImmutableList<ActivityData<Villager>> createActivities(Villager villager) {
//$$         return VillagerTradingOptimizationActivities.createActivities(villager);
//$$     }
//#endif
//#if MC>=12105
    public static ImmutableList<Pair<Integer, ? extends BehaviorControl<? super Villager>>> createCoreTasks(
            Holder<VillagerProfession> profession, float speed) {
//#else
//$$     @SuppressWarnings({"rawtypes", "unchecked"})
//$$     public static ImmutableList<Pair<Integer, ? extends BehaviorControl<? super Villager>>> createCoreTasks(
//$$             VillagerProfession profession, float speed) {
//#endif
        return ImmutableList.<Pair<Integer, ? extends BehaviorControl<? super Villager>>>of(
//#if MC>=12105
                Pair.of(0, new Swim<>(0.8F)),
                Pair.of(0, ValidateNearbyPoi.create(profession.value().heldJobSite(), MemoryModuleType.JOB_SITE)),
                Pair.of(0, ValidateNearbyPoi.create(profession.value().acquirableJobSite(), MemoryModuleType.POTENTIAL_JOB_SITE)),
//#else
//$$                 Pair.<Integer, BehaviorControl<? super Villager>>of(0, new Swim(0.8F)),
//$$                 Pair.of(0, ValidateNearbyPoi.create(profession.heldJobSite(), MemoryModuleType.JOB_SITE)),
//$$                 Pair.of(0, ValidateNearbyPoi.create(profession.acquirableJobSite(), MemoryModuleType.POTENTIAL_JOB_SITE)),
//#endif
                Pair.of(6, new NearbyJobSiteAcquireTask(profession)),
                Pair.of(10, AssignProfessionFromJobSite.create()),
                Pair.of(10, ResetProfession.create()),
                Pair.of(99, UpdateActivityFromSchedule.create())
        );
    }

    public static ImmutableList<Pair<Integer, ? extends BehaviorControl<? super Villager>>> createWorkTasks(float speed) {
        return ImmutableList.<Pair<Integer, ? extends BehaviorControl<? super Villager>>>of(
                Pair.of(5, new WorkAtPoi())
        );
    }
}
