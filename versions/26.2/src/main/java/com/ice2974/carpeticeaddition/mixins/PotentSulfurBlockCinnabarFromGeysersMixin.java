package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.CinnabarFromGeysers;
import com.llamalad7.mixinextras.injector.ModifyReturnValue;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.PotentSulfurBlock;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.entity.BlockEntityTicker;
import net.minecraft.world.level.block.entity.BlockEntityType;
import net.minecraft.world.level.block.entity.BlockEntityTypes;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.PotentSulfurState;
import org.jetbrains.annotations.Nullable;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;

/**
 * 复用原版活跃间歇泉（{@code ERUPTING} / {@code CONTINUOUS}）的服务端 {@code BlockEntityTicker}，
 * 在不改动原版状态机与弹射/倒计时行为的前提下挂载 {@code cinnabarFromGeysers} 矿化逻辑。
 *
 * <p>在包装的 Ticker 内部动态检查规则开关，保证在线开启或关闭规则对已加载的间歇泉立即生效。
 */
@Mixin(PotentSulfurBlock.class)
public abstract class PotentSulfurBlockCinnabarFromGeysersMixin {

    @ModifyReturnValue(method = "getTicker", at = @At("RETURN"))
    private <T extends BlockEntity> @Nullable BlockEntityTicker<T> carpetIceAddition$attachCinnabarMineralizationTicker(
            @Nullable BlockEntityTicker<T> original,
            Level level,
            BlockState blockState,
            BlockEntityType<T> type
    ) {
        if (original == null || level.isClientSide() || type != BlockEntityTypes.POTENT_SULFUR) {
            return original;
        }
        PotentSulfurState state = blockState.getValue(PotentSulfurBlock.STATE);
        if (state != PotentSulfurState.ERUPTING && state != PotentSulfurState.CONTINUOUS) {
            return original;
        }
        return (tickLevel, pos, tickState, blockEntity) -> {
            CinnabarFromGeysers.tickActiveGeyser(tickLevel, pos, tickState, blockEntity);
            original.tick(tickLevel, pos, tickState, blockEntity);
        };
    }
}
