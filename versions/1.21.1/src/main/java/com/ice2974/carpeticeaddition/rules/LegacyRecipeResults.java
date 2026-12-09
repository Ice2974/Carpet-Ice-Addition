package com.ice2974.carpeticeaddition.rules;

import net.minecraft.core.HolderLookup;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.crafting.Recipe;

import java.util.Set;

/** 从旧版配方的单一结果槽读取合成产物。 */
final class LegacyRecipeResults {
    private LegacyRecipeResults() {
    }

    static boolean matchesCraftingTarget(Recipe<?> recipe, HolderLookup.Provider lookup, Set<String> targets) {
        try {
            ItemStack result = recipe.getResultItem(lookup);
            if (result == null || result.isEmpty()) {
                return false;
            }
            Item item = result.getItem();
            if (item == null) {
                return false;
            }
            ResourceLocation resultId = BuiltInRegistries.ITEM.getKey(item);
            if (targets.contains(resultId.toString())) {
                return true;
            }
        } catch (Throwable ignored) {
            // 跳过无法提取产物的 recipe，避免单条异常导致整体检测失败
        }
        return false;
    }
}
