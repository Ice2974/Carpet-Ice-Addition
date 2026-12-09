package com.ice2974.carpeticeaddition.rules;

import java.util.function.BooleanSupplier;
import java.util.function.Consumer;

/** 各规则独立的运行时状态。在服务端线程修改，可在其他线程读取。 */
public final class RecipeConflictLock {
    public enum Detection { CONFLICT, NO_CONFLICT, UNDETERMINED }
    public enum Transition { LOCKED, UNLOCKED, UNCHANGED, UNDETERMINED }

    private volatile boolean locked;
    private volatile Boolean desired;

    public boolean isLocked() { return locked; }

    /** 读取器与写入器均直接访问 Carpet 规则字段。 */
    public Transition apply(Detection result, BooleanSupplier read, Consumer<Boolean> write) {
        if (result == Detection.UNDETERMINED) return Transition.UNDETERMINED;
        if (result == Detection.CONFLICT) {
            boolean wasLocked = locked;
            if (!wasLocked) desired = read.getAsBoolean();
            write.accept(false);
            locked = true;
            return wasLocked ? Transition.UNCHANGED : Transition.LOCKED;
        }
        if (locked) {
            if (desired != null) write.accept(desired);
            desired = null;
            locked = false;
            return Transition.UNLOCKED;
        }
        return Transition.UNCHANGED;
    }

    /** 即使该字段已经为 false，Carpet 验证器也会调用此方法。 */
    public boolean validateRequestedValue(boolean value) {
        if (!locked) return true;
        if (value) return false;
        desired = false;
        return true;
    }

    public void reset() { locked = false; desired = null; }
}
