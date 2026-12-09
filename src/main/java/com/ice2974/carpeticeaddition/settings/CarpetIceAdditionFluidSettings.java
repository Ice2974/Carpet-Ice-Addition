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
 * <p>缓存值（{@link #waterFrozen}、{@link #waterDelay} 等）由服务端主线程上的
 * {@link #refreshCachedValues()} 更新。调用时机包括 {@code parseSettingsClass}
 * 之后、规则观察器收到规则变更时，以及 {@code onServerLoadedWorlds} 中的兜底刷新。
 * Mixin 的高频路径（{@code getTickDelay} 和 {@code tick}）会读取这些缓存值。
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

    // ---- 缓存值（主线程写入，Mixin 高频路径读取）----

    public static volatile boolean waterFrozen = false;
    public static volatile boolean waterVanilla = true;
    public static volatile int waterDelay = FluidTickDelayUtil.DEFAULT_WATER_DELAY;

    public static volatile boolean lavaFrozen = false;
    public static volatile boolean lavaVanilla = true;
    public static volatile int lavaDelay = FluidTickDelayUtil.DEFAULT_LAVA_DELAY;

    /**
     * 重新读取规则字段，刷新缓存的模式、延迟和冻结标志。规则注册后和每次变更时
     * 均在服务端主线程调用，并在 {@code onServerLoadedWorlds} 中兜底调用。
     */
    public static void refreshCachedValues() {
        FluidTickDelayUtil.CachedDelayState water = FluidTickDelayUtil.computeWaterState(waterFluidTickDelay);
        waterFrozen = water.frozen();
        waterVanilla = water.vanilla();
        waterDelay = water.delay();

        FluidTickDelayUtil.CachedDelayState lava = FluidTickDelayUtil.computeLavaState(lavaFluidTickDelay);
        lavaFrozen = lava.frozen();
        lavaVanilla = lava.vanilla();
        lavaDelay = lava.delay();
    }
}
