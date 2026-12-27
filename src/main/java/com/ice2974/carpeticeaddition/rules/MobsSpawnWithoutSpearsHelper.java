//#if MC>=12111

package com.ice2974.carpeticeaddition.rules;

import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;

/**
 * {@code mobsSpawnWithoutSpears} 规则的共享辅助逻辑。
 */
public final class MobsSpawnWithoutSpearsHelper {
    private MobsSpawnWithoutSpearsHelper() {
    }

    public static boolean shouldRemoveSpears(EntitySpawnReason spawnReason) {
        return CarpetIceAdditionSettings.mobsSpawnWithoutSpears && isNaturalSpawn(spawnReason);
    }

    public static boolean isNaturalSpawn(EntitySpawnReason spawnReason) {
        return spawnReason == EntitySpawnReason.NATURAL
                || spawnReason == EntitySpawnReason.CHUNK_GENERATION
                || spawnReason == EntitySpawnReason.STRUCTURE;
    }

    public static void replaceIronSpearIfPresent(Mob mob) {
        replaceMainHandItem(mob, Items.IRON_SPEAR, Items.IRON_SWORD);
    }

    public static void replaceGoldenSpearIfPresent(Mob mob) {
        replaceMainHandItem(mob, Items.GOLDEN_SPEAR, Items.GOLDEN_SWORD);
    }

    private static void replaceMainHandItem(Mob mob, Item spear, Item replacement) {
        ItemStack mainHandStack = mob.getItemBySlot(EquipmentSlot.MAINHAND);
        if (mainHandStack.is(spear)) {
            mob.setItemSlot(EquipmentSlot.MAINHAND, new ItemStack(replacement));
        }
    }
}

//#endif
