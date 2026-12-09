//#if MC<260000
package com.ice2974.carpeticeaddition.villagerevents;

import java.util.ArrayDeque;
import net.minecraft.world.entity.Entity;

/**
 * 仅用于 1.21.1 的 ServerWorldAccess 默认方法，该方法返回 void，无法直接取得
 * spawnEntity 的布尔结果。栈中的记录仅在单次原方法调用中有效，且始终会出栈。
 */
public final class VillagerEventConversionScope121 {
    private static final ThreadLocal<ArrayDeque<Frame>> STACK = ThreadLocal.withInitial(ArrayDeque::new);
    private VillagerEventConversionScope121() { }

    public static void push(VillagerEventState state, Entity expectedRootWitch) { STACK.get().push(new Frame(state, expectedRootWitch)); }
    public static void pop(VillagerEventState expected) {
        ArrayDeque<Frame> stack = STACK.get();
        if (!stack.isEmpty() && stack.peek().sourceState == expected) stack.pop();
        else stack.removeIf(frame -> frame.sourceState == expected);
        if (stack.isEmpty()) STACK.remove();
    }
    public static void recordSpawn(Entity entity, boolean accepted) {
        ArrayDeque<Frame> stack = STACK.get();
        if (stack.isEmpty()) return;
        Frame frame = stack.peek();
        if (entity != frame.expectedRootWitch) return;
        if (accepted) frame.sourceState.carpetIceAddition$recordConversionSpawn(true);
    }
    private static final class Frame {
        private final VillagerEventState sourceState;
        private final Entity expectedRootWitch;
        private Frame(VillagerEventState sourceState, Entity expectedRootWitch) { this.sourceState = sourceState; this.expectedRootWitch = expectedRootWitch; }
    }
}
//#endif
