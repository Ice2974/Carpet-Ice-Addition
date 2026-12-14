package com.ice2974.carpeticeaddition.rules;

import com.ice2974.carpeticeaddition.settings.CalciteFromDripstoneBlockSettings;

/** CalciteFromDripstoneBlock 的独立运行时锁与生效状态。 */
public final class CalciteFromDripstoneBlockState {
    static final RecipeConflictLock LOCK = new RecipeConflictLock();
    private CalciteFromDripstoneBlockState() {}
    public static boolean isConflictLocked() { return LOCK.isLocked(); }

    /**
     * @return 规则的 effective 值：仅当字段为 true 且未处于冲突锁定时才为 true。
     */
    public static boolean effective() {
        return CalciteFromDripstoneBlockSettings.calciteFromDripstoneBlock && !isConflictLocked();
    }
}
