//#if MC>=12103
package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.CarpetIceAdditionMod;
import com.ice2974.carpeticeaddition.rules.EndPortalMomentumPreservationHelper;
import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import com.llamalad7.mixinextras.injector.ModifyReturnValue;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.level.block.EndPortalBlock;
import net.minecraft.world.level.portal.TeleportTransition;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;

@Mixin(EndPortalBlock.class)
public abstract class EndPortalBlockMomentumPreservationMixin {
    @ModifyReturnValue(method = "getPortalDestination", at = @At("RETURN"))
    private TeleportTransition carpetIceAddition$preserveNonPlayerMomentum(
            TeleportTransition original,
            ServerLevel level,
            Entity entity,
            BlockPos pos
    ) {
        if (original == null || !CarpetIceAdditionSettings.endPortalMomentumPreservation || entity instanceof ServerPlayer) {
            return original;
        }

        try {
            // 直接沿用传送前速度向量并移除 Relative.DELTA，绕过朝向旋转、Entity.load(>10.0) 清零与旧矿车水平速度截断
            return new TeleportTransition(
                    original.newLevel(),
                    original.position(),
                    entity.getDeltaMovement(),
                    original.yRot(),
                    original.xRot(),
                    original.missingRespawnBlock(),
                    original.asPassenger(),
                    EndPortalMomentumPreservationHelper.stripRelativeDelta(original.relatives()),
                    original.postTeleportTransition()
            );
        } catch (Throwable throwable) {
            CarpetIceAdditionMod.reportFeatureCompatibilityIssue("endPortalMomentumPreservation", throwable);
            return original;
        }
    }
}
//#endif
