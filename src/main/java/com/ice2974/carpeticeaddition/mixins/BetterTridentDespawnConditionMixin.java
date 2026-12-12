package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.BetterTridentDespawnEpoch;
import com.ice2974.carpeticeaddition.rules.BetterTridentDespawnSnapshot;
import com.ice2974.carpeticeaddition.rules.BetterTridentDespawnState;
import com.ice2974.carpeticeaddition.rules.BetterTridentDespawnTracker;
import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.projectile.arrow.AbstractArrow;
import net.minecraft.world.entity.projectile.arrow.ThrownTrident;
import net.minecraft.world.level.Level;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Unique;

/**
 * betterTridentDespawnCondition 规则的静止计时状态载体：仅 ThrownTrident 实例
 * 承载状态（普通箭实体零额外字段、零行为变化），实现 duck 接口
 * {@link BetterTridentDespawnState}，全部逻辑委托给纯状态机
 * {@link BetterTridentDespawnTracker.State}。
 *
 * <p>序列化入口共用这里的捕获和恢复逻辑，快照仅用于服务端仍插地的三叉戟。
 */
@Mixin(ThrownTrident.class)
public abstract class BetterTridentDespawnConditionMixin extends AbstractArrow implements BetterTridentDespawnState {

    @Unique
    private final BetterTridentDespawnTracker.State carpetIceAddition$despawnStationaryState =
            new BetterTridentDespawnTracker.State();

    protected BetterTridentDespawnConditionMixin(EntityType<? extends AbstractArrow> type, Level level) {
        super(type, level);
    }

    @Override
    public void carpetIceAddition$sampleGroundedStationary(double x, double y, double z, int currentEpoch) {
        this.carpetIceAddition$despawnStationaryState.onGroundedSample(x, y, z, currentEpoch);
    }

    @Override
    public void carpetIceAddition$onDisplacement() {
        this.carpetIceAddition$despawnStationaryState.onDisplacement();
    }

    @Override
    public int carpetIceAddition$stationaryTicks() {
        return this.carpetIceAddition$despawnStationaryState.stationaryTicks();
    }

    @Override
    public boolean carpetIceAddition$canPersistDespawnState() {
        return CarpetIceAdditionSettings.betterTridentDespawnCondition && !this.level().isClientSide();
    }

    @Override
    public BetterTridentDespawnSnapshot carpetIceAddition$captureDespawnSnapshot() {
        if (!this.carpetIceAddition$isGroundedForDespawnSnapshot()) {
            return null;
        }
        return this.carpetIceAddition$despawnStationaryState.snapshot(
                BetterTridentDespawnEpoch.serverSession(), BetterTridentDespawnEpoch.current(),
                this.getX(), this.getY(), this.getZ());
    }

    @Override
    public void carpetIceAddition$restoreDespawnSnapshot(BetterTridentDespawnSnapshot snapshot) {
        this.carpetIceAddition$despawnStationaryState.restore(
                this.carpetIceAddition$isGroundedForDespawnSnapshot() ? snapshot : null,
                BetterTridentDespawnEpoch.serverSession(), BetterTridentDespawnEpoch.current(),
                this.getX(), this.getY(), this.getZ());
    }

    @Unique
    private boolean carpetIceAddition$isGroundedForDespawnSnapshot() {
        //#if MC>=12103
        return this.isInGround();
        //#else
        //$$ return this.inGround;
        //#endif
    }
}
