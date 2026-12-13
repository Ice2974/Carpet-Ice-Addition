//#if MC>=12103
package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.command.NetherPortalCreationControllerHelper;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.level.block.NetherPortalBlock;
import net.minecraft.world.level.border.WorldBorder;
import net.minecraft.world.level.portal.TeleportTransition;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

@Mixin(NetherPortalBlock.class)
public abstract class NetherPortalCreationControllerMixin {
    @Inject(
            method = "getExitPortal",
            at = @At(
                    value = "INVOKE",
                    target = "Lnet/minecraft/world/level/portal/PortalForcer;createPortal(Lnet/minecraft/core/BlockPos;Lnet/minecraft/core/Direction$Axis;)Ljava/util/Optional;"
            ),
            cancellable = true
    )
    private void carpetIceAddition$controlNetherPortalCreation(
            ServerLevel level,
            Entity entity,
            BlockPos pos,
            BlockPos exitPos,
            boolean isNether,
            WorldBorder worldBorder,
            CallbackInfoReturnable<TeleportTransition> cir
    ) {
        // 仅拦截在目标维度创建新传送门的分支，并返回 null 以静默取消传送。
        if (!NetherPortalCreationControllerHelper.canCreatePortal(entity)) {
            cir.setReturnValue(null);
        }
    }
}
//#endif
