package com.ice2974.carpeticeaddition.rules;

//#if MC<12103
//$$ import net.minecraft.core.HolderLookup;
//#endif
import net.minecraft.server.MinecraftServer;
//#if MC>=12103
import net.minecraft.server.level.ServerLevel;
import net.minecraft.util.context.ContextMap;
//#endif
import net.minecraft.world.item.crafting.RecipeManager;
//#if MC>=12103
import net.minecraft.world.item.crafting.display.SlotDisplayContext;
//#endif

import java.util.Set;

/** 共享合成结果扫描逻辑，各平台提取结果时沿用原有的错误处理。 */
public final class CraftingRecipeConflictScanner {
    private CraftingRecipeConflictScanner() {}

    public static boolean detectConflict(MinecraftServer server, RecipeConflictDefinition definition) {
        if (server == null) {
            return false;
        }
//#if MC>=12103
        ServerLevel world = server.overworld();
        if (world == null) {
            return false;
        }
//#endif
        RecipeManager manager = server.getRecipeManager();
//#if MC>=12103
        ContextMap ctx = SlotDisplayContext.fromLevel(world);
//#else
//$$        HolderLookup.Provider lookup = server.registryAccess();
//#endif
        Set<String> targets = definition.targets();
        return RecipeConflictScanner.scan(manager.getRecipes(), definition,
                entry -> RecipeConflictScanner.matchesType(definition, entry.value().getType()),
//#if MC>=12103
                entry -> entry.id().identifier().toString(), entry -> {},
                entry -> DisplayedRecipeResults.matchesCraftingTarget(entry.value(), ctx, targets));
//#else
//$$                entry -> entry.id().toString(), entry -> {},
//$$                entry -> LegacyRecipeResults.matchesCraftingTarget(entry.value(), lookup, targets));
//#endif
    }

}
