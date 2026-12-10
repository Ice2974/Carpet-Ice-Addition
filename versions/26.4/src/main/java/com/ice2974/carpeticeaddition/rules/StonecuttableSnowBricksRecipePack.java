package com.ice2974.carpeticeaddition.rules;

import carpet.api.settings.CarpetRule;
import carpet.api.settings.Validator;
import com.ice2974.carpeticeaddition.settings.StonecuttableSnowBricksSettings;
import com.ice2974.carpeticeaddition.translation.TranslationFormatUtil;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.util.context.ContextMap;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.crafting.Recipe;
import net.minecraft.world.item.crafting.RecipeHolder;
import net.minecraft.world.item.crafting.RecipeType;
import net.minecraft.world.item.crafting.SingleItemRecipe;
import net.minecraft.world.item.crafting.display.SlotDisplayContext;
import org.jetbrains.annotations.Nullable;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.function.Consumer;
import java.util.function.Function;
import java.util.stream.Collectors;

public final class StonecuttableSnowBricksRecipePack {
    private static final Logger LOGGER = LoggerFactory.getLogger("Carpet Ice Addition");
    private static final String RULE = "stonecuttableSnowBricks";
    private static final String CONFLICT_KEY = "carpet.rule." + RULE + ".conflict.";
    private static final Identifier PACK_ID = Identifier.parse("carpet-ice-addition:stonecuttable_snow_bricks");
    private static final List<Output> OUTPUTS = List.of(
            new Output("slab", 2), new Output("stairs", 1), new Output("wall", 1));
    private static final Map<String, Output> OUTPUT_BY_RECIPE = OUTPUTS.stream()
            .collect(Collectors.toUnmodifiableMap(Output::recipeId, Function.identity()));
    private static final RecipeConflictDefinition CONFLICT = new RecipeConflictDefinition(
            RecipeConflictDefinition.Type.STONECUTTING,
            OUTPUTS.stream().map(Output::recipeId).toList(),
            OUTPUTS.stream().map(Output::itemId).toList());
    private static final List<ResourceKey<Recipe<?>>> RECIPE_KEYS = CONFLICT.recipeIds().stream()
            .<ResourceKey<Recipe<?>>>map(id -> ResourceKey.create(Registries.RECIPE, Identifier.parse(id)))
            .toList();
    private static final Set<String> TARGETS = CONFLICT.targets();
    private static final RecipeConflictLock LOCK = new RecipeConflictLock();

    private StonecuttableSnowBricksRecipePack() {
    }

    private record Output(String suffix, int count) {
        String recipeId() {
            return "carpet-ice-addition:snow_brick_" + suffix + "_from_snow_bricks_stonecutting";
        }

        String itemId() {
            return "minecraft:snow_brick_" + suffix;
        }
    }

    public static void register() {
        RecipePackCoordinator.register(new RecipePackCoordinator.ManagedPack(
                PACK_ID, RULE, CONFLICT_KEY + "locked", LOCK::isLocked, StonecuttableSnowBricksRecipePack::effective,
                StonecuttableSnowBricksRecipePack::recomputeConflict, StonecuttableSnowBricksRecipePack::syncPlayers,
                StonecuttableSnowBricksRecipePack::onPackDisabled, StonecuttableSnowBricksRecipePack::onPlayerJoin,
                LOCK::reset), CONFLICT);
    }

    private static boolean effective() {
        return StonecuttableSnowBricksSettings.stonecuttableSnowBricks && !LOCK.isLocked();
    }

    private static boolean packSelected(MinecraftServer server) {
        return RecipePackCoordinator.isBuiltinPackSelected(server, PACK_ID.toString());
    }

    private static String recipeId(RecipeHolder<?> holder) {
        return holder.id().identifier().toString();
    }

    private static boolean detectConflict(Iterable<RecipeHolder<?>> recipes, boolean selected, ContextMap context) {
        int ownRecipes = 0;
        for (RecipeHolder<?> holder : recipes) {
            String id = recipeId(holder);
            Output output = OUTPUT_BY_RECIPE.get(id);
            if (output != null) {
                if (!selected || !matchesContract(holder, output, context)) {
                    LOGGER.warn("[Carpet Ice Addition] Snow brick recipe {} is provided externally or differs from the built-in recipe", id);
                    return true;
                }
                ownRecipes++;
            } else if (StonecuttingRecipeConflictScanner.hasConflictingResult(holder.value(), id, context, CONFLICT, TARGETS)) {
                return true;
            }
        }
        if (selected && ownRecipes < OUTPUTS.size()) {
            LOGGER.warn("[Carpet Ice Addition] Snow brick stonecutting pack is selected but only {}/{} recipes are loaded",
                    ownRecipes, OUTPUTS.size());
        }
        return false;
    }

