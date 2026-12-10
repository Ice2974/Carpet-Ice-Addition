package com.ice2974.carpeticeaddition.command;

import carpet.utils.CommandHelper;
import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import com.ice2974.carpeticeaddition.translation.TranslationFormatUtil;
import com.mojang.brigadier.CommandDispatcher;
import com.mojang.brigadier.arguments.BoolArgumentType;
import com.mojang.brigadier.arguments.DoubleArgumentType;
import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.brigadier.arguments.StringArgumentType;
import com.mojang.brigadier.context.CommandContext;
import com.mojang.brigadier.exceptions.CommandSyntaxException;
import com.mojang.brigadier.exceptions.DynamicCommandExceptionType;
import com.mojang.brigadier.exceptions.SimpleCommandExceptionType;
import net.minecraft.commands.CommandSourceStack;
//#if MC<260400
import net.minecraft.commands.SharedSuggestionProvider;
//#else
//$$ import net.minecraft.commands.suggestions.SuggestionContext;
//$$ import net.minecraft.commands.suggestions.SuggestionProviders;
//#endif
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
//#if MC>=260000
//$$ import net.minecraft.ChatFormatting;
//$$ import net.minecraft.network.chat.ClickEvent;
//$$ import net.minecraft.network.chat.HoverEvent;
//$$ import net.minecraft.network.chat.Style;
//#endif
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.MutableComponent;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.Level;
//#if MC>=260000
//$$ import net.minecraft.world.level.entity.EntityTypeTest;
//#endif
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;
import java.io.IOException;
import java.text.NumberFormat;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.function.Predicate;

//#if MC<260400
import static com.mojang.brigadier.arguments.BoolArgumentType.bool;
import static com.mojang.brigadier.arguments.DoubleArgumentType.doubleArg;
import static com.mojang.brigadier.arguments.IntegerArgumentType.integer;
import static com.mojang.brigadier.arguments.StringArgumentType.greedyString;
import static com.mojang.brigadier.arguments.StringArgumentType.word;
//#else
//$$ import static net.minecraft.commands.arguments.BooleanArgument.bool;
//$$ import static net.minecraft.commands.arguments.DoubleArgument.doubleArg;
//$$ import static net.minecraft.commands.arguments.IntegerArgument.integer;
//$$ import static net.minecraft.commands.arguments.StringArgument.greedyString;
//$$ import static net.minecraft.commands.arguments.StringArgument.word;
//#endif
import static net.minecraft.commands.Commands.argument;
import static net.minecraft.commands.Commands.literal;

public final class KillItemCommand {
    private static final double MIN_RADIUS = 1.0D;
    private static final double MAX_RADIUS = 1024.0D;
    private static final int SUMMARY_ENTRY_LIMIT = 5;
    private static final int DETAIL_PAGE_SIZE = 10;
    private static final int MAX_CACHED_RESULTS_PER_PLAYER = 5;
    private static final long DETAIL_CACHE_TTL_MILLIS = 10L * 60L * 1000L;
    private static final Map<UUID, LinkedHashMap<String, CachedKillItemResult>> DETAIL_CACHE = new HashMap<>();

    private static final DynamicCommandExceptionType INVALID_IDENTIFIER = new DynamicCommandExceptionType(
            value -> tr("command.carpet-ice-addition.killitem.error.invalid_identifier", value)
    );
    private static final DynamicCommandExceptionType DIMENSION_NOT_FOUND = new DynamicCommandExceptionType(
            value -> tr("command.carpet-ice-addition.killitem.error.dimension_not_found", value)
    );
    private static final DynamicCommandExceptionType ITEM_NOT_FOUND = new DynamicCommandExceptionType(
            value -> tr("command.carpet-ice-addition.killitem.error.item_not_found", value)
    );

    private KillItemCommand() {
    }

