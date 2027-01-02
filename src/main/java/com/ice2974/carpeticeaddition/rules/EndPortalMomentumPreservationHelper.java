//#if MC>=12103
package com.ice2974.carpeticeaddition.rules;

import net.minecraft.world.entity.Relative;

import java.util.Collections;
import java.util.EnumSet;
import java.util.Set;

/**
 * {@code endPortalMomentumPreservation} 规则的纯逻辑辅助方法。
 */
public final class EndPortalMomentumPreservationHelper {
    private EndPortalMomentumPreservationHelper() {
    }

    /**
     * 返回移除 {@link Relative#DELTA} 全部成员后的不可变相对量集合，保留其余标志且不修改入参。
     */
    public static Set<Relative> stripRelativeDelta(Set<Relative> original) {
        if (original == null || original.isEmpty()) {
            return Set.of();
        }

        EnumSet<Relative> result = EnumSet.copyOf(original);
        result.removeAll(Relative.DELTA);
        if (result.isEmpty()) {
            return Set.of();
        }
        return Collections.unmodifiableSet(result);
    }
}
//#endif
