package com.ice2974.carpeticeaddition.rules;

import com.ice2974.carpeticeaddition.settings.CalciteStonecuttingRecipeSettings;
import com.ice2974.carpeticeaddition.translation.TranslationFormatUtil;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.server.MinecraftServer;
//#if MC>=12103
import net.minecraft.server.level.ServerLevel;
import net.minecraft.util.context.ContextMap;
//#else
//$$ import net.minecraft.core.HolderLookup;
//#endif
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.crafting.Ingredient;
import net.minecraft.world.item.crafting.Recipe;
import net.minecraft.world.item.crafting.RecipeHolder;
import net.minecraft.world.item.crafting.RecipeManager;
import net.minecraft.world.item.crafting.RecipeType;
//#if MC>=12103
import net.minecraft.world.item.crafting.SingleItemRecipe;
import net.minecraft.world.item.crafting.display.SlotDisplayContext;
//#endif
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.util.Set;

/**
 * {@code calciteStonecuttingRecipe} 的冲突检测器。
 *
 * <p>判定四条（任一成立即冲突）：
 * <ol>
 *   <li><b>异 id 同产物</b>：存在 recipe id ≠ 本模组的 {@code minecraft:stonecutting} 配方，结果含
 *       {@code minecraft:calcite}；</li>
 *   <li><b>同 id 内容不符</b>：本模组配方 id 存在，但其内容不满足规则承诺（类型 / 产物 / 数量 / 原料），
 *       说明该 id 被外部数据包覆盖；</li>
 *   <li><b>同 id 由外部提供</b>：本模组配方 id 存在，而本模组内置包当前未被选中；</li>
 *   <li>本模组内置包已选中但配方 id 缺失 → <b>仅告警</b>，按无冲突处理，已有锁可能解除。</li>
 * </ol>
 *
 * <p>仅在静默点（世界加载完成 / 资源 reload 成功的 END 之后）调用，此二时点「选中集合 ↔ RecipeManager」
 * 一致，判定 3 不会把「刚取消选中、管理器尚未切换」误判为冲突。
 *
 * <p>边界（刻意不做的复杂化）：原料为「超集」（同时接受滴水石块与其它物品）不算冲突，因为规则承诺的
 * 能力仍然成立；结果的数据组件不做逐组件深比较，只按物品 id + 数量判定。
 */
public final class CalciteStonecuttingRecipeConflictDetector {
    private static final Logger LOGGER = LoggerFactory.getLogger("Carpet Ice Addition");

    private CalciteStonecuttingRecipeConflictDetector() {
    }

    /** 扫描 RecipeManager 判定是否存在冲突。 */
    public static boolean detectConflict(MinecraftServer server) {
        if (server == null) {
            return false;
        }
//#if MC>=12103
        ServerLevel level = server.overworld();
        if (level == null) {
            return false;
        }
//#endif
        RecipeManager manager = server.getRecipeManager();
//#if MC>=12103
        ContextMap ctx = SlotDisplayContext.fromLevel(level);
//#else
//$$         HolderLookup.Provider ctx = server.registryAccess();
//#endif
        RecipeConflictDefinition definition = CalciteStonecuttingRecipeData.CONFLICT;
        Set<String> targets = definition.targets();

        boolean[] ownPresent = {false};
        boolean[] ownAcceptable = {false};
        boolean conflict = RecipeConflictScanner.scan(manager.getRecipes(), definition,
                holder -> true, CalciteStonecuttingRecipeConflictDetector::recipeId, holder -> {
                    ownPresent[0] = true;
                    ownAcceptable[0] = isOwnRecipeAcceptable(holder.value(), ctx);
                }, holder -> hasConflictingResult(holder.value(), recipeId(holder), ctx, targets));
        if (conflict) return true;

        // 2) 同 id 内容不符：被外部数据包覆盖成别的内容
        if (ownPresent[0] && !ownAcceptable[0]) {
            LOGGER.warn("[Carpet Ice Addition] Builtin calcite stonecutting recipe id is present but its content "
                    + "does not match the rule contract; treating it as a conflict");
            return true;
        }
        // 3) 同 id 由外部提供：本模组内置包未选中，但该 id 仍存在
        String packId = RecipeDatapackRegistry.CALCITE_STONECUTTING_PACK.toString();
        boolean packSelected = RecipePackCoordinator.isBuiltinPackSelected(server, packId);
        if (ownPresent[0] && !packSelected) {
            LOGGER.warn("[Carpet Ice Addition] Calcite stonecutting recipe id is provided while our builtin pack "
                    + "is not selected; treating it as a conflict");
            return true;
        }
        // 4) 内置包已选中但 id 缺失：仅告警
        if (!ownPresent[0] && packSelected) {
            LOGGER.warn("[Carpet Ice Addition] Calcite stonecutting builtin pack is selected but its recipe is "
                    + "absent from the recipe manager; treating absence as no conflict");
        }
        return false;
    }

    private static String recipeId(RecipeHolder<?> holder) {
//#if MC>=12103
        return holder.id().identifier().toString();
//#else
//$$        return holder.id().toString();
//#endif
    }