    public static void register(CommandDispatcher<CommandSourceStack> dispatcher) {
        dispatcher.register(literal("killitem")
//#if MC<260400
                .requires(source -> CommandHelper.canUseCommand(source, CarpetIceAdditionSettings.commandKillItem))
//#else
//$$                 .requires(CommandHelper.commandPermission(() -> CarpetIceAdditionSettings.commandKillItem))
//#endif
                .then(literal("range")
                        .then(argument("radius", doubleArg(MIN_RADIUS, MAX_RADIUS))
                                .executes(context -> executeRange(context, DoubleArgumentType.getDouble(context, "radius")))))
                .then(literal("dimension")
                        .then(CommandDimensionArgument.dimension()
                                .executes(context -> executeDimension(
                                        context,
                                        CommandDimensionArgument.getDimensionId(context)
                                ))))
                .then(literal("all")
                        .executes(KillItemCommand::executeAll))
                .then(literal("detail")
                        .then(argument("resultId", word())
                                .then(argument("page", integer())
                                        .executes(context -> showDetail(
                                                context,
                                                StringArgumentType.getString(context, "resultId"),
                                                IntegerArgumentType.getInteger(context, "page")
                                        )))))
                .then(literal("config")
                        .then(literal("blacklist")
                                .executes(KillItemCommand::showBlacklist)
                                .then(literal("add")
                                        .then(argument("item", greedyString())
//#if MC<260400
                                                .suggests((context, builder) -> SharedSuggestionProvider.suggestResource(BuiltInRegistries.ITEM.keySet(), builder))
//#else
//$$                                                 .suggests(SuggestionProviders.serverOnly((server, context, builder) ->
//$$                                                         SuggestionContext.suggestResource(BuiltInRegistries.ITEM.keySet(), builder)))
//#endif
                                                .executes(context -> addBlacklistItem(
                                                        context,
                                                        parseItemIdentifier(StringArgumentType.getString(context, "item"))
                                                ))))
                                .then(literal("remove")
                                        .then(argument("item", greedyString())
//#if MC<260400
                                                .suggests((context, builder) -> SharedSuggestionProvider.suggest(
                                                        KillItemConfigManager.snapshot().blacklist(),
                                                        builder
                                                ))
//#else
//$$                                                 .suggests(SuggestionProviders.serverOnly((server, context, builder) ->
//$$                                                         SuggestionContext.suggest(KillItemConfigManager.snapshot().blacklist(), builder)))
//#endif
                                                .executes(context -> removeBlacklistItem(
                                                        context,
                                                        parseItemIdentifier(StringArgumentType.getString(context, "item"))
                                                ))))
                                .then(literal("clear")
                                        .executes(KillItemCommand::clearBlacklist)))
                        .then(literal("clearNamedItems")
                                .executes(KillItemCommand::showClearNamedItems)
                                .then(argument("value", bool())
                                        .executes(context -> setClearNamedItems(
                                                context,
                                                BoolArgumentType.getBool(context, "value")
                                        ))))));
    }

    private static int executeRange(CommandContext<CommandSourceStack> context, double radius) throws CommandSyntaxException {
        ServerPlayer player = getPlayer(context.getSource());
        KillItemConfigManager.Snapshot config = KillItemConfigManager.snapshot();
//#if MC<260000
        Vec3 center = new Vec3(player.getX(), player.getY(), player.getZ());
//#else
//$$         Vec3 center = player.position();
//#endif
        double radiusSquared = radius * radius;
        AABB box = new AABB(
                center.x - radius,
                center.y - radius,
                center.z - radius,
                center.x + radius,
                center.y + radius,
                center.z + radius
        );
//#if MC>=12111
//#if MC<260000
        ServerLevel world = (ServerLevel) player.level();
//#else
//$$         ServerLevel world = player.level();
//#endif
//#else
//$$        ServerLevel world = PlayerWorlds.serverLevel(player);
//#endif

        ClearResult result = clearInBox(world, box, itemEntity -> itemEntity.distanceToSqr(center) <= radiusSquared, config);
        String formattedRadius = formatRadius(radius);
        sendClearResult(
                context.getSource(),
                result,
                trString("command.carpet-ice-addition.killitem.result.title.range", formattedRadius),
                trString("command.carpet-ice-addition.killitem.detail.scope.range", world.dimension().identifier().toString(), formattedRadius)
        );
        return result.entityCount;
    }

