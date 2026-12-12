//#if MC>=12106
package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.BetterTridentDespawnSnapshot;
import com.ice2974.carpeticeaddition.rules.BetterTridentDespawnState;
import net.minecraft.nbt.Tag;
import net.minecraft.util.ExtraCodecs;
import net.minecraft.world.entity.projectile.arrow.ThrownTrident;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

@Mixin(ThrownTrident.class)
public abstract class BetterTridentDespawnValueIOSaveMixin {

    @Inject(method = "addAdditionalSaveData", at = @At("TAIL"))
    private void carpetIceAddition$saveDespawnSnapshot(ValueOutput output, CallbackInfo ci) {
        BetterTridentDespawnState state = (BetterTridentDespawnState) this;
        if (!state.carpetIceAddition$canPersistDespawnState()) {
            return;
        }
        Tag snapshot = state.carpetIceAddition$saveDespawnTag();
        if (snapshot != null) {
            output.store(BetterTridentDespawnSnapshot.NBT_KEY, ExtraCodecs.NBT, snapshot);
        }
    }

    @Inject(method = "readAdditionalSaveData", at = @At("TAIL"))
    private void carpetIceAddition$loadDespawnSnapshot(ValueInput input, CallbackInfo ci) {
        BetterTridentDespawnState state = (BetterTridentDespawnState) this;
        if (state.carpetIceAddition$canPersistDespawnState()) {
            state.carpetIceAddition$loadDespawnTag(
                    input.read(BetterTridentDespawnSnapshot.NBT_KEY, ExtraCodecs.NBT).orElse(null));
        }
    }
}
//#endif
