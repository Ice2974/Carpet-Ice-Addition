package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.IronGolemVillagerOptimizationHooks;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.ai.behavior.BehaviorControl;
import net.minecraft.world.entity.ai.behavior.GoToWantedItem;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** 标记走向掉落物的行为，供铁傀儡生成优化按需跳过。 */
@Mixin(GoToWantedItem.class)
public abstract class GoToWantedItemIronGolemOptimizationMixin {

    @Inject(method = "create(FZI)Lnet/minecraft/world/entity/ai/behavior/BehaviorControl;", at = @At("RETURN"))
    private static void carpetIceAddition$markForIronGolemOptimization(float speed, boolean requiresWalkTarget, int radius, CallbackInfoReturnable<BehaviorControl<LivingEntity>> cir) {
//#if MC>=260000
//$$         IronGolemVillagerOptimizationHooks.markTaskInstance(cir.getReturnValue(), "GoToWantedItem.create");
//#elseif MC>=12103
        IronGolemVillagerOptimizationHooks.markTaskInstance(cir.getReturnValue(), "WalkTowardsNearestVisibleWantedItemTask.create");
//#else
//$$         IronGolemVillagerOptimizationHooks.markTaskInstance(cir.getReturnValue(), "WalkToNearestVisibleWantedItemTask.create");
//#endif
    }
}