    private static int executeDimension(CommandContext<CommandSourceStack> context, Identifier dimensionId) throws CommandSyntaxException {
        ServerLevel world = getWorld(context.getSource().getServer(), dimensionId);
        KillItemConfigManager.Snapshot config = KillItemConfigManager.snapshot();
        ClearResult result = clearInWorld(world, config);
        sendClearResult(
                context.getSource(),
                result,
                trString("command.carpet-ice-addition.killitem.result.title.dimension", dimensionId.toString()),
                dimensionId.toString()
        );
        return result.entityCount;
    }

    private static int executeAll(CommandContext<CommandSourceStack> context) {
        MinecraftServer server = context.getSource().getServer();
        KillItemConfigManager.Snapshot config = KillItemConfigManager.snapshot();
        ClearResult total = new ClearResult();
//#if MC<260000
        for (ResourceKey<Level> worldKey : server.levelKeys()) {
            ServerLevel world = server.getLevel(worldKey);
            if (world != null) {
                total.merge(clearInWorld(world, config));
            }
        }
//#else
//$$         for (ServerLevel world : server.getAllLevels()) {
//$$             total.merge(clearInWorld(world, config));
//$$         }
//#endif
        sendClearResult(
                context.getSource(),
                total,
                trString("command.carpet-ice-addition.killitem.result.title.all"),
                trString("command.carpet-ice-addition.killitem.detail.scope.all")
        );
        return total.entityCount;
    }

    private static int showDetail(CommandContext<CommandSourceStack> context, String resultId, int page) {
        Entity entity = context.getSource().getEntity();
        if (!(entity instanceof ServerPlayer player)) {
            context.getSource().sendSuccess(KillItemCommand::expiredDetailText, false);
            return 0;
        }

        CachedKillItemResult result = getCachedResult(player.getUUID(), resultId);
        if (result == null || result.entries.isEmpty()) {
            context.getSource().sendSuccess(KillItemCommand::expiredDetailText, false);
            return 0;
        }

        int totalPages = Math.max(1, (result.entries.size() + DETAIL_PAGE_SIZE - 1) / DETAIL_PAGE_SIZE);
        int resolvedPage = Math.max(1, Math.min(page, totalPages));
        context.getSource().sendSuccess(() -> detailText(result, resolvedPage, totalPages), false);
        return resolvedPage;
    }

    private static int showBlacklist(CommandContext<CommandSourceStack> context) {
        Set<String> blacklist = KillItemConfigManager.snapshot().blacklist();
        context.getSource().sendSuccess(
                () -> tr(
                        "command.carpet-ice-addition.killitem.config.blacklist.list",
                        blacklist.size(),
                        formatBlacklist(blacklist)
                ),
                false
        );
        return blacklist.size();
    }

    private static int addBlacklistItem(CommandContext<CommandSourceStack> context, Identifier itemId) throws CommandSyntaxException {
        ensureValidItem(itemId);
        try {
            boolean changed = KillItemConfigManager.addBlacklistItem(itemId.toString());
            context.getSource().sendSuccess(
                    () -> tr(
                            changed
                                    ? "command.carpet-ice-addition.killitem.config.blacklist.added"
                                    : "command.carpet-ice-addition.killitem.config.blacklist.already_present",
                            itemId.toString()
                    ),
                    false
            );
            return changed ? 1 : 0;
        } catch (IOException exception) {
            throw simpleError("command.carpet-ice-addition.killitem.error.config_save_failed");
        }
    }

    private static int removeBlacklistItem(CommandContext<CommandSourceStack> context, Identifier itemId) throws CommandSyntaxException {
        ensureValidItem(itemId);
        try {
            boolean changed = KillItemConfigManager.removeBlacklistItem(itemId.toString());
            context.getSource().sendSuccess(
                    () -> tr(
                            changed
                                    ? "command.carpet-ice-addition.killitem.config.blacklist.removed"
                                    : "command.carpet-ice-addition.killitem.config.blacklist.not_present",
                            itemId.toString()
                    ),
                    false
            );
            return changed ? 1 : 0;
        } catch (IOException exception) {
            throw simpleError("command.carpet-ice-addition.killitem.error.config_save_failed");
        }
    }

