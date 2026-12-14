package com.ice2974.carpeticeaddition.rules;

/** CalciteFromDripstoneBlock 的独立运行时锁。 */
public final class CalciteFromDripstoneBlockState {
    static final RecipeConflictLock LOCK = new RecipeConflictLock();
    private CalciteFromDripstoneBlockState() {}
    public static boolean isConflictLocked() { return LOCK.isLocked(); }
}
