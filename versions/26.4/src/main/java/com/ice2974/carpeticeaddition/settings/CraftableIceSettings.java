package com.ice2974.carpeticeaddition.settings;

import carpet.api.settings.Rule;
import com.ice2974.carpeticeaddition.rules.CraftableIceRecipePack;

import static carpet.api.settings.RuleCategory.FEATURE;
import static carpet.api.settings.RuleCategory.SURVIVAL;
import static com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings.ICE;

public final class CraftableIceSettings {
    private CraftableIceSettings() {
    }

    @Rule(categories = {ICE, FEATURE, SURVIVAL}, validators = CraftableIceRecipePack.ConflictValidator.class)
    public static boolean craftableIce = false;
}
