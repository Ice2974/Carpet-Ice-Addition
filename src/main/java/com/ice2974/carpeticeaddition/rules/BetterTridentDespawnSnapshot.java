package com.ice2974.carpeticeaddition.rules;

import com.mojang.serialization.Codec;
import com.mojang.serialization.codecs.RecordCodecBuilder;
import net.minecraft.core.UUIDUtil;

import java.util.UUID;

/** 两种实体存档 API 共用的静止计时快照。 */
public record BetterTridentDespawnSnapshot(UUID serverSession, int generation, double x, double y, double z, int ticks) {

    public static final String NBT_KEY = "carpet-ice-addition:trident_stationary";

    public static final Codec<BetterTridentDespawnSnapshot> CODEC = RecordCodecBuilder.create(instance -> instance.group(
            UUIDUtil.CODEC.fieldOf("session").forGetter(BetterTridentDespawnSnapshot::serverSession),
            Codec.INT.fieldOf("generation").forGetter(BetterTridentDespawnSnapshot::generation),
            Codec.DOUBLE.fieldOf("x").forGetter(BetterTridentDespawnSnapshot::x),
            Codec.DOUBLE.fieldOf("y").forGetter(BetterTridentDespawnSnapshot::y),
            Codec.DOUBLE.fieldOf("z").forGetter(BetterTridentDespawnSnapshot::z),
            Codec.intRange(1, BetterTridentDespawnTracker.STATIONARY_TICKS_REQUIRED)
                    .fieldOf("ticks").forGetter(BetterTridentDespawnSnapshot::ticks)
    ).apply(instance, BetterTridentDespawnSnapshot::new));
}
