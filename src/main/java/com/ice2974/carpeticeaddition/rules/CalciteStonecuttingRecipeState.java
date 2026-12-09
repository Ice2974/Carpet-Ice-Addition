package com.ice2974.carpeticeaddition.rules;

/** CalciteStonecuttingRecipe 的独立运行时锁。 */
public final class CalciteStonecuttingRecipeState {
    static final RecipeConflictLock LOCK = new RecipeConflictLock();
    private CalciteStonecuttingRecipeState() {}
    public static boolean isConflictLocked() { return LOCK.isLocked(); }
}
