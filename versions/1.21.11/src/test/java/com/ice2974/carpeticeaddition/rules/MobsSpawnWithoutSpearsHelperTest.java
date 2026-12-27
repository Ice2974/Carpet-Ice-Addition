package com.ice2974.carpeticeaddition.rules;

import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import net.minecraft.world.entity.EntitySpawnReason;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.util.EnumSet;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 验证 {@link MobsSpawnWithoutSpearsHelper} 对生成原因与规则开关的判定边界。
 */
class MobsSpawnWithoutSpearsHelperTest {
    private boolean originalRuleValue;

    @BeforeEach
    void setUp() {
        originalRuleValue = CarpetIceAdditionSettings.mobsSpawnWithoutSpears;
    }

    @AfterEach
    void tearDown() {
        CarpetIceAdditionSettings.mobsSpawnWithoutSpears = originalRuleValue;
    }

    @Test
    void isNaturalSpawnMatchesExpectedReasonsOnly() {
        Set<EntitySpawnReason> expectedNaturalReasons = EnumSet.of(
                EntitySpawnReason.NATURAL,
                EntitySpawnReason.CHUNK_GENERATION,
                EntitySpawnReason.STRUCTURE
        );

        for (EntitySpawnReason reason : EntitySpawnReason.values()) {
            assertEquals(
                    expectedNaturalReasons.contains(reason),
                    MobsSpawnWithoutSpearsHelper.isNaturalSpawn(reason),
                    "Unexpected natural spawn classification for " + reason
            );
        }
        assertFalse(MobsSpawnWithoutSpearsHelper.isNaturalSpawn(null));
    }

    @Test
    void shouldRemoveSpearsRespectsRuleToggleAndSpawnReason() {
        CarpetIceAdditionSettings.mobsSpawnWithoutSpears = false;
        assertFalse(MobsSpawnWithoutSpearsHelper.shouldRemoveSpears(EntitySpawnReason.NATURAL));
        assertFalse(MobsSpawnWithoutSpearsHelper.shouldRemoveSpears(EntitySpawnReason.CHUNK_GENERATION));
        assertFalse(MobsSpawnWithoutSpearsHelper.shouldRemoveSpears(EntitySpawnReason.STRUCTURE));
        assertFalse(MobsSpawnWithoutSpearsHelper.shouldRemoveSpears(EntitySpawnReason.COMMAND));

        CarpetIceAdditionSettings.mobsSpawnWithoutSpears = true;
        assertTrue(MobsSpawnWithoutSpearsHelper.shouldRemoveSpears(EntitySpawnReason.NATURAL));
        assertTrue(MobsSpawnWithoutSpearsHelper.shouldRemoveSpears(EntitySpawnReason.CHUNK_GENERATION));
        assertTrue(MobsSpawnWithoutSpearsHelper.shouldRemoveSpears(EntitySpawnReason.STRUCTURE));
        assertFalse(MobsSpawnWithoutSpearsHelper.shouldRemoveSpears(EntitySpawnReason.COMMAND));
        assertFalse(MobsSpawnWithoutSpearsHelper.shouldRemoveSpears(EntitySpawnReason.SPAWN_ITEM_USE));
        assertFalse(MobsSpawnWithoutSpearsHelper.shouldRemoveSpears(EntitySpawnReason.CONVERSION));
        assertFalse(MobsSpawnWithoutSpearsHelper.shouldRemoveSpears(EntitySpawnReason.JOCKEY));
    }
}
