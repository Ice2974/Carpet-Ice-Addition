package com.ice2974.carpeticeaddition.rules;

import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
//#if MC>=12103
import net.minecraft.util.context.ContextMap;
//#else
//$$ import net.minecraft.core.HolderLookup;
//#endif
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.crafting.Recipe;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

/** 共享外部切石配方结果的匹配逻辑及各平台的结果解析入口。 */
public final class StonecuttingRecipeConflictScanner {
    private static final Logger LOGGER = LoggerFactory.getLogger("Carpet Ice Addition");
    private static final Set<RecipeConflictDefinition> UNRESOLVABLE_RECIPE_WARNED = ConcurrentHashMap.newKeySet();
    private StonecuttingRecipeConflictScanner() {}

//#if MC>=12103
    public static boolean hasConflictingResult(Recipe<?> recipe, String recipeId, ContextMap ctx, RecipeConflictDefinition definition, Set<String> targets) {
//#else
//$$     public static boolean hasConflictingResult(Recipe<?> recipe, String recipeId, HolderLookup.Provider ctx, RecipeConflictDefinition definition, Set<String> targets) {
//#endif
        if (!RecipeConflictScanner.matchesType(definition, recipe.getType())) {
            return false;
        }
        Resolution resolution = resolveResultStacks(recipe, ctx);
        if (resolution.sawFailure()) {
            warnUnresolvableRecipe(definition, recipeId, resolution.firstFailure());
            return true;
        }
        for (ItemStack result : resolution.stacks()) {
            Identifier resultId = BuiltInRegistries.ITEM.getKey(result.getItem());
            if (resultId != null && targets.contains(resultId.toString())) {
                return true;
            }
        }
        return false;
    }

    /** 每个规则在 JVM 运行期至多告警一次，规则由其冲突描述标识。 */
    private static void warnUnresolvableRecipe(RecipeConflictDefinition definition, String recipeId, Throwable failure) {
        if (UNRESOLVABLE_RECIPE_WARNED.add(definition)) {
            LOGGER.warn("[Carpet Ice Addition] External stonecutting recipe '{}' failed to resolve its result ({})"
                    + " for recipes {}; treating it as a conflict", recipeId,
                    failure == null ? null : failure.getClass().getName(), definition.recipeIds());
        }
    }

    record Resolution(java.util.List<ItemStack> stacks, boolean sawFailure, Throwable firstFailure) {
    }

//#if MC>=12103
    static Resolution resolveResultStacks(Recipe<?> recipe, ContextMap ctx) {
        return DisplayedRecipeResults.resolveStonecuttingResults(recipe, ctx);
    }
//#else
//$$    static Resolution resolveResultStacks(Recipe<?> recipe, HolderLookup.Provider ctx) {
//$$        ItemStack result;
//$$        try {
//$$            result = recipe.getResultItem(ctx);
//$$        } catch (Throwable failure) {
//$$            return new Resolution(java.util.List.of(), true, failure);
//$$        }
//$$        return new Resolution(result == null || result.isEmpty() ? java.util.List.of() : java.util.List.of(result), false, null);
//$$    }
//#endif
}