    private static int clearBlacklist(CommandContext<CommandSourceStack> context) throws CommandSyntaxException {
        try {
            boolean changed = KillItemConfigManager.clearBlacklist();
            context.getSource().sendSuccess(
                    () -> tr(
                            changed
                                    ? "command.carpet-ice-addition.killitem.config.blacklist.cleared"
                                    : "command.carpet-ice-addition.killitem.config.blacklist.already_empty"
                    ),
                    false
            );
            return changed ? 1 : 0;
        } catch (IOException exception) {
            throw simpleError("command.carpet-ice-addition.killitem.error.config_save_failed");
        }
    }

    private static int showClearNamedItems(CommandContext<CommandSourceStack> context) {
        boolean clearNamedItems = KillItemConfigManager.snapshot().clearNamedItems();
        context.getSource().sendSuccess(
                () -> tr(
                        "command.carpet-ice-addition.killitem.config.clear_named_items.value",
                        trString(booleanKey(clearNamedItems))
                ),
                false
        );
        return clearNamedItems ? 1 : 0;
    }

    private static int setClearNamedItems(CommandContext<CommandSourceStack> context, boolean value) throws CommandSyntaxException {
        try {
            boolean changed = KillItemConfigManager.setClearNamedItems(value);
            context.getSource().sendSuccess(
                    () -> tr(
                            changed
                                    ? "command.carpet-ice-addition.killitem.config.clear_named_items.updated"
                                    : "command.carpet-ice-addition.killitem.config.clear_named_items.unchanged",
                            trString(booleanKey(value))
                    ),
                    false
            );
            return value ? 1 : 0;
        } catch (IOException exception) {
            throw simpleError("command.carpet-ice-addition.killitem.error.config_save_failed");
        }
    }

    private static void sendClearResult(CommandSourceStack source, ClearResult result, String title, String detailScope) {
        Entity entity = source.getEntity();
        String resultId = null;
        if (entity instanceof ServerPlayer player && result.summaryEntries.size() > SUMMARY_ENTRY_LIMIT) {
            resultId = cacheResult(player.getUUID(), detailScope, result);
        }
        String finalResultId = resultId;
        source.sendSuccess(() -> summaryText(result, title, finalResultId), false);
    }

    private static Component summaryText(ClearResult result, String title, String resultId) {
        List<SummaryEntry> entries = result.sortedEntries();
        MutableComponent text = Component.literal("\n[KillItem] " + title);
        text.append(Component.literal("\n"));
        text.append(tr("command.carpet-ice-addition.killitem.result.entities", formatCount(result.entityCount)));
        text.append(Component.literal("\n"));
        text.append(tr("command.carpet-ice-addition.killitem.result.items", formatCount(result.itemCount)));
        text.append(Component.literal("\n"));
        text.append(tr("command.carpet-ice-addition.killitem.result.details", formatSummaryEntries(entries)));

        int omittedEntries = Math.max(0, entries.size() - SUMMARY_ENTRY_LIMIT);
        if (omittedEntries > 0) {
            text.append(Component.literal("\n"));
            text.append(tr("command.carpet-ice-addition.killitem.result.more", omittedEntries));
            if (resultId != null) {
                text.append(Component.literal(" "));
                text.append(commandButton(
                        "command.carpet-ice-addition.killitem.button.expand",
                        "/killitem detail " + resultId + " 1"
                ));
            }
        }
        return text;
    }

