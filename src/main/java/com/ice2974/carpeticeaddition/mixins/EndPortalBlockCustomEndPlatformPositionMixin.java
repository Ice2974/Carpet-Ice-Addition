package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.CustomEndPlatformPositionHelper;
import com.ice2974.carpeticeaddition.rules.CustomEndPlatformPositionHelper.IntPosition;
import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionEndPlatformSettings;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

import java.util.Optional;
//#if MC>=12103
import java.util.Set;
//#endif
import net.minecraft.core.BlockPos;
//#if MC>=260000
//$$ import net.minecraft.core.Direction;
//#endif
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.Entity;
//#if MC>=12103
import net.minecraft.world.entity.Relative;
//#endif
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.EndPortalBlock;
import net.minecraft.world.level.levelgen.feature.EndPlatformFeature;
//#if MC>=12103
import net.minecraft.world.level.portal.TeleportTransition;
//#else
//$$ import net.minecraft.world.level.portal.DimensionTransition;
//#endif
import net.minecraft.world.phys.Vec3;

@Mixin(EndPortalBlock.class)
public abstract class EndPortalBlockCustomEndPlatformPositionMixin {
//#if MC<260000
    private static final float END_PLATFORM_YAW = 270.0F;
//#endif

    @Inject(method = "getPortalDestination", at = @At("HEAD"), cancellable = true)
//#if MC>=12103
    private void carpetIceAddition$customEndPlatformPosition(ServerLevel world, Entity entity, BlockPos pos, CallbackInfoReturnable<TeleportTransition> cir) {
//#else
//$$     private void carpetIceAddition$customEndPlatformPosition(ServerLevel world, Entity entity, BlockPos pos, CallbackInfoReturnable<DimensionTransition> cir) {
//#endif
        try {
            if (world.dimension() == Level.END) {
                return;
            }

            Optional<IntPosition> configuredPosition = CustomEndPlatformPositionHelper.parse(CarpetIceAdditionEndPlatformSettings.customEndPlatformPosition);
            if (configuredPosition.isEmpty()) {
                return;
            }

            ServerLevel endWorld = world.getServer().getLevel(Level.END);
            if (endWorld == null) {
                cir.setReturnValue(null);
                return;
            }

            BlockPos platformCenter = toBlockPos(configuredPosition.get());
            if (!carpetIceAddition$isPlatformAreaInBounds(endWorld, platformCenter)) {
                CustomEndPlatformPositionHelper.reportOutOfBoundsPosition(configuredPosition.get().asRuleString());
                return;
            }

//#if MC<260200
            Vec3 arrivalPos = platformCenter.above().getBottomCenter();
//#else
//$$             Vec3 arrivalPos = Vec3.atBottomCenterOf(platformCenter.above());
//#endif
            EndPlatformFeature.createEndPlatform(endWorld, platformCenter, true);
//#if MC>=12103
            Set<Relative> relatives = Relative.union(Relative.DELTA, Set.of(Relative.X_ROT));
//#endif
            if (entity instanceof ServerPlayer) {
                arrivalPos = arrivalPos.subtract(0.0, 1.0, 0.0);
            }

//#if MC>=12103
            cir.setReturnValue(new TeleportTransition(
                    endWorld,
                    arrivalPos,
                    Vec3.ZERO,
//#if MC<260000
                    END_PLATFORM_YAW,
//#else
//$$                     Direction.WEST.toYRot(),
//#endif
                    0.0F,
                    relatives,
                    TeleportTransition.PLAY_PORTAL_SOUND.then(TeleportTransition.PLACE_PORTAL_TICKET)
            ));
//#else
//$$             cir.setReturnValue(new DimensionTransition(
//$$                     endWorld,
//$$                     arrivalPos,
//$$                     entity.getDeltaMovement(),
//$$                     END_PLATFORM_YAW,
//$$                     entity.getXRot(),
//$$                     DimensionTransition.PLAY_PORTAL_SOUND.then(DimensionTransition.PLACE_PORTAL_TICKET)
//$$             ));
//#endif
        } catch (Throwable throwable) {
            CustomEndPlatformPositionHelper.reportCompatibilityIssue(throwable);
        }
    }

    private static BlockPos toBlockPos(IntPosition position) {
        return new BlockPos(position.x(), position.y(), position.z());
    }

    private static boolean carpetIceAddition$isPlatformAreaInBounds(ServerLevel world, BlockPos platformCenter) {
        return world.isInWorldBounds(platformCenter.below()) && world.isInWorldBounds(platformCenter.above(2));
    }
}
