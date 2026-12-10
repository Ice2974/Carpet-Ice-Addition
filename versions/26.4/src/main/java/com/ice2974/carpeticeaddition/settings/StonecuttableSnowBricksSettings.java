package com.ice2974.carpeticeaddition.settings;

import carpet.api.settings.Rule;
import com.ice2974.carpeticeaddition.rules.StonecuttableSnowBricksRecipePack;

import static carpet.api.settings.RuleCategory.FEATURE;
import static carpet.api.settings.RuleCategory.SURVIVAL;
import static com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings.ICE;

public final class StonecuttableSnowBricksSettings {
    private StonecuttableSnowBricksSettings() {
    }

    @Rule(categories = {ICE, FEATURE, SURVIVAL}, validators = StonecuttableSnowBricksRecipePack.ConflictValidator.class)
    public static boolean stonecuttableSnowBricks = false;
}
