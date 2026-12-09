//#if MC>=12103
package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.item.FallingBlockEntity;
import net.minecraft.world.level.portal.TeleportTransition;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

@Mixin(FallingBlockEntity.class)
public abstract class DisableFallingBlockDuplicationDimensionCheckMixin {
    @Inject(method = "teleport", at = @At("RETURN"))
    private void carpetIceAddition$disableFallingBlockDuplicationDimensionCheck(
            TeleportTransition transition,
            CallbackInfoReturnable<Entity> cir
    ) {
        if (!CarpetIceAdditionSettings.disableFallingBlockDuplicationDimensionCheck || cir.getReturnValue() == null) {
            return;
        }

        FallingBlockEntity source = (FallingBlockEntity) (Object) this;
        // 原版跨维度传送会返回一个替代实体，源实体仍关联原来的世界。
        if (source.level().dimension() != transition.newLevel().dimension()) {
            source.forceTickAfterTeleportToDuplicate = true;
        }
    }
}
//#endif
