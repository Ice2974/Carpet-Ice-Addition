package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import net.minecraft.util.StringUtil;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

@Mixin(StringUtil.class)
public abstract class DisableIllegalTextCharacterCheckCharMixin {

    @Inject(method = "isAllowedChatCharacter" + "(C)Z", at = @At("HEAD"), cancellable = true)
    private static void carpetIceAddition$disableIllegalTextCharacterCheck(
            char character,
            CallbackInfoReturnable<Boolean> cir
    ) {
        // 保留原版对回车字符（CR）的拒绝逻辑，使所有剪贴板路径继续清理该字符。
        if (CarpetIceAdditionSettings.disableIllegalTextCharacterCheck && character != '\r') {
            cir.setReturnValue(true);
        }
    }

}
