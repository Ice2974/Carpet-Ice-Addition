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

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class NetherPortalCreationControllerConfigManagerTest {
    @TempDir
    Path configDir;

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
        NetherPortalCreationControllerConfigManager.initialize(configDir);
        Path configFile = NetherPortalCreationControllerConfigManager.resolvePath(configDir);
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
        NetherPortalCreationControllerConfigManager.initialize(configDir);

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
        NetherPortalCreationControllerConfigManager.initialize(configDir);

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
            "{\"mode\":",
            "null",
            "[]",
            "{\"mode\":\"creative\",\"whitelist\":[\"minecraft:player\"]}",
            "{\"mode\":\"\",\"blacklist\":[\"minecraft:zombie\"]}",
            "{\"mode\":null}",
            "{\"mode\":123}",
            "{\"mode\":\"whitelist\",\"whitelist\":\"not-an-array\"}"
    })
    void malformedJsonOrInvalidModeEntersWriteProtectionAndFallsBackToVanilla(String invalidContent) throws IOException {
        Path path = NetherPortalCreationControllerConfigManager.resolvePath(configDir);
        Files.createDirectories(path.getParent());
        Files.writeString(path, invalidContent);

        for (int attempt = 0; attempt < 2; attempt++) {
            NetherPortalCreationControllerConfigManager.initialize(configDir);
            assertTrue(NetherPortalCreationControllerConfigManager.isWriteProtected());
            assertEquals(Snapshot.DEFAULT, NetherPortalCreationControllerConfigManager.snapshot());
            assertTrue(NetherPortalCreationControllerConfigManager.snapshot().allowsEntityId("minecraft:zombie"));
            assertAllMutationsRejectedWithWriteProtection();
            assertEquals(invalidContent, Files.readString(path));
        }

        // 修复后重启恢复可写
        Files.writeString(path, "{\"mode\":\"whitelist\",\"whitelist\":[\"player\"],\"blacklist\":[]}");
        NetherPortalCreationControllerConfigManager.initialize(configDir);
        assertFalse(NetherPortalCreationControllerConfigManager.isWriteProtected());
        assertEquals(
                new Snapshot(Mode.WHITELIST, Set.of("minecraft:player"), Set.of()),
                NetherPortalCreationControllerConfigManager.snapshot()
        );
    }

    @Test
    void ioFailureProtectsExistingFileUntilSuccessfulReinitialization() throws IOException {
        NetherPortalCreationControllerConfigManager.initialize(configDir);
        assertTrue(NetherPortalCreationControllerConfigManager.setMode(Mode.BLACKLIST));
        assertTrue(NetherPortalCreationControllerConfigManager.addEntity(ListType.BLACKLIST, "minecraft:item"));
        NetherPortalCreationControllerConfigManager.shutdown();

        Path path = NetherPortalCreationControllerConfigManager.resolvePath(configDir);
        Path backup = path.resolveSibling("original.json");
        Files.move(path, backup);
        byte[] original = Files.readAllBytes(backup);

        Files.createDirectory(path);
        NetherPortalCreationControllerConfigManager.initialize(configDir);
        assertTrue(NetherPortalCreationControllerConfigManager.isWriteProtected());
        assertEquals(Snapshot.DEFAULT, NetherPortalCreationControllerConfigManager.snapshot());
        Files.delete(path);
        Files.move(backup, path);

        assertAllMutationsRejectedWithWriteProtection();
        assertArrayEquals(original, Files.readAllBytes(path));
        assertFalse(Files.exists(path.resolveSibling("nether_portal_creation_controller.json.tmp")));

        NetherPortalCreationControllerConfigManager.initialize(configDir);
        assertFalse(NetherPortalCreationControllerConfigManager.isWriteProtected());
        assertEquals(
                new Snapshot(Mode.BLACKLIST, Set.of(), Set.of("minecraft:item")),
                NetherPortalCreationControllerConfigManager.snapshot()
        );
    }

    @Test
    void failedSaveDoesNotChangeSnapshotOrExistingFile() throws IOException {
        NetherPortalCreationControllerConfigManager.initialize(configDir);
        assertTrue(NetherPortalCreationControllerConfigManager.setMode(Mode.WHITELIST));
        assertTrue(NetherPortalCreationControllerConfigManager.addEntity(ListType.WHITELIST, "minecraft:player"));
        Path path = NetherPortalCreationControllerConfigManager.resolvePath(configDir);
        String original = Files.readString(path);
        Files.createDirectory(path.resolveSibling("nether_portal_creation_controller.json.tmp"));

        assertThrows(IOException.class, () -> NetherPortalCreationControllerConfigManager.setMode(Mode.BLACKLIST));
        assertEquals(original, Files.readString(path));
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
