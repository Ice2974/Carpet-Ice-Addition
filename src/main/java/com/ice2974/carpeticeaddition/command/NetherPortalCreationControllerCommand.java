package com.ice2974.carpeticeaddition.command;

import carpet.utils.CommandHelper;
import com.ice2974.carpeticeaddition.command.NetherPortalCreationControllerConfigManager.ListType;
import com.ice2974.carpeticeaddition.command.NetherPortalCreationControllerConfigManager.Mode;
import com.ice2974.carpeticeaddition.command.NetherPortalCreationControllerConfigManager.WriteProtectedException;
import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import com.ice2974.carpeticeaddition.translation.TranslationFormatUtil;
import com.mojang.brigadier.CommandDispatcher;
import com.mojang.brigadier.arguments.StringArgumentType;
import com.mojang.brigadier.builder.LiteralArgumentBuilder;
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
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.MutableComponent;
import net.minecraft.resources.Identifier;

import java.io.IOException;
import java.util.Set;

//#if MC<260400
import static com.mojang.brigadier.arguments.StringArgumentType.greedyString;
//#else
//$$ import static net.minecraft.commands.arguments.StringArgument.greedyString;
//#endif
import static net.minecraft.commands.Commands.argument;
import static net.minecraft.commands.Commands.literal;

/**
 * /netherPortalCreationController：控制实体穿过下界传送门时在目标维度创建新门的模式与黑白名单。
 */
public final class NetherPortalCreationControllerCommand {
    private static final String LIST_EMPTY_KEY =
            "command.carpet-ice-addition.nether_portal_creation_controller.list.empty";
    private static final DynamicCommandExceptionType INVALID_IDENTIFIER = new DynamicCommandExceptionType(
            value -> tr("command.carpet-ice-addition.nether_portal_creation_controller.error.invalid_identifier", value)
    );
    private static final DynamicCommandExceptionType ENTITY_NOT_FOUND = new DynamicCommandExceptionType(
            value -> tr("command.carpet-ice-addition.nether_portal_creation_controller.error.entity_not_found", value)
    );

    private NetherPortalCreationControllerCommand() {
    }

    public static void register(CommandDispatcher<CommandSourceStack> dispatcher) {
        dispatcher.register(literal("netherPortalCreationController")
//#if MC<260400
                .requires(source -> CommandHelper.canUseCommand(source, CarpetIceAdditionSettings.commandNetherPortalCreationController))
//#else
//$$                 .requires(CommandHelper.commandPermission(() -> CarpetIceAdditionSettings.commandNetherPortalCreationController))
//#endif
                .then(literal("mode")
                        .then(literal("vanilla")
                                .executes(context -> setMode(context, Mode.VANILLA)))
                        .then(literal("whitelist")
                                .executes(context -> setMode(context, Mode.WHITELIST)))
                        .then(literal("blacklist")
                                .executes(context -> setMode(context, Mode.BLACKLIST))))
                .then(buildListNode("whitelist", ListType.WHITELIST))
                .then(buildListNode("blacklist", ListType.BLACKLIST)));
    }

    private static LiteralArgumentBuilder<CommandSourceStack> buildListNode(String literalName, ListType listType) {
        return literal(literalName)
                .executes(context -> showList(context, listType))
                .then(literal("list")
                        .executes(context -> showList(context, listType)))
                .then(literal("add")
                        .then(argument("entity", greedyString())
//#if MC<260400
                                .suggests((context, builder) -> SharedSuggestionProvider.suggestResource(
                                        BuiltInRegistries.ENTITY_TYPE.keySet(),
                                        builder
                                ))
//#else
//$$                                 .suggests(SuggestionProviders.serverOnly((server, context, builder) ->
//$$                                         SuggestionContext.suggestResource(BuiltInRegistries.ENTITY_TYPE.keySet(), builder)))
//#endif
                                .executes(context -> addEntity(
                                        context,
                                        listType,
                                        parseEntityIdentifier(StringArgumentType.getString(context, "entity"))
                                ))))
                .then(literal("remove")
                        .then(argument("entity", greedyString())
//#if MC<260400
                                .suggests((context, builder) -> SharedSuggestionProvider.suggest(
                                        NetherPortalCreationControllerConfigManager.listValues(listType),
                                        builder
                                ))
//#else
//$$                                 .suggests(SuggestionProviders.serverOnly((server, context, builder) ->
//$$                                         SuggestionContext.suggest(
//$$                                                 NetherPortalCreationControllerConfigManager.listValues(listType),
//$$                                                 builder
//$$                                         )))
//#endif
                                .executes(context -> removeEntity(
                                        context,
                                        listType,
                                        parseEntityIdentifier(StringArgumentType.getString(context, "entity"))
                                ))))
                .then(literal("clear")
                        .executes(context -> clearList(context, listType)));
    }

