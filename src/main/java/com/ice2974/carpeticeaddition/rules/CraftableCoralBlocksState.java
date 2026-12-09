package com.ice2974.carpeticeaddition.rules;

/** CraftableCoralBlocks 的独立运行时锁。 */
public final class CraftableCoralBlocksState {
    static final RecipeConflictLock LOCK = new RecipeConflictLock();
    private CraftableCoralBlocksState() {}
    public static boolean isConflictLocked() { return LOCK.isLocked(); }
}
