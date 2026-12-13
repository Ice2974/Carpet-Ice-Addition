package com.ice2974.carpeticeaddition.command;

import com.ice2974.carpeticeaddition.command.NetherPortalCreationControllerConfigManager.ListType;
import com.ice2974.carpeticeaddition.command.NetherPortalCreationControllerConfigManager.Mode;
import com.ice2974.carpeticeaddition.command.NetherPortalCreationControllerConfigManager.Snapshot;
import com.ice2974.carpeticeaddition.command.NetherPortalCreationControllerConfigManager.WriteProtectedException;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

import java.io.FilterWriter;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class NetherPortalCreationControllerConfigManagerTest {
    @TempDir
    Path saveRoot;

    @AfterEach
    void shutdown() {
        NetherPortalCreationControllerConfigManager.shutdown();
    }

    @Test
    void uninitializedAndShutdownFallbackToVanillaWithoutThrowing() {
        NetherPortalCreationControllerConfigManager.shutdown();
        Snapshot snapshot = assertDoesNotThrow(NetherPortalCreationControllerConfigManager::snapshot);
        assertEquals(Snapshot.DEFAULT, snapshot);
        assertEquals(Mode.VANILLA, snapshot.mode());
        assertTrue(snapshot.whitelist().isEmpty());
        assertTrue(snapshot.blacklist().isEmpty());
        assertTrue(snapshot.allowsEntityId("minecraft:player"));
        assertTrue(snapshot.allowsEntityId("zombie"));
    }

    @Test
    void missingFileIsNotCreatedUntilFirstMutationAndReloadsPersistedState() throws IOException {
        NetherPortalCreationControllerConfigManager.initialize(saveRoot);
        Path configFile = NetherPortalCreationControllerConfigManager.resolvePath(saveRoot);
        assertEquals(saveRoot.resolve("carpet-ice-addition").resolve("nether_portal_creation_controller.json"), configFile);
        assertFalse(Files.exists(configFile));
        assertFalse(NetherPortalCreationControllerConfigManager.setMode(Mode.VANILLA));
        assertFalse(NetherPortalCreationControllerConfigManager.clearList(ListType.WHITELIST));
        assertFalse(NetherPortalCreationControllerConfigManager.clearList(ListType.BLACKLIST));
        assertFalse(Files.exists(configFile));

        assertTrue(NetherPortalCreationControllerConfigManager.setMode(Mode.WHITELIST));
        assertTrue(Files.exists(configFile));
        assertTrue(NetherPortalCreationControllerConfigManager.addEntity(ListType.WHITELIST, "player"));
        assertFalse(NetherPortalCreationControllerConfigManager.addEntity(ListType.WHITELIST, "minecraft:player"));
        assertTrue(NetherPortalCreationControllerConfigManager.addEntity(ListType.BLACKLIST, "item"));
        assertTrue(NetherPortalCreationControllerConfigManager.addEntity(ListType.WHITELIST, "modid:custom_mob"));

        NetherPortalCreationControllerConfigManager.shutdown();
        NetherPortalCreationControllerConfigManager.initialize(saveRoot);

        Snapshot reloaded = NetherPortalCreationControllerConfigManager.snapshot();
        assertEquals(
                new Snapshot(Mode.WHITELIST, Set.of("minecraft:player", "modid:custom_mob"), Set.of("minecraft:item")),
                reloaded
        );
        assertTrue(NetherPortalCreationControllerConfigManager.containsEntity(ListType.WHITELIST, "player"));
        assertTrue(NetherPortalCreationControllerConfigManager.removeEntity(ListType.WHITELIST, "minecraft:player"));
        assertFalse(NetherPortalCreationControllerConfigManager.removeEntity(ListType.WHITELIST, "player"));
        assertTrue(NetherPortalCreationControllerConfigManager.clearList(ListType.BLACKLIST));
        assertFalse(NetherPortalCreationControllerConfigManager.clearList(ListType.BLACKLIST));
    }

    @Test
    void modeAndEmptyListSemanticsMatchSpecification() throws IOException {
        NetherPortalCreationControllerConfigManager.initialize(saveRoot);

        // vanilla 模式：始终放行
        Snapshot vanilla = NetherPortalCreationControllerConfigManager.snapshot();
        assertTrue(vanilla.allowsEntityId("minecraft:player"));
        assertTrue(vanilla.allowsEntityId("minecraft:zombie"));

        // whitelist 模式：空表拒绝所有实体，非空仅放行白名单实体（支持省略 minecraft:）
        assertTrue(NetherPortalCreationControllerConfigManager.setMode(Mode.WHITELIST));
        Snapshot emptyWhitelist = NetherPortalCreationControllerConfigManager.snapshot();
        assertFalse(emptyWhitelist.allowsEntityId("minecraft:player"));
        assertFalse(emptyWhitelist.allowsEntityId("zombie"));

        assertTrue(NetherPortalCreationControllerConfigManager.addEntity(ListType.WHITELIST, "player"));
        Snapshot nonEmptyWhitelist = NetherPortalCreationControllerConfigManager.snapshot();
        assertTrue(nonEmptyWhitelist.allowsEntityId("minecraft:player"));
        assertTrue(nonEmptyWhitelist.allowsEntityId("player"));
        assertFalse(nonEmptyWhitelist.allowsEntityId("minecraft:zombie"));

        // blacklist 模式：空表放行所有实体，非空仅拦截黑名单实体
        assertTrue(NetherPortalCreationControllerConfigManager.setMode(Mode.BLACKLIST));
        Snapshot emptyBlacklist = NetherPortalCreationControllerConfigManager.snapshot();
        assertTrue(emptyBlacklist.allowsEntityId("minecraft:player"));
        assertTrue(emptyBlacklist.allowsEntityId("minecraft:zombie"));

        assertTrue(NetherPortalCreationControllerConfigManager.addEntity(ListType.BLACKLIST, "zombie"));
        Snapshot nonEmptyBlacklist = NetherPortalCreationControllerConfigManager.snapshot();
        assertFalse(nonEmptyBlacklist.allowsEntityId("minecraft:zombie"));
        assertFalse(nonEmptyBlacklist.allowsEntityId("zombie"));
        assertTrue(nonEmptyBlacklist.allowsEntityId("minecraft:player"));
    }

    @ParameterizedTest
    @ValueSource(strings = {
            "",
            "   \n",
            "{\"mode\":",
            "null",
            "[]",
            "{mode:'whitelist',whitelist:[]}",
            "{mode:whitelist}",
            "{\"mode\":'whitelist'}",
            "{\"mode\":\"whitelist\",}",
            "{\"mode\":\"vanilla\"} trailing",
            "{\"mode\":\"vanilla\"} {\"mode\":\"whitelist\"}",
            "{\"mode\":\"vanilla\"} 123",
            "{\"mode\":\"vanilla\"} // comment",
            "/* comment */ {\"mode\":\"vanilla\"}",
            "{\"mode\":\"whitelist\",\"whitelist\":[\"minecraft:player\n\"]}",
            "{\"mode\":\"whitelist\",\"whitelist\":[\"minecraft:player\t\"]}",
            "{\"mode\":\"whitelist\",\"whitelist\":[\"minecraft:player\r\"]}",
            "{\"mode\":\"whitelist\",\"whitelist\":[\"minecraft:player\0\"]}",
            "{\"mode\":\"whitelist\",\"whitelist\":[\"minecraft:player\\\n\"]}",
            "{\"mode\":\"creative\",\"whitelist\":[\"minecraft:player\"]}",
            "{\"mode\":\"\",\"blacklist\":[\"minecraft:zombie\"]}",
            "{\"mode\":null}",
            "{\"mode\":123}",
            "{\"mode\":\"whitelist\",\"whitelist\":\"not-an-array\"}"
    })
    void malformedJsonOrInvalidModeEntersWriteProtectionAndFallsBackToVanilla(String invalidContent) throws IOException {
        Path path = NetherPortalCreationControllerConfigManager.resolvePath(saveRoot);
        Files.createDirectories(path.getParent());
        Files.writeString(path, invalidContent);

        for (int attempt = 0; attempt < 2; attempt++) {
            NetherPortalCreationControllerConfigManager.initialize(saveRoot);
            assertTrue(NetherPortalCreationControllerConfigManager.isWriteProtected());
            assertEquals(Snapshot.DEFAULT, NetherPortalCreationControllerConfigManager.snapshot());
            assertTrue(NetherPortalCreationControllerConfigManager.snapshot().allowsEntityId("minecraft:zombie"));
            assertAllMutationsRejectedWithWriteProtection();
            assertEquals(invalidContent, Files.readString(path));
        }

        // 修复后重启服务器或重新进入存档恢复可写（允许标准 JSON 末尾带空白符）
        Files.writeString(path, "{\"mode\":\"whitelist\",\"whitelist\":[\"player\"],\"blacklist\":[]}  \n");
        NetherPortalCreationControllerConfigManager.initialize(saveRoot);
        assertFalse(NetherPortalCreationControllerConfigManager.isWriteProtected());
        assertEquals(
                new Snapshot(Mode.WHITELIST, Set.of("minecraft:player"), Set.of()),
                NetherPortalCreationControllerConfigManager.snapshot()
        );
    }

    @Test
    void validJsonWithEscapedQuotesAndBackslashesLoadsWithoutWriteProtection() throws IOException {
        Path path = NetherPortalCreationControllerConfigManager.resolvePath(saveRoot);
        Files.createDirectories(path.getParent());
        String validContent = "{\n"
                + "\t\"note\": \"escaped \\\\\",\n"
                + "\t\"mode\": \"whitelist\",\n"
                + "\t\"whitelist\": [\"quote \\\" ignored\", \"minecraft:player\"],\n"
                + "\t\"blacklist\": []\n"
                + "}\n";
        Files.writeString(path, validContent);

        NetherPortalCreationControllerConfigManager.initialize(saveRoot);
        assertFalse(NetherPortalCreationControllerConfigManager.isWriteProtected());
        assertEquals(
                new Snapshot(Mode.WHITELIST, Set.of("minecraft:player"), Set.of()),
                NetherPortalCreationControllerConfigManager.snapshot()
        );
    }

    @Test
    void ioFailureProtectsExistingFileUntilSuccessfulReinitialization() throws IOException {
        NetherPortalCreationControllerConfigManager.initialize(saveRoot);
        assertTrue(NetherPortalCreationControllerConfigManager.setMode(Mode.BLACKLIST));
        assertTrue(NetherPortalCreationControllerConfigManager.addEntity(ListType.BLACKLIST, "minecraft:item"));
        NetherPortalCreationControllerConfigManager.shutdown();

        Path path = NetherPortalCreationControllerConfigManager.resolvePath(saveRoot);
        Path backup = path.resolveSibling("original.json");
        Files.move(path, backup);
        byte[] original = Files.readAllBytes(backup);

        Files.createDirectory(path);
        NetherPortalCreationControllerConfigManager.initialize(saveRoot);
        assertTrue(NetherPortalCreationControllerConfigManager.isWriteProtected());
        assertEquals(Snapshot.DEFAULT, NetherPortalCreationControllerConfigManager.snapshot());
        Files.delete(path);
        Files.move(backup, path);

        assertAllMutationsRejectedWithWriteProtection();
        assertArrayEquals(original, Files.readAllBytes(path));
        assertFalse(Files.exists(path.resolveSibling("nether_portal_creation_controller.json.tmp")));

        NetherPortalCreationControllerConfigManager.initialize(saveRoot);
        assertFalse(NetherPortalCreationControllerConfigManager.isWriteProtected());
        assertEquals(
                new Snapshot(Mode.BLACKLIST, Set.of(), Set.of("minecraft:item")),
                NetherPortalCreationControllerConfigManager.snapshot()
        );
    }

    @Test
    void failedSaveDoesNotChangeSnapshotOrExistingFile() throws IOException {
        NetherPortalCreationControllerConfigManager.initialize(saveRoot);
        assertTrue(NetherPortalCreationControllerConfigManager.setMode(Mode.WHITELIST));
        assertTrue(NetherPortalCreationControllerConfigManager.addEntity(ListType.WHITELIST, "minecraft:player"));
        Path path = NetherPortalCreationControllerConfigManager.resolvePath(saveRoot);
        Path tempDir = path.resolveSibling("nether_portal_creation_controller.json.tmp");
        String original = Files.readString(path);
        Files.createDirectory(tempDir);

        assertThrows(IOException.class, () -> NetherPortalCreationControllerConfigManager.setMode(Mode.BLACKLIST));
        assertTrue(Files.isDirectory(tempDir));
        assertEquals(original, Files.readString(path));
        assertEquals(
                new Snapshot(Mode.WHITELIST, Set.of("minecraft:player"), Set.of()),
                NetherPortalCreationControllerConfigManager.snapshot()
        );
    }

    @Test
    void writerIoExceptionDuringSerializationThrowsIoExceptionAndCleansUpTempFile() throws IOException {
        NetherPortalCreationControllerConfigManager.initialize(saveRoot);
        assertTrue(NetherPortalCreationControllerConfigManager.setMode(Mode.WHITELIST));
        assertTrue(NetherPortalCreationControllerConfigManager.addEntity(ListType.WHITELIST, "minecraft:player"));
        Path path = NetherPortalCreationControllerConfigManager.resolvePath(saveRoot);
        Path tempFile = path.resolveSibling("nether_portal_creation_controller.json.tmp");
        String original = Files.readString(path);
        Snapshot originalSnapshot = NetherPortalCreationControllerConfigManager.snapshot();

        NetherPortalCreationControllerConfigManager.setTempFileWriterOpenerForTest(file -> new FilterWriter(Files.newBufferedWriter(
                file,
                StandardCharsets.UTF_8,
                StandardOpenOption.CREATE,
                StandardOpenOption.TRUNCATE_EXISTING,
                StandardOpenOption.WRITE
        )) {
            @Override
            public void write(String str, int off, int len) throws IOException {
                throw new IOException("Simulated write failure");
            }

            @Override
            public void write(char[] cbuf, int off, int len) throws IOException {
                throw new IOException("Simulated write failure");
            }

            @Override
            public void write(int c) throws IOException {
                throw new IOException("Simulated write failure");
            }
        });

        IOException thrown = assertThrows(
                IOException.class,
                () -> NetherPortalCreationControllerConfigManager.setMode(Mode.BLACKLIST)
        );
        assertNotNull(thrown.getCause());
        assertFalse(Files.exists(tempFile));
        assertEquals(original, Files.readString(path));
        assertEquals(originalSnapshot, NetherPortalCreationControllerConfigManager.snapshot());
    }

    @Test
    void moveFailureCleansUpTempFileWithoutUpdatingSnapshot() throws IOException {
        NetherPortalCreationControllerConfigManager.initialize(saveRoot);
        assertTrue(NetherPortalCreationControllerConfigManager.setMode(Mode.WHITELIST));
        Path path = NetherPortalCreationControllerConfigManager.resolvePath(saveRoot);
        Path tempFile = path.resolveSibling("nether_portal_creation_controller.json.tmp");
        Snapshot originalSnapshot = NetherPortalCreationControllerConfigManager.snapshot();

        Files.delete(path);
        Files.createDirectory(path);
        Files.writeString(path.resolve("keep.txt"), "non-empty");

        assertThrows(IOException.class, () -> NetherPortalCreationControllerConfigManager.setMode(Mode.BLACKLIST));
        assertFalse(Files.exists(tempFile));
        assertEquals(originalSnapshot, NetherPortalCreationControllerConfigManager.snapshot());
    }

    @Test
    void configurationsAreIsolatedPerSaveRoot() throws IOException {
        Path saveA = saveRoot.resolve("world-a");
        Path saveB = saveRoot.resolve("world-b");

        NetherPortalCreationControllerConfigManager.initialize(saveA);
        assertTrue(NetherPortalCreationControllerConfigManager.setMode(Mode.WHITELIST));
        assertTrue(NetherPortalCreationControllerConfigManager.addEntity(ListType.WHITELIST, "minecraft:player"));
        assertTrue(Files.exists(saveA.resolve("carpet-ice-addition").resolve("nether_portal_creation_controller.json")));

        // 切换到另一存档时不会继承前一个存档的配置，写入也各自独立落盘
        NetherPortalCreationControllerConfigManager.initialize(saveB);
        assertEquals(Snapshot.DEFAULT, NetherPortalCreationControllerConfigManager.snapshot());
        assertFalse(Files.exists(saveB.resolve("carpet-ice-addition").resolve("nether_portal_creation_controller.json")));

        assertTrue(NetherPortalCreationControllerConfigManager.setMode(Mode.BLACKLIST));
        assertTrue(NetherPortalCreationControllerConfigManager.addEntity(ListType.BLACKLIST, "minecraft:zombie"));
        assertTrue(Files.exists(saveB.resolve("carpet-ice-addition").resolve("nether_portal_creation_controller.json")));

        NetherPortalCreationControllerConfigManager.initialize(saveA);
        assertEquals(
                new Snapshot(Mode.WHITELIST, Set.of("minecraft:player"), Set.of()),
                NetherPortalCreationControllerConfigManager.snapshot()
        );
    }

    private static void assertAllMutationsRejectedWithWriteProtection() {
        assertThrows(WriteProtectedException.class, () -> NetherPortalCreationControllerConfigManager.setMode(Mode.WHITELIST));
        // 真实配置未知时，即使目标值与回退默认值相同，也不能报告成功。
        assertThrows(WriteProtectedException.class, () -> NetherPortalCreationControllerConfigManager.setMode(Mode.VANILLA));
        assertThrows(WriteProtectedException.class, () -> NetherPortalCreationControllerConfigManager.addEntity(ListType.WHITELIST, "minecraft:player"));
        assertThrows(WriteProtectedException.class, () -> NetherPortalCreationControllerConfigManager.removeEntity(ListType.WHITELIST, "minecraft:player"));
        assertThrows(WriteProtectedException.class, () -> NetherPortalCreationControllerConfigManager.clearList(ListType.WHITELIST));
        assertThrows(WriteProtectedException.class, () -> NetherPortalCreationControllerConfigManager.clearList(ListType.BLACKLIST));
    }
}