    /**
     * 异 id 配方是否产出目标物品（包私有以供单测直接驱动）。
     *
     * <p>fail-closed：切石配方的产物解析抛异常时计为冲突——「无法判定」不得等同于「无冲突」，
     * 与本模组自身配方向的保守方向对称。display 为 null / 解析结果为空不计为冲突（合法场景）。
     */
//#if MC>=12103
    static boolean hasConflictingResult(Recipe<?> recipe, String recipeId, ContextMap ctx, Set<String> targets) {
//#else
//$$     static boolean hasConflictingResult(Recipe<?> recipe, String recipeId, HolderLookup.Provider ctx, Set<String> targets) {
//#endif
        return StonecuttingRecipeConflictScanner.hasConflictingResult(recipe, recipeId, ctx, CalciteStonecuttingRecipeData.CONFLICT, targets);
    }

    /** 本模组配方 id 的内容是否符合规则承诺：切石类型 + 恰好 1 个方解石 + 原料接受滴水石块。 */
//#if MC>=12103
    private static boolean isOwnRecipeAcceptable(Recipe<?> recipe, ContextMap ctx) {
//#else
//$$     private static boolean isOwnRecipeAcceptable(Recipe<?> recipe, HolderLookup.Provider ctx) {
//#endif
        boolean stonecuttingType = recipe.getType() == RecipeType.STONECUTTING;
        java.util.List<ItemStack> results = StonecuttingRecipeConflictScanner.resolveResultStacks(recipe, ctx).stacks();
        if (results.size() != 1) {
            return false;
        }
        ItemStack result = results.get(0);
        Identifier resultId = BuiltInRegistries.ITEM.getKey(result.getItem());
        return CalciteStonecuttingRecipeData.ownRecipeAcceptable(
                stonecuttingType,
                resultId == null ? null : resultId.toString(),
                result.getCount(),
                acceptsDripstone(recipe));
    }

    /** 原料是否接受滴水石块（覆盖「原料被改、类型与产物不变」的覆盖场景）。 */
    private static boolean acceptsDripstone(Recipe<?> recipe) {
//#if MC>=12103
        if (!(recipe instanceof SingleItemRecipe singleItemRecipe)) {
            return false;
        }
//#endif
        try {
//#if MC>=12103
            Ingredient ingredient = singleItemRecipe.input();
//#else
//$$             var ingredients = recipe.getIngredients();
//$$             if (ingredients.isEmpty()) {
//$$                 return false;
//$$             }
//$$             Ingredient ingredient = ingredients.get(0);
//#endif
            return ingredient != null && ingredient.test(new ItemStack(Items.DRIPSTONE_BLOCK));
        } catch (Throwable ignored) {
            return false;
        }
    }

    /**
     * 撤销前判定：该 holder 的内容是否仍是本规则承诺（供解锁记录撤销使用）。
     *
     * <p>与冲突判定共用 {@link #isOwnRecipeAcceptable}，避免「锁定判定」与「撤销判定」两处漂移。
     * 主世界缺失或整体无法解析时返回 false；部分 display 失败时仍使用其余解析结果。
     */
    static boolean matchesRuleContract(MinecraftServer server, RecipeHolder<?> holder) {
        if (server == null || holder == null) {
            return false;
        }
        try {
//#if MC>=12103
            ServerLevel level = server.overworld();
            if (level == null) {
                return false;
            }
            return isOwnRecipeAcceptable(holder.value(), SlotDisplayContext.fromLevel(level));
//#else
//$$             return isOwnRecipeAcceptable(holder.value(), server.registryAccess());
//#endif
        } catch (Throwable ignored) {
            return false;
        }
    }

    /**
     * 重新计算冲突锁定状态，并在状态迁移时广播提示与写日志。
     *
     * <p>字段压 false / 恢复 desiredValue 均通过直接静态字段写完成，不经 SettingsManager，
     * 因此不触发 observer / validator / 配置保存，不修改 {@code carpet.conf}。
     * 调用方（静默点）会在之后执行菜单同步——直接字段写不触发 observer，不能依赖 observer 同步。
     */
    public static void recomputeAndNotify(MinecraftServer server) {
//#if MC>=12103
        RecipeConflictLock.Detection result = server == null || server.overworld() == null
                ? RecipeConflictLock.Detection.UNDETERMINED
                : (detectConflict(server) ? RecipeConflictLock.Detection.CONFLICT : RecipeConflictLock.Detection.NO_CONFLICT);
//#else
//$$         RecipeConflictLock.Detection result = detectConflict(server)
//$$                 ? RecipeConflictLock.Detection.CONFLICT : RecipeConflictLock.Detection.NO_CONFLICT;
//#endif
        RecipeConflictLock.Transition transition = CalciteStonecuttingRecipeState.LOCK.apply(result,
                () -> CalciteStonecuttingRecipeSettings.calciteStonecuttingRecipe, value -> CalciteStonecuttingRecipeSettings.calciteStonecuttingRecipe = value);
        if (transition == RecipeConflictLock.Transition.LOCKED) {
            broadcast(server, "carpet.rule.calciteStonecuttingRecipe.conflict.locked");
        } else if (transition == RecipeConflictLock.Transition.UNLOCKED) {
            broadcast(server, "carpet.rule.calciteStonecuttingRecipe.conflict.resolved");
        }
    }

    private static void broadcast(MinecraftServer server, String key) {
        String text = TranslationFormatUtil.translate(key);
        LOGGER.warn("[Carpet Ice Addition] {}", text);
        if (server.getPlayerList() != null) {
            Component msg = Component.literal(text);
            server.getPlayerList().broadcastSystemMessage(msg, false);
        }
    }
}
