//#if MC>=12103
package com.ice2974.carpeticeaddition.rules;

import com.ice2974.carpeticeaddition.rules.StonecuttingRecipeConflictScanner.Resolution;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.util.context.ContextMap;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.crafting.Recipe;
import net.minecraft.world.item.crafting.display.RecipeDisplay;
import net.minecraft.world.item.crafting.display.SlotDisplay;

import java.util.ArrayList;
import java.util.List;
import java.util.Set;

/** 从配方 display 解析结果，分别保留合成与切石扫描的错误处理。 */
final class DisplayedRecipeResults {
    private DisplayedRecipeResults() {
    }

    static boolean matchesCraftingTarget(Recipe<?> recipe, ContextMap ctx, Set<String> targets) {
        try {
            List<RecipeDisplay> displays = recipe.display();
            if (displays == null || displays.isEmpty()) {
                return false;
            }
            for (RecipeDisplay display : displays) {
                try {
                    SlotDisplay resultDisplay = display.result();
                    if (resultDisplay == null) {
                        continue;
                    }
                    List<ItemStack> results = resultDisplay.resolveForStacks(ctx);
                    if (results == null) {
                        continue;
                    }
                    for (ItemStack result : results) {
                        try {
                            if (result == null || result.isEmpty()) {
                                continue;
                            }
                            Item item = result.getItem();
                            if (item == null) {
                                continue;
                            }
                            Identifier resultId = BuiltInRegistries.ITEM.getKey(item);
                            if (targets.contains(resultId.toString())) {
                                return true;
                            }
                        } catch (Throwable ignored) {
                            // 跳过无法解析的 result，继续检查同一 display 的其他 result
                        }
                    }
                } catch (Throwable ignored) {
                    // 跳过无法提取的 display，继续检查同一 recipe 的其他 display
                }
            }
        } catch (Throwable ignored) {
            // 跳过无法提取产物的 recipe
        }
        return false;
    }

    /** 汇总配方全部 display 解析出的非空结果栈；单条 display 异常只跳过自身，但记录失败信号。 */
    static Resolution resolveStonecuttingResults(Recipe<?> recipe, ContextMap ctx) {
        List<ItemStack> results = new ArrayList<>();
        Throwable firstFailure = null;
        try {
            List<RecipeDisplay> displays = recipe.display();
            if (displays == null) {
                return new Resolution(results, false, null);
            }
            for (RecipeDisplay display : displays) {
                try {
                    SlotDisplay resultDisplay = display.result();
                    if (resultDisplay == null) {
                        continue;
                    }
                    List<ItemStack> resolved = resultDisplay.resolveForStacks(ctx);
                    if (resolved == null) {
                        continue;
                    }
                    for (ItemStack stack : resolved) {
                        if (stack != null && !stack.isEmpty()) {
                            results.add(stack);
                        }
                    }
                } catch (Throwable failure) {
                    // 跳过无法解析的 display，但保留失败信号（fail-closed 判定依据）
                    if (firstFailure == null) {
                        firstFailure = failure;
                    }
                }
            }
        } catch (Throwable failure) {
            // 无法提取 display 列表的配方：整体视为解析失败
            return new Resolution(List.of(), true, failure);
        }
        return new Resolution(results, firstFailure != null, firstFailure);
    }
}
//#endif
