package com.ice2974.carpeticeaddition.mixins;

import com.google.common.collect.ImmutableList;
import com.ice2974.carpeticeaddition.rules.IronGolemVillagerOptimizationHooks;
import com.mojang.datafixers.util.Pair;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.ai.behavior.BehaviorControl;
import net.minecraft.world.entity.ai.behavior.VillagerGoalPackages;
import net.minecraft.world.entity.npc.villager.Villager;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** 为村民的 WORK、PLAY、IDLE、MEET 活动及共用的张望行为加标记。优先级 99 的日程切换保留，以免村民无法进入 REST。 */
@Mixin(VillagerGoalPackages.class)
public abstract class VillagerGoalPackagesIronGolemOptimizationMixin {

    private static final int ACTIVITY_SCHEDULE_UPDATE_PRIORITY = 99;

    @Inject(method = "getWorkPackage", at = @At("RETURN"))
    private static void carpetIceAddition$markWorkTasksForIronGolemOptimization(CallbackInfoReturnable<ImmutableList<Pair<Integer, ? extends BehaviorControl<? super Villager>>>> cir) {
//#if MC<260000
        carpetIceAddition$markSkippedTopLevelTasks(cir.getReturnValue(), "createWorkTasks");
//#else
//$$         carpetIceAddition$markSkippedTopLevelTasks(cir.getReturnValue(), "getWorkPackage");
//#endif
    }

    @Inject(method = "getPlayPackage", at = @At("RETURN"))
    private static void carpetIceAddition$markPlayTasksForIronGolemOptimization(CallbackInfoReturnable<ImmutableList<Pair<Integer, ? extends BehaviorControl<? super Villager>>>> cir) {
//#if MC<260000
        carpetIceAddition$markSkippedTopLevelTasks(cir.getReturnValue(), "createPlayTasks");
//#else
//$$         carpetIceAddition$markSkippedTopLevelTasks(cir.getReturnValue(), "getPlayPackage");
//#endif
    }

    @Inject(method = "getIdlePackage", at = @At("RETURN"))
    private static void carpetIceAddition$markIdleTasksForIronGolemOptimization(CallbackInfoReturnable<ImmutableList<Pair<Integer, ? extends BehaviorControl<? super Villager>>>> cir) {
//#if MC<260000
        carpetIceAddition$markSkippedTopLevelTasks(cir.getReturnValue(), "createIdleTasks");
//#else
//$$         carpetIceAddition$markSkippedTopLevelTasks(cir.getReturnValue(), "getIdlePackage");
//#endif
    }

    @Inject(method = "getMeetPackage", at = @At("RETURN"))
    private static void carpetIceAddition$markMeetTasksForIronGolemOptimization(CallbackInfoReturnable<ImmutableList<Pair<Integer, ? extends BehaviorControl<? super Villager>>>> cir) {
//#if MC<260000
        carpetIceAddition$markSkippedTopLevelTasks(cir.getReturnValue(), "createMeetTasks");
//#else
//$$         carpetIceAddition$markSkippedTopLevelTasks(cir.getReturnValue(), "getMeetPackage");
//#endif
    }

    @Inject(method = "getMinimalLookBehavior", at = @At("RETURN"))
    private static void carpetIceAddition$markBusyFollowTaskForIronGolemOptimization(CallbackInfoReturnable<Pair<Integer, BehaviorControl<LivingEntity>>> cir) {
//#if MC<260000
        IronGolemVillagerOptimizationHooks.markTaskInstance(cir.getReturnValue().getSecond(), "createBusyFollowTask");
//#else
//$$         IronGolemVillagerOptimizationHooks.markTaskInstance(cir.getReturnValue().getSecond(), "getMinimalLookBehavior");
//#endif
    }

    private static void carpetIceAddition$markSkippedTopLevelTasks(ImmutableList<Pair<Integer, ? extends BehaviorControl<? super Villager>>> tasks, String source) {
        for (Pair<Integer, ? extends BehaviorControl<? super Villager>> pair : tasks) {
            if (pair.getFirst() == ACTIVITY_SCHEDULE_UPDATE_PRIORITY) {
                continue;
            }
            IronGolemVillagerOptimizationHooks.markTaskInstance(pair.getSecond(), source);
        }
    }
}
