package com.ice2974.carpeticeaddition.rules;

import java.util.function.IntUnaryOperator;
import java.util.function.Predicate;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import org.jetbrains.annotations.Nullable;

/**
 * {@code cinnabarFromGeysers} 规则的纯判定与候选挑选逻辑。
 *
 * <p>不依赖 26.2 专属原版类，便于在 core 平台（1.21.11）直接进行单元测试。
 */
public final class CinnabarFromGeysersLogic {
    /** 与原版 {@code PotentSulfurBlockEntity} 倒计时对齐的矿化节拍（每秒一次）。 */
    public static final long MINERALIZE_INTERVAL_TICKS = 20L;

    /** 与原版 {@code PotentSulfurBlock#ALLOWED_WATER_BLOCKS_ABOVE} 一致的最大有效水柱高度。 */
    public static final int MAX_WATER_COLUMN_HEIGHT = 4;

    private CinnabarFromGeysersLogic() {
    }

    /**
     * 判断当前游戏刻是否允许为该间歇泉执行一次矿化尝试。
     *
     * <p>同时要求规则开启、服务端环境、间歇泉处于活跃喷发状态、游戏刻对齐 20 gt
     * 节拍且该间歇泉实例在同一游戏刻尚未执行过矿化。
     */
    public static boolean shouldAttemptMineralization(
            boolean ruleEnabled,
            boolean isServer,
            boolean activeGeyserState,
            long gameTime,
            long lastMineralizedGameTime
    ) {
        return ruleEnabled
                && isServer
                && activeGeyserState
                && (gameTime % MINERALIZE_INTERVAL_TICKS) == 0L
                && gameTime != lastMineralizedGameTime;
    }

    /** 根据原版喷口坐标与强效硫磺坐标计算有效水柱高度（1–4），无效时返回 0。 */
    public static int clampWaterColumnHeight(int originY, int sourceBlockY) {
        int height = sourceBlockY - originY - 1;
        return height > 0 && height <= MAX_WATER_COLUMN_HEIGHT ? height : 0;
    }

    /**
     * 在有效水柱（1–4 格）全部四个水平邻接位置（最多 16 格）中使用蓄水池抽样均匀随机挑选一个候选位置。
     *
     * <p>扫描过程复用单个 {@link BlockPos.MutableBlockPos} 游标，不创建临时集合；
     * 存在至少一个候选时必定返回其中之一（100% 确定性转化）。
     */
    public static @Nullable BlockPos selectSulfurCandidate(
            BlockPos origin,
            int waterBlocks,
            Predicate<BlockPos> isCandidate,
            IntUnaryOperator nextInt
    ) {
        if (origin == null || waterBlocks <= 0 || waterBlocks > MAX_WATER_COLUMN_HEIGHT) {
            return null;
        }
        BlockPos.MutableBlockPos cursor = new BlockPos.MutableBlockPos();
        int selectedX = 0;
        int selectedY = 0;
        int selectedZ = 0;
        int matchCount = 0;
        for (int dy = 1; dy <= waterBlocks; dy++) {
            int y = origin.getY() + dy;
            for (Direction direction : Direction.Plane.HORIZONTAL) {
                cursor.set(origin.getX() + direction.getStepX(), y, origin.getZ() + direction.getStepZ());
                if (isCandidate.test(cursor)) {
                    matchCount++;
                    if (nextInt.applyAsInt(matchCount) == 0) {
                        selectedX = cursor.getX();
                        selectedY = cursor.getY();
                        selectedZ = cursor.getZ();
                    }
                }
            }
        }
        return matchCount > 0 ? new BlockPos(selectedX, selectedY, selectedZ) : null;
    }
}
