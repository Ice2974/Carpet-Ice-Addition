package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import net.minecraft.server.network.ServerGamePacketListenerImpl;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.ModifyArg;
import org.spongepowered.asm.mixin.injection.Slice;

import java.util.function.Function;

@Mixin(ServerGamePacketListenerImpl.class)
public abstract class ServerSignUpdateDisableIllegalTextCharacterCheckMixin {
    @ModifyArg(
            method = "handleSignUpdate",
            at = @At(value = "INVOKE", target = "Ljava/util/stream/Stream;map(Ljava/util/function/Function;)Ljava/util/stream/Stream;"),
            slice = @Slice(
                    from = @At(
                            value = "INVOKE",
                            target = "Lnet/minecraft/network/protocol/game/ServerboundSignUpdatePacket;lines()Ljava/util/List;"
                    ),
                    to = @At(
                            value = "INVOKE",
                            target = "Ljava/util/stream/Stream;collect(Ljava/util/stream/Collector;)Ljava/lang/Object;"
                    )
            ),
            index = 0
    )
    private Function<String, String> carpetIceAddition$preserveSignFormatting(Function<String, String> formatter) {
        return CarpetIceAdditionSettings.disableIllegalTextCharacterCheck ? Function.identity() : formatter;
    }
}
