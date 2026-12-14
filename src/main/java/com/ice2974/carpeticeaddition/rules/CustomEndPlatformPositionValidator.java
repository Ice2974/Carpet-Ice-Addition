package com.ice2974.carpeticeaddition.rules;

import carpet.api.settings.CarpetRule;
import carpet.api.settings.Validator;
import net.minecraft.commands.CommandSourceStack;

/**
 * 校验 {@code customEndPlatformPosition} 规则值是否为 {@code vanilla} 或合法的 {@code x,y,z} 整数坐标。
 */
public final class CustomEndPlatformPositionValidator extends Validator<String> {
    @Override
    public String validate(CommandSourceStack source, CarpetRule<String> changingRule, String newValue, String userInput) {
        if (newValue == null) {
            return null;
        }

        String normalized = newValue.trim();
        if (CustomEndPlatformPositionHelper.VANILLA.equals(normalized)) {
            return CustomEndPlatformPositionHelper.VANILLA;
        }

        return CustomEndPlatformPositionHelper.parse(normalized)
                .map(CustomEndPlatformPositionHelper.IntPosition::asRuleString)
                .orElse(null);
    }

    @Override
    public String description() {
        return "Must be 'vanilla' or three integers in x,y,z format";
    }
}
