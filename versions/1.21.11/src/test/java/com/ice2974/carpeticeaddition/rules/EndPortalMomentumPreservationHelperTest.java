package com.ice2974.carpeticeaddition.rules;

import net.minecraft.world.entity.Relative;
import org.junit.jupiter.api.Test;

import java.util.EnumSet;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class EndPortalMomentumPreservationHelperTest {
    @Test
    void stripsDeltaWhileKeepingXRotForEnteringEnd() {
        Set<Relative> original = Relative.union(Relative.DELTA, Set.of(Relative.X_ROT));
        Set<Relative> result = EndPortalMomentumPreservationHelper.stripRelativeDelta(original);

        assertEquals(Set.of(Relative.X_ROT), result);
        assertEquals(Relative.union(Relative.DELTA, Set.of(Relative.X_ROT)), original);
        assertThrows(UnsupportedOperationException.class, () -> result.add(Relative.ROTATE_DELTA));
    }

    @Test
    void stripsDeltaWhileKeepingRotationForReturningFromEnd() {
        Set<Relative> original = Relative.union(Relative.DELTA, Relative.ROTATION);
        Set<Relative> result = EndPortalMomentumPreservationHelper.stripRelativeDelta(original);

        assertEquals(Relative.ROTATION, result);
        assertEquals(Relative.union(Relative.DELTA, Relative.ROTATION), original);
        assertThrows(UnsupportedOperationException.class, () -> result.remove(Relative.Y_ROT));
    }

    @Test
    void handlesDeltaOnlyEmptyNullAndNonDeltaSets() {
        assertTrue(EndPortalMomentumPreservationHelper.stripRelativeDelta(Relative.DELTA).isEmpty());
        assertTrue(EndPortalMomentumPreservationHelper.stripRelativeDelta(Set.of()).isEmpty());
        assertTrue(EndPortalMomentumPreservationHelper.stripRelativeDelta(null).isEmpty());

        Set<Relative> rotationCopy = EnumSet.copyOf(Relative.ROTATION);
        Set<Relative> result = EndPortalMomentumPreservationHelper.stripRelativeDelta(rotationCopy);
        assertEquals(Relative.ROTATION, result);
        assertThrows(UnsupportedOperationException.class, () -> result.add(Relative.DELTA_X));
    }
}
