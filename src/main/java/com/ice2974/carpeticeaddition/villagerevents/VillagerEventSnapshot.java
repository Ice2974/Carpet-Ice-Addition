package com.ice2974.carpeticeaddition.villagerevents;

import net.minecraft.network.chat.Component;

/** 捕获后不可变的事件数据，刻意避免持有实体、世界或 DamageSource 的引用。 */
public record VillagerEventSnapshot(long sequence, String dimensionId, int x, int y, int z, Component identity, Component deathMessage) {
    public VillagerEventSnapshot {
        identity = identity.copy();
        deathMessage = deathMessage == null ? null : deathMessage.copy();
    }
}
