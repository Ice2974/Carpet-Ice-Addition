package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import com.llamalad7.mixinextras.injector.wrapoperation.WrapOperation;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;

@Mixin(targets = "net.minecraft.client.gui.screens.inventory.AbstractSignEditScreen$SignLineEditBox")
public abstract class SignLineEditBoxDisableIllegalTextCharacterCheckMixin {
    @WrapOperation(
            method = "insertText",
            at = @At(
                    value = "INVOKE",
                    target = "Lnet/minecraft/ChatFormatting;stripFormatting(Ljava/lang/String;)Ljava/lang/String;"
            )
    )
    private String carpetIceAddition$preserveSignFormatting(String text, Operation<String> original) {
        return CarpetIceAdditionSettings.disableIllegalTextCharacterCheck ? text : original.call(text);
    }
}