    private static Component detailText(CachedKillItemResult result, int page, int totalPages) {
        MutableComponent text = Component.literal("\n[KillItem] ");
        text.append(tr("command.carpet-ice-addition.killitem.detail.header", page, totalPages));
        text.append(Component.literal("\n"));
        text.append(tr("command.carpet-ice-addition.killitem.detail.scope", result.scopeText));
        text.append(Component.literal("\n"));
        text.append(tr(
                "command.carpet-ice-addition.killitem.detail.total",
                formatCount(result.entityCount),
                formatCount(result.itemCount)
        ));

        int startIndex = (page - 1) * DETAIL_PAGE_SIZE;
        int endIndex = Math.min(startIndex + DETAIL_PAGE_SIZE, result.entries.size());
        for (int index = startIndex; index < endIndex; index++) {
            CachedSummaryEntry entry = result.entries.get(index);
            text.append(Component.literal("\n"));
            text.append(tr(
                    "command.carpet-ice-addition.killitem.detail.entry",
                    String.format(Locale.ROOT, "%02d", index + 1),
                    entry.displayName,
                    formatCount(entry.itemCount)
            ));
        }

        if (totalPages > 1) {
            text.append(Component.literal("\n"));
            if (page > 1) {
                text.append(commandButton(
                        "command.carpet-ice-addition.killitem.button.previous",
                        "/killitem detail " + result.resultId + " " + (page - 1)
                ));
            }
            if (page > 1 && page < totalPages) {
                text.append(Component.literal(" "));
            }
            if (page < totalPages) {
                text.append(commandButton(
                        "command.carpet-ice-addition.killitem.button.next",
                        "/killitem detail " + result.resultId + " " + (page + 1)
                ));
            }
        }
        return text;
    }

    private static Component expiredDetailText() {
        return Component.literal("\n[KillItem] ").append(tr("command.carpet-ice-addition.killitem.detail.expired"));
    }

    private static String formatSummaryEntries(List<SummaryEntry> entries) {
        if (entries.isEmpty()) {
            return trString("command.carpet-ice-addition.killitem.summary.none");
        }
        List<String> formattedEntries = new ArrayList<>();
        int limit = Math.min(SUMMARY_ENTRY_LIMIT, entries.size());
        for (int index = 0; index < limit; index++) {
            SummaryEntry entry = entries.get(index);
            formattedEntries.add(trString(
                    "command.carpet-ice-addition.killitem.summary.entry",
                    entry.displayName,
                    formatCount(entry.itemCount)
            ));
        }
        return String.join(trString("command.carpet-ice-addition.killitem.summary.separator"), formattedEntries);
    }

    private static String cacheResult(UUID playerUuid, String scopeText, ClearResult result) {
        cleanupExpiredCache();
        String resultId = UUID.randomUUID().toString().replace("-", "");
        LinkedHashMap<String, CachedKillItemResult> playerCache = DETAIL_CACHE.computeIfAbsent(playerUuid, ignored -> new LinkedHashMap<>());
        playerCache.put(resultId, new CachedKillItemResult(
                resultId,
                scopeText,
                result.entityCount,
                result.itemCount,
                result.sortedEntries().stream().map(CachedSummaryEntry::new).toList(),
                System.currentTimeMillis() + DETAIL_CACHE_TTL_MILLIS
        ));
        while (playerCache.size() > MAX_CACHED_RESULTS_PER_PLAYER) {
            Iterator<String> iterator = playerCache.keySet().iterator();
            if (!iterator.hasNext()) {
                break;
            }
            iterator.next();
            iterator.remove();
        }
        return resultId;
    }

    private static CachedKillItemResult getCachedResult(UUID playerUuid, String resultId) {
        cleanupExpiredCache();
        Map<String, CachedKillItemResult> playerCache = DETAIL_CACHE.get(playerUuid);
        if (playerCache == null) {
            return null;
        }
        return playerCache.get(resultId);
    }

    private static void cleanupExpiredCache() {
        long now = System.currentTimeMillis();
        Iterator<Map.Entry<UUID, LinkedHashMap<String, CachedKillItemResult>>> playerIterator = DETAIL_CACHE.entrySet().iterator();
        while (playerIterator.hasNext()) {
            Map.Entry<UUID, LinkedHashMap<String, CachedKillItemResult>> playerEntry = playerIterator.next();
            playerEntry.getValue().values().removeIf(result -> result.expiresAtMillis <= now);
            if (playerEntry.getValue().isEmpty()) {
                playerIterator.remove();
            }
        }
    }