    private static boolean matchesContract(RecipeHolder<?> holder, Output output, ContextMap context) {
        if (!(holder.value() instanceof SingleItemRecipe recipe) || recipe.getType() != RecipeType.STONECUTTING) {
            return false;
        }
        var result = StonecuttingRecipeConflictScanner.resolveResultStacks(recipe, context);
        if (result.sawFailure() || result.stacks().size() != 1) {
            return false;
        }
        ItemStack stack = result.stacks().getFirst();
        return stack.getCount() == output.count()
                && output.itemId().equals(BuiltInRegistries.ITEM.getKey(stack.getItem()).toString())
                && recipe.input().test(new ItemStack(Items.SNOW_BRICKS));
    }

    private static void recomputeConflict(MinecraftServer server) {
        if (server.overworld() == null) {
            return;
        }
        var transition = updateConflictLock(server.getRecipeManager().getRecipes(), packSelected(server),
                SlotDisplayContext.fromLevel(server.overworld()));
        switch (transition) {
            case LOCKED -> broadcast(server, CONFLICT_KEY + "locked");
            case UNLOCKED -> broadcast(server, CONFLICT_KEY + "resolved");
            default -> { }
        }
    }

    private static RecipeConflictLock.Transition updateConflictLock(
            Iterable<RecipeHolder<?>> recipes, boolean selected, ContextMap context) {
        return LOCK.apply(
                detectConflict(recipes, selected, context)
                        ? RecipeConflictLock.Detection.CONFLICT : RecipeConflictLock.Detection.NO_CONFLICT,
                () -> StonecuttableSnowBricksSettings.stonecuttableSnowBricks,
                value -> StonecuttableSnowBricksSettings.stonecuttableSnowBricks = value);
    }

    private static void broadcast(MinecraftServer server, String key) {
        String text = TranslationFormatUtil.translate(key);
        LOGGER.warn("[Carpet Ice Addition] {}", text);
        server.getPlayerList().broadcastSystemMessage(Component.literal(text), false);
    }

    private static List<RecipeHolder<?>> ownRecipes(MinecraftServer server) {
        var manager = server.getRecipeManager();
        return RECIPE_KEYS.stream()
                .map(manager::byKey)
                .flatMap(Optional::stream)
                .toList();
    }

    private static void syncPlayers(MinecraftServer server) {
        runPlayerHooks(server, () -> {
            if (effective() && packSelected(server)) {
                List<RecipeHolder<?>> recipes = ownRecipes(server);
                if (!recipes.isEmpty()) {
                    forPlayers(server, player -> player.awardRecipes(recipes));
                }
            }
        }, StonecutterRefresherDispatcher::refreshOpenStonecutterMenu);
    }

    private static void onPlayerJoin(MinecraftServer server, ServerPlayer player) {
        if (effective() && packSelected(server)) {
            List<RecipeHolder<?>> recipes = ownRecipes(server);
            if (!recipes.isEmpty()) {
                player.awardRecipes(recipes);
            }
        }
    }

    private static void onPackDisabled(MinecraftServer server) {
        runPlayerHooks(server, () -> {
            if (server.overworld() == null) {
                return;
            }
            ContextMap context = SlotDisplayContext.fromLevel(server.overworld());
            List<RecipeHolder<?>> revocable = ownRecipes(server).stream()
                    .filter(holder -> matchesContract(holder, OUTPUT_BY_RECIPE.get(recipeId(holder)), context))
                    .toList();
            if (!revocable.isEmpty()) {
                forPlayers(server, player -> player.resetRecipes(revocable));
            }
        }, StonecutterRefresherDispatcher::clearOpenStonecutterResult);
    }

    // 配方查询、解锁或撤销失败时，仍需刷新菜单或清理结果槽。
    private static void runPlayerHooks(MinecraftServer server, Runnable recipeBook, Consumer<ServerPlayer> menuAction) {
        var result = IsolatedHookRunner.runAll(List.of(recipeBook, () -> forPlayers(server, menuAction)));
        if (!result.ok()) {
            throw result.aggregatedException(RULE + " recipe book and stonecutter sync");
        }
    }

    private static void forPlayers(MinecraftServer server, Consumer<ServerPlayer> action) {
        List<Runnable> tasks = server.getPlayerList().getPlayers().stream()
                .<Runnable>map(player -> () -> action.accept(player))
                .toList();
        var result = IsolatedHookRunner.runAll(tasks);
        if (!result.ok()) {
            throw result.aggregatedException(RULE + " player sync");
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
