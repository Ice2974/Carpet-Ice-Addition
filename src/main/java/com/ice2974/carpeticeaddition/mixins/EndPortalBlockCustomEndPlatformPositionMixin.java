package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.CustomEndPlatformPositionHelper;
import com.ice2974.carpeticeaddition.rules.CustomEndPlatformPositionHelper.IntPosition;
import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import com.llamalad7.mixinextras.injector.ModifyExpressionValue;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.EndPortalBlock;
import org.objectweb.asm.Opcodes;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;

import java.util.Optional;

@Mixin(EndPortalBlock.class)
public abstract class EndPortalBlockCustomEndPlatformPositionMixin {
    @ModifyExpressionValue(
            method = "getPortalDestination",
            at = @At(
                    value = "FIELD",
                    target = "Lnet/minecraft/server/level/ServerLevel;END_SPAWN_POINT:Lnet/minecraft/core/BlockPos;",
                    opcode = Opcodes.GETSTATIC
            )
    )
    private BlockPos carpetIceAddition$customEndPlatformSpawnPoint(BlockPos original, ServerLevel world) {
        try {
            if (world.dimension() == Level.END) {
                return original;
            }

            Optional<IntPosition> configuredPosition = CustomEndPlatformPositionHelper.parse(CarpetIceAdditionSettings.customEndPlatformPosition);
            if (configuredPosition.isEmpty()) {
                return original;
            }

            // 1.21.9+ 先读取 END_SPAWN_POINT 再检查目标维度是否为空；返回 original 交由原版返回 null，避免误报越界
            ServerLevel endWorld = world.getServer().getLevel(Level.END);
            if (endWorld == null) {
                return original;
            }

            BlockPos platformCenter = toBlockPos(configuredPosition.get());
            if (!carpetIceAddition$isPlatformAreaInBounds(endWorld, platformCenter)) {
                CustomEndPlatformPositionHelper.reportOutOfBoundsPosition(configuredPosition.get().asRuleString());
                return original;
            }

            // 原版以 BlockPos.containing(arrivalPos).below() 生成平台，并对 ServerPlayer 将 Y 减 1，故此处返回中心上方一格
            return platformCenter.above();
        } catch (Throwable throwable) {
            CustomEndPlatformPositionHelper.reportCompatibilityIssue(throwable);
            return original;
        }
    }

    private static BlockPos toBlockPos(IntPosition position) {
        return new BlockPos(position.x(), position.y(), position.z());
    }

    private static boolean carpetIceAddition$isPlatformAreaInBounds(ServerLevel world, BlockPos platformCenter) {
        // 先检查中心点本身以防极端坐标在 offset 时发生 int 溢出，再覆盖 5×4×5 平台区域对角点
        return world.isInWorldBounds(platformCenter)
                && world.isInWorldBounds(platformCenter.offset(-2, -1, -2))
                && world.isInWorldBounds(platformCenter.offset(2, 2, 2));
    }
}
