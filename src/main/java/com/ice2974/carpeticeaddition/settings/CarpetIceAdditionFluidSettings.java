package com.ice2974.carpeticeaddition.settings;

import carpet.api.settings.Rule;
import com.ice2974.carpeticeaddition.rules.FluidTickDelayUtil;
import com.ice2974.carpeticeaddition.rules.FluidTickDelayValidator;

import static carpet.api.settings.RuleCategory.FEATURE;

/**
 * 流体刻延迟规则。
 *
 * <p>{@link FluidTickDelayValidator} 依赖 Minecraft 的 {@code CommandSourceStack} 类型。
 * 纯解析逻辑由 {@link FluidTickDelayUtil} 提供。
 *
 * <p>规则默认值为 {@code vanilla}，由原版及注入同一方法的其他模组通过
 * {@code getTickDelay} 决定延迟。任何显式整数都会强制覆盖延迟，即使等于原版默认值。
 * {@code freeze} 会冻结流动调度，通过原版 {@code getTickDelay} 调用路径在运行时获取续排周期。
 *
 * <p>缓存值由 {@link com.ice2974.carpeticeaddition.rules.FluidTickDelayCache} 维护并刷新。
 */
public final class CarpetIceAdditionFluidSettings {
    public static final String ICE = CarpetIceAdditionSettings.ICE;

    private CarpetIceAdditionFluidSettings() {
    }

    @Rule(
            categories = {ICE, FEATURE},
            options = {"freeze", "vanilla"},
            strict = false,
            validators = FluidTickDelayValidator.class
    )
    public static String waterFluidTickDelay = FluidTickDelayUtil.VANILLA;

    @Rule(
            categories = {ICE, FEATURE},
            options = {"freeze", "vanilla"},
            strict = false,
            validators = FluidTickDelayValidator.class
    )
    public static String lavaFluidTickDelay = FluidTickDelayUtil.VANILLA;
}
