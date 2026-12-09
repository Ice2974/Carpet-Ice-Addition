package com.ice2974.carpeticeaddition.rules;

import com.ice2974.carpeticeaddition.settings.CraftableCoralBlocksSettings;
import net.minecraft.resources.Identifier;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.item.crafting.RecipeHolder;
import net.minecraft.world.item.crafting.RecipeManager;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * 仅同步 craftableCoralBlocks 的配方书状态。
 *
 * <p>配方 ID 是判定配方身份的依据。每次同步都从当前 RecipeManager 获取
 * RecipeEntry 实例，数据包重载后重新获取。
 */
public final class CraftableCoralBlocksRecipeBookHelper {
    private CraftableCoralBlocksRecipeBookHelper() {
    }

    private static List<RecipeHolder<?>> findCurrentRecipes(MinecraftServer server) {
        Map<String, RecipeHolder<?>> byId = new HashMap<>();
        RecipeManager manager = server.getRecipeManager();
        for (RecipeHolder<?> entry : manager.getRecipes()) {
//#if MC>=12103
            Identifier id = entry.id().identifier();
//#else
//$$             ResourceLocation id = entry.id();
//#endif
            if (CraftableCoralBlocksRecipes.isCoralRecipe(id.getNamespace(), id.getPath())) {
                byId.put(id.toString(), entry);
            }
        }
        List<RecipeHolder<?>> result = new ArrayList<>();
        for (String path : CraftableCoralBlocksRecipes.RECIPE_PATHS) {
            RecipeHolder<?> entry = byId.get(CraftableCoralBlocksRecipes.NAMESPACE + ":" + path);
            if (entry != null) {
                result.add(entry);
            }
        }
        return result;
    }

    private static void apply(ServerPlayer player, List<RecipeHolder<?>> recipes) {
        if (recipes.isEmpty()) {
            return;
        }
        if (CraftableCoralBlocksSettings.effective()) {
            player.awardRecipes(recipes);
        } else {
            removeRecipes(player, recipes);
        }
    }

    private static void removeRecipes(ServerPlayer player, List<RecipeHolder<?>> recipes) {
//#if MC<260000
        player.resetRecipes(recipes);
//#else
//$$        player.getRecipeBook().removeRecipes(recipes, player);
//#endif
    }

    private static void syncPlayers(MinecraftServer server) {
        List<RecipeHolder<?>> recipes = findCurrentRecipes(server);
        for (ServerPlayer player : server.getPlayerList().getPlayers()) {
            apply(player, recipes);
            CraftingRefresherDispatcher.refreshOpenCraftingMenu(player);
        }
    }

    public static void onPackDisable(MinecraftServer server) {
        if (server == null) {
            return;
        }
        List<RecipeHolder<?>> recipes = findCurrentRecipes(server);
        for (ServerPlayer player : server.getPlayerList().getPlayers()) {
            if (!recipes.isEmpty()) {
                removeRecipes(player, recipes);
            }
            CraftingRefresherDispatcher.refreshOpenCraftingMenu(player);
        }
    }

    public static void onReload(MinecraftServer server) {
        if (server != null) {
            syncPlayers(server);
        }
    }

    public static void onPlayerJoin(MinecraftServer server, ServerPlayer player) {
        if (server != null && player != null) {
            apply(player, findCurrentRecipes(server));
        }
    }

}
