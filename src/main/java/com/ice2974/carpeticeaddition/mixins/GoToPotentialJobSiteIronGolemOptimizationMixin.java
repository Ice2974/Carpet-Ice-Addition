//#if MC<260000

package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.IronGolemVillagerOptimizationHooks;
import net.minecraft.world.entity.ai.behavior.GoToPotentialJobSite;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** 在村民走向潜在工作站的行为构造时标记该实例，供铁傀儡生成优化按需跳过。 */
@Mixin(GoToPotentialJobSite.class)
public abstract class GoToPotentialJobSiteIronGolemOptimizationMixin {

//#if MC>=12103
    @Inject(method = "<init>(F)V", at = @At("TAIL"))
//#else
//$$     @Inject(method = "<init>" + "(F)V", at = @At("TAIL"))
//#endif
    private void carpetIceAddition$markSelfForIronGolemOptimization(float speed, CallbackInfo ci) {
//#if MC>=12103
        IronGolemVillagerOptimizationHooks.markTaskInstance(this, "WalkTowardsJobSiteTask");
//#else
//$$         IronGolemVillagerOptimizationHooks.markTaskInstance(this, "WalkTowardJobSiteTask");
//#endif
    }
}
//#endif
