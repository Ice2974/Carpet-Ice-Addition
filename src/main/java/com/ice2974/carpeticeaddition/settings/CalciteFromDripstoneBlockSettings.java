package com.ice2974.carpeticeaddition.settings;

import carpet.api.settings.Rule;
import com.ice2974.carpeticeaddition.rules.CalciteFromDripstoneBlockValidator;

import static carpet.api.settings.RuleCategory.FEATURE;
import static carpet.api.settings.RuleCategory.SURVIVAL;

/**
 * {@code calciteFromDripstoneBlock} 规则定义。
 *
 * <p>规则字段独立于 {@link CarpetIceAdditionSettings} 定义：其 {@link CalciteFromDripstoneBlockValidator}
 * 需引用 MC 类（{@code CommandSourceStack}）。
 *
 * <p>运行期生效状态由 {@link com.ice2974.carpeticeaddition.rules.CalciteFromDripstoneBlockState#effective()}
 * 结合冲突锁定标志判定：当外部数据包 / 模组提供与本模组自带切石配方同产物的切石配方，或本模组配方 id
 * 被覆盖成不符合规则承诺的内容时，{@code conflictLocked} 被置 true，规则在运行期锁定为 false。Carpet 字段本身与
 * {@code carpet.conf} 均不被修改。
 */
public final class CalciteFromDripstoneBlockSettings {
    public static final String ICE = CarpetIceAdditionSettings.ICE;

    private CalciteFromDripstoneBlockSettings() {
    }

    @Rule(categories = {ICE, FEATURE, SURVIVAL}, validators = CalciteFromDripstoneBlockValidator.class)
    public static boolean calciteFromDripstoneBlock = false;
}
