package com.ice2974.carpeticeaddition.settings;

import carpet.api.settings.Rule;
import com.ice2974.carpeticeaddition.rules.CustomEndPlatformPositionValidator;

import static carpet.api.settings.RuleCategory.FEATURE;

public final class CarpetIceAdditionEndPlatformSettings {
    private CarpetIceAdditionEndPlatformSettings() {
    }

    @Rule(
            categories = {CarpetIceAdditionSettings.ICE, FEATURE},
            options = {"vanilla", "-100,49,0"},
            strict = false,
            validators = CustomEndPlatformPositionValidator.class
    )
    public static String customEndPlatformPosition = "vanilla";
}
