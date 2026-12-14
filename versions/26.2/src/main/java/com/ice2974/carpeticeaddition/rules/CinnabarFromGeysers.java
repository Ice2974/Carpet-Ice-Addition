package com.ice2974.carpeticeaddition.rules;

import com.ice2974.carpeticeaddition.mixins.PotentSulfurBlockEntityInvoker;
import com.ice2974.carpeticeaddition.settings.CarpetIceAddition2602Settings;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.PotentSulfurBlock;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.PotentSulfurState;

/**
 * {@code cinnabarFromGeysers} 在 MC >= 26.2 平台上的服务端矿化执行逻辑。
 *
 * <p>复用原版活跃间歇泉（{@code ERUPTING} / {@code CONTINUOUS}）Ticker，
 * 按 20 gt 世界刻对齐并使用每实例同刻去重守卫，避免重复 Ticker 调用导致同刻多次转化。
 */
public final class CinnabarFromGeysers {
    private CinnabarFromGeysers() {
    }

    /** 在活跃间歇泉服务端 Ticker 内尝试将有效水柱侧面的一块普通硫磺静默转化为朱砂。 */
    public static void tickActiveGeyser(Level level, BlockPos pos, BlockState state, BlockEntity blockEntity) {
        if (!CarpetIceAddition2602Settings.cinnabarFromGeysers
                || level.isClientSide()
                || !(level instanceof ServerLevel serverLevel)) {
            return;
        }
        if (blockEntity.isRemoved()
                || !(blockEntity instanceof CinnabarFromGeysersMineralizeGuard guard)
                || !state.is(Blocks.POTENT_SULFUR)) {
            return;
        }

        PotentSulfurState geyserState = state.getValue(PotentSulfurBlock.STATE);
        boolean active = geyserState == PotentSulfurState.ERUPTING || geyserState == PotentSulfurState.CONTINUOUS;
        long gameTime = serverLevel.getGameTime();
        if (!CinnabarFromGeysersLogic.shouldAttemptMineralization(
                true, true, active, gameTime, guard.carpetIceAddition$getLastMineralizeGameTime())) {
            return;
        }

        // 先登记当前游戏刻，防止外部回调或异常重入导致同一座间歇泉在同刻重复矿化。
        guard.carpetIceAddition$setLastMineralizeGameTime(gameTime);

        BlockPos sourceBlock = PotentSulfurBlockEntityInvoker.carpetIceAddition$findNoxiousGasSourceBlock(serverLevel, pos);
        if (sourceBlock == null) {
            return;
        }

        int waterBlocks = CinnabarFromGeysersLogic.clampWaterColumnHeight(pos.getY(), sourceBlock.getY());
        if (waterBlocks <= 0) {
            return;
        }

        BlockPos chosen = CinnabarFromGeysersLogic.selectSulfurCandidate(
                pos,
                waterBlocks,
                candidate -> serverLevel.getBlockState(candidate).is(Blocks.SULFUR),
                serverLevel.getRandom()::nextInt
        );
        if (chosen != null && serverLevel.getBlockState(chosen).is(Blocks.SULFUR)) {
            serverLevel.setBlock(chosen, Blocks.CINNABAR.defaultBlockState(), Block.UPDATE_ALL);
        }
    }
}
