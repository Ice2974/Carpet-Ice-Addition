package com.ice2974.carpeticeaddition.rules;

/** 为单个 {@code PotentSulfurBlockEntity} 实例记录最近一次已执行矿化的世界刻，防止同刻重复触发。 */
public interface CinnabarFromGeysersMineralizeGuard {
    long carpetIceAddition$getLastMineralizeGameTime();

    void carpetIceAddition$setLastMineralizeGameTime(long gameTime);
}
