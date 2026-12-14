package com.ice2974.carpeticeaddition.rules;

import carpet.api.settings.CarpetRule;
import carpet.api.settings.Validator;
import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import com.ice2974.carpeticeaddition.translation.TranslationFormatUtil;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.inventory.InventoryMenu;
import net.minecraft.world.item.crafting.Recipe;
import net.minecraft.world.item.crafting.RecipeHolder;
import org.jetbrains.annotations.Nullable;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.util.List;

public final class CraftableIceRecipePack {
    private static final Logger LOGGER = LoggerFactory.getLogger("Carpet Ice Addition");
    private static final String RULE = "craftableIce";
    private static final String CONFLICT_KEY = "carpet.rule.craftableIce.conflict.";
    private static final String RECIPE_ID = "carpet-ice-addition:ice_from_icicles";
    private static final ResourceKey<Recipe<?>> RECIPE_KEY = ResourceKey.create(Registries.RECIPE, Identifier.parse(RECIPE_ID));
    private static final RecipeConflictDefinition CONFLICT = new RecipeConflictDefinition(
            RecipeConflictDefinition.Type.CRAFTING, List.of(RECIPE_ID), List.of("minecraft:ice"));
    private static final RecipeConflictLock LOCK = new RecipeConflictLock();

    private CraftableIceRecipePack() {
    }

    public static void register() {
        RecipePackCoordinator.register(new RecipePackCoordinator.ManagedPack(
                Identifier.parse("carpet-ice-addition:craftable_ice"),
                RULE, CONFLICT_KEY + "locked", LOCK::isLocked, CraftableIceRecipePack::effective,
                CraftableIceRecipePack::recomputeConflict, CraftableIceRecipePack::syncPlayers,
                CraftableIceRecipePack::removeRecipes, CraftableIceRecipePack::syncPlayerOnJoin, LOCK::reset), CONFLICT);
    }

    private static boolean effective() {
        return CarpetIceAdditionSettings.craftableIce && !LOCK.isLocked();
    }

    private static void recomputeConflict(MinecraftServer server) {
        boolean conflict = CraftingRecipeConflictScanner.detectConflict(server, CONFLICT);
        RecipeConflictLock.Transition transition = LOCK.apply(
                conflict ? RecipeConflictLock.Detection.CONFLICT : RecipeConflictLock.Detection.NO_CONFLICT,
                () -> CarpetIceAdditionSettings.craftableIce, value -> CarpetIceAdditionSettings.craftableIce = value);
        switch (transition) {
            case LOCKED -> broadcast(server, CONFLICT_KEY + "locked");
            case UNLOCKED -> broadcast(server, CONFLICT_KEY + "resolved");
            default -> { }
        }
    }

    private static void broadcast(MinecraftServer server, String key) {
        String text = TranslationFormatUtil.translate(key);
        LOGGER.warn("[Carpet Ice Addition] {}", text);
        server.getPlayerList().broadcastSystemMessage(Component.literal(text), false);
    }

    private static List<RecipeHolder<?>> currentRecipes(MinecraftServer server) {
        return server.getRecipeManager().byKey(RECIPE_KEY).stream().toList();
    }

    private static void syncPlayers(MinecraftServer server) {
        List<RecipeHolder<?>> recipes = currentRecipes(server);
        for (ServerPlayer player : server.getPlayerList().getPlayers()) {
            syncRecipeBook(player, recipes);
            // 配方撤下后也要用当前配方管理器重算，清除输入未改变时残留的结果。
            if (player.containerMenu instanceof InventoryMenu menu) {
                menu.slotsChanged(menu.getCraftSlots());
            } else {
                CraftingRefresherDispatcher.refreshOpenCraftingMenu(player);
            }
        }
    }

    private static void syncPlayerOnJoin(MinecraftServer server, ServerPlayer player) {
        syncRecipeBook(player, currentRecipes(server));
    }

    private static void syncRecipeBook(ServerPlayer player, List<RecipeHolder<?>> recipes) {
        if (effective()) {
            player.awardRecipes(recipes);
        } else {
            player.getRecipeBook().removeRecipes(recipes, player);
        }
    }

    private static void removeRecipes(MinecraftServer server) {
        List<RecipeHolder<?>> recipes = currentRecipes(server);
        for (ServerPlayer player : server.getPlayerList().getPlayers()) {
            player.getRecipeBook().removeRecipes(recipes, player);
        }
    }

    public static final class ConflictValidator extends Validator<Boolean> {
        @Override
        public Boolean validate(@Nullable CommandSourceStack source, CarpetRule<Boolean> rule, Boolean value, String input) {
            return value != null && LOCK.validateRequestedValue(value) ? value : null;
        }

        @Override
        public void notifyFailure(CommandSourceStack source, CarpetRule<Boolean> rule, String input) {
            source.sendSuccess(() -> Component.literal(TranslationFormatUtil.translate(CONFLICT_KEY + "command")), false);
        }
    }
}
