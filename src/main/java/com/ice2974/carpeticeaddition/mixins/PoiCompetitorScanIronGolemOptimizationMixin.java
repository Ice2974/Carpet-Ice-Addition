package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.IronGolemVillagerOptimizationHooks;
import net.minecraft.world.entity.ai.behavior.BehaviorControl;
import net.minecraft.world.entity.ai.behavior.PoiCompetitorScan;
import net.minecraft.world.entity.npc.villager.Villager;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** 标记村民工作站竞争扫描的 CORE 行为，供铁傀儡生成优化按需跳过。 */
@Mixin(PoiCompetitorScan.class)
public abstract class PoiCompetitorScanIronGolemOptimizationMixin {

    @Inject(method = "create", at = @At("RETURN"))
    private static void carpetIceAddition$markForIronGolemOptimization(CallbackInfoReturnable<BehaviorControl<Villager>> cir) {
//#if MC<260000
        IronGolemVillagerOptimizationHooks.markTaskInstance(cir.getReturnValue(), "WorkStationCompetitionTask.create");
//#else
//$$         IronGolemVillagerOptimizationHooks.markTaskInstance(cir.getReturnValue(), "PoiCompetitorScan.create");
//#endif
    }
}
