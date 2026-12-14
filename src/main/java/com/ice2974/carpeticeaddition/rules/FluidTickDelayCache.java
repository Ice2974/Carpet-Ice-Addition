package com.ice2974.carpeticeaddition.rules;

import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionFluidSettings;

/**
 * 流体刻延迟规则的运行期缓存。
 *
 * <p>缓存值（{@link #waterFrozen}、{@link #waterDelay} 等）由服务端主线程上的
 * {@link #refreshCachedValues()} 更新。调用时机包括 {@code parseSettingsClass}
 * 之后、规则观察器收到规则变更时，以及 {@code onServerLoadedWorlds} 中的兜底刷新。
 * Mixin 的高频路径（{@code getTickDelay} 和 {@code tick}）会读取这些缓存值。
 */
public final class FluidTickDelayCache {
    private FluidTickDelayCache() {
    }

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
        FluidTickDelayUtil.CachedDelayState water =
                FluidTickDelayUtil.computeWaterState(CarpetIceAdditionFluidSettings.waterFluidTickDelay);
        waterFrozen = water.frozen();
        waterVanilla = water.vanilla();
        waterDelay = water.delay();

        FluidTickDelayUtil.CachedDelayState lava =
                FluidTickDelayUtil.computeLavaState(CarpetIceAdditionFluidSettings.lavaFluidTickDelay);
        lavaFrozen = lava.frozen();
        lavaVanilla = lava.vanilla();
        lavaDelay = lava.delay();
    }
}
