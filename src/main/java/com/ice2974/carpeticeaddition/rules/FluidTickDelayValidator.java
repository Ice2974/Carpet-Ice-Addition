package com.ice2974.carpeticeaddition.rules;

import carpet.api.settings.CarpetRule;
import carpet.api.settings.Validator;
import net.minecraft.commands.CommandSourceStack;
import org.jetbrains.annotations.Nullable;

/**
 * 验证 {@code waterFluidTickDelay} 和 {@code lavaFluidTickDelay} 的规则值。
 *
 * <p>接受 {@code freeze}、{@code vanilla} 或 1 至
 * {@link FluidTickDelayUtil#MAX_FLUID_TICK_DELAY} 的整数。拒绝零、负数、小数、
 * 非数字字符串、空字符串和越界值。实际解析委托给共享的 {@link FluidTickDelayUtil}，
 * 解析逻辑由该类的单元测试覆盖。
 *
 * <p>验证器只校验输入。规则设置成功后，由规则观察器刷新缓存。
 */
public final class FluidTickDelayValidator extends Validator<String> {
    @Override
    public @Nullable String validate(@Nullable CommandSourceStack source, CarpetRule<String> changingRule, String newValue, String userInput) {
        return FluidTickDelayUtil.isValidRuleValue(newValue) ? newValue : null;
    }
}
