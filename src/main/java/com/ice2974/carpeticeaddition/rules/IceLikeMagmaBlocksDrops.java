package com.ice2974.carpeticeaddition.rules;

import com.ice2974.carpeticeaddition.CarpetIceAdditionMod;
import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.enchantment.EnchantmentHelper;
import net.minecraft.world.item.enchantment.Enchantments;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;

/** 类冰岩浆块规则的生存模式掉落判定。 */
public final class IceLikeMagmaBlocksDrops {
    private IceLikeMagmaBlocksDrops() {
    }

    public static boolean shouldSuppress(Player player, BlockState state, ItemStack tool) {
        if (!CarpetIceAdditionSettings.iceLikeMagmaBlocks) {
            return false;
        }

        try {
            if (!state.is(Blocks.MAGMA_BLOCK) || player.isCreative()) {
                return false;
            }

            return EnchantmentHelper.getEnchantmentsForCrafting(tool)
                    .entrySet()
                    .stream()
                    .noneMatch(entry -> entry.getKey().is(Enchantments.SILK_TOUCH) && entry.getIntValue() > 0);
        } catch (Throwable throwable) {
            CarpetIceAdditionMod.reportFeatureCompatibilityIssue("iceLikeMagmaBlocks", throwable);
            return false;
        }
    }
}
