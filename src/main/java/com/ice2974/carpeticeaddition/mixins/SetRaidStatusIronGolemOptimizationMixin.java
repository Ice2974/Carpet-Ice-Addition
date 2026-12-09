package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.IronGolemVillagerOptimizationHooks;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.ai.behavior.BehaviorControl;
import net.minecraft.world.entity.ai.behavior.SetRaidStatus;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** 标记发起袭击活动切换的 CORE 行为。已进入 RAID / PRE_RAID 的村民仍按原版流程退出。 */
@Mixin(SetRaidStatus.class)
public abstract class SetRaidStatusIronGolemOptimizationMixin {

    @Inject(method = "create", at = @At("RETURN"))
    private static void carpetIceAddition$markForIronGolemOptimization(CallbackInfoReturnable<BehaviorControl<LivingEntity>> cir) {
//#if MC<260000
        IronGolemVillagerOptimizationHooks.markTaskInstance(cir.getReturnValue(), "StartRaidTask.create");
//#else
//$$         IronGolemVillagerOptimizationHooks.markTaskInstance(cir.getReturnValue(), "SetRaidStatus.create");
//#endif
    }
}