    private static Component commandButton(String key, String command) {
//#if MC<260000
        return tr(key).setStyle(KillItemLegacyTextEvents.commandButtonStyle(command));
//#else
//$$         Style style = Style.EMPTY
//$$                 .withColor(ChatFormatting.AQUA)
//$$                 .withClickEvent(new ClickEvent.RunCommand(command))
//$$                 .withHoverEvent(new HoverEvent.ShowText(tr("command.carpet-ice-addition.killitem.button.hover")));
//$$         return tr(key).copy().setStyle(style);
//#endif
    }

    private static ServerPlayer getPlayer(CommandSourceStack source) throws CommandSyntaxException {
        Entity entity = source.getEntity();
        if (entity instanceof ServerPlayer player) {
            return player;
        }
        throw simpleError("command.carpet-ice-addition.killitem.error.player_only");
    }

    private static ServerLevel getWorld(MinecraftServer server, Identifier dimensionId) throws CommandSyntaxException {
        ResourceKey<Level> worldKey = ResourceKey.create(net.minecraft.core.registries.Registries.DIMENSION, dimensionId);
        ServerLevel world = server.getLevel(worldKey);
        if (world == null) {
            throw DIMENSION_NOT_FOUND.create(dimensionId);
        }
        return world;
    }

    private static Identifier parseItemIdentifier(String value) throws CommandSyntaxException {
        String normalized = value.trim();
        if (normalized.indexOf(':') < 0) {
            normalized = "minecraft:" + normalized;
        }

        Identifier identifier = Identifier.tryParse(normalized);
        if (identifier == null) {
            throw INVALID_IDENTIFIER.create(value);
        }
        return identifier;
    }

    private static void ensureValidItem(Identifier itemId) throws CommandSyntaxException {
        if (!BuiltInRegistries.ITEM.containsKey(itemId)) {
            throw ITEM_NOT_FOUND.create(itemId);
        }
    }

    private static ClearResult clearInWorld(ServerLevel world, KillItemConfigManager.Snapshot config) {
        ClearResult result = new ClearResult();
        List<ItemEntity> itemsToClear = new ArrayList<>();
        for (Entity entity : world.getAllEntities()) {
            if (entity instanceof ItemEntity itemEntity && shouldClear(itemEntity, config)) {
                itemsToClear.add(itemEntity);
            }
        }
        for (ItemEntity itemEntity : itemsToClear) {
            if (!itemEntity.isRemoved() && shouldClear(itemEntity, config)) {
                result.record(itemEntity);
                itemEntity.discard();
            }
        }
        return result;
    }

    private static ClearResult clearInBox(
            ServerLevel world,
            AABB box,
            Predicate<ItemEntity> extraFilter,
            KillItemConfigManager.Snapshot config
    ) {
        ClearResult result = new ClearResult();
//#if MC<260000
        for (ItemEntity itemEntity : world.getEntitiesOfClass(ItemEntity.class, box, item -> true)) {
//#else
//$$         for (ItemEntity itemEntity : world.getEntities(
//$$                 EntityTypeTest.forClass(ItemEntity.class), item -> item.getBoundingBox().intersects(box)
//$$         )) {
//#endif
            if (!extraFilter.test(itemEntity) || !shouldClear(itemEntity, config)) {
                continue;
            }
            result.record(itemEntity);
            itemEntity.discard();
        }
        return result;
    }

    private static boolean shouldClear(ItemEntity itemEntity, KillItemConfigManager.Snapshot config) {
        ItemStack stack = itemEntity.getItem();
        if (config.blacklist().contains(BuiltInRegistries.ITEM.getKey(stack.getItem()).toString())) {
            return false;
        }
        return config.clearNamedItems() || (stack.get(DataComponents.CUSTOM_NAME) == null && !itemEntity.hasCustomName());
    }

