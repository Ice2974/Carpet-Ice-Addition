package com.ice2974.carpeticeaddition.mixins;

//#if MC<260000
import com.ice2974.carpeticeaddition.villagerevents.VillagerDeathSide121;
//#endif
import com.ice2974.carpeticeaddition.villagerevents.VillagerEventSnapshot;
import com.ice2974.carpeticeaddition.villagerevents.VillagerEventState;
import com.ice2974.carpeticeaddition.villagerevents.VillagerEventsRuntime;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.npc.villager.Villager;
import com.ice2974.carpeticeaddition.villagerevents.VillagerEventsCompatibility;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

@Mixin(Villager.class)
public abstract class VillagerVillagerEventsMixin implements VillagerEventState {
    @Unique private VillagerEventSnapshot carpetIceAddition$deathSnapshot;
//#if MC<260000
    @Unique private VillagerEventSnapshot carpetIceAddition$conversionSnapshot;
//#endif
    @Unique private boolean carpetIceAddition$conversionActive;
    @Unique private boolean carpetIceAddition$conversionSpawned;
    @Unique private boolean carpetIceAddition$conversionDiscarded;
    @Unique private boolean carpetIceAddition$convertedDuringDeath;

    @Inject(method = "die", at = @At("HEAD"))
    private void carpetIceAddition$captureDeath(DamageSource source, CallbackInfo ci) {
        Villager self = (Villager) (Object) this;
//#if MC<260000
        try {
            carpetIceAddition$clearVillagerEventState();
            if (VillagerDeathSide121.serverWorld(self) == null) return;
            carpetIceAddition$beginDeath(VillagerEventsRuntime.captureDeath(self, source));
        }
        catch (Throwable error) { carpetIceAddition$clearVillagerEventState(); VillagerEventsCompatibility.report("death_capture", error); }
//#else
//$$         carpetIceAddition$clearVillagerEventState();
//$$         try {
//$$             if (self.level() instanceof ServerLevel) {
//$$                 carpetIceAddition$deathSnapshot = VillagerEventsRuntime.captureDeath(self, source);
//$$             }
//$$         } catch (Throwable error) {
//$$             VillagerEventsCompatibility.report("death_capture", error);
//$$         }
//#endif
    }

    @Inject(method = "die", at = @At("TAIL"))
    private void carpetIceAddition$reportDeath(DamageSource source, CallbackInfo ci) {
        Villager self = (Villager) (Object) this;
        try {
//#if MC<260000
            ServerLevel world = VillagerDeathSide121.serverWorld(self);
            VillagerEventSnapshot snapshot = carpetIceAddition$deathSnapshot;
            boolean converted = carpetIceAddition$convertedDuringDeath;
            if (world != null && !converted && snapshot != null) {
                VillagerEventsRuntime.death(world.getServer(), snapshot);
            }
//#else
//$$             if (!carpetIceAddition$convertedDuringDeath && carpetIceAddition$deathSnapshot != null
//$$                     && self.level() instanceof ServerLevel world) {
//$$                 VillagerEventsRuntime.death(world.getServer(), carpetIceAddition$deathSnapshot);
//$$             }
//#endif
        }
        catch (Throwable error) { VillagerEventsCompatibility.report("death_report", error); }
        finally { carpetIceAddition$clearVillagerEventState(); }
    }

//#if MC<260000
    @Override public void carpetIceAddition$beginDeath(VillagerEventSnapshot snapshot) {
        carpetIceAddition$deathSnapshot = snapshot;
        carpetIceAddition$conversionSnapshot = null;
        carpetIceAddition$conversionActive = false;
        carpetIceAddition$conversionSpawned = false;
        carpetIceAddition$conversionDiscarded = false;
        carpetIceAddition$convertedDuringDeath = false;
    }
    @Override public VillagerEventSnapshot carpetIceAddition$deathSnapshot() { return carpetIceAddition$deathSnapshot; }
//#endif
    @Override public void carpetIceAddition$beginConversion(VillagerEventSnapshot snapshot) {
//#if MC<260000
        carpetIceAddition$conversionSnapshot = snapshot;
//#endif
        carpetIceAddition$conversionActive = true;
        carpetIceAddition$conversionSpawned = false;
        carpetIceAddition$conversionDiscarded = false;
    }
//#if MC<260000
    @Override public VillagerEventSnapshot carpetIceAddition$conversionSnapshot() { return carpetIceAddition$conversionSnapshot; }
//#endif
    @Override public boolean carpetIceAddition$conversionActive() { return carpetIceAddition$conversionActive; }
    @Override public void carpetIceAddition$recordConversionSpawn(boolean accepted) { if (carpetIceAddition$conversionActive && accepted) carpetIceAddition$conversionSpawned = true; }
    @Override public void carpetIceAddition$recordConversionDiscard() { if (carpetIceAddition$conversionActive) carpetIceAddition$conversionDiscarded = true; }
    @Override public boolean carpetIceAddition$finishConversion(boolean returnedEntity) {
        boolean success = carpetIceAddition$conversionActive && returnedEntity && carpetIceAddition$conversionSpawned && carpetIceAddition$conversionDiscarded;
        carpetIceAddition$resetConversion();
        if (success) carpetIceAddition$convertedDuringDeath = true;
        return success;
    }
    @Override public void carpetIceAddition$abortConversion() {
        carpetIceAddition$resetConversion();
    }
//#if MC>=260000
//$$    @Override public boolean carpetIceAddition$convertedDuringDeath() { return carpetIceAddition$convertedDuringDeath; }
//#endif
    @Override public void carpetIceAddition$clearVillagerEventState() {
        carpetIceAddition$deathSnapshot = null;
        carpetIceAddition$resetConversion();
        carpetIceAddition$convertedDuringDeath = false;
    }

    @Unique
    private void carpetIceAddition$resetConversion() {
//#if MC<260000
        carpetIceAddition$conversionSnapshot = null;
//#endif
        carpetIceAddition$conversionActive = false;
        carpetIceAddition$conversionSpawned = false;
        carpetIceAddition$conversionDiscarded = false;
    }
}
