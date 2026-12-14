package com.ice2974.carpeticeaddition.rules;

import java.util.Objects;

/**
 * 为 Carpet 规则 {@code waterFluidTickDelay} 和 {@code lavaFluidTickDelay}
 * 提供纯 Java 的解析与计算方法。
 *
 * <p>此类无需 Minecraft 类型即可在核心平台运行单元测试（{@code :1.21.11:test}）。
 * 规则字段及依赖 Minecraft 类型的 {@code Validator} 在
 * {@code CarpetIceAdditionSettings} 中接入，运行期缓存由 {@code FluidTickDelayCache} 维护。
 */
public final class FluidTickDelayUtil {
    /** 表示流体已冻结的特殊值。 */
    public static final String FREEZE = "freeze";

    /**
     * 规则的默认特殊值，表示沿用原版的流体刻延迟计算。
     * 实际延迟由原版及注入同一方法的其他模组决定。
     */
    public static final String VANILLA = "vanilla";

    /** 水的默认延迟，与原版一致。 */
    public static final int DEFAULT_WATER_DELAY = 5;

    /** 岩浆在普通流速维度中的默认延迟，与原版一致。 */
    public static final int DEFAULT_LAVA_DELAY = 30;

    /** 两条流体刻延迟规则允许的最大基础延迟。 */
    public static final int MAX_FLUID_TICK_DELAY = 72_000;

    private FluidTickDelayUtil() {
    }

    /**
     * 流体刻延迟规则值可解析为三种互斥状态。各工厂方法保证每个缓存状态仅启用一种模式。
     */
    public enum Mode {
        /**
         * 冻结模式会停止流体的流动调度。缓存中的 {@link CachedDelayState#delay() delay}
         * 仅保留原版基准值以兼容缓存结构。实际续排周期由 {@code FlowingFluidFreezeMixin}
         * 在运行时通过 {@code Fluid#getTickDelay} 获取。
         */
        FROZEN,
        /**
         * 原版模式下，Mixin 保留原版 {@code getTickDelay} 的执行流程，
         * 其他模组对该方法的注入仍会生效。
         */
        VANILLA,
        /**
         * 显式数值模式下，Mixin 强制使用配置的延迟，覆盖原版及其他模组的修改结果。
         */
        EXPLICIT
    }

    /**
     * 单个规则值计算出的不可变缓存状态。
     *
     * <p>仅在 {@link Mode#EXPLICIT} 下，流体刻延迟 Mixin 才会读取 {@code delay}
     * 并强制使用配置值。{@link Mode#FROZEN} 和 {@link Mode#VANILLA} 下的延迟值
     * 只为兼容缓存结构而保留原版基准。冻结时，{@code FlowingFluidFreezeMixin}
     * 通过 {@code Fluid#getTickDelay} 获取实际续排周期。
     */
    public static final class CachedDelayState {
        private final Mode mode;
        private final int delay;

        public CachedDelayState(Mode mode, int delay) {
            this.mode = mode;
            this.delay = delay;
        }

        public Mode mode() {
            return mode;
        }

        /** @return 仅在此状态为冻结模式时返回 {@code true} */
        public boolean frozen() {
            return mode == Mode.FROZEN;
        }

        /** @return 仅在此状态为原版模式时返回 {@code true} */
        public boolean vanilla() {
            return mode == Mode.VANILLA;
        }

        public int delay() {
            return delay;
        }

        @Override
        public boolean equals(Object o) {
            if (this == o) return true;
            if (!(o instanceof CachedDelayState)) return false;
            CachedDelayState that = (CachedDelayState) o;
            return mode == that.mode && delay == that.delay;
        }

        @Override
        public int hashCode() {
            return Objects.hash(mode, delay);
        }

        @Override
        public String toString() {
            return "CachedDelayState{mode=" + mode + ", delay=" + delay + "}";
        }
    }

    /**
     * @return 规则值表示冻结模式时返回 {@code true}
     */
    public static boolean isFrozen(String value) {
        return FREEZE.equals(value);
    }

