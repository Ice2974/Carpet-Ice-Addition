package com.ice2974.carpeticeaddition.command;

import com.ice2974.carpeticeaddition.command.NetherPortalCreationControllerConfigManager.ListType;
import com.ice2974.carpeticeaddition.command.NetherPortalCreationControllerConfigManager.Mode;
import com.ice2974.carpeticeaddition.translation.CarpetIceAdditionTranslations;
import com.mojang.brigadier.CommandDispatcher;
import com.mojang.brigadier.exceptions.CommandSyntaxException;
import com.mojang.brigadier.tree.CommandNode;
import net.minecraft.SharedConstants;
import net.minecraft.commands.CommandSource;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.network.chat.Component;
import net.minecraft.server.Bootstrap;
import net.minecraft.server.permissions.PermissionSet;
import net.minecraft.world.phys.Vec2;
import net.minecraft.world.phys.Vec3;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.function.Supplier;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * /netherPortalCreationController 查看黑白名单功能单元测试。
 */
class NetherPortalCreationControllerCommandTest {
    private static final String KEY_LIST_EMPTY =
            "command.carpet-ice-addition.nether_portal_creation_controller.list.empty";
    private static final String KEY_WHITELIST_LIST =
            "command.carpet-ice-addition.nether_portal_creation_controller.whitelist.list";
    private static final String KEY_BLACKLIST_LIST =
            "command.carpet-ice-addition.nether_portal_creation_controller.blacklist.list";

    @TempDir
    Path saveRoot;

    @BeforeAll
    static void bootstrapMinecraft() {
        SharedConstants.tryDetectVersion();
        Bootstrap.bootStrap();
    }

    @AfterEach
    void shutdown() {
        NetherPortalCreationControllerConfigManager.shutdown();
    }

    @Test
    void translationDictionariesContainListAndEmptyKeys() {
        Map<String, String> zh = CarpetIceAdditionTranslations.get("zh_cn");
        Map<String, String> en = CarpetIceAdditionTranslations.get("en_us");

        assertEquals("无", zh.get(KEY_LIST_EMPTY));
        assertEquals("当前白名单（%1$s）：%2$s", zh.get(KEY_WHITELIST_LIST));
        assertEquals("当前黑名单（%1$s）：%2$s", zh.get(KEY_BLACKLIST_LIST));

        assertEquals("none", en.get(KEY_LIST_EMPTY));
        assertEquals("Current whitelist (%1$s): %2$s", en.get(KEY_WHITELIST_LIST));
        assertEquals("Current blacklist (%1$s): %2$s", en.get(KEY_BLACKLIST_LIST));
    }

    @Test
    void formatsEmptyAndOrderedEntriesInBothLanguagesWithoutExtraState() {
        NetherPortalCreationControllerCommand.Translator zhTranslator =
                dictionaryTranslator(CarpetIceAdditionTranslations.get("zh_cn"));
        NetherPortalCreationControllerCommand.Translator enTranslator =
                dictionaryTranslator(CarpetIceAdditionTranslations.get("en_us"));

        assertEquals(
                "当前白名单（0）：无",
                NetherPortalCreationControllerCommand.formatListMessage(ListType.WHITELIST, Set.of(), zhTranslator)
        );
        assertEquals(
                "Current whitelist (0): none",
                NetherPortalCreationControllerCommand.formatListMessage(ListType.WHITELIST, Set.of(), enTranslator)
        );
        assertEquals(
                "当前黑名单（0）：无",
                NetherPortalCreationControllerCommand.formatListMessage(ListType.BLACKLIST, Set.of(), zhTranslator)
        );
        assertEquals(
                "Current blacklist (0): none",
                NetherPortalCreationControllerCommand.formatListMessage(ListType.BLACKLIST, Set.of(), enTranslator)
        );

        // 验证保持 LinkedHashSet 插入顺序且仅以 ", " 拼接，不额外混入 mode 或写保护信息。
        Set<String> orderedEntries = new LinkedHashSet<>(List.of(
                "minecraft:zombie",
                "minecraft:player",
                "modid:custom_mob"
        ));
        assertEquals(
                "当前白名单（3）：minecraft:zombie, minecraft:player, modid:custom_mob",
                NetherPortalCreationControllerCommand.formatListMessage(ListType.WHITELIST, orderedEntries, zhTranslator)
        );
        assertEquals(
                "Current blacklist (3): minecraft:zombie, minecraft:player, modid:custom_mob",
                NetherPortalCreationControllerCommand.formatListMessage(ListType.BLACKLIST, orderedEntries, enTranslator)
        );
    }

    @Test
    void commandTreeRegistersListAndDirectExecutorsAndPreservesExistingSubcommands() {
        CommandDispatcher<CommandSourceStack> dispatcher = new CommandDispatcher<>();
        NetherPortalCreationControllerCommand.register(dispatcher);

        CommandNode<CommandSourceStack> root = dispatcher.getRoot().getChild("netherPortalCreationController");
        assertNotNull(root);
        assertNotNull(root.getChild("mode"));

        for (String listName : List.of("whitelist", "blacklist")) {
            CommandNode<CommandSourceStack> listNode = root.getChild(listName);
            assertNotNull(listNode);
            assertNotNull(listNode.getCommand(), listName + " 节点自身应可直接执行");

            CommandNode<CommandSourceStack> explicitListNode = listNode.getChild("list");
            assertNotNull(explicitListNode, listName + " 下应存在 list 子节点");
            assertNotNull(explicitListNode.getCommand(), listName + " list 节点应可执行");

            assertNotNull(listNode.getChild("add"));
            assertNotNull(listNode.getChild("remove"));
            assertNotNull(listNode.getChild("clear"));
        }
    }

