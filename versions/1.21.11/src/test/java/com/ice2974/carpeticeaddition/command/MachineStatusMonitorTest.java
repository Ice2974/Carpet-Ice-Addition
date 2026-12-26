package com.ice2974.carpeticeaddition.command;

import carpet.CarpetServer;
import carpet.logging.Logger;
import carpet.logging.LoggerRegistry;
import com.ice2974.carpeticeaddition.translation.CarpetIceAdditionTranslations;
import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import net.minecraft.ChatFormatting;
import net.minecraft.SharedConstants;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.MutableComponent;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.Bootstrap;
import net.minecraft.server.dedicated.DedicatedPlayerList;
import net.minecraft.server.dedicated.DedicatedServer;
import net.minecraft.server.level.ServerChunkCache;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.LeverBlock;
import net.minecraft.world.level.block.RedStoneWireBlock;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.chunk.LevelChunk;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.lang.reflect.Field;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class MachineStatusMonitorTest {
    private static final BlockPos POS_A = new BlockPos(10, 64, -20);
    private static final BlockPos POS_B = new BlockPos(11, 64, -20);
    private static final BlockPos UNTRACKED_POS = new BlockPos(999, 64, 999);

    private static BlockState LEVER_OFF;
    private static BlockState LEVER_ON;
    private static BlockState STONE;
    private static BlockState COBBLESTONE;
    private static BlockState AIR;
    private static final String LEVER_OFF_STR = "minecraft:lever[face=wall,facing=north,powered=false]";
    private static final String LEVER_ON_STR = "minecraft:lever[face=wall,facing=north,powered=true]";

    @TempDir
    Path saveRoot;

    private ProbeLevel overworld;
    private ProbeLevel nether;
    private List<TransitionEvent> events;

    @BeforeAll
    static void bootstrapMinecraft() {
        SharedConstants.tryDetectVersion();
        Bootstrap.bootStrap();
        LEVER_OFF = Blocks.LEVER.defaultBlockState();
        LEVER_ON = Blocks.LEVER.defaultBlockState().setValue(LeverBlock.POWERED, true);
        STONE = Blocks.STONE.defaultBlockState();
        COBBLESTONE = Blocks.COBBLESTONE.defaultBlockState();
        AIR = Blocks.AIR.defaultBlockState();
    }

    @BeforeEach
    void setUp() throws Exception {
        events = new ArrayList<>();
        overworld = createLevel(Level.OVERWORLD);
        nether = createLevel(Level.NETHER);
        MachineStatusConfigManager.setIndexBuilderForTest(null);
        MachineStatusConfigManager.initialize(saveRoot);
        MachineStatusMonitor.setNotificationSinkForTest((name, oldKind, newKind) ->
                events.add(new TransitionEvent(name, oldKind, newKind)));
    }

    @AfterEach
    void tearDown() {
        MachineStatusMonitor.setNotificationSinkForTest(null);
        MachineStatusConfigManager.setIndexBuilderForTest(null);
        MachineStatusLogger.onServerClosed();
        MachineStatusConfigManager.shutdown();
        LoggerRegistry.stopLoggers();
        CarpetServer.minecraft_server = null;
    }

    @Test
    void coversAllSixValidTransitions() throws Exception {
        MachineStatusConfigManager.addMachine("ironFarm", "minecraft:overworld",
                POS_A.getX(), POS_A.getY(), POS_A.getZ(), LEVER_OFF_STR);
        overworld.setLoadedState(POS_A, LEVER_OFF);

        // 1. STOPPED -> RUNNING
        simulateSetBlock(overworld, POS_A, LEVER_ON);
        // 2. RUNNING -> STOPPED
        simulateSetBlock(overworld, POS_A, LEVER_OFF);
        // 3. STOPPED -> INVALID
        simulateSetBlock(overworld, POS_A, AIR);
        // 4. INVALID -> STOPPED
        simulateSetBlock(overworld, POS_A, LEVER_OFF);
        // 5. STOPPED -> RUNNING, 6. RUNNING -> INVALID, 7. INVALID -> RUNNING
        simulateSetBlock(overworld, POS_A, LEVER_ON);
        simulateSetBlock(overworld, POS_A, STONE);
        simulateSetBlock(overworld, POS_A, LEVER_ON);

        assertEquals(List.of(
                new TransitionEvent("ironFarm", MachineStatusKind.STOPPED, MachineStatusKind.RUNNING),
                new TransitionEvent("ironFarm", MachineStatusKind.RUNNING, MachineStatusKind.STOPPED),
                new TransitionEvent("ironFarm", MachineStatusKind.STOPPED, MachineStatusKind.INVALID),
                new TransitionEvent("ironFarm", MachineStatusKind.INVALID, MachineStatusKind.STOPPED),
                new TransitionEvent("ironFarm", MachineStatusKind.STOPPED, MachineStatusKind.RUNNING),
                new TransitionEvent("ironFarm", MachineStatusKind.RUNNING, MachineStatusKind.INVALID),
                new TransitionEvent("ironFarm", MachineStatusKind.INVALID, MachineStatusKind.RUNNING)
        ), events);
        assertEquals(0, MachineStatusMonitor.activeDepthForTest());
    }

    @Test
    void remainsSilentForUnloadedSameLogicalStateAndFailedWrites() throws Exception {
        String wireOff = MachineStatusQuery.serializeBlockState(
                Blocks.REDSTONE_WIRE.defaultBlockState().setValue(RedStoneWireBlock.POWER, 0));
        MachineStatusConfigManager.addMachine("wire", "minecraft:overworld",
                POS_A.getX(), POS_A.getY(), POS_A.getZ(), wireOff);

        // 变化前区块未加载（UNLOADED -> RUNNING），必须静默
        simulateSetBlockCustom(overworld, POS_A, () -> overworld.setLoadedState(POS_A,
                Blocks.REDSTONE_WIRE.defaultBlockState().setValue(RedStoneWireBlock.POWER, 15)));
        assertTrue(events.isEmpty());

        // 同逻辑状态变更：RUNNING(15) -> RUNNING(10)
        simulateSetBlock(overworld, POS_A, Blocks.REDSTONE_WIRE.defaultBlockState().setValue(RedStoneWireBlock.POWER, 10));
        assertTrue(events.isEmpty());

        // 写入相同状态（或失败写入）
        simulateSetBlock(overworld, POS_A, Blocks.REDSTONE_WIRE.defaultBlockState().setValue(RedStoneWireBlock.POWER, 10));
        simulateSetBlockCustom(overworld, POS_A, () -> { /* no-op failed write */ });
        assertTrue(events.isEmpty());

        // 变化后变为 INVALID，然后 INVALID -> INVALID（石头 -> 圆石）静默
        simulateSetBlock(overworld, POS_A, STONE);
        assertEquals(1, events.size());
        events.clear();
        simulateSetBlock(overworld, POS_A, COBBLESTONE);
        assertTrue(events.isEmpty());

        // 变化后区块卸载（INVALID -> UNLOADED）必须静默
        simulateSetBlockCustom(overworld, POS_A, () -> overworld.unloadChunk(POS_A));
        assertTrue(events.isEmpty());
    }

    @Test
    void handlesSynchronousNestingReboundCascadeCrossPosAndMutablePos() throws Exception {
        MachineStatusConfigManager.addMachine("mA", "minecraft:overworld",
                POS_A.getX(), POS_A.getY(), POS_A.getZ(), LEVER_OFF_STR);
        MachineStatusConfigManager.addMachine("mB", "minecraft:overworld",
                POS_B.getX(), POS_B.getY(), POS_B.getZ(), LEVER_OFF_STR);
        overworld.setLoadedState(POS_A, LEVER_OFF);
        overworld.setLoadedState(POS_B, LEVER_OFF);

        // 同步回弹 A -> B -> A 必须静默
        simulateSetBlockCustom(overworld, POS_A, () -> {
            overworld.setLoadedState(POS_A, LEVER_ON);
            simulateSetBlock(overworld, POS_A, LEVER_OFF);
        });
        assertTrue(events.isEmpty());

        // 同步级联 A(STOPPED) -> B(RUNNING) -> C(INVALID)：忽略中间态 B，仅通知 STOPPED -> INVALID
        simulateSetBlockCustom(overworld, POS_A, () -> {
            overworld.setLoadedState(POS_A, LEVER_ON);
            simulateSetBlock(overworld, POS_A, STONE);
        });
        assertEquals(List.of(new TransitionEvent("mA", MachineStatusKind.STOPPED, MachineStatusKind.INVALID)), events);
        events.clear();

        // 不同坐标同步级联（POS_A 写入期间触发 POS_B），且传入会被原地修改的 MutableBlockPos
        BlockPos.MutableBlockPos mutablePos = POS_A.mutable();
        simulateSetBlockCustom(overworld, mutablePos, () -> {
            overworld.setLoadedState(POS_A, LEVER_OFF);
            mutablePos.set(99, 99, 99);
            simulateSetBlock(overworld, POS_B, LEVER_ON);
        });
        assertEquals(List.of(
                new TransitionEvent("mB", MachineStatusKind.STOPPED, MachineStatusKind.RUNNING),
                new TransitionEvent("mA", MachineStatusKind.INVALID, MachineStatusKind.STOPPED)
        ), events);
        assertEquals(0, MachineStatusMonitor.activeDepthForTest());
    }

    @Test
    void propagatesVanillaExceptionWithoutLeakingActiveStateOrNotifying() throws Exception {
        MachineStatusConfigManager.addMachine("farm", "minecraft:overworld",
                POS_A.getX(), POS_A.getY(), POS_A.getZ(), LEVER_OFF_STR);
        overworld.setLoadedState(POS_A, LEVER_OFF);

        RuntimeException vanillaBoom = new RuntimeException("vanilla failure");
        RuntimeException thrown = assertThrows(RuntimeException.class, () -> {
            MachineStatusMonitor.BlockChangeContext context = MachineStatusMonitor.beginBlockChange(overworld, POS_A);
            assertNotNull(context);
            assertEquals(1, MachineStatusMonitor.activeDepthForTest());
            boolean completedNormally = false;
            try {
                overworld.setLoadedState(POS_A, LEVER_ON);
                throw vanillaBoom;
            } finally {
                MachineStatusMonitor.endBlockChange(context, completedNormally);
            }
        });

        assertSame(vanillaBoom, thrown);
        assertEquals(0, MachineStatusMonitor.activeDepthForTest());
        assertTrue(events.isEmpty());

        // 异常清理后，下一次正常写入仍能准确工作
        simulateSetBlock(overworld, POS_A, LEVER_OFF);
        assertEquals(List.of(new TransitionEvent("farm", MachineStatusKind.RUNNING, MachineStatusKind.STOPPED)), events);
    }

    @Test
    void managementCommandsRemainSilentAndUpdateIndexImmediately() throws Exception {
        overworld.setLoadedState(POS_A, LEVER_ON);
        overworld.setLoadedState(POS_B, LEVER_OFF);

        MachineStatusConfigManager.addMachine("m1", "minecraft:overworld",
                POS_A.getX(), POS_A.getY(), POS_A.getZ(), LEVER_OFF_STR);
        MachineStatusConfigManager.updateMachineState("m1", LEVER_ON_STR);
        MachineStatusConfigManager.renameMachine("m1", "m2");
        MachineStatusConfigManager.moveMachine("m2", "minecraft:overworld",
                POS_B.getX(), POS_B.getY(), POS_B.getZ(), LEVER_OFF_STR);
        assertTrue(events.isEmpty());

        // 旧位置不再触发
        simulateSetBlock(overworld, POS_A, LEVER_OFF);
        assertTrue(events.isEmpty());

        // 新位置立即生效
        simulateSetBlock(overworld, POS_B, LEVER_ON);
        assertEquals(List.of(new TransitionEvent("m2", MachineStatusKind.STOPPED, MachineStatusKind.RUNNING)), events);
        events.clear();

        // 删除后静默且不再触发
        MachineStatusConfigManager.removeMachine("m2");
        assertTrue(events.isEmpty());
        simulateSetBlock(overworld, POS_B, LEVER_OFF);
        assertTrue(events.isEmpty());
    }

    @Test
    void deleteAndRecreateSameNameDuringSetBlockDoesNotNotifyAcrossRecordIdentity() throws Exception {
        MachineStatusConfigManager.addMachine("farm", "minecraft:overworld",
                POS_A.getX(), POS_A.getY(), POS_A.getZ(), LEVER_OFF_STR);
        MachineStatusConfigManager.addMachine("unrelated", "minecraft:overworld",
                POS_B.getX(), POS_B.getY(), POS_B.getZ(), LEVER_OFF_STR);
        overworld.setLoadedState(POS_A, LEVER_OFF);
        overworld.setLoadedState(POS_B, LEVER_OFF);

        // 在单次 setBlock 期间删除 farm 后立即同名同坐标同基准重建：禁止跨记录身份通知
        simulateSetBlockCustom(overworld, POS_A, () -> {
            overworld.setLoadedState(POS_A, LEVER_ON);
            try {
                MachineStatusConfigManager.removeMachine("farm");
                MachineStatusConfigManager.addMachine("farm", "minecraft:overworld",
                        POS_A.getX(), POS_A.getY(), POS_A.getZ(), LEVER_OFF_STR);
            } catch (IOException e) {
                throw new RuntimeException(e);
            }
        });
        assertTrue(events.isEmpty());

        // 在单次 setBlock 期间对 farm 执行 update：禁止跨基准通知
        simulateSetBlockCustom(overworld, POS_A, () -> {
            overworld.setLoadedState(POS_A, LEVER_OFF);
            try {
                MachineStatusConfigManager.updateMachineState("farm", LEVER_ON_STR);
            } catch (IOException e) {
                throw new RuntimeException(e);
            }
        });
        assertTrue(events.isEmpty());

        // 在单次 setBlock 期间仅新增无关机器，原记录 identity 未变，应正常收到通知
        simulateSetBlockCustom(overworld, POS_B, () -> {
            overworld.setLoadedState(POS_B, LEVER_ON);
            try {
                MachineStatusConfigManager.addMachine("extra", "minecraft:the_nether", 0, 64, 0, "minecraft:stone");
            } catch (IOException e) {
                throw new RuntimeException(e);
            }
        });
        assertEquals(List.of(new TransitionEvent("unrelated", MachineStatusKind.STOPPED, MachineStatusKind.RUNNING)), events);
    }

    @Test
    void candidateIndexBuildFailureLeavesDiskMemoryAndRuntimeIndexConsistent() throws Exception {
        MachineStatusConfigManager.addMachine("existing", "minecraft:overworld",
                POS_A.getX(), POS_A.getY(), POS_A.getZ(), LEVER_OFF_STR);
        Path configFile = MachineStatusConfigManager.resolvePath(saveRoot);
        String originalFileContent = Files.readString(configFile);
        MachineStatusPositionIndex originalIndex = MachineStatusMonitor.currentIndex();

        MachineStatusConfigManager.setIndexBuilderForTest(records -> {
            throw new IllegalStateException("simulated index build failure");
        });

        assertThrows(IOException.class, () -> MachineStatusConfigManager.addMachine(
                "broken", "minecraft:overworld", 1, 64, 1, "minecraft:stone"));
        assertEquals(originalFileContent, Files.readString(configFile));
        assertEquals(List.of("existing"), MachineStatusConfigManager.snapshot().stream()
                .map(MachineStatusConfigManager.MachineRecord::name).toList());
        assertSame(originalIndex, MachineStatusMonitor.currentIndex());

        // initialize 时索引构建失败也必须进入写保护并保持索引清空一致
        MachineStatusConfigManager.initialize(saveRoot);
        assertTrue(MachineStatusConfigManager.snapshot().isEmpty());
        assertTrue(MachineStatusMonitor.currentIndex().isEmpty());
        MachineStatusConfigManager.setIndexBuilderForTest(null);
        assertThrows(IOException.class, () -> MachineStatusConfigManager.addMachine(
                "blocked", "minecraft:overworld", 2, 64, 2, "minecraft:stone"));
    }

    @Test
    void supportsMultipleMachinesAtSamePosAndIsolatesDimensions() throws Exception {
        MachineStatusConfigManager.addMachine("beta", "minecraft:overworld",
                POS_A.getX(), POS_A.getY(), POS_A.getZ(), LEVER_ON_STR);
        MachineStatusConfigManager.addMachine("alpha", "minecraft:overworld",
                POS_A.getX(), POS_A.getY(), POS_A.getZ(), LEVER_OFF_STR);
        MachineStatusConfigManager.addMachine("stoneRef", "minecraft:overworld",
                POS_A.getX(), POS_A.getY(), POS_A.getZ(), "minecraft:stone");
        MachineStatusConfigManager.addMachine("netherMachine", "minecraft:the_nether",
                POS_A.getX(), POS_A.getY(), POS_A.getZ(), LEVER_OFF_STR);
        MachineStatusConfigManager.addMachine("badDim", "not a valid dim",
                POS_A.getX(), POS_A.getY(), POS_A.getZ(), LEVER_OFF_STR);
        MachineStatusConfigManager.addMachine("badState", "minecraft:overworld",
                POS_A.getX(), POS_A.getY(), POS_A.getZ(), "invalid[state");

        overworld.setLoadedState(POS_A, LEVER_OFF);
        nether.setLoadedState(POS_A, LEVER_OFF);

        simulateSetBlock(overworld, POS_A, LEVER_ON);

        // alpha: STOPPED -> RUNNING, beta: RUNNING -> STOPPED; stoneRef/badState 始终 INVALID，netherMachine 维度不同
        assertEquals(List.of(
                new TransitionEvent("alpha", MachineStatusKind.STOPPED, MachineStatusKind.RUNNING),
                new TransitionEvent("beta", MachineStatusKind.RUNNING, MachineStatusKind.STOPPED)
        ), events);
        events.clear();

        simulateSetBlock(nether, POS_A, LEVER_ON);
        assertEquals(List.of(
                new TransitionEvent("netherMachine", MachineStatusKind.STOPPED, MachineStatusKind.RUNNING)
        ), events);
    }

    @Test
    void loggerRegistrationOptionsLifecycleAndFormattingMatchSpec() {
        MachineStatusLogger.register();
        Logger registered = LoggerRegistry.getLogger(MachineStatusLogger.LOGGER_NAME);
        assertNotNull(registered);
        assertNull(registered.getDefault());
        assertEquals(0, registered.getOptions().length);
        assertFalse(registered.isOptionValid("all"));
        assertFalse(registered.isOptionValid("running"));
        assertFalse(MachineStatusLogger.active());

        // 验证中英文语言文件中包含全部所需键
        Map<String, String> zh = CarpetIceAdditionTranslations.get("zh_cn");
        Map<String, String> en = CarpetIceAdditionTranslations.get("en_us");
        for (String key : List.of(
                "logger.carpet-ice-addition.machine_status.prefix",
                "logger.carpet-ice-addition.machine_status.separator",
                "logger.carpet-ice-addition.machine_status.arrow"
        )) {
            assertNotNull(zh.get(key), "Missing zh_cn key: " + key);
            assertNotNull(en.get(key), "Missing en_us key: " + key);
        }

        // 验证消息样式段：prefix(GOLD), space, name(WHITE), sep, old(GREEN), arrow, new(YELLOW)
        MutableComponent msg = MachineStatusLogger.formatTransitionMessage(
                "ironFarm", MachineStatusKind.STOPPED, MachineStatusKind.RUNNING);
        assertEquals(ChatFormatting.GOLD.getColor(), msg.getStyle().getColor().getValue());
        List<Component> siblings = msg.getSiblings();
        assertEquals(6, siblings.size());
        assertEquals("ironFarm", siblings.get(1).getString());
        assertEquals(ChatFormatting.WHITE.getColor(), siblings.get(1).getStyle().getColor().getValue());
        assertEquals(ChatFormatting.GREEN.getColor(), siblings.get(3).getStyle().getColor().getValue());
        assertEquals(ChatFormatting.YELLOW.getColor(), siblings.get(5).getStyle().getColor().getValue());

        // 模拟关服清理：即便 __machineStatus 为 true 也必须重置
        MachineStatusLogger.__machineStatus = true;
        assertTrue(MachineStatusLogger.active());
        MachineStatusLogger.onServerClosed();
        assertFalse(MachineStatusLogger.__machineStatus);
        assertFalse(MachineStatusLogger.active());
        assertTrue(MachineStatusMonitor.currentIndex().isEmpty());
    }

    @Test
    void deliversRealLoggerMessagesAcrossSubscribersUnsubscribeDisconnectAndResubscribe() throws Exception {
        ProbePlayerList playerList = createPlayerList();
        ProbeDedicatedServer server = createDedicatedServer(playerList);
        CarpetServer.minecraft_server = server;

        ProbeServerPlayer alice = createPlayer("Alice");
        ProbeServerPlayer bob = createPlayer("Bob");
        ProbeServerPlayer charlie = createPlayer("Charlie");
        playerList.addOnline(alice);
        playerList.addOnline(bob);
        playerList.addOnline(charlie);

        MachineStatusLogger.register();
        MachineStatusMonitor.setNotificationSinkForTest(null); // 使用真实 MachineStatusLogger::notifyTransition
        MachineStatusConfigManager.addMachine("ironFarm", "minecraft:overworld",
                POS_A.getX(), POS_A.getY(), POS_A.getZ(), LEVER_OFF_STR);
        overworld.setLoadedState(POS_A, LEVER_OFF);

        // 无订阅者时快速退出，不发消息
        assertFalse(MachineStatusLogger.active());
        simulateGuardedSetBlock(overworld, POS_A, LEVER_ON);
        assertTrue(alice.messages.isEmpty() && bob.messages.isEmpty() && charlie.messages.isEmpty());

        // Alice 与 Bob 订阅，Charlie 未订阅
        LoggerRegistry.togglePlayerSubscription("Alice", MachineStatusLogger.LOGGER_NAME);
        LoggerRegistry.subscribePlayer("Bob", MachineStatusLogger.LOGGER_NAME, null);
        assertTrue(MachineStatusLogger.__machineStatus);
        assertTrue(MachineStatusLogger.active());

        simulateGuardedSetBlock(overworld, POS_A, LEVER_OFF);
        assertEquals(1, alice.messages.size());
        assertEquals(1, bob.messages.size());
        assertTrue(charlie.messages.isEmpty());
        assertTrue(alice.messages.getFirst().getString().contains("ironFarm"));

        // 部分退订：Alice 退订，Bob 继续接收
        LoggerRegistry.unsubscribePlayer("Alice", MachineStatusLogger.LOGGER_NAME);
        assertTrue(MachineStatusLogger.active());
        simulateGuardedSetBlock(overworld, POS_A, LEVER_ON);
        assertEquals(1, alice.messages.size());
        assertEquals(2, bob.messages.size());
        assertTrue(charlie.messages.isEmpty());

        // 最后一名订阅者退订：__machineStatus 立即归零并走快速退出
        LoggerRegistry.togglePlayerSubscription("Bob", MachineStatusLogger.LOGGER_NAME);
        assertFalse(MachineStatusLogger.__machineStatus);
        assertFalse(MachineStatusLogger.active());
        simulateGuardedSetBlock(overworld, POS_A, LEVER_OFF);
        assertEquals(2, bob.messages.size());

        // 重新订阅后恢复正常通知
        LoggerRegistry.togglePlayerSubscription("Bob", MachineStatusLogger.LOGGER_NAME);
        assertTrue(MachineStatusLogger.active());
        simulateGuardedSetBlock(overworld, POS_A, LEVER_ON);
        assertEquals(3, bob.messages.size());

        // 最后一名订阅者断线：__machineStatus 立即归零
        LoggerRegistry.playerDisconnected(bob);
        playerList.removeOnline("Bob");
        assertFalse(MachineStatusLogger.__machineStatus);
        assertFalse(MachineStatusLogger.active());
        simulateGuardedSetBlock(overworld, POS_A, LEVER_OFF);
        assertEquals(3, bob.messages.size());

        // 断线重连后自动恢复订阅与通知
        playerList.addOnline(bob);
        LoggerRegistry.playerConnected(bob);
        assertTrue(MachineStatusLogger.__machineStatus);
        assertTrue(MachineStatusLogger.active());
        simulateGuardedSetBlock(overworld, POS_A, LEVER_ON);
        assertEquals(4, bob.messages.size());
        assertTrue(charlie.messages.isEmpty());
    }

    @Test
    void benchmarkWrapMethodThreeScenariosForPerformanceEvaluation() throws Exception {
        for (int i = 0; i < 50; i++) {
            MachineStatusConfigManager.addMachine("m" + i, "minecraft:overworld", i * 2, 64, 0, LEVER_OFF_STR);
        }
        overworld.setLoadedState(POS_A, LEVER_OFF);
        MachineStatusConfigManager.addMachine("hitTarget", "minecraft:overworld",
                POS_A.getX(), POS_A.getY(), POS_A.getZ(), LEVER_OFF_STR);

        final int warmup = 200_000;
        final int iterations = 1_000_000;
        final int hitIterations = 50_000;

        Operation<Boolean> directOp = args -> true;
        Operation<Boolean> hitToggleOp = args -> {
            BlockPos pos = (BlockPos) args[0];
            BlockState next = (BlockState) args[1];
            overworld.setLoadedState(pos, next);
            return true;
        };

        // 预热
        for (int i = 0; i < warmup; i++) {
            invokeSimulatedWrap(false, overworld, UNTRACKED_POS, STONE, 3, 512, directOp);
            invokeSimulatedWrap(true, overworld, UNTRACKED_POS, STONE, 3, 512, directOp);
        }

        // 0. 无包装直调基线
        long t0 = System.nanoTime();
        int blackhole = 0;
        for (int i = 0; i < iterations; i++) {
            if (directSetBlockBaseline(UNTRACKED_POS, STONE, 3, 512)) {
                blackhole++;
            }
        }
        long baselineNs = System.nanoTime() - t0;

        // 1. 无订阅者（@WrapMethod Operation.call 路径）
        long t1 = System.nanoTime();
        for (int i = 0; i < iterations; i++) {
            if (invokeSimulatedWrap(false, overworld, UNTRACKED_POS, STONE, 3, 512, directOp)) {
                blackhole++;
            }
        }
        long noSubNs = System.nanoTime() - t1;

        // 2. 有订阅者但无坐标命中（50+ 机器索引查表未命中）
        long t2 = System.nanoTime();
        for (int i = 0; i < iterations; i++) {
            if (invokeSimulatedWrap(true, overworld, UNTRACKED_POS, STONE, 3, 512, directOp)) {
                blackhole++;
            }
        }
        long missNs = System.nanoTime() - t2;

        // 3. 监控坐标命中（交替翻转触发通知）
        MachineStatusMonitor.setNotificationSinkForTest((name, oldKind, newKind) -> {
            // 仅测监控与判定路径开销，避免累积 50k 对象干扰
        });
        long t3 = System.nanoTime();
        for (int i = 0; i < hitIterations; i++) {
            BlockState next = (i & 1) == 0 ? LEVER_ON : LEVER_OFF;
            if (invokeSimulatedWrap(true, overworld, POS_A, next, 3, 512, hitToggleOp)) {
                blackhole++;
            }
        }
        long hitNs = System.nanoTime() - t3;

        assertTrue(blackhole > 0);
        System.out.printf(
                "[MachineStatusPerf] baseline=%.2f ns/op | noSubWrap=%.2f ns/op | subscribedMiss=%.2f ns/op | subscribedHit=%.2f ns/op%n",
                (double) baselineNs / iterations,
                (double) noSubNs / iterations,
                (double) missNs / iterations,
                (double) hitNs / hitIterations
        );
    }

    private static boolean directSetBlockBaseline(BlockPos pos, BlockState state, int flags, int recursionLeft) {
        return pos != null && state != null && flags >= 0 && recursionLeft >= 0;
    }

    private static boolean invokeSimulatedWrap(
            boolean subscribed,
            ServerLevel level,
            BlockPos pos,
            BlockState state,
            int flags,
            int recursionLeft,
            Operation<Boolean> original
    ) {
        if (!subscribed) {
            return original.call(pos, state, flags, recursionLeft);
        }
        MachineStatusMonitor.BlockChangeContext context = MachineStatusMonitor.beginBlockChange(level, pos);
        if (context == null) {
            return original.call(pos, state, flags, recursionLeft);
        }
        boolean completedNormally = false;
        try {
            boolean result = original.call(pos, state, flags, recursionLeft);
            completedNormally = true;
            return result;
        } finally {
            MachineStatusMonitor.endBlockChange(context, completedNormally);
        }
    }

    private static void simulateGuardedSetBlock(ProbeLevel level, BlockPos pos, BlockState newState) {
        if (!MachineStatusLogger.active()) {
            level.setLoadedState(pos, newState);
            return;
        }
        simulateSetBlock(level, pos, newState);
    }

    private static void simulateSetBlock(ProbeLevel level, BlockPos pos, BlockState newState) {
        simulateSetBlockCustom(level, pos, () -> level.setLoadedState(pos, newState));
    }

    private static void simulateSetBlockCustom(ProbeLevel level, BlockPos pos, Runnable action) {
        MachineStatusMonitor.BlockChangeContext context = MachineStatusMonitor.beginBlockChange(level, pos);
        boolean completedNormally = false;
        try {
            action.run();
            completedNormally = true;
        } finally {
            if (context != null) {
                MachineStatusMonitor.endBlockChange(context, completedNormally);
            }
        }
    }

    private static ProbeLevel createLevel(ResourceKey<Level> dimension) throws Exception {
        ProbeChunkCache chunks = allocate(ProbeChunkCache.class);
        chunks.chunks = new HashMap<>();
        ProbeLevel level = allocate(ProbeLevel.class);
        level.chunks = chunks;
        level.dimKey = dimension;
        return level;
    }

    private static ProbeDedicatedServer createDedicatedServer(ProbePlayerList playerList) throws Exception {
        ProbeDedicatedServer server = allocate(ProbeDedicatedServer.class);
        server.players = playerList;
        return server;
    }

    private static ProbePlayerList createPlayerList() throws Exception {
        ProbePlayerList list = allocate(ProbePlayerList.class);
        list.byName = new HashMap<>();
        return list;
    }

    private static ProbeServerPlayer createPlayer(String name) throws Exception {
        ProbeServerPlayer player = allocate(ProbeServerPlayer.class);
        player.playerName = Component.literal(name);
        player.messages = new ArrayList<>();
        return player;
    }

    private static <T> T allocate(Class<T> type) throws Exception {
        Class<?> unsafeType = Class.forName("sun.misc.Unsafe");
        Field instance = unsafeType.getDeclaredField("theUnsafe");
        instance.setAccessible(true);
        return type.cast(unsafeType.getMethod("allocateInstance", Class.class).invoke(instance.get(null), type));
    }

    private record TransitionEvent(String name, MachineStatusKind oldKind, MachineStatusKind newKind) {
    }

    private static final class ProbeLevel extends ServerLevel {
        private ProbeChunkCache chunks;
        private ResourceKey<Level> dimKey;

        private ProbeLevel() {
            super(null, Runnable::run, null, null, Level.OVERWORLD, null, false, 0L, List.of(), false, null);
        }

        @Override
        public ResourceKey<Level> dimension() {
            return dimKey;
        }

        @Override
        public ServerChunkCache getChunkSource() {
            return chunks;
        }

        void setLoadedState(BlockPos pos, BlockState state) {
            long chunkKey = ChunkPos.asLong(pos.getX() >> 4, pos.getZ() >> 4);
            ProbeChunk chunk = chunks.chunks.computeIfAbsent(chunkKey, key -> {
                try {
                    ProbeChunk created = allocate(ProbeChunk.class);
                    created.states = new HashMap<>();
                    return created;
                } catch (Exception e) {
                    throw new RuntimeException(e);
                }
            });
            chunk.states.put(pos.immutable(), state);
        }

        void unloadChunk(BlockPos pos) {
            chunks.chunks.remove(ChunkPos.asLong(pos.getX() >> 4, pos.getZ() >> 4));
        }
    }

    private static final class ProbeChunkCache extends ServerChunkCache {
        private Map<Long, ProbeChunk> chunks;

        private ProbeChunkCache() {
            super(null, null, null, null, Runnable::run, null, 0, 0, false, null, null);
        }

        @Override
        public LevelChunk getChunkNow(int x, int z) {
            return chunks.get(ChunkPos.asLong(x, z));
        }
    }

    private static final class ProbeChunk extends LevelChunk {
        private Map<BlockPos, BlockState> states;

        private ProbeChunk() {
            super(null, new ChunkPos(0, 0));
        }

        @Override
        public BlockState getBlockState(BlockPos pos) {
            return states.getOrDefault(pos.immutable(), AIR);
        }
    }

    private static final class ProbeDedicatedServer extends DedicatedServer {
        private ProbePlayerList players;

        private ProbeDedicatedServer() {
            super(null, null, null, null, null, null, null);
        }

        @Override
        public DedicatedPlayerList getPlayerList() {
            return players;
        }
    }

    private static final class ProbePlayerList extends DedicatedPlayerList {
        private Map<String, ServerPlayer> byName;

        private ProbePlayerList() {
            super(null, null, null);
        }

        void addOnline(ProbeServerPlayer player) {
            byName.put(player.getName().getString(), player);
        }

        void removeOnline(String name) {
            byName.remove(name);
        }

        @Override
        public ServerPlayer getPlayerByName(String name) {
            return byName.get(name);
        }
    }

    private static final class ProbeServerPlayer extends ServerPlayer {
        private Component playerName;
        private List<Component> messages;

        private ProbeServerPlayer() {
            super(null, null, null, null);
        }

        @Override
        public Component getName() {
            return playerName;
        }

        @Override
        public void sendSystemMessage(Component message) {
            messages.add(message);
        }
    }
}
