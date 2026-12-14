package com.ice2974.carpeticeaddition.settings;

import carpet.api.settings.Rule;

import static carpet.api.settings.RuleCategory.FEATURE;
import static carpet.api.settings.RuleCategory.SURVIVAL;

/** 仅在 MC >= 26.2 平台注册的规则定义。 */
public final class CarpetIceAddition2602Settings {
    private CarpetIceAddition2602Settings() {
    }

    @Rule(categories = {CarpetIceAdditionSettings.ICE, FEATURE, SURVIVAL})
    public static boolean cinnabarFromGeysers = false;
}
