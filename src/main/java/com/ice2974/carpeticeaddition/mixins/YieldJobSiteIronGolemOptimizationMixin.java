package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.IronGolemVillagerOptimizationHooks;
import net.minecraft.world.entity.ai.behavior.BehaviorControl;
import net.minecraft.world.entity.ai.behavior.YieldJobSite;
import net.minecraft.world.entity.npc.villager.Villager;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** 标记让出工作站的 CORE 行为，供铁傀儡生成优化按需跳过。 */
@Mixin(YieldJobSite.class)
public abstract class YieldJobSiteIronGolemOptimizationMixin {

    @Inject(method = "create", at = @At("RETURN"))
    private static void carpetIceAddition$markForIronGolemOptimization(float speed, CallbackInfoReturnable<BehaviorControl<Villager>> cir) {
//#if MC<260000
        IronGolemVillagerOptimizationHooks.markTaskInstance(cir.getReturnValue(), "TakeJobSiteTask.create");
//#else
//$$         IronGolemVillagerOptimizationHooks.markTaskInstance(cir.getReturnValue(), "YieldJobSite.create");
//#endif
    }
}
