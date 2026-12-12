//#if MC<=12105
//$$ package com.ice2974.carpeticeaddition.mixins;

//$$ import com.ice2974.carpeticeaddition.rules.BetterTridentDespawnSnapshot;
//$$ import com.ice2974.carpeticeaddition.rules.BetterTridentDespawnState;
//$$ import net.minecraft.nbt.CompoundTag;
//$$ import net.minecraft.nbt.NbtOps;
//$$ import net.minecraft.nbt.Tag;
//$$ import net.minecraft.world.entity.projectile.ThrownTrident;
//$$ import org.spongepowered.asm.mixin.Mixin;
//$$ import org.spongepowered.asm.mixin.injection.At;
//$$ import org.spongepowered.asm.mixin.injection.Inject;
//$$ import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

//$$ @Mixin(ThrownTrident.class)
//$$ public abstract class BetterTridentDespawnCompoundTagMixin {

//$$     @Inject(method = "addAdditionalSaveData", at = @At("TAIL"))
//$$     private void carpetIceAddition$saveDespawnSnapshot(CompoundTag tag, CallbackInfo ci) {
//$$         BetterTridentDespawnState state = (BetterTridentDespawnState) this;
//$$         if (!state.carpetIceAddition$canPersistDespawnState()) {
//$$             return;
//$$         }
//$$         BetterTridentDespawnSnapshot snapshot = state.carpetIceAddition$captureDespawnSnapshot();
//$$         if (snapshot != null) {
//$$             BetterTridentDespawnSnapshot.CODEC.encodeStart(NbtOps.INSTANCE, snapshot).result()
//$$                     .ifPresent(encoded -> tag.put(BetterTridentDespawnSnapshot.NBT_KEY, encoded));
//$$         }
//$$     }

//$$     @Inject(method = "readAdditionalSaveData", at = @At("TAIL"))
//$$     private void carpetIceAddition$loadDespawnSnapshot(CompoundTag tag, CallbackInfo ci) {
//$$         BetterTridentDespawnState state = (BetterTridentDespawnState) this;
//$$         if (!state.carpetIceAddition$canPersistDespawnState()) {
//$$             return;
//$$         }
//$$         Tag encoded = tag.get(BetterTridentDespawnSnapshot.NBT_KEY);
//$$         state.carpetIceAddition$restoreDespawnSnapshot(encoded == null ? null
//$$                 : BetterTridentDespawnSnapshot.CODEC.parse(NbtOps.INSTANCE, encoded).result().orElse(null));
//$$     }
//$$ }
//#endif
