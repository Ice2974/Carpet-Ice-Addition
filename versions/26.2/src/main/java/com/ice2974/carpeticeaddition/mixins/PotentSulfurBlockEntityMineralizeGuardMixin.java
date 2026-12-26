package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.CinnabarFromGeysersMineralizeGuard;
import net.minecraft.world.level.block.entity.PotentSulfurBlockEntity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Unique;

/** 为每座间歇泉方块实体附加内存级同刻去重标记（不写入存档 NBT）。 */
@Mixin(PotentSulfurBlockEntity.class)
public abstract class PotentSulfurBlockEntityMineralizeGuardMixin implements CinnabarFromGeysersMineralizeGuard {

    @Unique
    private long carpetIceAddition$lastMineralizeGameTime = Long.MIN_VALUE;

    @Override
    public long carpetIceAddition$getLastMineralizeGameTime() {
        return this.carpetIceAddition$lastMineralizeGameTime;
    }

    @Override
    public void carpetIceAddition$setLastMineralizeGameTime(long gameTime) {
        this.carpetIceAddition$lastMineralizeGameTime = gameTime;
    }
}