    private static int setMode(CommandContext<CommandSourceStack> context, Mode mode) throws CommandSyntaxException {
        try {
            boolean changed = NetherPortalCreationControllerConfigManager.setMode(mode);
            context.getSource().sendSuccess(
                    () -> tr(
                            changed
                                    ? "command.carpet-ice-addition.nether_portal_creation_controller.mode.updated"
                                    : "command.carpet-ice-addition.nether_portal_creation_controller.mode.unchanged",
                            mode.id()
                    ),
                    false
            );
            return changed ? 1 : 0;
        } catch (IOException exception) {
            throw storageError(exception);
        }
    }

    private static int addEntity(
            CommandContext<CommandSourceStack> context,
            ListType listType,
            Identifier entityId
    ) throws CommandSyntaxException {
        if (!BuiltInRegistries.ENTITY_TYPE.containsKey(entityId)) {
            throw ENTITY_NOT_FOUND.create(entityId);
        }
        try {
            boolean changed = NetherPortalCreationControllerConfigManager.addEntity(listType, entityId.toString());
            String keyPrefix = keyPrefix(listType);
            context.getSource().sendSuccess(
                    () -> tr(changed ? keyPrefix + ".added" : keyPrefix + ".already_present", entityId.toString()),
                    false
            );
            return changed ? 1 : 0;
        } catch (IOException exception) {
            throw storageError(exception);
        }
    }

    private static int removeEntity(
            CommandContext<CommandSourceStack> context,
            ListType listType,
            Identifier entityId
    ) throws CommandSyntaxException {
        String idString = entityId.toString();
        // 允许移除当前名单中已存在的合法 Identifier（如历史残留条目），仅当既不在注册表也不在名单中时报错。
        if (!BuiltInRegistries.ENTITY_TYPE.containsKey(entityId)
                && !NetherPortalCreationControllerConfigManager.containsEntity(listType, idString)) {
            throw ENTITY_NOT_FOUND.create(entityId);
        }
        try {
            boolean changed = NetherPortalCreationControllerConfigManager.removeEntity(listType, idString);
            String keyPrefix = keyPrefix(listType);
            context.getSource().sendSuccess(
                    () -> tr(changed ? keyPrefix + ".removed" : keyPrefix + ".not_present", idString),
                    false
            );
            return changed ? 1 : 0;
        } catch (IOException exception) {
            throw storageError(exception);
        }
    }

    private static int showList(CommandContext<CommandSourceStack> context, ListType listType) {
        Set<String> entries = NetherPortalCreationControllerConfigManager.listValues(listType);
        context.getSource().sendSuccess(
                () -> Component.literal(formatListMessage(listType, entries, TranslationFormatUtil::translate)),
                false
        );
        return entries.size();
    }

    static String formatListMessage(ListType listType, Set<String> entries, Translator translator) {
        String formattedEntries = entries.isEmpty()
                ? translator.translate(LIST_EMPTY_KEY)
                : String.join(", ", entries);
        return translator.translate(keyPrefix(listType) + ".list", entries.size(), formattedEntries);
    }

    private static int clearList(CommandContext<CommandSourceStack> context, ListType listType) throws CommandSyntaxException {
        try {
            boolean changed = NetherPortalCreationControllerConfigManager.clearList(listType);
            String keyPrefix = keyPrefix(listType);
            context.getSource().sendSuccess(
                    () -> tr(changed ? keyPrefix + ".cleared" : keyPrefix + ".already_empty"),
                    false
            );
            return changed ? 1 : 0;
        } catch (IOException exception) {
            throw storageError(exception);
        }
    }

    private static String keyPrefix(ListType listType) {
        return switch (listType) {
            case WHITELIST -> "command.carpet-ice-addition.nether_portal_creation_controller.whitelist";
            case BLACKLIST -> "command.carpet-ice-addition.nether_portal_creation_controller.blacklist";
        };
    }

    private static Identifier parseEntityIdentifier(String value) throws CommandSyntaxException {
        String normalized = value.trim();
        if (normalized.isEmpty()) {
            throw INVALID_IDENTIFIER.create(value);
        }
        if (normalized.indexOf(':') < 0) {
            normalized = "minecraft:" + normalized;
        }

        Identifier identifier = Identifier.tryParse(normalized);
        if (identifier == null || identifier.getNamespace().isEmpty() || identifier.getPath().isEmpty()) {
            throw INVALID_IDENTIFIER.create(value);
        }
        return identifier;
    }

    private static CommandSyntaxException storageError(IOException exception) {
        if (exception instanceof WriteProtectedException) {
            return simpleError("command.carpet-ice-addition.nether_portal_creation_controller.error.config_protected");
        }
        return simpleError("command.carpet-ice-addition.nether_portal_creation_controller.error.config_save_failed");
    }

    static CommandSyntaxException simpleError(String key, Object... args) {
        return new SimpleCommandExceptionType(tr(key, args)).create();
    }

    private static MutableComponent tr(String key, Object... args) {
        return Component.literal(TranslationFormatUtil.translate(key, args));
    }

    @FunctionalInterface
    interface Translator {
        String translate(String key, Object... args);
    }
}
