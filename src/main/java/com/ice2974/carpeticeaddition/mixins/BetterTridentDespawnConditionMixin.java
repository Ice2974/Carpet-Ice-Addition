package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.BetterTridentDespawnEpoch;
import com.ice2974.carpeticeaddition.rules.BetterTridentDespawnSnapshot;
import com.ice2974.carpeticeaddition.rules.BetterTridentDespawnState;
import com.ice2974.carpeticeaddition.rules.BetterTridentDespawnTracker;
import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import net.minecraft.nbt.NbtOps;
import net.minecraft.nbt.Tag;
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
 * <p>序列化入口共用这里的捕获和恢复逻辑。规则关闭时，已有标签随实体原样保存，
 * 活动的静止计时仅在规则开启且三叉戟仍插地时恢复。
 */
@Mixin(ThrownTrident.class)
public abstract class BetterTridentDespawnConditionMixin extends AbstractArrow implements BetterTridentDespawnState {

    @Unique
    private final BetterTridentDespawnTracker.State carpetIceAddition$despawnStationaryState =
            new BetterTridentDespawnTracker.State();

    @Unique
    private Tag carpetIceAddition$savedDespawnTag;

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
        return !this.level().isClientSide();
    }

    @Override
    public Tag carpetIceAddition$saveDespawnTag() {
        if (CarpetIceAdditionSettings.betterTridentDespawnCondition) {
            BetterTridentDespawnSnapshot snapshot = this.carpetIceAddition$isGroundedForDespawnSnapshot()
                    ? this.carpetIceAddition$despawnStationaryState.snapshot(
                            BetterTridentDespawnEpoch.serverSession(), BetterTridentDespawnEpoch.current(),
                            this.getX(), this.getY(), this.getZ())
                    : null;
            this.carpetIceAddition$savedDespawnTag = snapshot == null ? null
                    : BetterTridentDespawnSnapshot.CODEC.encodeStart(NbtOps.INSTANCE, snapshot).result().orElse(null);
        }
        return this.carpetIceAddition$savedDespawnTag == null ? null : this.carpetIceAddition$savedDespawnTag.copy();
    }

    @Override
    public void carpetIceAddition$loadDespawnTag(Tag tag) {
        this.carpetIceAddition$savedDespawnTag = tag == null ? null : tag.copy();
        BetterTridentDespawnSnapshot snapshot = CarpetIceAdditionSettings.betterTridentDespawnCondition
                && tag != null && this.carpetIceAddition$isGroundedForDespawnSnapshot()
                ? BetterTridentDespawnSnapshot.CODEC.parse(NbtOps.INSTANCE, tag).result().orElse(null)
                : null;
        this.carpetIceAddition$despawnStationaryState.restore(
                snapshot, BetterTridentDespawnEpoch.serverSession(), BetterTridentDespawnEpoch.current(),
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