    /**
     * @return 规则值表示原版模式时返回 {@code true}
     */
    public static boolean isVanilla(String value) {
        return VANILLA.equals(value);
    }

    /**
     * 将规则值解析为正整数延迟。
     *
     * @return 解析得到的延迟。只接受 1 至 {@link #MAX_FLUID_TICK_DELAY} 的整数，
     *         零、负数、小数、非数字、空值和越界值均返回 {@code null}
     */
    public static Integer parsePositiveDelayOrNull(String value) {
        if (value == null) {
            return null;
        }
        try {
            // 先用 long 检查输入范围，再转换为较窄的类型。
            long parsed = Long.parseLong(value);
            if (parsed <= 0 || parsed > MAX_FLUID_TICK_DELAY) {
                return null;
            }
            return (int) parsed;
        } catch (NumberFormatException e) {
            return null;
        }
    }

    /**
     * @return 有效规则值返回 {@code true}，包括 {@code freeze}、{@code vanilla}
     *         和 1 至 {@link #MAX_FLUID_TICK_DELAY} 的整数
     */
    public static boolean isValidRuleValue(String value) {
        if (value == null || value.isEmpty()) {
            return false;
        }
        if (isFrozen(value) || isVanilla(value)) {
            return true;
        }
        return parsePositiveDelayOrNull(value) != null;
    }

    /**
     * 根据水的规则值计算缓存状态。
     *
     * <p>冻结时记录原版默认延迟（{@link #DEFAULT_WATER_DELAY}）。
     * 规则值无效时回退到原版模式，避免用未知值覆盖原版延迟。
     *
     * @param value 当前规则值字符串
     * @return 可直接用于更新 volatile 缓存字段的不可变 {@link CachedDelayState}
     */
    public static CachedDelayState computeWaterState(String value) {
        if (isFrozen(value)) {
            return new CachedDelayState(Mode.FROZEN, DEFAULT_WATER_DELAY);
        }
        if (isVanilla(value)) {
            return new CachedDelayState(Mode.VANILLA, DEFAULT_WATER_DELAY);
        }
        Integer parsed = parsePositiveDelayOrNull(value);
        return parsed != null
                ? new CachedDelayState(Mode.EXPLICIT, parsed)
                : new CachedDelayState(Mode.VANILLA, DEFAULT_WATER_DELAY);
    }

    /**
     * 根据岩浆的规则值计算缓存状态。
     *
     * <p>冻结时记录原版默认延迟（{@link #DEFAULT_LAVA_DELAY}）。
     * 规则值无效时回退到原版模式，避免用未知值覆盖原版延迟。
     *
     * @param value 当前规则值字符串
     * @return 可直接用于更新 volatile 缓存字段的不可变 {@link CachedDelayState}
     */
    public static CachedDelayState computeLavaState(String value) {
        if (isFrozen(value)) {
            return new CachedDelayState(Mode.FROZEN, DEFAULT_LAVA_DELAY);
        }
        if (isVanilla(value)) {
            return new CachedDelayState(Mode.VANILLA, DEFAULT_LAVA_DELAY);
        }
        Integer parsed = parsePositiveDelayOrNull(value);
        return parsed != null
                ? new CachedDelayState(Mode.EXPLICIT, parsed)
                : new CachedDelayState(Mode.VANILLA, DEFAULT_LAVA_DELAY);
    }

    /**
     * 计算指定维度中岩浆流动的实际延迟。
     *
     * @param configuredDelay 配置的延迟，单位为游戏刻
     * @param ultrawarm       当前维度是否加速岩浆流动（26.x 由 FAST_LAVA 决定）
     * @return 实际延迟。岩浆加速维度中将配置的延迟除以 3，最小为 1
     */
    public static int getLavaDelay(int configuredDelay, boolean ultrawarm) {
        if (ultrawarm) {
            return Math.max(1, configuredDelay / 3);
        }
        return configuredDelay;
    }
}