    @Test
    void executingListAndBareListNodesProduceEquivalentResultsAndRespectPermissions() throws Exception {
        NetherPortalCreationControllerConfigManager.initialize(saveRoot);
        CommandDispatcher<CommandSourceStack> dispatcher = new CommandDispatcher<>();
        NetherPortalCreationControllerCommand.register(dispatcher);

        // 无权限源不可解析执行命令
        CommandSourceStack noPermSource = new CapturingCommandSourceStack(PermissionSet.NO_PERMISSIONS);
        assertThrows(
                CommandSyntaxException.class,
                () -> dispatcher.execute("netherPortalCreationController whitelist", noPermSource)
        );
        assertThrows(
                CommandSyntaxException.class,
                () -> dispatcher.execute("netherPortalCreationController whitelist list", noPermSource)
        );

        // 空名单：返回 0，两种写法等效且 broadcast=false
        assertEquivalentExecution(dispatcher, "netherPortalCreationController whitelist",
                "netherPortalCreationController whitelist list", 0);
        assertEquivalentExecution(dispatcher, "netherPortalCreationController blacklist",
                "netherPortalCreationController blacklist list", 0);

        // 添加条目后：返回条目数，保留顺序，且独立于 mode 改动
        assertTrue(NetherPortalCreationControllerConfigManager.setMode(Mode.BLACKLIST));
        assertTrue(NetherPortalCreationControllerConfigManager.addEntity(ListType.WHITELIST, "zombie"));
        assertTrue(NetherPortalCreationControllerConfigManager.addEntity(ListType.WHITELIST, "player"));
        assertTrue(NetherPortalCreationControllerConfigManager.addEntity(ListType.BLACKLIST, "item"));

        assertEquivalentExecution(dispatcher, "netherPortalCreationController whitelist",
                "netherPortalCreationController whitelist list", 2);
        assertEquivalentExecution(dispatcher, "netherPortalCreationController blacklist",
                "netherPortalCreationController blacklist list", 1);

        // 写保护模式下只读查看仍应正常工作且不抛出异常
        NetherPortalCreationControllerConfigManager.shutdown();
        Path configFile = NetherPortalCreationControllerConfigManager.resolvePath(saveRoot);
        Files.writeString(configFile, "{broken");
        NetherPortalCreationControllerConfigManager.initialize(saveRoot);
        assertTrue(NetherPortalCreationControllerConfigManager.isWriteProtected());

        assertEquivalentExecution(dispatcher, "netherPortalCreationController whitelist",
                "netherPortalCreationController whitelist list", 0);
    }

    private static void assertEquivalentExecution(
            CommandDispatcher<CommandSourceStack> dispatcher,
            String bareCommand,
            String explicitCommand,
            int expectedReturn
    ) throws CommandSyntaxException {
        CapturingCommandSourceStack bareSource = new CapturingCommandSourceStack(PermissionSet.ALL_PERMISSIONS);
        CapturingCommandSourceStack explicitSource = new CapturingCommandSourceStack(PermissionSet.ALL_PERMISSIONS);

        int bareResult = dispatcher.execute(bareCommand, bareSource);
        int explicitResult = dispatcher.execute(explicitCommand, explicitSource);

        assertEquals(expectedReturn, bareResult);
        assertEquals(expectedReturn, explicitResult);
        assertEquals(1, bareSource.messages.size());
        assertEquals(1, explicitSource.messages.size());
        assertEquals(bareSource.messages.getFirst().getString(), explicitSource.messages.getFirst().getString());
        assertFalse(bareSource.broadcasts.getFirst());
        assertFalse(explicitSource.broadcasts.getFirst());
    }

    private static NetherPortalCreationControllerCommand.Translator dictionaryTranslator(Map<String, String> dictionary) {
        return (key, args) -> {
            String template = dictionary.get(key);
            assertNotNull(template, "缺少翻译键: " + key);
            if (args.length == 0) {
                return template;
            }
            Object[] stringArgs = new Object[args.length];
            for (int i = 0; i < args.length; i++) {
                stringArgs[i] = args[i] == null ? "null" : args[i].toString();
            }
            return String.format(Locale.ROOT, template, stringArgs);
        };
    }

    private static final class CapturingCommandSourceStack extends CommandSourceStack {
        private final List<Component> messages = new ArrayList<>();
        private final List<Boolean> broadcasts = new ArrayList<>();

        private CapturingCommandSourceStack(PermissionSet permissions) {
            super(
                    CommandSource.NULL,
                    Vec3.ZERO,
                    Vec2.ZERO,
                    null,
                    permissions,
                    "test",
                    Component.literal("test"),
                    null,
                    null
            );
        }

        @Override
        public void sendSuccess(Supplier<Component> messageSupplier, boolean allowLogging) {
            this.messages.add(messageSupplier.get());
            this.broadcasts.add(allowLogging);
        }
    }
}