    private static String formatBlacklist(Set<String> blacklist) {
        if (blacklist.isEmpty()) {
            return trString("command.carpet-ice-addition.killitem.summary.none");
        }
        return String.join(", ", blacklist);
    }

    private static String booleanKey(boolean value) {
        return value
                ? "command.carpet-ice-addition.killitem.boolean.true"
                : "command.carpet-ice-addition.killitem.boolean.false";
    }

    private static String formatRadius(double radius) {
        if (Math.rint(radius) == radius) {
            return Integer.toString((int) radius);
        }
        return String.format(Locale.ROOT, "%.2f", radius);
    }

    private static String formatCount(long value) {
        return NumberFormat.getIntegerInstance(Locale.US).format(value);
    }

    static CommandSyntaxException simpleError(String key, Object... args) {
        return new SimpleCommandExceptionType(tr(key, args)).create();
    }

    private static MutableComponent tr(String key, Object... args) {
        return Component.literal(TranslationFormatUtil.translate(key, args));
    }

    private static String trString(String key, Object... args) {
        return TranslationFormatUtil.translate(key, args);
    }

    private static final class ClearResult {
        private int entityCount;
        private long itemCount;
        private final LinkedHashMap<String, SummaryEntry> summaryEntries = new LinkedHashMap<>();

        private void record(ItemEntity itemEntity) {
            ItemStack stack = itemEntity.getItem();
            this.entityCount++;
            this.itemCount += stack.getCount();

            String itemId = BuiltInRegistries.ITEM.getKey(stack.getItem()).toString();
            String displayName = itemEntity.hasCustomName()
                    ? itemEntity.getCustomName().getString()
//#if MC<260000
                    : stack.getHoverName().getString();
//#else
//$$                     : stack.getDisplayName().getString();
//#endif
            String summaryKey = itemId + "|" + displayName;

            SummaryEntry entry = this.summaryEntries.computeIfAbsent(summaryKey, key -> new SummaryEntry(itemId, displayName));
            entry.itemCount += stack.getCount();
        }

        private void merge(ClearResult other) {
            this.entityCount += other.entityCount;
            this.itemCount += other.itemCount;
            other.summaryEntries.forEach((key, value) -> {
                SummaryEntry entry = this.summaryEntries.computeIfAbsent(key, ignored -> new SummaryEntry(value.itemId, value.displayName));
                entry.itemCount += value.itemCount;
            });
        }

        private List<SummaryEntry> sortedEntries() {
            return this.summaryEntries.values().stream()
                    .map(SummaryEntry::copy)
                    .sorted(Comparator
                            .comparingLong((SummaryEntry entry) -> entry.itemCount).reversed()
                            .thenComparing(entry -> entry.displayName)
                            .thenComparing(entry -> entry.itemId))
                    .toList();
        }
    }

    private static final class SummaryEntry {
        private final String itemId;
        private final String displayName;
        private long itemCount;

        private SummaryEntry(String itemId, String displayName) {
            this.itemId = itemId;
            this.displayName = displayName;
        }

        private SummaryEntry copy() {
            SummaryEntry copy = new SummaryEntry(this.itemId, this.displayName);
            copy.itemCount = this.itemCount;
            return copy;
        }
    }

    private static final class CachedSummaryEntry {
        private final String displayName;
        private final long itemCount;

        private CachedSummaryEntry(SummaryEntry entry) {
            this.displayName = entry.displayName;
            this.itemCount = entry.itemCount;
        }
    }

    private static final class CachedKillItemResult {
        private final String resultId;
        private final String scopeText;
        private final int entityCount;
        private final long itemCount;
        private final List<CachedSummaryEntry> entries;
        private final long expiresAtMillis;

        private CachedKillItemResult(
                String resultId,
                String scopeText,
                int entityCount,
                long itemCount,
                List<CachedSummaryEntry> entries,
                long expiresAtMillis
        ) {
            this.resultId = resultId;
            this.scopeText = scopeText;
            this.entityCount = entityCount;
            this.itemCount = itemCount;
            this.entries = List.copyOf(entries);
            this.expiresAtMillis = expiresAtMillis;
        }
    }
}
